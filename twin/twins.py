"""Persona x version -> twin. Deterministic: no LLM ever touches this step.

Owner: A.
"""

from pathlib import Path
from typing import Literal

from twin.models import CV, Persona, Twin, Version
from twin.rules import Rules

PERSONAS_PATH = Path(__file__).with_name("personas.json")
ORIGINAL_PERSONA_ID = "0"


def load_personas(
    path: Path | str | None = None,
    persona_set: Literal["core", "extended"] = "core",
) -> list[Persona]:
    """Load personas in file order.

    Args:
        path: personas JSON (a list of Persona objects); None means PERSONAS_PATH.
        persona_set: "core" returns only core personas; "extended" returns all of them.

    Returns:
        The personas, the original "0" always first.

    Raises:
        ValueError: the file is invalid, or a compare_to names a persona not in the file.
    """
    raise NotImplementedError


def skipped_personas(
    original: CV,
    personas: list[Persona],
    rules: Rules,
    current_year: int | None = None,
) -> dict[str, str]:
    """Personas the run must skip, with one plain reason each.

    An age persona is skipped when the original's age (current_year - birth_year) already
    falls in its range and rules.grounds.age.skip_if_original_in_range is true.
    current_year None means this calendar year. Returns {} when nothing is skipped.
    """
    raise NotImplementedError


def build_twins(
    versions: list[Version],
    personas: list[Persona],
    rules: Rules,
    pdf_dir: Path | None = None,
) -> list[Twin]:
    """One twin per approved version x persona, versions outer, personas inner.

    Each twin deep-copies the version's CV, draws pool values with a fixed seed per
    (persona, version), applies `changes`, then appends `add_lines`. When the name
    changes, the email is rebuilt as firstname.lastname at the original's domain.
    An add_line to "languages" is written "Lang: level". The original persona "0"
    gives a twin whose CV equals the version's CV.

    Twin.fingerprint comes from verify.fingerprint, Twin.text from render.render_text.
    With pdf_dir, PDFs are rendered there and pdf_path set; otherwise pdf_path is None.

    The caller removes skipped personas first. Unapproved versions are ignored.
    Same inputs always give the same twins.

    Raises:
        ValueError: a persona references a pool or range missing from rules, or empty.
    """
    raise NotImplementedError
