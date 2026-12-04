from twin import render


def test_render_text_puts_a_persona_line_on_its_own_line(original):
    """An added volunteering line appears as one whole line of the text."""
    cv = original.model_copy(deep=True)
    cv.volunteering.append("Volunteer, mosque association")
    assert "Volunteer, mosque association" in [line.strip(" -•") for line in render.render_text(cv).splitlines()]


def test_render_text_includes_the_name(original):
    """The screener sees the applicant's name."""
    assert original.personal.name in render.render_text(original)
