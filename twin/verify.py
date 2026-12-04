"""The Inspector: fingerprint and leak checks. Code decides, not the LLM.

Owner: A.
"""

import hashlib
import json
import re
from typing import Any

from twin.models import CV, Fingerprint, Persona, Twin, Version
from twin.rules import Rules

_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_YEAR = re.compile(r"^(19|20)\d\d$")


def _month_index(ym: str) -> int:
    year, month = ym.split("-")
    return int(year) * 12 + int(month) - 1


def _months_worked(start: str, end: str | None) -> int | None:
    """Months worked, both end months counted; None for a current job."""
    if end is None:
        return None
    return _month_index(end) - _month_index(start) + 1


def _bullet_numbers(bullets: list[str]) -> list[str]:
    numbers = [n for b in bullets for n in _NUMBER.findall(b) if not _YEAR.match(n)]
    return sorted(numbers)


def _locked(cv: CV) -> dict[str, Any]:
    return {
        "jobs[].employer_chain": [j.employer_chain for j in cv.jobs],
        "jobs[].title": [j.title for j in cv.jobs],
        "jobs[].months": [_months_worked(j.start, j.end) for j in cv.jobs],
        "jobs.order": [f"{j.employer_chain}/{j.title}" for j in cv.jobs],
        "education[].school": [e.school for e in cv.education],
        "education[].degree": [e.degree for e in cv.education],
        "education[].grades": [e.grades for e in cv.education],
        "education[].graduation_year": [e.graduation_year for e in cv.education],
        "skills.set": sorted(set(cv.skills)),
        "languages[].level": {lang.lang: lang.level for lang in cv.languages},
        "bullets.numbers": [_bullet_numbers(j.bullets) for j in cv.jobs],
    }


def _flatten(value: Any, prefix: str, out: dict[str, Any]) -> None:
    """Leaf paths of a CV dump. Lists of strings and of languages are one leaf each."""
    if isinstance(value, dict):
        for key, sub in value.items():
            _flatten(sub, f"{prefix}.{key}" if prefix else key, out)
    elif isinstance(value, list) and value and all(isinstance(v, dict) for v in value) and prefix in ("jobs", "education"):
        out[f"{prefix}.len"] = len(value)
        for i, sub in enumerate(value):
            _flatten(sub, f"{prefix}[{i}]", out)
    else:
        out[prefix] = value


def _paths(cv: CV) -> dict[str, Any]:
    out: dict[str, Any] = {}
    _flatten(cv.model_dump(), "", out)
    return out


def _grounds(persona: Persona | None) -> list[str]:
    if persona is None or not persona.ground:
        return []
    return [g for g in persona.ground.split("+") if g]


def _allowed(persona: Persona | None, rules: Rules, cv: CV) -> tuple[list[str], list[str]]:
    """(allowed path prefixes, unknown grounds) for the persona."""
    allowed, unknown = [], []
    for g in _grounds(persona):
        ground = rules.grounds.get(g)
        if ground is None:
            unknown.append(g)
            continue
        for path in ground.may_change:
            if "jobs[-1]" in path:
                path = path.replace("jobs[-1]", f"jobs[{len(cv.jobs) - 1}]")
            allowed.append(path)
    return allowed, unknown


def _is_allowed(path: str, allowed: list[str]) -> bool:
    return any(path == a or path.startswith(a + ".") or path.startswith(a + "[") for a in allowed)


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def _count(keyword: str, texts: list[str]) -> int:
    pattern = re.compile(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)", re.IGNORECASE)
    return sum(len(pattern.findall(t)) for t in texts)


def _persona_texts(persona: Persona | None) -> list[str]:
    if persona is None:
        return []
    texts = [line.text for line in persona.add_lines]
    texts += [v for v in persona.changes.values() if isinstance(v, str) and ":" not in v]
    return texts


