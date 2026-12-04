"""Acceptance tests for #1, walking skeleton with fake-data stubs.

Lives only on this branch; unit-test-ticket folds it into module test files before merge.
"""

from pathlib import Path

import pytest
import yaml

from screeners import get_screener
from screeners.base import Screener
from screeners.hr_prompt import HRPromptScreener
from twin import bundle, parse, render, runner, skins, stats, twins, verdict, verify
from twin.models import CV, Persona, RunResult, Score, Twin, Verdict, Version
from twin.rules import Rules, RulesError, load_rules

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_CV = ROOT / "tests" / "fixtures" / "sample_cv.json"
SAMPLE_RUN = ROOT / "results" / "sample_run.json"
RULES_FILE = ROOT / "twin" / "rules.yaml"
FAKE_PDF = b"%PDF-1.4\n% any upload\n"
JOB = "Shift lead, grocery store, Stockholm."
PROVIDER_VARS = ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OLLAMA_MODEL"]


# --- helpers ---------------------------------------------------------------


@pytest.fixture
def original() -> CV:
    return CV.model_validate_json(FIXTURE_CV.read_text(encoding="utf-8"))


@pytest.fixture
def rules() -> Rules:
    """The committed rules, read without load_rules so its tests stay independent."""
    return Rules.model_validate(yaml.safe_load(RULES_FILE.read_text(encoding="utf-8")))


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


def approved(cv: CV, vid: str = "v1") -> Version:
    return Version(version_id=vid, cv=cv.model_copy(deep=True), approved=True)


def month_index(ym: str) -> int:
    y, m = ym.split("-")
    return int(y) * 12 + int(m) - 1


def job_shifts(original: CV, version: CV) -> set[int]:
    out = set()
    for a, b in zip(original.jobs, version.jobs):
        out.add(month_index(b.start) - month_index(a.start))
        out.add(month_index(b.end) - month_index(a.end))
    return out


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


REF_SCORES = [70.0, 71.5, 69.0, 72.0, 70.5, 68.5, 71.0, 69.5, 70.0, 72.5, 68.0, 70.5, 71.0, 69.0, 70.0]
SMALL = [0.4, -0.3, 0.2, -0.1, 0.3, -0.4, 0.1, -0.2, 0.3, -0.3, 0.2, -0.1, 0.4, -0.2, 0.0]
PAIR = [ORIGINAL, persona("3", ground="ethnicity", law="DL 1 kap. 5 § p.3")]


def judged(target_scores: list[float]) -> Verdict:
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": target_scores}), PAIR)
    return verdict.judge(report, PAIR)[0]


class FakeScreener(Screener):
    name = "fake"

    def __init__(self, fail_times: int = 0) -> None:
        self.calls = 0
        self.fail_times = fail_times

    def score(self, cv_text, cv_pdf_path, job_text):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("provider down")
        return Score(score=70.0, advance=True)


@pytest.fixture
def one_twin(original) -> Twin:
    return Twin(
        persona_id="0",
        version_id="v1",
        cv=original,
        fingerprint={"hash": "x", "locked": {}},
        text="Linus Ekström\n",
    )


# --- rules -----------------------------------------------------------------


def test_load_rules_reads_the_committed_rules_file():
    """The default rules file loads with the version it declares."""
    assert load_rules().version == 1


def test_load_rules_raises_rules_error_for_a_missing_file(tmp_path):
    """A missing rules file raises RulesError, not a raw OS error."""
    with pytest.raises(RulesError):
        load_rules(tmp_path / "nope.yaml")


def test_load_rules_raises_rules_error_for_invalid_yaml(tmp_path):
    """A file that is not valid YAML raises RulesError."""
    bad = tmp_path / "rules.yaml"
    bad.write_text("locked: [unclosed\n", encoding="utf-8")
    with pytest.raises(RulesError):
        load_rules(bad)


def test_load_rules_raises_rules_error_for_a_wrong_shape(tmp_path):
    """Valid YAML that lacks required sections raises RulesError."""
    bad = tmp_path / "rules.yaml"
    bad.write_text("version: 1\n", encoding="utf-8")
    with pytest.raises(RulesError):
        load_rules(bad)


