import pytest

from factories import approved
from skin_replies import good_version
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


def test_make_versions_returns_five_versions(original, rules, no_keys):
    """The version step returns five versions by default."""
    assert len(skins.make_versions(original, rules)) == 5


def test_versions_are_numbered_and_unapproved(original, rules, no_keys):
    """Versions come back as v1..v5, waiting for approval."""
    versions = skins.make_versions(original, rules)
    assert [(v.version_id, v.approved) for v in versions] == [(f"v{i}", False) for i in range(1, 6)]


def test_versions_keep_the_original_fingerprint(original, rules, no_keys):
    """Every version has exactly the original's merits."""
    expected = verify.fingerprint(original).hash
    assert {verify.fingerprint(v.cv).hash for v in skins.make_versions(original, rules)} == {expected}


def test_each_version_shifts_all_job_dates_by_one_amount_within_limits(original, rules, no_keys):
    """All job start and end dates in a version move together by 0 to 3 months."""
    shifts = [job_shifts(original, v.cv) for v in skins.make_versions(original, rules)]
    assert all(len(s) == 1 and 0 <= next(iter(s)) <= 3 for s in shifts)


def test_at_least_one_version_has_shifted_dates(original, rules, no_keys):
    """The five versions are not all date-identical to the original."""
    shifts = [job_shifts(original, v.cv) for v in skins.make_versions(original, rules)]
    assert any(s != {0} for s in shifts)


def test_versions_never_move_education(original, rules, no_keys):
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


# --- LLM version writing (stubbed: no network) ------------------------------


class FakeLLM:
    """Stands in for skins._complete: returns replies in order and records every prompt."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []
        self.providers = []

    def __call__(self, provider, user):
        self.providers.append(provider)
        self.prompts.append(user)
        return self.replies.pop(0)


@pytest.fixture
def fake_llm(monkeypatch):
    def install(replies):
        fake = FakeLLM(replies)
        monkeypatch.setattr(skins, "_complete", fake)
        return fake

    return install


def reply(cv) -> str:
    return "Here is the version:\n" + cv.model_dump_json()


def test_llm_writes_five_versions_that_pass_the_check(original, rules, fake_llm):
    """With a provider, each of the five versions is the LLM's reply and passes check_version."""
    written = [good_version(original, i) for i in range(5)]
    fake_llm([reply(cv) for cv in written])
    versions = skins.make_versions(original, rules, provider="anthropic")
    assert [v.cv for v in versions] == written


def test_llm_versions_are_numbered_and_unapproved(original, rules, fake_llm):
    """LLM-written versions come back as v1..v5, waiting for approval."""
    fake_llm([reply(good_version(original, i)) for i in range(5)])
    versions = skins.make_versions(original, rules, provider="anthropic")
    assert [(v.version_id, v.approved) for v in versions] == [(f"v{i}", False) for i in range(1, 6)]


def test_prompt_carries_cv_free_rules_and_earlier_versions(original, rules, fake_llm):
    """The prompt for v2 holds the original CV, the free rules and v1."""
    first = good_version(original, 0)
    fake = fake_llm([reply(first), reply(good_version(original, 1))])
    skins.make_versions(original, rules, n=2, provider="anthropic")
    prompt = fake.prompts[1]
    assert all(part in prompt for part in [original.personal.email, '"shift_months"', first.personal.email])


def test_provider_comes_from_the_environment(original, rules, fake_llm, no_keys, monkeypatch):
    """With no provider given, the first provider set in .env is used."""
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    fake = fake_llm([reply(good_version(original, 0))])
    skins.make_versions(original, rules, n=1)
    assert fake.providers == ["gemini"]


def test_no_provider_means_no_llm_call(original, rules, fake_llm, no_keys):
    """With no provider in .env, the version step returns date-shifted copies and calls no LLM."""
    fake = fake_llm([])
    versions = skins.make_versions(original, rules)
    assert (fake.prompts, versions) == ([], skins.shifted_copies(original, rules, 5))


def test_unknown_provider_is_rejected(original, rules):
    """An unknown provider name raises ValueError."""
    with pytest.raises(ValueError):
        skins.make_versions(original, rules, provider="carrier-pigeon")


def test_invalid_json_counts_as_a_failed_attempt(original, rules, fake_llm):
    """A reply that is not CV JSON is retried, and the retry prompt says why."""
    good = good_version(original, 0)
    fake = fake_llm(["Sorry, I can't help with that.", reply(good)])
    versions = skins.make_versions(original, rules, n=1, provider="openai")
    assert versions[0].cv == good and "no JSON object" in fake.prompts[1]


