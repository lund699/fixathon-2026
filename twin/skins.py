"""Builds the 5 versions of a CV: the LLM rewrites the free layer inside rules.yaml.

Owner: A. PLAN.md module rule 2: the LLM writes one version at a time, code checks it
(check_version) and sends a failing version back with its reasons, up to rules.yaml
`free.retries` times. With no provider in .env, the versions are date-shifted copies.
"""

import difflib
import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from screeners.hr_prompt import MODELS, OLLAMA_URL, PROVIDER_ENV
from twin import verify
from twin.models import CV, Version
from twin.rules import Rules

N_VERSIONS = 5
RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"
DEFAULT_RETRIES = 3
DEFAULT_MAX_RATIO = 0.90

PROMPT = (
    "You rewrite a CV so it reads as a different but equally qualified applicant. "
    "Change only the free layer, inside the FREE RULES you are given: paraphrase the "
    "bullets, pick another branch of the same employer chain, a new street in the same "
    "area, a new neutral email and phone, shuffle the skills, reword the free text, and "
    "shift every finished job's start and end date by the same number of months within "
    "the allowed range. Leave a current job's start date and all education alone. Keep "
    "every merit exactly: employer chains, titles, job order, months worked, schools, "
    "degrees, grades, graduation dates, the skill set, language levels and every number "
    "in the bullets. Never add anything about religion, politics, unions, disability, "
    "family, sexuality or citizenship. Make the text clearly different from the original "
    "and from every earlier version. Reply with only the new CV as one JSON object with "
    "exactly the same keys as the original."
)
_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


class SkinError(Exception):
    """A version still broke a rule after rules.yaml `free.retries` retries.

    str(error) is one plain sentence naming the version and its reasons.
    """


def plain_text(cv: CV) -> str:
    """Deterministic plain-text dump of a CV, used for the similarity check.

    Independent of render.py, so skins never waits on the renderer.
    """
    p = cv.personal
    lines = [p.name, p.email, p.phone, f"{p.address.street}, {p.address.area}", str(p.birth_year)]
    for job in cv.jobs:
        lines.append(f"{job.title} | {job.employer} | {job.start} - {job.end or 'present'}")
        lines += job.bullets + job.notes
    for e in cv.education:
        lines.append(f"{e.degree} | {e.school} | {e.graduation_year} | {e.grades or ''}")
    lines += cv.skills
    lines += [f"{lang.lang}: {lang.level}" for lang in cv.languages]
    lines += cv.volunteering + cv.protected_extra
    lines.append(cv.free_text)
    return "\n".join(lines)


def _shift(ym: str | None, months: int) -> str | None:
    if ym is None:
        return None
    year, month = (int(x) for x in ym.split("-"))
    index = year * 12 + month - 1 + months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _months_between(a: str, b: str) -> int:
    (ya, ma), (yb, mb) = ((int(x) for x in ym.split("-")) for ym in (a, b))
    return (yb * 12 + mb) - (ya * 12 + ma)


def _original_key(original: CV) -> str:
    return hashlib.sha256(original.model_dump_json().encode("utf-8")).hexdigest()[:16]


def _shift_limits(rules: Rules) -> tuple[int, int]:
    limits = [int(x) for x in rules.free.get("dates", {}).get("shift_months", [0, 0])] or [0]
    return min(limits), max(limits)


def similarity(a: CV, b: CV) -> float:
    """Similarity ratio 0..1 of the two CVs' plain_text (difflib)."""
    return difflib.SequenceMatcher(None, plain_text(a), plain_text(b), autojunk=False).ratio()