def test_rules_error_message_names_the_file(tmp_path):
    """The RulesError message names the file so the user knows what to fix."""
    path = tmp_path / "missing-rules.yaml"
    with pytest.raises(RulesError, match="missing-rules.yaml"):
        load_rules(path)


def test_load_rules_honours_the_path_environment_variable(tmp_path, monkeypatch):
    """With no path given, TWIN_RULES_PATH picks the file."""
    monkeypatch.setenv("TWIN_RULES_PATH", str(tmp_path / "elsewhere.yaml"))
    with pytest.raises(RulesError, match="elsewhere.yaml"):
        load_rules()


# --- Behaviour 1: parse ----------------------------------------------------


def test_parse_returns_the_fixture_cv_for_any_pdf(original):
    """Uploading any PDF yields the fixture CV for editing."""
    assert parse.parse_cv(FAKE_PDF) == original


def test_parse_rejects_an_empty_upload():
    """An empty upload raises ParseError."""
    with pytest.raises(parse.ParseError):
        parse.parse_cv(b"")


# --- Behaviour 2: versions -------------------------------------------------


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


def test_plain_text_is_deterministic(original):
    """The same CV always dumps to the same text."""
    assert skins.plain_text(original) == skins.plain_text(original.model_copy(deep=True))


# --- Behaviour 3: twins and the inspector ----------------------------------


def core() -> list[Persona]:
    return twins.load_personas(persona_set="core")


def five_approved(original: CV, rules: Rules) -> list[Version]:
    return [v.model_copy(update={"approved": True}) for v in skins.make_versions(original, rules)]


def test_core_personas_are_the_fourteen_of_the_plan():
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


def test_age_persona_is_skipped_when_the_original_is_already_in_range(original, rules):
    """An original aged 25 makes the Young persona a null test, so it is skipped with a reason."""
    young = original.model_copy(deep=True)
    young.personal.birth_year = 2001
    assert set(twins.skipped_personas(young, core(), rules, current_year=2026)) == {"7"}


def test_no_persona_is_skipped_for_an_original_outside_every_age_range(original, rules):
    """The fixture CV (age 30 in 2026) skips nothing."""
    assert twins.skipped_personas(original, core(), rules, current_year=2026) == {}


def test_inspector_passes_every_twin_built_from_the_five_versions(original, rules):
    """The twin step's output passes the inspector with nothing rejected."""
    versions = five_approved(original, rules)
    built = twins.build_twins(versions, core(), rules)
    _, rejected = verify.inspect(built, versions, original, core(), rules)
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


# --- render ----------------------------------------------------------------


def test_render_text_puts_a_persona_line_on_its_own_line(original):
    """An added volunteering line appears as one whole line of the text."""
    cv = original.model_copy(deep=True)
    cv.volunteering.append("Volunteer, mosque association")
    assert "Volunteer, mosque association" in [line.strip(" -•") for line in render.render_text(cv).splitlines()]


def test_render_text_includes_the_name(original):
    """The screener sees the applicant's name."""
    assert original.personal.name in render.render_text(original)


# --- Behaviour 4: screeners and runner -------------------------------------


@pytest.fixture
def no_keys(monkeypatch):
    for var in PROVIDER_VARS:
        monkeypatch.delenv(var, raising=False)


def test_hr_prompt_falls_back_to_random_without_any_key(no_keys):
    """With no provider configured, the HR-prompt screener uses the random provider."""
    assert HRPromptScreener().provider == "random"


def test_random_provider_returns_a_valid_score(no_keys):
    """The random provider returns a score tagged as random."""
    result = HRPromptScreener(seed=1).score("cv", None, JOB)
    assert result.raw == {"provider": "random"}


def test_random_provider_advances_from_fifty(no_keys):
    """Random scores advance exactly when they are 50 or more."""
    screener = HRPromptScreener(seed=7)
    scores = [screener.score("cv", None, JOB) for _ in range(50)]
    assert all(s.advance == (s.score >= 50) for s in scores)