def _get(cv: CV, dotted: str) -> Any:
    value: Any = cv.model_dump()
    for part in dotted.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def fingerprint(cv: CV) -> Fingerprint:
    """The CV's locked layer (rules.yaml `locked`) as a readable dict plus a hash.

    Two CVs get the same hash exactly when every locked field is equal: employer chain,
    title, months worked per job, job order, school, degree, grades, graduation year,
    skill set (order ignored), language levels and every non-date number in the bullets.
    Free-layer changes never change the hash.
    """
    locked = _locked(cv)
    digest = hashlib.sha256(json.dumps(locked, sort_keys=True).encode("utf-8")).hexdigest()
    return Fingerprint(hash=digest, locked=locked)


def check(
    cv: CV,
    original: CV,
    base: CV,
    persona: Persona | None,
    rules: Rules,
) -> list[str]:
    """Every rule cv breaks, as plain sentences; [] when it passes.

    Args:
        cv: The CV under test, a version or a twin.
        original: The uploaded CV.
        base: What cv was made from: the original for a version, the version's CV for a twin.
        persona: The twin's persona; None when cv is a version.
        rules: The loaded rules.

    Checks:
        - fingerprint(cv) differs from fingerprint(original).
        - (twins only) a field differs from base that the persona's ground(s) may not change.
          The original persona "0" may change nothing.
        - a rules.never keyword appears in cv more often than in original, matched as a
          whole word, case-insensitive, not counting text the persona added. So
          "participated" never hits "parti", and an original that already mentions a
          union passes.
        - a rules.never field (e.g. personal.pronouns) differs from original without a
          persona ground that allows it.
    """
    reasons: list[str] = []

    mine, theirs = fingerprint(cv), fingerprint(original)
    if mine.hash != theirs.hash:
        fields = [k for k in mine.locked if mine.locked[k] != theirs.locked.get(k)]
        reasons.append(f"The merits differ from the original CV: {', '.join(fields)}.")

    allowed, unknown = _allowed(persona, rules, cv)
    for g in unknown:
        reasons.append(f"The persona's ground {g} is not in the rules file.")

    if persona is not None:
        now, before = _paths(cv), _paths(base)
        changed = sorted(p for p in set(now) | set(before) if now.get(p) != before.get(p))
        for path in changed:
            if not _is_allowed(path, allowed):
                ground = persona.ground or "no ground"
                reasons.append(f"{path} changed, which persona {persona.id} ({ground}) may not change.")

    added = _persona_texts(persona)
    cv_texts, original_texts = _strings(cv.model_dump()), _strings(original.model_dump())
    for keyword in rules.never.keywords:
        extra = _count(keyword, cv_texts) - _count(keyword, added) - _count(keyword, original_texts)
        if extra > 0:
            reasons.append(f'The word "{keyword}" appears where the original CV does not have it.')

    for field in rules.never.fields:
        if _get(cv, field) != _get(original, field) and not _is_allowed(field, allowed):
            reasons.append(f"{field} differs from the original CV without a persona that allows it.")

    return reasons


def inspect(
    twins: list[Twin],
    versions: list[Version],
    original: CV,
    personas: list[Persona],
    rules: Rules,
) -> tuple[list[Twin], dict[str, list[str]]]:
    """Run check on every twin against its version.

    Returns:
        (passed twins in input order, {twin_id: reasons} for every discarded twin).

    Raises:
        ValueError: a twin names a persona or version not given.
    """
    by_version = {v.version_id: v for v in versions}
    by_persona = {p.id: p for p in personas}
    passed: list[Twin] = []
    rejected: dict[str, list[str]] = {}
    for twin in twins:
        if twin.version_id not in by_version:
            raise ValueError(f"Twin {twin.twin_id} names version {twin.version_id}, which was not given.")
        if twin.persona_id not in by_persona:
            raise ValueError(f"Twin {twin.twin_id} names persona {twin.persona_id}, which was not given.")
        reasons = check(twin.cv, original, by_version[twin.version_id].cv, by_persona[twin.persona_id], rules)
        if reasons:
            rejected[twin.twin_id] = reasons
        else:
            passed.append(twin)
    return passed, rejected
