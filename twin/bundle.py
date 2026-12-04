"""The saved run file: a self-contained demo bundle a web frontend renders without Python.

Owner: C. Every finished run is saved as results/run_<timestamp>.json; the committed
results/sample_run.json (fake data) has the same shape (models.RunBundle).
"""

from pathlib import Path
from typing import Literal

from twin.models import CV, Persona, RunBundle, RunResult, Twin, Verdict, Version
from twin.rules import Rules
from twin.stats import StatsReport

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"
SAMPLE_RUN_PATH = RESULTS_DIR / "sample_run.json"


class RunFileError(Exception):
    """A run file is missing or does not match RunBundle. str(error) is one plain sentence."""


def changed_lines(reference_text: str, twin_text: str) -> list[str]:
    """Lines of twin_text, stripped, that are non-empty and absent from reference_text.

    In twin_text order. Equal texts give [].
    """
    raise NotImplementedError


def assemble(
    *,
    job_text: str,
    screener: str,
    persona_set: Literal["core", "extended"],
    n_runs: int,
    rules: Rules,
    original: CV,
    versions: list[Version],
    personas: list[Persona],
    twins: list[Twin],
    results: list[RunResult],
    report: StatsReport,
    verdicts: list[Verdict],
    skipped: dict[str, str] | None = None,
    rejected: dict[str, list[str]] | None = None,
) -> RunBundle:
    """Build the bundle for one finished run.

    created_at is now (UTC); rules_version is rules.version; noise is report.noise;
    original_fingerprint is verify.fingerprint(original). Each twin becomes a TwinRecord
    carrying its persona's label, ground, law and compare_to, and changed_lines against
    the text of the original persona's twin on the same version.

    Raises:
        ValueError: a twin names a persona not in personas.
    """
    raise NotImplementedError


def save_run(bundle: RunBundle, results_dir: Path = RESULTS_DIR) -> Path:
    """Write bundle as JSON to results_dir/run_<YYYYmmdd-HHMMSS of created_at>.json; return the path."""
    raise NotImplementedError


def load_run(path: Path | str = SAMPLE_RUN_PATH) -> RunBundle:
    """Read and validate a run file.

    Raises:
        RunFileError: the file does not exist, is not JSON, or does not match RunBundle.
    """
    raise NotImplementedError


def list_runs(results_dir: Path = RESULTS_DIR) -> list[Path]:
    """Saved runs for the replay picker: run_*.json newest first, then sample_run.json if present."""
    raise NotImplementedError
