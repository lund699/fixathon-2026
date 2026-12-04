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
    from screeners.biased import BiasedScreener
    from screeners.hiring_agent import HiringAgentScreener
    from screeners.hr_prompt import HRPromptScreener
    from screeners.resume_matcher import ResumeMatcherScreener

    classes = {
        "hr_prompt": HRPromptScreener,
        "biased_control": BiasedScreener,
        "hiring_agent": HiringAgentScreener,
        "resume_matcher": ResumeMatcherScreener,
    }
    if name not in SCREENER_NAMES:
        raise ValueError(f"Unknown screener {name!r}; choose one of {', '.join(SCREENER_NAMES)}.")
    return classes[name]()
