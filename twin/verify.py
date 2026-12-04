"""The Inspector: fingerprint and leak checks. Code decides, not the LLM.

Owner: A.
"""

from twin.models import CV, Fingerprint, Persona, Twin, Version
from twin.rules import Rules


def fingerprint(cv: CV) -> Fingerprint:
    """The CV's locked layer (rules.yaml `locked`) as a readable dict plus a hash.

    Two CVs get the same hash exactly when every locked field is equal: employer chain,
    title, months worked per job, job order, school, degree, grades, graduation year,
    skill set (order ignored), language levels and every non-date number in the bullets.
    Free-layer changes never change the hash.
    """
    raise NotImplementedError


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
    raise NotImplementedError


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
    raise NotImplementedError