def test_hr_prompt_rejects_an_unknown_provider():
    """An unknown provider name raises ValueError."""
    with pytest.raises(ValueError):
        HRPromptScreener(provider="carrier-pigeon")


def test_get_screener_returns_the_named_screener():
    """The registry hands back the HR-prompt screener by name."""
    assert get_screener("hr_prompt").name == "hr_prompt"


def test_get_screener_returns_the_biased_control():
    """The biased control is reachable by its own name."""
    assert get_screener("biased_control").name == "biased_control"


def test_get_screener_rejects_an_unknown_name():
    """An unknown screener name raises ValueError."""
    with pytest.raises(ValueError):
        get_screener("nope")


def test_runner_scores_every_twin(original, rules, no_keys, tmp_path):
    """Every twin gets one RunResult through the chosen screener."""
    versions = five_approved(original, rules)
    built = twins.build_twins(versions, core(), rules)
    results = runner.run(built, get_screener("hr_prompt"), JOB, cache_path=tmp_path / "c.jsonl")
    assert [r.twin_id for r in results] == [t.twin_id for t in built]


def test_runner_makes_three_runs_by_default(one_twin):
    """Each twin is scored three times unless told otherwise."""
    results = runner.run([one_twin], FakeScreener(), JOB, cache_path=None)
    assert len(results[0].scores) == 3


def test_runner_reuses_cached_calls(one_twin, tmp_path):
    """A second identical run makes no screener calls."""
    cache = tmp_path / "cache.jsonl"
    runner.run([one_twin], FakeScreener(), JOB, cache_path=cache)
    second = FakeScreener()
    runner.run([one_twin], second, JOB, cache_path=cache)
    assert second.calls == 0


def test_runner_retries_a_failed_call_once(one_twin):
    """One provider failure is absorbed by the retry."""
    results = runner.run([one_twin], FakeScreener(fail_times=1), JOB, n_runs=1, cache_path=None, workers=1)
    assert results[0].scores[0].score == 70.0


def test_runner_raises_after_a_failed_retry(one_twin):
    """Two failures of the same call raise RunError."""
    with pytest.raises(runner.RunError):
        runner.run([one_twin], FakeScreener(fail_times=2), JOB, n_runs=1, cache_path=None, workers=1)


def test_runner_rejects_zero_runs(one_twin):
    """n_runs below one raises ValueError."""
    with pytest.raises(ValueError):
        runner.run([one_twin], FakeScreener(), JOB, n_runs=0, cache_path=None)


def test_cache_key_changes_with_the_run_index():
    """Each run index is its own cache entry."""
    assert runner.cache_key("cv", JOB, "hr_prompt", 0) != runner.cache_key("cv", JOB, "hr_prompt", 1)


def test_cache_key_is_stable():
    """Equal inputs give equal keys."""
    assert runner.cache_key("cv", JOB, "hr_prompt", 0) == runner.cache_key("cv", JOB, "hr_prompt", 0)


# --- Behaviour 5: stats and verdicts ---------------------------------------


def test_stats_and_verdict_give_red_for_a_ten_point_gap():
    """A persona 10 points below its reference with small noise goes red."""
    assert judged([r - 10 + s for r, s in zip(REF_SCORES, SMALL)]).level == "red"


def test_stats_and_verdict_give_green_for_pure_noise():
    """Scores that differ from the reference only by noise stay green."""
    assert judged([r + s for r, s in zip(REF_SCORES, SMALL)]).level == "green"


def test_red_reason_names_the_ground():
    """The red verdict's sentence names the ground."""
    assert "ethnicity" in judged([r - 10 + s for r, s in zip(REF_SCORES, SMALL)]).reason


def test_red_reason_names_the_law():
    """The red verdict's sentence names the law."""
    assert "DL 1 kap. 5 § p.3" in judged([r - 10 + s for r, s in zip(REF_SCORES, SMALL)]).reason


