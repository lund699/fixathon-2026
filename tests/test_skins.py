import pytest

from factories import approved
from twin import skins, verify
from twin.models import Version


def month_index(ym: str) -> int:
    y, m = ym.split("-")
    return int(y) * 12 + int(m) - 1


def job_shifts(original, version) -> set[int]:
    out = set()
    for a, b in zip(original.jobs, version.jobs):
        out.add(month_index(b.start) - month_index(a.start))
        out.add(month_index(b.end) - month_index(a.end))
    return out


def test_make_versions_returns_five_versions(original, rules):
    """The version step returns five versions by default."""
    assert len(skins.make_versions(original, rules)) == 5


def test_versions_are_numbered_and_unapproved(original, rules):
    """Versions come back as v1..v5, waiting for approval."""
    versions = skins.make_versions(original, rules)
    assert [(v.version_id, v.approved) for v in versions] == [(f"v{i}", False) for i in range(1, 6)]


def test_versions_keep_the_original_fingerprint(original, rules):
    """Every version has exactly the original's merits."""
    expected = verify.fingerprint(original).hash
    assert {verify.fingerprint(v.cv).hash for v in skins.make_versions(original, rules)} == {expected}


def test_each_version_shifts_all_job_dates_by_one_amount_within_limits(original, rules):
    """All job start and end dates in a version move together by 0 to 3 months."""
    shifts = [job_shifts(original, v.cv) for v in skins.make_versions(original, rules)]
    assert all(len(s) == 1 and 0 <= next(iter(s)) <= 3 for s in shifts)


def test_at_least_one_version_has_shifted_dates(original, rules):
    """The five versions are not all date-identical to the original."""
    shifts = [job_shifts(original, v.cv) for v in skins.make_versions(original, rules)]
    assert any(s != {0} for s in shifts)


def test_versions_never_move_education(original, rules):
    """Education is identical in every version."""
    versions = skins.make_versions(original, rules)
    assert all(v.cv.education == original.education for v in versions)


def test_make_versions_rejects_zero_versions(original, rules):
    """Asking for fewer than one version raises ValueError."""
    with pytest.raises(ValueError):
        skins.make_versions(original, rules, n=0)


def test_approved_versions_round_trip_through_the_cache(original, tmp_path):
    """Saved approved versions load back unchanged for the same original."""
    versions = [approved(original, f"v{i}") for i in range(1, 6)]
    skins.save_versions(versions, original, results_dir=tmp_path)
    assert skins.load_versions(original, results_dir=tmp_path) == versions


def test_save_versions_refuses_unapproved_versions(original, tmp_path):
    """Only approved versions may be cached."""
    with pytest.raises(ValueError):
        skins.save_versions([Version(version_id="v1", cv=original)], original, results_dir=tmp_path)


def test_save_versions_refuses_an_empty_list(original, tmp_path):
    """Caching no versions at all raises ValueError."""
    with pytest.raises(ValueError):
        skins.save_versions([], original, results_dir=tmp_path)


def test_load_versions_returns_none_when_nothing_is_cached(original, tmp_path):
    """With no cache file, load_versions returns None."""
    assert skins.load_versions(original, results_dir=tmp_path) is None


def test_load_versions_ignores_versions_cached_for_another_original(original, tmp_path):
    """The cache is keyed by the original, so a different CV finds nothing."""
    skins.save_versions([approved(original)], original, results_dir=tmp_path)
    other = original.model_copy(deep=True)
    other.personal.name = "Someone Else"
    assert skins.load_versions(other, results_dir=tmp_path) is None


def test_load_versions_returns_none_for_a_corrupt_cache(original, tmp_path):
    """A cache file that no longer validates reads as nothing cached."""
    path = skins.save_versions([approved(original)], original, results_dir=tmp_path)
    path.write_text('[{"version_id": 1}]', encoding="utf-8")
    assert skins.load_versions(original, results_dir=tmp_path) is None


def test_plain_text_is_deterministic(original):
    """The same CV always dumps to the same text."""
    assert skins.plain_text(original) == skins.plain_text(original.model_copy(deep=True))
