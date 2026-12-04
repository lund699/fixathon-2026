from pathlib import Path
from unittest.mock import Mock

import streamlit as st
from streamlit.testing.v1 import AppTest

import screeners
from twin import bundle, parse, runner

ROOT = Path(__file__).resolve().parent.parent


def _app() -> AppTest:
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)


def test_replay_shows_the_decision_held_banner(no_keys):
    """With replay on, the sample run's red verdict shows the Decision held banner."""
    at = _app().run()
    next(t for t in at.sidebar.toggle if t.label == "Replay saved run").set_value(True)
    at.run()
    assert any(e.value.startswith("Decision held") for e in at.error)


def test_replay_downloads_valid_run_without_a_screener(no_keys, monkeypatch, tmp_path):
    factory = Mock(side_effect=AssertionError("Replay must not build a screener"))
    score = Mock(side_effect=AssertionError("Replay must not score a CV"))
    download = Mock()
    monkeypatch.setattr(screeners, "get_screener", factory)
    monkeypatch.setattr(runner, "run", score)
    monkeypatch.setattr(st, "download_button", download)

    at = _app().run()
    next(t for t in at.sidebar.toggle if t.label == "Replay saved run").set_value(True)
    at.run()

    assert not at.exception
    factory.assert_not_called()
    score.assert_not_called()
    download.assert_called_once()
    assert download.call_args.args == ("Download run file",)
    payload = download.call_args.kwargs
    assert payload["file_name"] == bundle.SAMPLE_RUN_PATH.name
    assert payload["mime"] == "application/json"
    saved = tmp_path / payload["file_name"]
    saved.write_text(payload["data"], encoding="utf-8")
    assert bundle.load_run(saved) == bundle.load_run(bundle.SAMPLE_RUN_PATH)


def test_missing_rules_file_shows_a_plain_error(tmp_path, monkeypatch):
    """A missing rules file shows an error naming the file."""
    monkeypatch.setenv("TWIN_RULES_PATH", str(tmp_path / "gone.yaml"))
    at = _app().run()
    assert any("gone.yaml" in e.value for e in at.error)


def test_upload_changes_are_parsed_once_and_errors_stay_on_step_one(no_keys, monkeypatch, original):
    upload = Mock()
    upload.getvalue.return_value = b"first file"
    monkeypatch.setattr(st, "file_uploader", Mock(return_value=upload))
    parse_cv = Mock(side_effect=[original, parse.ParseError("The provider reply contained invalid JSON.")])
    monkeypatch.setattr(parse, "parse_cv", parse_cv)

    at = _app().run()
    assert not at.exception
    fields = [field for field in at.text_area if field.label == "CV (JSON, editable)"]
    assert len(fields) == 1
    assert parse.CV.model_validate_json(fields[0].value) == original
    at.run()
    parse_cv.assert_called_once_with(b"first file")

    upload.getvalue.return_value = b"replacement file"
    at.run()
    assert not at.exception
    assert any("contained invalid JSON" in error.value for error in at.error)
    assert not any(field.label == "CV (JSON, editable)" for field in at.text_area)
    at.run()
    assert parse_cv.call_count == 2


def test_missing_rules_file_shows_no_traceback(tmp_path, monkeypatch):
    """A missing rules file stops the app cleanly, without an exception on screen."""
    monkeypatch.setenv("TWIN_RULES_PATH", str(tmp_path / "gone.yaml"))
    at = _app().run()
    assert not at.exception


def test_banner_text_is_none_when_nothing_is_red():
    """A run with no red verdict gets no Decision held banner."""
    import app

    run = bundle.load_run(ROOT / "results" / "sample_run.json")
    calm = run.model_copy(update={"verdicts": [v for v in run.verdicts if v.level != "red"]})
    assert app.banner_text(calm) is None