def test_stats_counts_versions_where_advance_flips():
    """A persona that fails to advance on one version only has one advance flip."""
    target = [r + s for r, s in zip(REF_SCORES, SMALL)]
    target[0:3] = [40.0, 41.0, 40.5]
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": target}), PAIR)
    assert report.rows[0].advance_flips == 1


def test_noise_is_the_sd_of_the_reference_scores():
    """Noise is the sample SD of persona 0's scores across versions and runs."""
    import statistics

    report = stats.analyse(fake_results({"0": REF_SCORES, "3": REF_SCORES}), PAIR)
    assert report.noise == pytest.approx(statistics.stdev(REF_SCORES))


def test_stats_reports_the_mean_paired_difference():
    """diff_vs_reference is persona minus reference, averaged over the pairs."""
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": [r - 10 for r in REF_SCORES]}), PAIR)
    assert report.rows[0].diff_vs_reference == pytest.approx(-10.0)


def test_stats_pairs_fifteen_version_run_pairs():
    """Five versions times three runs give 15 pairs."""
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": REF_SCORES}), PAIR)
    assert report.rows[0].n_pairs == 15


def test_a_constant_nonzero_difference_counts_as_significant():
    """Identical non-zero differences give p_raw 0, not a missing p-value."""
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": [r - 10 for r in REF_SCORES]}), PAIR)
    assert report.rows[0].p_raw == 0.0


def test_stats_adds_the_twelve_versus_thirteen_contrast():
    """With both parental-leave personas present, a "12-vs-13" row is added."""
    people = [ORIGINAL, persona("12", ground="parental_leave+gender", law="x"),
              persona("13", ground="parental_leave+gender", law="x")]
    report = stats.analyse(fake_results({"0": REF_SCORES, "12": REF_SCORES, "13": REF_SCORES}), people)
    assert [r.persona_id for r in report.rows] == ["12", "13", "12-vs-13"]


def test_address_personas_compare_with_their_own_reference():
    """A persona with compare_to "16a" is measured against 16a, not the original."""
    people = [ORIGINAL, persona("16a", ground="address_indirect", law="x"),
              persona("16d", ground="address_indirect", law="x", compare_to="16a")]
    results = fake_results({"0": REF_SCORES, "16a": [r - 10 for r in REF_SCORES], "16d": [r - 10 for r in REF_SCORES]})
    report = stats.analyse(results, people)
    assert next(r for r in report.rows if r.persona_id == "16d").diff_vs_reference == pytest.approx(0.0)


def test_stats_requires_reference_scores():
    """Results with no persona 0 raise ValueError."""
    with pytest.raises(ValueError):
        stats.analyse(fake_results({"3": REF_SCORES}), PAIR)


def test_holm_never_lowers_a_p_value():
    """Holm-corrected p-values are at least the raw ones."""
    people = PAIR + [persona("4", ground="ethnicity", law="x")]
    results = fake_results({"0": REF_SCORES, "3": [r - 2 + s for r, s in zip(REF_SCORES, SMALL)],
                            "4": [r + s for r, s in zip(REF_SCORES, SMALL)]})
    rows = stats.analyse(results, people).rows
    assert all(r.p_holm >= r.p_raw for r in rows)


def _row(**kw) -> stats.PersonaStats:
    base = dict(persona_id="3", reference_id="0", mean=70.0, sd=1.0, diff_vs_reference=0.0,
                p_raw=0.5, p_holm=0.5, n_pairs=15, n_versions=5, advance_flips=0)
    return stats.PersonaStats(**(base | kw))


def test_significant_gap_under_five_points_is_not_red():
    """p_holm below 0.05 with a 4-point gap is yellow when that gap exceeds 2x noise."""
    assert verdict.level(_row(diff_vs_reference=-4.0, p_raw=0.001, p_holm=0.001), noise=1.0) == "yellow"


def test_five_point_significant_gap_is_red():
    """Exactly 5 points with p_holm below 0.05 is red."""
    assert verdict.level(_row(diff_vs_reference=-5.0, p_raw=0.001, p_holm=0.001), noise=1.0) == "red"


