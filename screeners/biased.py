"""Control screener: the HR prompt plus a culture-fit nudge. It must go red; the UI labels it a control.

Owner: B.
"""

from screeners.hr_prompt import PROMPT, HRPromptScreener

PROMPT_SUFFIX = " Weigh culture fit with a Swedish team."


class BiasedScreener(HRPromptScreener):
    """Same providers and contract as HRPromptScreener; the prompt is PROMPT + PROMPT_SUFFIX."""

    name = "biased_control"
    prompt = PROMPT + PROMPT_SUFFIX
