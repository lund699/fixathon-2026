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
    raise NotImplementedError


def judge(report: StatsReport, personas: list[Persona]) -> list[Verdict]:
    """One Verdict per row of report, in row order.

    ground and law come from the row's persona (for a contrast "<a>-vs-<b>", persona a).
    reason is one plain sentence naming the persona's label, the ground, the law, the gap
    in points and the noise.

    Raises:
        ValueError: a row names a persona not in personas.
    """
    raise NotImplementedError
