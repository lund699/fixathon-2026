import pytest

from twin import parse

FAKE_PDF = b"%PDF-1.4\n% any upload\n"


def test_parse_returns_the_fixture_cv_for_any_pdf(original):
    """Uploading any PDF yields the fixture CV for editing."""
    assert parse.parse_cv(FAKE_PDF) == original


def test_parse_rejects_an_empty_upload():
    """An empty upload raises ParseError."""
    with pytest.raises(parse.ParseError):
        parse.parse_cv(b"")


def test_extract_text_rejects_an_empty_upload():
    """extract_text raises ParseError for empty bytes."""
    with pytest.raises(parse.ParseError, match="empty"):
        parse.extract_text(b"")


def test_extract_text_rejects_bytes_that_are_not_a_pdf():
    """Unreadable bytes raise ParseError, not a PyMuPDF error."""
    with pytest.raises(parse.ParseError, match="not a readable PDF"):
        parse.extract_text(b"this is not a pdf")
