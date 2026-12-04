import pytest

from screeners import get_screener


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
