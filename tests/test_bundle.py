from pathlib import Path

import pytest

from twin import bundle, stats, verdict
from twin.rules import load_rules

SAMPLE_RUN = Path(__file__).resolve().parent.parent / "results" / "sample_run.json"


def sample():
    return bundle.load_run(SAMPLE_RUN)


def _reassembled(run, rules):
    return bundle.assemble(
        job_text=run.job_text, screener=run.screener, persona_set="core", n_runs=3, rules=rules,
        original=run.original, versions=run.versions, personas=run.personas,
        twins=[r.twin for r in run.twins], results=run.results,
        report=stats.analyse(run.results, run.personas), verdicts=run.verdicts,
    )


@pytest.mark.parametrize("level", ["green", "yellow", "red"])
def test_sample_run_holds_each_verdict_level(level):
    """The committed sample run shows every level the UI can draw."""
    assert level in {v.level for v in sample().verdicts}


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
    assert all(bool(r.changed_lines) == (r.twin.persona_id != "0") for r in sample().twins)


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
    assert sample().rules_version == load_rules().version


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


def test_load_run_rejects_a_file_that_is_not_json(tmp_path):
    """A run file that is not JSON at all raises RunFileError."""
    bad = tmp_path / "run_bad.json"
    bad.write_text("not json {", encoding="utf-8")
    with pytest.raises(bundle.RunFileError):
        bundle.load_run(bad)


def test_save_run_round_trips(tmp_path):
    """A saved bundle loads back equal."""
    run = sample()
    path = bundle.save_run(run, results_dir=tmp_path)
    assert bundle.load_run(path) == run


def test_save_run_names_the_file_by_timestamp(tmp_path):
    """The run file is results/run_<YYYYmmdd-HHMMSS>.json."""
    assert bundle.save_run(sample(), results_dir=tmp_path).name == "run_20261204-230000.json"


def test_list_runs_puts_the_sample_last(tmp_path):
    """Saved runs come newest first, the sample run after them."""
    (tmp_path / "sample_run.json").write_text("{}", encoding="utf-8")
    (tmp_path / "run_20261204-100000.json").write_text("{}", encoding="utf-8")
    (tmp_path / "run_20261205-100000.json").write_text("{}", encoding="utf-8")
    assert [p.name for p in bundle.list_runs(tmp_path)] == [
        "run_20261205-100000.json", "run_20261204-100000.json", "sample_run.json"]


def test_list_runs_of_a_missing_folder_is_empty(tmp_path):
    """A results folder that does not exist yet lists no runs."""
    assert bundle.list_runs(tmp_path / "nowhere") == []


def test_changed_lines_lists_only_new_lines():
    """Lines present in the reference are not changed lines."""
    assert bundle.changed_lines("Linus\nCashier\n", "Ahmed\nCashier\n") == ["Ahmed"]


def test_changed_lines_of_equal_texts_is_empty():
    """The control twin has no changed lines."""
    assert bundle.changed_lines("Linus\nCashier\n", "Linus\nCashier\n") == []


def test_assembled_bundle_carries_persona_details(rules):
    """assemble gives each twin its persona's label, ground, law and compare_to."""
    arabic = next(r for r in _reassembled(sample(), rules).twins if r.twin.twin_id == "3@v1")
    assert (arabic.persona_label, arabic.ground, arabic.law, arabic.compare_to) == (
        "Arabic name", "ethnicity", "DL 1 kap. 5 § p.3", "original")


def test_assembled_bundle_marks_the_changed_name_line(rules):
    """The Arabic-name twin's changed lines include its new name."""
    arabic = next(r for r in _reassembled(sample(), rules).twins if r.twin.twin_id == "3@v1")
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
