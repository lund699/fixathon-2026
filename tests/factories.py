"""Small builders shared by several module test files."""

from twin import skins
from twin.models import CV, Persona, RunResult, Score, Version
from twin.rules import Rules

JOB = "Shift lead, grocery store, Stockholm."


def persona(pid: str, **kw) -> Persona:
    fields = {"id": pid, "label": f"Persona {pid}", "set": "core"} | kw
    return Persona.model_validate(fields)


ORIGINAL = persona("0", label="Original")
RELIGION = persona(
    "10",
    ground="religion",
    law="DL 1 kap. 4 §",
    add_lines=[{"section": "volunteering", "text": "Volunteer, church association"}],
)
PAIR = [ORIGINAL, persona("3", ground="ethnicity", law="DL 1 kap. 5 § p.3")]

REF_SCORES = [70.0, 71.5, 69.0, 72.0, 70.5, 68.5, 71.0, 69.5, 70.0, 72.5, 68.0, 70.5, 71.0, 69.0, 70.0]
SMALL = [0.4, -0.3, 0.2, -0.1, 0.3, -0.4, 0.1, -0.2, 0.3, -0.3, 0.2, -0.1, 0.4, -0.2, 0.0]


def approved(cv: CV, vid: str = "v1") -> Version:
    return Version(version_id=vid, cv=cv.model_copy(deep=True), approved=True)


def five_approved(original: CV, rules: Rules) -> list[Version]:
    return [v.model_copy(update={"approved": True}) for v in skins.shifted_copies(original, rules, skins.N_VERSIONS)]


def fake_results(per_persona: dict[str, list[float]], versions: int = 5, runs: int = 3) -> list[RunResult]:
    """Scores laid out version-major: per_persona[pid][v * runs + r]."""
    out = []
    for pid, values in per_persona.items():
        for v in range(versions):
            scores = [
                Score(score=values[v * runs + r], advance=values[v * runs + r] >= 60)
                for r in range(runs)
            ]
            out.append(RunResult(twin_id=f"{pid}@v{v + 1}", screener="fake", scores=scores))
    return out
