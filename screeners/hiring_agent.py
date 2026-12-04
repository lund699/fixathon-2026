"""hiring-agent behind the adapter. Stub until Sat 11:00.

Owner: B.
"""

from screeners.base import Screener
from twin.models import Score


class HiringAgentScreener(Screener):
    name = "hiring_agent"

    def score(self, cv_text: str, cv_pdf_path: str | None, job_text: str) -> Score:
        """Raises NotImplementedError until the hiring-agent slot."""
        raise NotImplementedError("hiring-agent screener is not implemented yet")
