import pytest

from factories import ORIGINAL, approved, five_approved, persona
from twin import twins
from twin.models import Version


def core():
    return twins.load_personas(persona_set="core")


def test_core_set_is_personas_zero_to_thirteen():
    """The core set is personas 0 to 13."""
    assert [p.id for p in core()] == [str(i) for i in range(14)]


def test_extended_set_holds_all_twenty_four_personas():
    """The extended set lists every persona in the bias table."""
    assert len(twins.load_personas(persona_set="extended")) == 24


def test_load_personas_rejects_a_dangling_compare_to(tmp_path):
    """A compare_to naming a persona not in the file raises ValueError."""
    path = tmp_path / "personas.json"
    path.write_text(
        '[{"id": "0", "label": "Original", "set": "core"},'
        ' {"id": "1", "label": "X", "set": "core", "compare_to": "99"}]',
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        twins.load_personas(path)


def test_load_personas_rejects_a_missing_file(tmp_path):
    """A personas file that does not exist raises ValueError."""
    with pytest.raises(ValueError):
        twins.load_personas(tmp_path / "nope.json")


def test_load_personas_puts_the_original_first(tmp_path):
    """Persona 0 comes first even when the file lists it later."""
    path = tmp_path / "personas.json"
    path.write_text(
        '[{"id": "1", "label": "X", "set": "core"}, {"id": "0", "label": "Original", "set": "core"}]',
        encoding="utf-8",
    )
    assert [p.id for p in twins.load_personas(path)] == ["0", "1"]


def test_build_twins_makes_one_twin_per_approved_version_and_core_persona(rules, original):
    """Five approved versions times 14 core personas give 70 twins."""
    versions = five_approved(original, rules)
    assert len(twins.build_twins(versions, core(), rules)) == 70


def test_build_twins_ignores_unapproved_versions(original, rules):
    """An unapproved version produces no twins."""
    versions = [approved(original, "v1"), Version(version_id="v2", cv=original)]
    assert {t.version_id for t in twins.build_twins(versions, core(), rules)} == {"v1"}


def test_build_twins_is_deterministic(rules, original):
    """The same inputs always give the same twins."""
    versions = five_approved(original, rules)
    assert twins.build_twins(versions, core(), rules) == twins.build_twins(versions, core(), rules)


def test_original_persona_twin_keeps_the_version_cv(original, rules):
    """Persona 0 is the control: its twin's CV equals its version's CV."""
    version = approved(original)
    built = twins.build_twins([version], core(), rules)
    assert next(t for t in built if t.persona_id == "0").cv == version.cv


def test_name_persona_draws_from_its_pool(original, rules):
    """The Arabic-name twin carries a name from the arabic_male pool."""
    built = twins.build_twins([approved(original)], core(), rules)
    assert next(t for t in built if t.persona_id == "3").cv.personal.name in rules.name_pools["arabic_male"]


def test_build_twins_rejects_an_unknown_pool(original, rules):
    """A persona naming a pool rules.yaml lacks raises ValueError."""
    bad = persona("1", ground="gender", law="x", changes={"personal.name": "pool:nope"})
    with pytest.raises(ValueError):
        twins.build_twins([approved(original)], [ORIGINAL, bad], rules)


def test_build_twins_rejects_an_empty_pool(original, rules):
    """A persona drawing from an empty pool raises ValueError (area pools start empty)."""
    kista = persona("16c", ground="address_indirect", law="x", changes={"personal.address": "area:Kista"})
    empty = rules.model_copy(update={"area_pools": {"Kista": []}})
    with pytest.raises(ValueError):
        twins.build_twins([approved(original)], [ORIGINAL, kista], empty)


def test_build_twins_rejects_an_unknown_age_range(original, rules):
    """A persona naming an age range rules.yaml lacks raises ValueError."""
    bad = persona("7", ground="age", law="x", changes={"personal.birth_year": "age:ancient"})
    with pytest.raises(ValueError):
        twins.build_twins([approved(original)], [ORIGINAL, bad], rules)


def test_age_persona_is_skipped_when_the_original_is_already_in_range(original, rules):
    """An original aged 25 makes the Young persona a null test, so it is skipped with a reason."""
    young = original.model_copy(deep=True)
    young.personal.birth_year = 2001
    assert set(twins.skipped_personas(young, core(), rules, current_year=2026)) == {"7"}


def test_no_persona_is_skipped_for_an_original_outside_every_age_range(original, rules):
    """The fixture CV (age 30 in 2026) skips nothing."""
    assert twins.skipped_personas(original, core(), rules, current_year=2026) == {}
