from pathlib import Path

from streamlit.testing.v1 import AppTest

from twin import bundle

ROOT = Path(__file__).resolve().parent.parent


def _app() -> AppTest:
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)


def test_replay_shows_the_decision_held_banner(no_keys):
    """With replay on, the sample run's red verdict shows the Decision held banner."""
    at = _app().run()
    next(t for t in at.sidebar.toggle if t.label == "Replay saved run").set_value(True)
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


def test_banner_text_is_none_when_nothing_is_red():
    """A run with no red verdict gets no Decision held banner."""
    import app

    run = bundle.load_run(ROOT / "results" / "sample_run.json")
    calm = run.model_copy(update={"verdicts": [v for v in run.verdicts if v.level != "red"]})
    assert app.banner_text(calm) is None
