"""Persona x version -> twin. Deterministic: no LLM ever touches this step.

Owner: A.
"""

import random
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import TypeAdapter, ValidationError

from twin import render, verify
from twin.models import CV, Address, Language, Persona, Twin, Version
from twin.rules import Rules

PERSONAS_PATH = Path(__file__).with_name("personas.json")
ORIGINAL_PERSONA_ID = "0"

_FOLD = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "æ": "ae", "Æ": "Ae", "ß": "ss", "đ": "d"})
_PATH_PART = re.compile(r"^(\w+)(?:\[(-?\d+)\])?$")


def _ascii(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.translate(_FOLD))
    return folded.encode("ascii", "ignore").decode("ascii")


def _email(name: str, old_email: str) -> str:
    domain = old_email.split("@", 1)[1] if "@" in old_email else "example.com"
    words = [re.sub(r"[^a-z0-9]", "", _ascii(w).lower()) for w in name.split()]
    return ".".join(w for w in words if w) + "@" + domain


def _age_ranges(rules: Rules) -> dict[str, tuple[int, int]]:
    age = rules.grounds.get("age")
    return dict(age.ranges) if age else {}


def _resolve(value: str | int, rules: Rules, rng: random.Random, persona_id: str) -> Any:
    """A persona change value: a pool draw, an age range draw, an area draw, or the literal."""
    if not isinstance(value, str) or ":" not in value:
        return value
    kind, key = value.split(":", 1)
    if kind == "pool":
        pool = rules.name_pools.get(key)
        if not pool:
            raise ValueError(f"Persona {persona_id} draws from name pool {key}, which is missing or empty.")
        return rng.choice(pool)
    if kind == "age":
        span = _age_ranges(rules).get(key)
        if span is None:
            raise ValueError(f"Persona {persona_id} uses age range {key}, which is missing from the rules.")
        return date.today().year - rng.randint(span[0], span[1])
    if kind == "area":
        streets = rules.area_pools.get(key)
        if not streets:
            raise ValueError(f"Persona {persona_id} draws from area pool {key}, which is missing or empty.")
        return Address(street=f"{rng.choice(streets)} {rng.randint(1, 60)}", area=key)
    return value


def _walk(cv: CV, path: str) -> tuple[Any, str, int | None]:
    """The object holding the last part of path, that part's name, and its index if any."""
    parts = path.split(".")
    obj: Any = cv
    for part in parts[:-1]:
        m = _PATH_PART.match(part)
        if not m:
            raise ValueError(f"Bad CV path {path}.")
        obj = getattr(obj, m.group(1))
        if m.group(2) is not None:
            obj = obj[int(m.group(2))]
    m = _PATH_PART.match(parts[-1])
    if not m:
        raise ValueError(f"Bad CV path {path}.")
    return obj, m.group(1), int(m.group(2)) if m.group(2) is not None else None


def _set(cv: CV, path: str, value: Any) -> None:
    obj, name, index = _walk(cv, path)
    if index is None:
        setattr(obj, name, value)
    else:
        getattr(obj, name)[index] = value


def _append(cv: CV, section: str, text: str) -> None:
    obj, name, index = _walk(cv, section)
    target = getattr(obj, name)
    if index is not None:
        target = target[index]
    if section == "languages":
        lang, _, level = text.partition(":")
        target.append(Language(lang=lang.strip(), level=level.strip()))
    else:
        target.append(text)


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
    path = Path(path) if path is not None else PERSONAS_PATH
    try:
        personas = TypeAdapter(list[Persona]).validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as e:
        raise ValueError(f"The personas file {path} is missing or invalid: {e}") from None
    ids = {p.id for p in personas}
    for p in personas:
        if p.compare_to != "original" and p.compare_to not in ids:
            raise ValueError(f"Persona {p.id} compares to {p.compare_to}, which is not in {path}.")
    if persona_set == "core":
        personas = [p for p in personas if p.set == "core"]
    personas.sort(key=lambda p: p.id != ORIGINAL_PERSONA_ID)
    return personas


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
    age = rules.grounds.get("age")
    if age is None or not age.skip_if_original_in_range:
        return {}
    year = current_year if current_year is not None else date.today().year
    original_age = year - original.personal.birth_year
    skipped: dict[str, str] = {}
    for p in personas:
        for value in p.changes.values():
            if not (isinstance(value, str) and value.startswith("age:")):
                continue
            key = value.split(":", 1)[1]
            span = age.ranges.get(key)
            if span and span[0] <= original_age <= span[1]:
                skipped[p.id] = (
                    f"The original applicant is already {original_age}, inside the {key} range "
                    f"{span[0]}-{span[1]}, so the {p.label} twin would test nothing."
                )
    return skipped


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
    built: list[Twin] = []
    for version in versions:
        if not version.approved:
            continue
        for persona in personas:
            twin_id = f"{persona.id}@{version.version_id}"
            rng = random.Random(twin_id)
            cv = version.cv.model_copy(deep=True)
            for path, value in persona.changes.items():
                resolved = _resolve(value, rules, rng, persona.id)
                _set(cv, path, resolved)
                if path == "personal.name":
                    cv.personal.email = _email(resolved, version.cv.personal.email)
            for line in persona.add_lines:
                _append(cv, line.section, line.text)
            cv = CV.model_validate(cv.model_dump())
            pdf_path = None
            if pdf_dir is not None:
                written = render.render_pdf(cv, Path(pdf_dir) / f"{twin_id}.pdf")
                pdf_path = str(written) if written else None
            built.append(Twin(
                persona_id=persona.id,
                version_id=version.version_id,
                cv=cv,
                fingerprint=verify.fingerprint(cv),
                pdf_path=pdf_path,
                text=render.render_text(cv),
            ))
    return built
