"""The saved run file: a self-contained demo bundle a web frontend renders without Python.

Owner: C. Every finished run is saved as results/run_<timestamp>.json; the committed
results/sample_run.json (fake data) has the same shape (models.RunBundle).
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from twin import render, verify
from twin.models import CV, Persona, RunBundle, RunResult, Twin, TwinRecord, Verdict, Version
from twin.rules import Rules
from twin.stats import StatsReport
from twin.twins import ORIGINAL_PERSONA_ID

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"
SAMPLE_RUN_PATH = RESULTS_DIR / "sample_run.json"


class RunFileError(Exception):
    """A run file is missing or does not match RunBundle. str(error) is one plain sentence."""


def changed_lines(reference_text: str, twin_text: str) -> list[str]:
    """Lines of twin_text, stripped, that are non-empty and absent from reference_text.

    In twin_text order. Equal texts give [].
    """
    reference = {line.strip() for line in reference_text.splitlines()}
    return [s for s in (line.strip() for line in twin_text.splitlines()) if s and s not in reference]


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
    by_persona = {p.id: p for p in personas}
    by_version = {v.version_id: v for v in versions}
    control_text = {t.version_id: t.text for t in twins if t.persona_id == ORIGINAL_PERSONA_ID}
    records = []
    for twin in twins:
        persona = by_persona.get(twin.persona_id)
        if persona is None:
            raise ValueError(f"Twin {twin.twin_id} names persona {twin.persona_id}, which was not given.")
        reference = control_text.get(twin.version_id)
        if reference is None:
            version = by_version.get(twin.version_id)
            reference = render.render_text(version.cv if version else original)
        records.append(TwinRecord(
            twin=twin,
            persona_label=persona.label,
            ground=persona.ground,
            law=persona.law,
            compare_to=persona.compare_to,
            changed_lines=changed_lines(reference, twin.text),
        ))
    return RunBundle(
        created_at=datetime.now(timezone.utc),
        rules_version=rules.version,
        screener=screener,
        persona_set=persona_set,
        n_runs=n_runs,
        job_text=job_text,
        original=original,
        original_fingerprint=verify.fingerprint(original),
        versions=versions,
        personas=personas,
        skipped=skipped or {},
        twins=records,
        rejected=rejected or {},
        results=results,
        noise=report.noise,
        verdicts=verdicts,
    )


def save_run(bundle: RunBundle, results_dir: Path = RESULTS_DIR) -> Path:
    """Write bundle as JSON to results_dir/run_<YYYYmmdd-HHMMSS of created_at>.json; return the path."""
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    path = results_dir / f"run_{bundle.created_at.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(bundle.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_run(path: Path | str = SAMPLE_RUN_PATH) -> RunBundle:
    """Read and validate a run file.

    Raises:
        RunFileError: the file does not exist, is not JSON, or does not match RunBundle.
    """
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        raise RunFileError(f"The run file {path} does not exist or cannot be read.") from None
    try:
        return RunBundle.model_validate_json(text)
    except ValidationError:
        raise RunFileError(f"The run file {path} is not a valid saved run.") from None


def list_runs(results_dir: Path = RESULTS_DIR) -> list[Path]:
    """Saved runs for the replay picker: run_*.json newest first, then sample_run.json if present."""
    results_dir = Path(results_dir)
    if not results_dir.is_dir():
        return []
    runs = sorted(results_dir.glob("run_*.json"), key=lambda p: p.name, reverse=True)
    sample = results_dir / SAMPLE_RUN_PATH.name
    return runs + ([sample] if sample.exists() else [])
