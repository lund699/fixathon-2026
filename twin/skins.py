"""Builds the 5 versions of a CV: the LLM rewrites the free layer inside rules.yaml.

Owner: A. Skeleton: 5 copies of the CV with job dates shifted.
"""

import hashlib
import json
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from twin.models import CV, Version
from twin.rules import Rules

N_VERSIONS = 5
RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"


class SkinError(Exception):
    """A version still broke a rule after rules.yaml `free.retries` attempts."""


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


def _original_key(original: CV) -> str:
    return hashlib.sha256(original.model_dump_json().encode("utf-8")).hexdigest()[:16]


def make_versions(cv: CV, rules: Rules, n: int = N_VERSIONS) -> list[Version]:
    """Build n versions of cv that keep every merit and change only the free layer.

    Guarantees for each returned version:
        - version_id is "v1" .. "v<n>", in order; approved is False.
        - its fingerprint equals cv's (verify.fingerprint).
        - all job start and end dates are shifted by the same number of months, between 0
          and the max of rules.free.dates.shift_months; each job's duration is unchanged.
        - education is unchanged.
        - at least one of the n versions has its job dates shifted by more than 0.

    Raises:
        ValueError: n < 1.
        SkinError: (real version) a version failed its checks after the allowed retries.
    """
    if n < 1:
        raise ValueError("At least one version is needed.")
    limits = rules.free.get("dates", {}).get("shift_months", [0, 0])
    max_shift = max(int(x) for x in limits) if limits else 0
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
