import pytest

from twin.rules import RulesError, load_rules


def test_load_rules_reads_the_committed_rules_file():
    """The default rules file loads with the version it declares."""
    assert load_rules().version == 1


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
    """A missing file raises RulesError naming the file, so the user knows what to fix."""
    path = tmp_path / "missing-rules.yaml"
    with pytest.raises(RulesError, match="missing-rules.yaml"):
        load_rules(path)


def test_load_rules_honours_the_path_environment_variable(tmp_path, monkeypatch):
    """With no path given, TWIN_RULES_PATH picks the file."""
    monkeypatch.setenv("TWIN_RULES_PATH", str(tmp_path / "elsewhere.yaml"))
    with pytest.raises(RulesError, match="elsewhere.yaml"):
        load_rules()
