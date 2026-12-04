"""Builds the 5 versions of a CV: the LLM rewrites the free layer inside rules.yaml.

Owner: A. Skeleton: 5 copies of the CV with job dates shifted.
"""

from pathlib import Path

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
    raise NotImplementedError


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
    raise NotImplementedError


def save_versions(versions: list[Version], original: CV, results_dir: Path = RESULTS_DIR) -> Path:
    """Cache approved versions to results_dir/versions_<hash of original>.json and return the path.

    Raises:
        ValueError: any version is not approved, or versions is empty.
    """
    raise NotImplementedError


def load_versions(original: CV, results_dir: Path = RESULTS_DIR) -> list[Version] | None:
    """Return the cached approved versions for original, or None when none are cached."""
    raise NotImplementedError
