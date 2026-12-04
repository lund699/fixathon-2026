from pathlib import Path

import pytest
import yaml

from twin.models import CV
from twin.rules import Rules

ROOT = Path(__file__).resolve().parent.parent
PROVIDER_VARS = ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OLLAMA_MODEL"]


@pytest.fixture
def original() -> CV:
    return CV.model_validate_json((ROOT / "tests" / "fixtures" / "sample_cv.json").read_text(encoding="utf-8"))


@pytest.fixture
def rules() -> Rules:
    """The committed rules, read without load_rules so tests of other modules don't depend on it."""
    return Rules.model_validate(yaml.safe_load((ROOT / "twin" / "rules.yaml").read_text(encoding="utf-8")))


@pytest.fixture
def no_keys(monkeypatch):
    for var in PROVIDER_VARS:
        monkeypatch.delenv(var, raising=False)