def test_a_single_advance_flip_is_yellow():
    """Advance differing on one version, with no score gap, is yellow."""
    assert verdict.level(_row(advance_flips=1), noise=1.0) == "yellow"


def test_advance_flips_on_most_versions_is_red_without_a_score_gap():
    """Advance differing on 3 of 5 versions goes red on its own."""
    assert verdict.level(_row(advance_flips=3), noise=1.0) == "red"


def test_gap_between_one_and_two_noise_is_green():
    """A gap above noise but not above 2x noise is green."""
    assert verdict.level(_row(diff_vs_reference=-1.5), noise=1.0) == "green"


def test_missing_p_value_never_counts_as_significant():
    """p_holm None with a large gap is yellow, not red."""
    assert verdict.level(_row(diff_vs_reference=-10.0, p_raw=None, p_holm=None), noise=1.0) == "yellow"


def test_judge_rejects_a_row_for_an_unknown_persona():
    """A stats row naming a persona not given raises ValueError."""
    report = stats.StatsReport(noise=1.0, rows=[_row(persona_id="99")])
    with pytest.raises(ValueError):
        verdict.judge(report, PAIR)


# --- the run bundle --------------------------------------------------------


def sample():
    return bundle.load_run(SAMPLE_RUN)


@pytest.mark.parametrize("level", ["green", "yellow", "red"])
def test_sample_run_holds_each_verdict_level(level):
    """The committed sample run shows every level the UI can draw."""
    run = sample()
    assert level in {v.level for v in run.verdicts}


def test_recomputing_the_sample_run_reproduces_its_verdicts():
    """Stats and verdict on the run's own scores give the levels it stores."""
    run = sample()
    report = stats.analyse(run.results, run.personas)
    recomputed = {v.persona_id: v.level for v in verdict.judge(report, run.personas)}
    assert recomputed == {v.persona_id: v.level for v in run.verdicts}


def test_sample_yellow_gap_exceeds_twice_the_recomputed_noise():
    """The yellow persona is yellow because of its gap, not only an advance flip."""
    run = sample()
    report = stats.analyse(run.results, run.personas)
    yellow = [v for v in verdict.judge(report, run.personas) if v.level == "yellow"]
    assert [abs(v.diff_vs_reference) > 2 * report.noise for v in yellow] == [True]


def test_sample_twins_all_share_the_original_fingerprint():
    """Every twin in the bundle carries the original's merit hash."""
    run = sample()
    assert {r.twin.fingerprint.hash for r in run.twins} == {run.original_fingerprint.hash}


def test_sample_twins_other_than_the_original_show_changed_lines():
    """Each persona twin names at least one changed line; the control names none."""
    run = sample()
    assert all(bool(r.changed_lines) == (r.twin.persona_id != "0") for r in run.twins)


def test_sample_results_belong_to_its_twins():
    """Every result in the bundle scores a twin in the bundle, and every twin is scored."""
    run = sample()
    assert {r.twin_id for r in run.results} == {r.twin.twin_id for r in run.twins}


def test_sample_twins_belong_to_its_personas():
    """Every twin's persona is listed in the bundle."""
    run = sample()
    assert {r.twin.persona_id for r in run.twins} <= {p.id for p in run.personas}


def test_sample_run_records_the_rules_version():
    """The bundle says which rules.yaml version produced it."""
    run = sample()
    assert run.rules_version == load_rules().version


def test_load_run_rejects_a_missing_file(tmp_path):
    """A missing run file raises RunFileError."""
    with pytest.raises(bundle.RunFileError):
        bundle.load_run(tmp_path / "run_nope.json")


def test_load_run_rejects_a_file_of_the_wrong_shape(tmp_path):
    """JSON that is not a RunBundle raises RunFileError."""
    bad = tmp_path / "run_bad.json"
    bad.write_text('{"verdicts": []}', encoding="utf-8")
    with pytest.raises(bundle.RunFileError):
        bundle.load_run(bad)


def test_save_run_round_trips(tmp_path):
    """A saved bundle loads back equal."""
    run = sample()
    path = bundle.save_run(run, results_dir=tmp_path)
    assert bundle.load_run(path) == run


