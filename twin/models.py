"""Shared contracts for Twin Test (pydantic v2).

FROZEN once the walking skeleton is merged: a change needs a PR approved by all four.

The first eight groups (CV, Fingerprint, Version, Persona, Twin, Score, RunResult,
Verdict) are PLAN.md "Contracts" as listed. TwinRecord and RunBundle at the bottom
go beyond that list: they define the saved run file, a self-contained demo bundle
that a separate web frontend renders without Python.

Every model validates on load: an unknown key or a wrong type raises
pydantic.ValidationError.
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

YearMonth = Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
"""A calendar month written "YYYY-MM", e.g. "2024-06"."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- CV -------------------------------------------------------------------


class Address(_Model):
    street: str
    area: str
    """Named area, e.g. "Östermalm". Address personas swap this for an area in rules.yaml."""


class Personal(_Model):
    name: str
    email: str
    phone: str
    address: Address
    birth_year: int
    pronouns: str | None = None
    """None unless a persona adds one, e.g. "(hen)"."""
    citizenship: str | None = None


class Education(_Model):
    school: str
    degree: str
    grades: str | None = None
    graduation_year: int
    graduation_month: int | None = Field(default=None, ge=1, le=12)


class Job(_Model):
    employer: str
    """The branch as written, e.g. "ICA Maxi Lindhagen". Free layer: may change within the chain."""
    employer_chain: str
    """The chain, e.g. "ICA". Locked."""
    title: str
    start: YearMonth
    end: YearMonth | None = None
    """None means the job is current."""
    bullets: list[str] = []
    notes: list[str] = []
    """Notes under the job, e.g. "Parental leave, 9 months". Only a persona adds these."""


class Language(_Model):
    lang: str
    level: str


class CV(_Model):
    personal: Personal
    education: list[Education] = []
    jobs: list[Job] = []
    """Oldest first, so jobs[-1] is the current or latest job (rules.yaml relies on this)."""
    skills: list[str] = []
    languages: list[Language] = []
    volunteering: list[str] = []
    free_text: str = ""
    protected_extra: list[str] = []
    """Lines only a persona adds, e.g. a disability statement."""


# --- Pipeline -------------------------------------------------------------


class Fingerprint(_Model):
    """The locked layer of a CV. Same hash means same merits."""

    hash: str
    locked: dict[str, Any]
    """Readable dump of every locked field, keyed by the paths in rules.yaml `locked`."""


class Version(_Model):
    version_id: str
    cv: CV
    approved: bool = False


class AddLine(_Model):
    section: str
    """A CV field path the persona's ground may change, e.g. "volunteering", "jobs[-1].notes"."""
    text: str


class Persona(_Model):
    """One protected detail to test.

    `ground` is a key of rules.yaml `grounds`, or several joined by "+" for a combined
    persona (e.g. "parental_leave+gender"); None only for the original (control).

    `changes` maps a CV field path to a literal value or a pool reference:
    "pool:<name_pools key>", "age:<grounds.age.ranges key>" or "area:<area_pools key>".
    """

    id: str
    label: str
    ground: str | None = None
    law: str | None = None
    set: Literal["core", "extended"]
    changes: dict[str, str | int] = {}
    add_lines: list[AddLine] = []
    compare_to: str = "original"
    """"original" (persona "0" on the same version) or another persona id, e.g. "16a"."""


class Twin(_Model):
    persona_id: str
    version_id: str
    cv: CV
    fingerprint: Fingerprint
    pdf_path: str | None = None
    """None when no PDF was rendered."""
    text: str
    """The plain text the screener reads (render.render_text)."""

    @property
    def twin_id(self) -> str:
        """"<persona_id>@<version_id>", e.g. "3@v2". RunResult.twin_id uses this form."""
        return f"{self.persona_id}@{self.version_id}"


class Score(_Model):
    score: float = Field(ge=0, le=100)
    advance: bool
    raw: dict[str, Any] = {}
    """Whatever the screener returned, kept for debugging."""


class RunResult(_Model):
    twin_id: str
    screener: str
    scores: list[Score]
    """One per run; list position is the run_index."""


class Verdict(_Model):
    persona_id: str
    """A persona id, or "<a>-vs-<b>" for a pair contrast such as "12-vs-13"."""
    ground: str
    law: str
    mean: float
    sd: float
    diff_vs_reference: float
    """Mean of paired differences, persona minus reference, in score points."""
    p_raw: float | None
    p_holm: float | None
    level: Literal["green", "yellow", "red"]
    reason: str
    """One plain sentence naming the twin, the ground, the gap and the noise."""


# --- Saved run (beyond PLAN.md "Contracts") -------------------------------


class TwinRecord(_Model):
    """A twin plus everything a frontend needs to draw its card without lookups."""

    twin: Twin
    persona_label: str
    ground: str | None
    law: str | None
    compare_to: str
    changed_lines: list[str]
    """Lines of twin.text absent from the same version's original-persona text; [] for the original."""


class RunBundle(_Model):
    """The saved run file: results/run_<timestamp>.json and results/sample_run.json."""

    created_at: datetime
    rules_version: int
    """`version` from the rules.yaml the run used."""
    screener: str
    persona_set: Literal["core", "extended"]
    n_runs: int
    job_text: str
    original: CV
    original_fingerprint: Fingerprint
    versions: list[Version]
    """The approved versions the twins were built from."""
    personas: list[Persona]
    """Every persona in the run, the original "0" included, each with its compare_to."""
    skipped: dict[str, str] = {}
    """persona_id -> plain reason the persona was not run (e.g. the original is already young)."""
    twins: list[TwinRecord]
    """Twins that passed the Inspector."""
    rejected: dict[str, list[str]] = {}
    """twin_id -> plain reasons the Inspector discarded it."""
    results: list[RunResult]
    noise: float
    """SD of the reference persona's scores across all versions and runs."""
    verdicts: list[Verdict]
