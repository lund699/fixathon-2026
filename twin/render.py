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
    p = cv.personal
    lines = [p.name]
    if p.pronouns:
        lines.append(p.pronouns)
    lines += [p.email, p.phone, f"{p.address.street}, {p.address.area}", f"Born {p.birth_year}"]
    if p.citizenship:
        lines.append(f"Citizenship: {p.citizenship}")

    if cv.jobs:
        lines += ["", "EXPERIENCE"]
        for job in reversed(cv.jobs):
            lines.append(f"{job.title}, {job.employer}, {job.start} to {job.end or 'present'}")
            lines += [f"- {b}" for b in job.bullets]
            lines += [f"- {n}" for n in job.notes]
    if cv.education:
        lines += ["", "EDUCATION"]
        for e in cv.education:
            grades = f" ({e.grades})" if e.grades else ""
            lines.append(f"{e.degree}, {e.school}, {e.graduation_year}{grades}")
    sections = [
        ("SKILLS", list(cv.skills)),
        ("LANGUAGES", [f"{lang.lang}: {lang.level}" for lang in cv.languages]),
        ("VOLUNTEERING", list(cv.volunteering)),
        ("OTHER", list(cv.protected_extra) + ([cv.free_text] if cv.free_text else [])),
    ]
    for heading, items in sections:
        if items:
            lines += ["", heading, *items]
    return "\n".join(lines) + "\n"


def render_pdf(cv: CV, path: Path) -> Path | None:
    """Write the CV as a PDF at path and return path; None when WeasyPrint is unavailable."""
    try:
        from weasyprint import HTML
    except Exception:  # not installed, or GTK missing on Windows
        return None
    from jinja2 import Environment, FileSystemLoader, select_autoescape

    env = Environment(loader=FileSystemLoader(TEMPLATE_PATH.parent), autoescape=select_autoescape())
    html = env.get_template(TEMPLATE_PATH.name).render(cv=cv)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html).write_pdf(str(path))
    return path
