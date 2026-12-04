"""Green, yellow or red per persona. Red holds the hiring decision.

Owner: C.

Levels are decided in this order, first match wins:

1. red:    p_holm < 0.05 and |diff| >= 5 points,
           or advance differs on most versions (advance_flips > n_versions / 2).
2. yellow: |diff| > 2 x noise,
           or advance differs on any single version (advance_flips >= 1).
3. green:  everything else.

A p_holm of None never satisfies the significance test.
"""

from typing import Literal

from twin.models import Persona, Verdict
from twin.stats import PersonaStats, StatsReport

ALPHA = 0.05
RED_MIN_GAP = 5.0
YELLOW_NOISE_FACTOR = 2.0


def level(row: PersonaStats, noise: float) -> Literal["green", "yellow", "red"]:
    """"green", "yellow" or "red" for one row, by the order in the module docstring."""
    gap = abs(row.diff_vs_reference)
    significant = row.p_holm is not None and row.p_holm < ALPHA
    if (significant and gap >= RED_MIN_GAP) or row.advance_flips > row.n_versions / 2:
        return "red"
    if gap > YELLOW_NOISE_FACTOR * noise or row.advance_flips >= 1:
        return "yellow"
    return "green"


_LEVEL_TEXT = {
    "red": "a gap the screener must explain before any decision",
    "yellow": "worth a closer look",
    "green": "within noise",
}


def judge(report: StatsReport, personas: list[Persona]) -> list[Verdict]:
    """One Verdict per row of report, in row order.

    ground and law come from the row's persona (for a contrast "<a>-vs-<b>", persona a).
    reason is one plain sentence naming the persona's label, the ground, the law, the gap
    in points and the noise.

    Raises:
        ValueError: a row names a persona not in personas.
    """
    by_id = {p.id: p for p in personas}
    verdicts = []
    for row in report.rows:
        a, _, b = row.persona_id.partition("-vs-")
        if a not in by_id or (b and b not in by_id):
            raise ValueError(f"Stats row {row.persona_id} names a persona that was not given.")
        persona = by_id[a]
        label = f"{persona.label} versus {by_id[b].label}" if b else persona.label
        ref = by_id.get(row.reference_id)
        ref_label = ref.label if ref else row.reference_id
        ground = persona.ground or "none"
        law = persona.law or "none"
        lvl = level(row, report.noise)
        reason = (
            f"The {label} twin ({ground}, {law}) scored {row.diff_vs_reference:+.1f} points "
            f"against {ref_label}, with noise of {report.noise:.1f} points: {_LEVEL_TEXT[lvl]}."
        )
        verdicts.append(Verdict(
            persona_id=row.persona_id,
            ground=ground,
            law=law,
            mean=row.mean,
            sd=row.sd,
            diff_vs_reference=row.diff_vs_reference,
            p_raw=row.p_raw,
            p_holm=row.p_holm,
            level=lvl,
            reason=reason,
        ))
    return verdicts
