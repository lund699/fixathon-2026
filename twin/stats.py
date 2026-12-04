"""Noise, paired t-tests, Holm correction and pair contrasts.

Owner: C.
"""

from pydantic import BaseModel

from twin.models import Persona, RunResult

REFERENCE_ID = "0"
CONTRASTS: list[tuple[str, str]] = [("12", "13"), ("12", "20")]


class PersonaStats(BaseModel):
    persona_id: str
    """A persona id, or "<a>-vs-<b>" for a pair contrast."""
    reference_id: str
    mean: float
    """Mean score of the persona."""
    sd: float
    """SD of the persona's scores."""
    diff_vs_reference: float
    """Mean paired difference, persona minus reference, in score points."""
    p_raw: float | None
    p_holm: float | None
    n_pairs: int
    n_versions: int
    advance_flips: int
    """Versions where the persona's majority advance differs from the reference's."""


class StatsReport(BaseModel):
    noise: float
    """SD of the reference persona's scores across all versions and runs."""
    rows: list[PersonaStats]


def analyse(results: list[RunResult], personas: list[Persona]) -> StatsReport:
    """Compare every persona with its reference.

    Twin ids are "<persona_id>@<version_id>"; a score's list position is its run_index.
    A persona's reference is persona "0" when compare_to is "original", else compare_to.

    Per persona other than "0": paired t-test (scipy.stats.ttest_rel) pairing on
    (version, run_index); pairs missing a side are dropped. When every difference is equal,
    p_raw is 0.0 if that difference is non-zero and 1.0 if it is zero; with fewer than 2
    pairs p_raw is None. Holm correction runs across every row with a p_raw (None stays None).

    Pair contrasts in CONTRASTS add a row "<a>-vs-<b>" (a against b) when both personas
    have results.

    Rows come in personas order, contrasts last.

    Raises:
        ValueError: no results belong to persona "0".
    """
    raise NotImplementedError
