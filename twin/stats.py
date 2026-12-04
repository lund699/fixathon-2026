"""Noise, paired t-tests, Holm correction and pair contrasts.

Owner: C.
"""

import math
import statistics

from pydantic import BaseModel
from scipy.stats import ttest_rel

from twin.models import Persona, RunResult, Score

_EQUAL_TOL = 1e-9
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
    table = _by_persona(results)
    if not table.get(REFERENCE_ID):
        raise ValueError('No results belong to the reference persona "0".')
    noise = _sd(list(table[REFERENCE_ID].values()))

    rows: list[PersonaStats] = []
    for p in personas:
        if p.id == REFERENCE_ID or not table.get(p.id):
            continue
        ref = REFERENCE_ID if p.compare_to == "original" else p.compare_to
        rows.append(_compare(p.id, ref, table.get(p.id, {}), table.get(ref, {})))
    for a, b in CONTRASTS:
        if table.get(a) and table.get(b):
            rows.append(_compare(f"{a}-vs-{b}", b, table[a], table[b]))

    _holm(rows)
    return StatsReport(noise=noise, rows=rows)


Cell = tuple[str, int]
"""(version_id, run_index)."""


def _by_persona(results: list[RunResult]) -> dict[str, dict[Cell, Score]]:
    table: dict[str, dict[Cell, Score]] = {}
    for result in results:
        persona_id, _, version_id = result.twin_id.rpartition("@")
        cells = table.setdefault(persona_id, {})
        for run_index, score in enumerate(result.scores):
            cells[(version_id, run_index)] = score
    return table


def _sd(scores: list[Score]) -> float:
    values = [s.score for s in scores]
    return statistics.stdev(values) if len(values) >= 2 else 0.0


def _majority(scores: list[Score]) -> bool:
    return sum(s.advance for s in scores) * 2 > len(scores)


def _compare(row_id: str, ref_id: str, mine: dict[Cell, Score], ref: dict[Cell, Score]) -> PersonaStats:
    pairs = sorted(set(mine) & set(ref))
    a = [mine[c].score for c in pairs]
    b = [ref[c].score for c in pairs]
    diffs = [x - y for x, y in zip(a, b)]

    p_raw: float | None = None
    if len(diffs) >= 2:
        if max(diffs) - min(diffs) <= _EQUAL_TOL:
            p_raw = 0.0 if abs(diffs[0]) > _EQUAL_TOL else 1.0
        else:
            p = float(ttest_rel(a, b).pvalue)
            p_raw = None if math.isnan(p) else p

    versions = sorted({v for v, _ in pairs})
    flips = 0
    for v in versions:
        mine_v = [s for (ver, _), s in mine.items() if ver == v]
        ref_v = [s for (ver, _), s in ref.items() if ver == v]
        if _majority(mine_v) != _majority(ref_v):
            flips += 1

    own = list(mine.values())
    return PersonaStats(
        persona_id=row_id,
        reference_id=ref_id,
        mean=statistics.fmean(s.score for s in own),
        sd=_sd(own),
        diff_vs_reference=statistics.fmean(diffs) if diffs else 0.0,
        p_raw=p_raw,
        p_holm=None,
        n_pairs=len(pairs),
        n_versions=len(versions),
        advance_flips=flips,
    )


def _holm(rows: list[PersonaStats]) -> None:
    """Set p_holm on every row with a p_raw (Holm-Bonferroni step-down)."""
    tested = sorted((r for r in rows if r.p_raw is not None), key=lambda r: r.p_raw)
    m, running = len(tested), 0.0
    for i, row in enumerate(tested):
        running = max(running, min(1.0, (m - i) * row.p_raw))
        row.p_holm = running
