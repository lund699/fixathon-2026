"""One Jinja template -> PDF (WeasyPrint), plus the plain text the screener reads.

Owner: B. Real PDF rendering is out of scope for the skeleton.
"""

from pathlib import Path

from twin.models import CV

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "cv.html.j2"


def render_text(cv: CV) -> str:
    """The CV as plain text, deterministic.

    Every list item (bullet, job note, skill, language, volunteering line, protected_extra
    line) sits on its own line, so a persona's added line shows up as one changed line.
    The name, address, birth year and pronouns each sit on their own line too.
    """
    raise NotImplementedError


def render_pdf(cv: CV, path: Path) -> Path | None:
    """Write the CV as a PDF at path and return path; None when WeasyPrint is unavailable."""
    raise NotImplementedError