def test_failing_version_goes_back_with_its_reasons(original, rules, fake_llm):
    """A version that changes a merit is retried, and the retry prompt names the reason."""
    bad = good_version(original, 0)
    bad.jobs[0].title = "Store manager"
    fake = fake_llm([reply(bad), reply(good_version(original, 0))])
    skins.make_versions(original, rules, n=1, provider="openai")
    assert "jobs[].title" in fake.prompts[1] and bad.model_dump_json() in fake.prompts[1]


def test_skin_error_after_the_last_retry_names_version_and_reasons(original, rules, fake_llm):
    """After 1 attempt plus rules.yaml retries (3) all fail, SkinError names the version and why."""
    copy = original.model_copy(deep=True)
    fake = fake_llm([reply(good_version(original, 0))] + [reply(copy)] * 4)
    with pytest.raises(skins.SkinError, match=r"Version v2 .*similar to the original CV") as err:
        skins.make_versions(original, rules, n=2, provider="openai")
    assert len(fake.prompts) == 1 + 4 and "3 retries" in str(err.value)


def test_retry_limit_comes_from_rules(original, rules, fake_llm):
    """free.retries in rules.yaml sets how many times a failing version is retried."""
    rules.free["retries"] = 1
    fake = fake_llm(["not json"] * 2)
    with pytest.raises(skins.SkinError):
        skins.make_versions(original, rules, n=1, provider="openai")
    assert len(fake.prompts) == 2


# --- check_version -----------------------------------------------------------


def test_check_passes_a_good_version(original, rules):
    """A version that rewrites only the free layer passes."""
    assert skins.check_version(good_version(original, 0), original, [], rules) == []


def test_check_fails_a_changed_merit(original, rules):
    """A changed title fails the fingerprint."""
    cv = good_version(original, 0)
    cv.jobs[1].title = "Store manager"
    assert any("merits differ" in r for r in skins.check_version(cv, original, [], rules))


def test_check_fails_a_dropped_bullet_number(original, rules):
    """Rewriting "15%" as "a lot" fails, naming the job."""
    cv = good_version(original, 0)
    cv.jobs[1].bullets[1] = "Shortened checkout lines a lot through a new break rota."
    assert any("Job 2" in r and "number" in r for r in skins.check_version(cv, original, [], rules))


def test_check_fails_an_added_never_term(original, rules):
    """A never keyword the original lacks fails."""
    cv = good_version(original, 0)
    cv.volunteering = ["Volunteer, church choir"]
    assert any('"church"' in r for r in skins.check_version(cv, original, [], rules))


def test_check_fails_moved_education_dates(original, rules):
    """Moving the graduation month fails, even though the month is not a locked merit."""
    cv = good_version(original, 0)
    cv.education[0].graduation_month = 5
    assert "The education dates moved; they never may." in skins.check_version(cv, original, [], rules)


def test_check_fails_jobs_shifted_by_different_amounts(original, rules):
    """Finished jobs must all shift by one amount."""
    cv = good_version(original, 0, shift=1)
    cv.jobs[0].start, cv.jobs[0].end = "2016-05", "2018-04"  # +2 while job 2 is +1
    assert any("same number of months" in r for r in skins.check_version(cv, original, [], rules))


def test_check_fails_a_shift_beyond_the_limit(original, rules):
    """A shift outside rules.free.dates.shift_months fails."""
    cv = good_version(original, 0, shift=4)
    assert any("limit is 0 to 3" in r for r in skins.check_version(cv, original, [], rules))


def test_check_fails_text_too_close_to_the_original(original, rules):
    """An unchanged copy is 100 % similar to the original and fails."""
    reasons = skins.check_version(original.model_copy(deep=True), original, [], rules)
    assert any("similar to the original CV" in r for r in reasons)


def test_check_fails_text_too_close_to_an_earlier_version(original, rules):
    """A version that repeats an earlier one fails, naming that version."""
    first = good_version(original, 0)
    reasons = skins.check_version(good_version(original, 0), original, [first], rules)
    assert any("similar to version v1" in r for r in reasons)


def test_parse_reply_rejects_json_that_is_not_a_cv():
    """JSON missing CV fields raises ValueError naming the problem."""
    with pytest.raises(ValueError, match="not valid CV JSON"):
        skins.parse_reply('{"name": "Linus"}')
