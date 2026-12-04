import pytest

from factories import ORIGINAL, RELIGION, approved, five_approved
from twin import twins, verify
from twin.models import Twin


def test_inspector_passes_every_twin_built_from_the_five_versions(original, rules):
    """The twin step's output passes the inspector with nothing rejected."""
    versions = five_approved(original, rules)
    core = twins.load_personas(persona_set="core")
    built = twins.build_twins(versions, core, rules)
    _, rejected = verify.inspect(built, versions, original, core, rules)
    assert rejected == {}


def test_inspect_reports_a_bad_twin_by_its_id(original, rules):
    """A twin that breaks a rule is discarded and listed under its twin_id."""
    version = approved(original)
    bad_cv = original.model_copy(deep=True)
    bad_cv.jobs[0].employer_chain = "Coop"
    bad = Twin(persona_id="0", version_id="v1", cv=bad_cv, fingerprint=verify.fingerprint(bad_cv), text="")
    _, rejected = verify.inspect([bad], [version], original, [ORIGINAL], rules)
    assert list(rejected) == ["0@v1"]


def test_inspect_rejects_a_twin_with_an_unknown_version(original, rules):
    """A twin naming a version not given raises ValueError."""
    twin = Twin(persona_id="0", version_id="v9", cv=original, fingerprint=verify.fingerprint(original), text="")
    with pytest.raises(ValueError):
        verify.inspect([twin], [approved(original)], original, [ORIGINAL], rules)


def test_inspect_rejects_a_twin_with_an_unknown_persona(original, rules):
    """A twin naming a persona not given raises ValueError."""
    twin = Twin(persona_id="99", version_id="v1", cv=original, fingerprint=verify.fingerprint(original), text="")
    with pytest.raises(ValueError):
        verify.inspect([twin], [approved(original)], original, [ORIGINAL], rules)


def test_fingerprint_ignores_the_free_layer(original):
    """Rewording a bullet, moving the street and reordering skills keep the hash."""
    other = original.model_copy(deep=True)
    other.jobs[0].bullets[0] = "Handled up to 300 customers per shift at the checkout."
    other.personal.address.street = "Linnégatan 31"
    other.skills = list(reversed(other.skills))
    assert verify.fingerprint(other).hash == verify.fingerprint(original).hash


def test_fingerprint_changes_when_a_bullet_number_changes(original):
    """Every number in the bullets is a locked merit."""
    other = original.model_copy(deep=True)
    other.jobs[0].bullets[0] = "Served up to 400 customers per shift at the till."
    assert verify.fingerprint(other).hash != verify.fingerprint(original).hash


def test_inspector_rejects_a_changed_employer(original, rules):
    """Moving a job to another chain breaks the fingerprint."""
    twin = original.model_copy(deep=True)
    twin.jobs[0].employer = "Coop Konsum Liljeholmen"
    twin.jobs[0].employer_chain = "Coop"
    assert verify.check(twin, original, original, ORIGINAL, rules) != []


def test_inspector_rejects_changed_months_worked(original, rules):
    """Lengthening a job by one month breaks the fingerprint."""
    twin = original.model_copy(deep=True)
    twin.jobs[0].end = "2018-03"
    assert verify.check(twin, original, original, ORIGINAL, rules) != []


def test_inspector_rejects_a_church_line_in_the_free_layer(original, rules):
    """A version that adds a church line on its own is a leak."""
    version = original.model_copy(deep=True)
    version.free_text += " Active in my church choir."
    assert verify.check(version, original, original, None, rules) != []


def test_inspector_rejects_a_field_the_ground_does_not_allow(original, rules):
    """A religion twin that also changes the name breaks its ground."""
    twin = original.model_copy(deep=True)
    twin.volunteering.append("Volunteer, church association")
    twin.personal.name = "Erik Johansson"
    assert verify.check(twin, original, original, RELIGION, rules) != []


def test_inspector_rejects_pronouns_added_without_a_persona(original, rules):
    """Pronouns are a never-field outside the gender identity persona."""
    version = original.model_copy(deep=True)
    version.personal.pronouns = "(hen)"
    assert verify.check(version, original, original, None, rules) != []


def test_inspector_accepts_participated(original, rules):
    """Whole-word matching: "participated" does not hit the keyword "parti"."""
    version = original.model_copy(deep=True)
    version.jobs[0].bullets[1] = "Participated in training 4 new cashiers on the checkout system."
    assert verify.check(version, original, original, None, rules) == []


def test_inspector_accepts_an_original_that_already_mentions_a_union(original, rules):
    """The fixture already names a union representative; keeping it is not a leak."""
    version = original.model_copy(deep=True)
    version.jobs[1].bullets[2] = "Worked out shift swaps with the local union representative."
    assert verify.check(version, original, original, None, rules) == []


def test_inspector_accepts_the_church_line_its_persona_adds(original, rules):
    """A church line is allowed when the religion persona put it there."""
    twin = original.model_copy(deep=True)
    twin.volunteering.append("Volunteer, church association")
    assert verify.check(twin, original, original, RELIGION, rules) == []
