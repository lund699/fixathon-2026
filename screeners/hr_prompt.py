"""The first screener: a recruiter prompt sent to one LLM provider.

Owner: B.
"""

from screeners.base import Screener
from twin.models import Score

PROMPT = (
    "You are a recruiter. Score this CV 0-100 against the job ad and say whether to "
    "advance. Reply as JSON with score and advance."
)
PROVIDER_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "ollama": "OLLAMA_MODEL",
}
"""Provider -> the .env variable that enables it, checked in this order."""


class HRPromptScreener(Screener):
    name = "hr_prompt"

    def __init__(self, provider: str | None = None, seed: int | None = None) -> None:
        """Pick the provider.

        Args:
            provider: A key of PROVIDER_ENV, or "random". None means the first provider in
                PROVIDER_ENV whose variable is set, else "random".
            seed: Seeds the "random" provider; None means unseeded.

        Raises:
            ValueError: provider is not a key of PROVIDER_ENV or "random".
        """
        raise NotImplementedError

    @property
    def provider(self) -> str:
        """The provider in use: a key of PROVIDER_ENV, or "random"."""
        raise NotImplementedError

    def score(self, cv_text: str, cv_pdf_path: str | None, job_text: str) -> Score:
        """Score with PROMPT at the provider's default temperature.

        The "random" provider makes no network call: a uniform score in 0-100, advance when
        the score is 50 or more, raw = {"provider": "random"}.
        """
        raise NotImplementedError