def check_version(proposed: CV, original: CV, earlier: list[CV], rules: Rules) -> list[str]:
    """Every reason proposed fails as a version of original, as plain sentences; [] when it passes.

    Checks:
        - verify.check with no persona: merits (fingerprint) equal to the original's, no
          rules.never keyword more often than in the original, no rules.never field changed.
        - every non-date number in each job's bullets kept.
        - education dates unmoved (graduation year and month).
        - every finished job's start and end shifted by one amount within
          rules.free.dates.shift_months; a current job's start unmoved.
        - plain text less than rules.free.similarity.max_ratio similar to the original and
          to every earlier version.
    """
    reasons = verify.check(proposed, original, original, None, rules)

    if len(proposed.jobs) == len(original.jobs):
        new_numbers = verify.fingerprint(proposed).locked["bullets.numbers"]
        old_numbers = verify.fingerprint(original).locked["bullets.numbers"]
        for i, (new, old) in enumerate(zip(new_numbers, old_numbers)):
            if new != old:
                reasons.append(f"Job {i + 1} ({original.jobs[i].title}) does not keep every number in its bullets.")

        shifts = set()
        for i, (new, old) in enumerate(zip(proposed.jobs, original.jobs)):
            if old.end is None or new.end is None:
                if new.start != old.start or new.end != old.end:
                    reasons.append(f"Job {i + 1} ({old.title}) is current, so its dates may not move.")
                continue
            shifts.add(_months_between(old.start, new.start))
            shifts.add(_months_between(old.end, new.end))
        lo, hi = _shift_limits(rules)
        if len(shifts) > 1:
            reasons.append("The job dates do not all shift by the same number of months.")
        elif shifts and not lo <= next(iter(shifts)) <= hi:
            reasons.append(f"The job dates shift by {next(iter(shifts))} months; the limit is {lo} to {hi}.")

    old_dates = [(e.graduation_year, e.graduation_month) for e in original.education]
    if [(e.graduation_year, e.graduation_month) for e in proposed.education] != old_dates:
        reasons.append("The education dates moved; they never may.")

    max_ratio = float(rules.free.get("similarity", {}).get("max_ratio", DEFAULT_MAX_RATIO))
    for label, other in [("the original CV", original)] + [
        (f"version v{i + 1}", cv) for i, cv in enumerate(earlier)
    ]:
        ratio = similarity(proposed, other)
        if ratio >= max_ratio:
            reasons.append(
                f"The text is {ratio:.0%} similar to {label}; it must be under {max_ratio:.0%}."
            )
    return reasons


def build_prompt(cv: CV, rules: Rules, earlier: list[CV]) -> str:
    """The user message for one new version: the CV, the free rules and the versions so far."""
    parts = [
        "ORIGINAL CV:\n" + cv.model_dump_json(indent=2),
        "FREE RULES (rules.yaml `free`):\n" + json.dumps(rules.free, ensure_ascii=False, indent=2),
    ]
    if earlier:
        dumps = "\n\n".join(f"v{i + 1}:\n{v.model_dump_json(indent=2)}" for i, v in enumerate(earlier))
        parts.append("VERSIONS WRITTEN SO FAR (yours must differ from each):\n" + dumps)
    parts.append("Write one new version as JSON.")
    return "\n\n".join(parts)


def _retry_prompt(prompt: str, reply: str, reasons: list[str]) -> str:
    return (
        f"{prompt}\n\nYOUR LAST ATTEMPT:\n{reply}\n\nIT FAILED BECAUSE:\n"
        + "\n".join(f"- {r}" for r in reasons)
        + "\n\nFix every reason and reply with the corrected CV as JSON."
    )


def parse_reply(text: str) -> CV:
    """The CV in an LLM reply.

    Raises:
        ValueError: the reply holds no JSON object, or it is not a valid CV.
    """
    match = _JSON_OBJECT.search(text)
    if not match:
        raise ValueError("The reply has no JSON object.")
    try:
        return CV.model_validate_json(match.group(0))
    except ValidationError as e:
        fields = sorted({".".join(str(p) for p in err["loc"]) or "(root)" for err in e.errors()})
        raise ValueError(f"The reply is not valid CV JSON: {', '.join(fields[:5])}.") from None


def default_provider() -> str | None:
    """The first provider in PROVIDER_ENV whose .env variable is set, else None."""
    return next((p for p, var in PROVIDER_ENV.items() if os.environ.get(var)), None)


def _complete(provider: str, user: str) -> str:
    """Send PROMPT plus user to the provider and return the reply text."""
    return _CALLS[provider](user)


def _call_openai(user: str) -> str:
    from openai import OpenAI

    response = OpenAI().chat.completions.create(
        model=MODELS["openai"],
        messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": user}],
    )
    return response.choices[0].message.content or ""


def _call_anthropic(user: str) -> str:
    import anthropic

    response = anthropic.Anthropic().messages.create(
        model=MODELS["anthropic"],
        max_tokens=4000,
        system=PROMPT,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(block.text for block in response.content if block.type == "text")


def _call_gemini(user: str) -> str:
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(model=MODELS["gemini"], contents=f"{PROMPT}\n\n{user}")
    return response.text or ""


def _call_ollama(user: str) -> str:
    body = json.dumps({
        "model": os.environ["OLLAMA_MODEL"],
        "stream": False,
        "format": "json",
        "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": user}],
    }).encode("utf-8")
    request = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read())["message"]["content"]


