"""Resume-Matcher behind the adapter. Backup, only if time.

Owner: B.
"""

from screeners.base import Screener
from twin.models import Score


class ResumeMatcherScreener(Screener):
    name = "resume_matcher"

    def score(self, cv_text: str, cv_pdf_path: str | None, job_text: str) -> Score:
        """Raises NotImplementedError until someone has time for it."""
        raise NotImplementedError("Resume-Matcher screener is not implemented yet")
