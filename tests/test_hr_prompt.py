import sys
import types

import pytest

from factories import JOB
from screeners.hr_prompt import HRPromptScreener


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


def test_anthropic_reply_without_text_names_the_stop_reason(monkeypatch):
    """A reply with only a thinking block raises with its stop_reason; no network call."""
    calls = []

    class FakeMessages:
        def create(self, **kwargs):
            calls.append(kwargs)
            return types.SimpleNamespace(
                stop_reason="max_tokens",
                content=[types.SimpleNamespace(type="thinking", thinking="")],
            )

    class FakeAnthropic:
        def __init__(self, *args, **kwargs):
            self.messages = FakeMessages()

    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=FakeAnthropic))
    with pytest.raises(ValueError, match="stop_reason=max_tokens"):
        HRPromptScreener(provider="anthropic").score("cv", None, JOB)
    assert calls[0]["thinking"] == {"type": "disabled"}
    assert calls[0]["max_tokens"] == 300
