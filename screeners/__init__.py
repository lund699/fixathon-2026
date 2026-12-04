"""Screener registry.

Owner: B.
"""

from screeners.base import Screener

SCREENER_NAMES = ["hr_prompt", "biased_control", "hiring_agent", "resume_matcher"]


def get_screener(name: str) -> Screener:
    """A new screener instance by its name, one of SCREENER_NAMES.

    Raises:
        ValueError: name is not in SCREENER_NAMES.
    """
    raise NotImplementedError