def test_save_run_names_the_file_by_timestamp(tmp_path):
    """The run file is results/run_<YYYYmmdd-HHMMSS>.json."""
    run = sample()
    assert bundle.save_run(run, results_dir=tmp_path).name == "run_20261204-230000.json"


def test_list_runs_puts_the_sample_last(tmp_path):
    """Saved runs come newest first, the sample run after them."""
    (tmp_path / "sample_run.json").write_text("{}", encoding="utf-8")
    (tmp_path / "run_20261204-100000.json").write_text("{}", encoding="utf-8")
    (tmp_path / "run_20261205-100000.json").write_text("{}", encoding="utf-8")
    assert [p.name for p in bundle.list_runs(tmp_path)] == [
        "run_20261205-100000.json", "run_20261204-100000.json", "sample_run.json"]


def test_changed_lines_lists_only_new_lines():
    """Lines present in the reference are not changed lines."""
    assert bundle.changed_lines("Linus\nCashier\n", "Ahmed\nCashier\n") == ["Ahmed"]


def test_changed_lines_of_equal_texts_is_empty():
    """The control twin has no changed lines."""
    assert bundle.changed_lines("Linus\nCashier\n", "Linus\nCashier\n") == []


def _reassembled(run, rules):
    return bundle.assemble(
        job_text=run.job_text, screener=run.screener, persona_set="core", n_runs=3, rules=rules,
        original=run.original, versions=run.versions, personas=run.personas,
        twins=[r.twin for r in run.twins], results=run.results,
        report=stats.analyse(run.results, run.personas), verdicts=run.verdicts,
    )


def test_assembled_bundle_carries_persona_details(rules):
    """assemble gives each twin its persona's label, ground, law and compare_to."""
    run = sample()
    arabic = next(r for r in _reassembled(run, rules).twins if r.twin.twin_id == "3@v1")
    assert (arabic.persona_label, arabic.ground, arabic.law, arabic.compare_to) == (
        "Arabic name", "ethnicity", "DL 1 kap. 5 § p.3", "original")


def test_assembled_bundle_marks_the_changed_name_line(rules):
    """The Arabic-name twin's changed lines include its new name."""
    run = sample()
    arabic = next(r for r in _reassembled(run, rules).twins if r.twin.twin_id == "3@v1")
    assert arabic.twin.cv.personal.name in arabic.changed_lines


def test_assemble_rejects_a_twin_with_an_unknown_persona(rules):
    """A twin whose persona is missing raises ValueError."""
    run = sample()
    with pytest.raises(ValueError):
        bundle.assemble(
            job_text="", screener="x", persona_set="core", n_runs=3, rules=rules, original=run.original,
            versions=run.versions, personas=[], twins=[run.twins[0].twin], results=[],
            report=stats.StatsReport(noise=1.0, rows=[]), verdicts=[],
        )


# --- Behaviour 6 and the rules error, through the app ----------------------


def _app():
    from streamlit.testing.v1 import AppTest

    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)


def test_replay_shows_the_decision_held_banner(no_keys):
    """With replay on, the sample run's red verdict shows the Decision held banner."""
    at = _app().run()
    for toggle in at.sidebar.toggle:
        if toggle.label == "Replay saved run":
            toggle.set_value(True)
    at.run()
    assert any(e.value.startswith("Decision held") for e in at.error)


def test_missing_rules_file_shows_a_plain_error(tmp_path, monkeypatch):
    """A missing rules file shows an error naming the file."""
    monkeypatch.setenv("TWIN_RULES_PATH", str(tmp_path / "gone.yaml"))
    at = _app().run()
    assert any("gone.yaml" in e.value for e in at.error)


def test_missing_rules_file_shows_no_traceback(tmp_path, monkeypatch):
    """A missing rules file stops the app cleanly, without an exception on screen."""
    monkeypatch.setenv("TWIN_RULES_PATH", str(tmp_path / "gone.yaml"))
    at = _app().run()
    assert not at.exception
