import json
from datetime import date
from unittest.mock import Mock

import pymupdf
import pytest

from twin import parse

@pytest.fixture
def cv_pdf():
    with pymupdf.open() as document:
        for line in ("Candidate details on page one", "Work experience on page two"):
            document.new_page().insert_text((72, 72), line)
        return document.tobytes()


def test_parse_returns_the_fixture_cv_offline(cv_pdf, original, no_keys, monkeypatch):
    request = Mock()
    monkeypatch.setattr(parse, "_request_cv_json", request)
    assert parse.parse_cv(cv_pdf) == original
    request.assert_not_called()


def test_parse_sends_all_pages_to_the_first_provider_once(cv_pdf, original, no_keys, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    reply = Mock(return_value=f"```json\n{original.model_dump_json()}\n```")
    monkeypatch.setattr(parse, "_request_cv_json", reply)

    assert parse.parse_cv(cv_pdf) == original
    reply.assert_called_once()
    provider, text = reply.call_args.args
    assert provider == "openai"
    assert text.splitlines()[0] == "Candidate details on page one"
    assert text.splitlines()[-1] == "Work experience on page two"


@pytest.mark.parametrize(("reply", "error"), [
    ("No CV here", "did not contain a CV JSON object"),
    ("{broken}", "contained invalid JSON"),
    ('{"personal": {}}', "personal.name"),
])
def test_parse_reports_reply_errors(cv_pdf, no_keys, monkeypatch, reply, error):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(parse, "_request_cv_json", Mock(return_value=reply))
    with pytest.raises(parse.ParseError, match=error):
        parse.parse_cv(cv_pdf)


def test_parse_does_not_send_unreadable_or_blank_uploads(no_keys, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    request = Mock()
    monkeypatch.setattr(parse, "_request_cv_json", request)

    with pytest.raises(parse.ParseError, match="not a readable PDF"):
        parse.parse_cv(b"not a PDF")
    with pymupdf.open() as document:
        document.new_page()
        with pytest.raises(parse.ParseError, match="does not contain readable text"):
            parse.parse_cv(document.tobytes())
    request.assert_not_called()


def test_parse_derives_a_missing_birth_year_from_header_age_and_preserves_merits(original, no_keys, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    candidate = original.model_copy(deep=True)
    candidate.personal.address.street = ""
    candidate.personal.address.area = "Örebro"
    candidate.education[0].graduation_year = 2020
    candidate.education[0].graduation_month = None
    candidate.education[0].grades = None
    candidate.jobs[-1].end = None
    candidate.jobs[-1].bullets = ["Plockade 300 orderrader per pass."]
    payload = candidate.model_dump()
    payload["personal"]["birth_year"] = None
    request = Mock(return_value=json.dumps(payload))
    monkeypatch.setattr(parse, "_request_cv_json", request)
    monkeypatch.setattr(parse, "extract_text", Mock(return_value="Testperson\nÖrebro, 31 år\nProfil\nCV-text"))

    candidate.personal.birth_year = date.today().year - 31
    assert parse.parse_cv(b"test PDF") == candidate
    request.assert_called_once()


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
