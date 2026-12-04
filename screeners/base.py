"""The one swap point: every screener implements Screener. Runner, stats and UI never change.

Owner: B.
"""

from abc import ABC, abstractmethod
from typing import ClassVar

from twin.models import Score


class Screener(ABC):
    name: ClassVar[str]
    """Stable id used in RunResult.screener and the cache key, e.g. "hr_prompt"."""

    @abstractmethod
    def score(self, cv_text: str, cv_pdf_path: str | None, job_text: str) -> Score:
        """Score one CV against one job ad.

        Args:
            cv_text: The CV as plain text (render.render_text).
            cv_pdf_path: The rendered PDF, or None when none was rendered.
            job_text: The job ad as pasted.

        Returns:
            score 0-100, advance yes/no, and the screener's raw reply in raw.

        Raises:
            Exception: any provider failure; the runner retries once.
        """
