"""PDF -> text -> CV JSON. PyMuPDF extracts the text; one LLM call returns CV JSON.

Owner: A. Skeleton: parse_cv returns tests/fixtures/sample_cv.json for any PDF.
"""

from pathlib import Path

from twin.models import CV

FIXTURE_CV_PATH = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "sample_cv.json"


class ParseError(Exception):
    """The upload could not be turned into a CV. str(error) is one plain sentence."""


def extract_text(pdf_bytes: bytes) -> str:
    """Return the text of every page of the PDF, in page order.

    Raises:
        ParseError: pdf_bytes is empty or is not a readable PDF.
    """
    raise NotImplementedError


def parse_cv(pdf_bytes: bytes) -> CV:
    """Turn an uploaded CV PDF into a validated CV.

    Skeleton behaviour: returns the fixture CV (FIXTURE_CV_PATH) for any non-empty input.

    Raises:
        ParseError: pdf_bytes is empty, or (real version) the LLM's JSON does not validate.
    """
    raise NotImplementedError