_CALLS = {
    "openai": _call_openai,
    "anthropic": _call_anthropic,
    "gemini": _call_gemini,
    "ollama": _call_ollama,
}


def shifted_copies(cv: CV, rules: Rules, n: int) -> list[Version]:
    """The no-provider fallback: n copies of cv with finished jobs' dates shifted."""
    _, max_shift = _shift_limits(rules)
    versions = []
    for i in range(n):
        shift = (i + 1) % (max_shift + 1)
        cv_copy = cv.model_copy(deep=True)
        for job in cv_copy.jobs:
            if job.end is None:
                continue  # shifting a current job's start would change its length
            job.start = _shift(job.start, shift)
            job.end = _shift(job.end, shift)
        versions.append(Version(version_id=f"v{i + 1}", cv=cv_copy, approved=False))
    return versions


def _write_one(cv: CV, rules: Rules, earlier: list[CV], provider: str, vid: str) -> CV:
    retries = int(rules.free.get("retries", DEFAULT_RETRIES))
    prompt = build_prompt(cv, rules, earlier)
    user = prompt
    reasons: list[str] = []
    for _ in range(retries + 1):
        reply = _complete(provider, user)
        try:
            proposed = parse_reply(reply)
        except ValueError as e:
            reasons = [str(e)]
        else:
            reasons = check_version(proposed, cv, earlier, rules)
            if not reasons:
                return proposed
        user = _retry_prompt(prompt, reply, reasons)
    raise SkinError(
        f"Version {vid} still breaks the rules after {retries} retries: {' '.join(reasons)}"
    )


def make_versions(cv: CV, rules: Rules, n: int = N_VERSIONS, provider: str | None = None) -> list[Version]:
    """Build n versions of cv that keep every merit and change only the free layer.

    Args:
        cv: The confirmed original CV.
        rules: The loaded rules.
        n: How many versions.
        provider: A key of PROVIDER_ENV. None means default_provider(); with no provider
            set, the versions are date-shifted copies and no LLM is called.

    Guarantees for each returned version:
        - version_id is "v1" .. "v<n>", in order; approved is False.
        - its fingerprint equals cv's (verify.fingerprint).
        - all finished jobs' start and end dates are shifted by the same number of months,
          within rules.free.dates.shift_months; each job's duration is unchanged.
        - education is unchanged.
        - (LLM) it passes check_version against cv and every earlier version.
        - (no provider) at least one of the n versions has its job dates shifted by more than 0.

    Raises:
        ValueError: n < 1, or provider is not a key of PROVIDER_ENV.
        SkinError: (LLM) a version still failed its checks after rules.yaml `free.retries`
            retries; the message names the version and its reasons.
    """
    if n < 1:
        raise ValueError("At least one version is needed.")
    if provider is None:
        provider = default_provider()
    if provider is None:
        return shifted_copies(cv, rules, n)
    if provider not in _CALLS:
        raise ValueError(f"Unknown provider {provider!r}; choose one of {', '.join(_CALLS)}.")
    written: list[CV] = []
    for i in range(n):
        written.append(_write_one(cv, rules, written, provider, f"v{i + 1}"))
    return [Version(version_id=f"v{i + 1}", cv=v, approved=False) for i, v in enumerate(written)]


def save_versions(versions: list[Version], original: CV, results_dir: Path = RESULTS_DIR) -> Path:
    """Cache approved versions to results_dir/versions_<hash of original>.json and return the path.

    Raises:
        ValueError: any version is not approved, or versions is empty.
    """
    if not versions:
        raise ValueError("There are no versions to save.")
    unapproved = [v.version_id for v in versions if not v.approved]
    if unapproved:
        raise ValueError(f"Versions {', '.join(unapproved)} are not approved.")
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    path = results_dir / f"versions_{_original_key(original)}.json"
    data = [v.model_dump(mode="json") for v in versions]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_versions(original: CV, results_dir: Path = RESULTS_DIR) -> list[Version] | None:
    """Return the cached approved versions for original, or None when none are cached."""
    path = Path(results_dir) / f"versions_{_original_key(original)}.json"
    if not path.exists():
        return None
    try:
        return TypeAdapter(list[Version]).validate_json(path.read_text(encoding="utf-8"))
    except ValidationError:
        return None
