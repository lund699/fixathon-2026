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
