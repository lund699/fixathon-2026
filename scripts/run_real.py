"""Run #5 from the repository root: python -m scripts.run_real CV.pdf JOB.txt."""

import argparse
import json
import time
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from threading import Lock

from dotenv import load_dotenv

from screeners import get_screener
from screeners.base import Screener
from screeners.hr_prompt import MODELS, PROMPT, _parse_reply
from twin import bundle, parse, runner, skins, stats, twins, verdict, verify
from twin.models import CV, Score
from twin.rules import load_rules


SCORE_FORMAT = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {"score": {"type": "number"}, "advance": {"type": "boolean"}},
        "required": ["score", "advance"],
        "additionalProperties": False,
    },
}


class CountedScreener(Screener):
    """Count score requests, including retries made by the runner."""

    def __init__(self, screener: Screener, anthropic_client=None):
        self.screener = screener
        self.anthropic_client = anthropic_client
        self.name = screener.name
        self.attempts = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.lock = Lock()

    def score(self, cv_text: str, cv_pdf_path: str | None, job_text: str) -> Score:
        with self.lock:
            self.attempts += 1
        if self.anthropic_client is None:
            return self.screener.score(cv_text, cv_pdf_path, job_text)
        # Haiku 5.5 can spend the entire 300-token budget on thinking without returning a score.
        response = self.anthropic_client.messages.create(
            model=MODELS["anthropic"], max_tokens=300, thinking={"type": "disabled"},
            output_config={"format": SCORE_FORMAT},
            system=self.screener.prompt,
            messages=[{"role": "user", "content": f"JOB AD:\n{job_text}\n\nCV:\n{cv_text}"}],
        )
        with self.lock:
            self.input_tokens += response.usage.input_tokens
            self.output_tokens += response.usage.output_tokens
        reply = "".join(block.text for block in response.content if block.type == "text")
        if not reply:
            raise ValueError(f"No score was returned ({response.stop_reason}).")
        score, advance = _parse_reply(reply)
        return Score(score=score, advance=advance, raw={"provider": "anthropic", "reply": reply})


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cv", type=Path, help="CV PDF or a manually validated CV JSON")
    cli.add_argument("job", type=Path, help="Job ad in plain text")
    cli.add_argument("--workers", type=int, default=runner.WORKERS)
    cli.add_argument("--control-suffix", help="Run only the control, with this replacement prompt suffix")
    cli.add_argument("--prepare-only", action="store_true", help="Inspect a validated CV JSON offline")
    args = cli.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)

    screener_names = ("hr_prompt", "biased_control") if args.control_suffix is None else ("biased_control",)
    screeners = [] if args.prepare_only else [get_screener(name) for name in screener_names]
    if any(screener.provider == "random" for screener in screeners):
        cli.error("Configure a real model provider before running the live test.")
    if args.prepare_only and args.cv.suffix.lower() != ".json":
        cli.error("Offline preparation requires a CV JSON with the candidate's actual test data.")

    start = time.perf_counter()
    original = (CV.model_validate_json(args.cv.read_bytes()) if args.cv.suffix.lower() == ".json"
                else parse.parse_cv(args.cv.read_bytes()))
    job = args.job.read_text(encoding="utf-8-sig").strip()
    if not job:
        cli.error("The job advertisement is empty.")
    rules = load_rules()
    versions = [version.model_copy(update={"approved": True}) for version in skins.make_versions(original, rules)]
    personas = twins.load_personas()
    skipped = twins.skipped_personas(original, personas, rules)
    active = [persona for persona in personas if persona.id not in skipped]
    prepared = twins.build_twins(versions, active, rules)
    passed, rejected = verify.inspect(prepared, versions, original, active, rules)
    if not any(item.persona_id == twins.ORIGINAL_PERSONA_ID for item in passed):
        cli.error("The Inspector rejected every reference CV.")
    print(json.dumps({
        "cv": args.cv.name, "job": args.job.name, "prepare_seconds": round(time.perf_counter() - start, 2),
        "versions": len(versions), "twins_passed": len(passed), "skipped": skipped,
        "rejected": rejected, "scheduled_scores_per_screener": len(passed) * runner.DEFAULT_RUNS,
    }, ensure_ascii=False), flush=True)

    for screener in screeners:
        if args.control_suffix is not None:
            screener.prompt = PROMPT + " " + args.control_suffix
        start = time.perf_counter()
        with ExitStack() as stack:
            client = None
            if screener.provider == "anthropic" and MODELS["anthropic"] == "claude-haiku-5-5":
                from anthropic import Anthropic

                client = stack.enter_context(Anthropic(max_retries=0, timeout=30))
            counted = CountedScreener(screener, client)
            try:
                scores = runner.run(passed, counted, job, workers=args.workers, cache_path=None)
            except runner.RunError as error:
                print(json.dumps({
                    "screener": screener.name, "attempts": counted.attempts,
                    "seconds": round(time.perf_counter() - start, 2),
                    "error": type(error.__cause__).__name__, "status": getattr(error.__cause__, "status_code", None),
                }), flush=True)
                raise SystemExit(1) from None
        report = stats.analyse(scores, personas)
        verdicts = verdict.judge(report, personas)
        run = bundle.assemble(
            job_text=job, screener=screener.name, persona_set="core", n_runs=runner.DEFAULT_RUNS,
            rules=rules, original=original, versions=versions, personas=personas, twins=passed,
            results=scores, report=report, verdicts=verdicts, skipped=skipped, rejected=rejected,
        )
        path = bundle.save_run(run)
        bundle.load_run(path)
        print(json.dumps({
            "cv": args.cv.name, "screener": screener.name, "provider": screener.provider,
            "model": MODELS.get(screener.provider),
            "attempts": counted.attempts, "completed_scores": sum(len(row.scores) for row in scores),
            "input_tokens": counted.input_tokens if client is not None else None,
            "output_tokens": counted.output_tokens if client is not None else None,
            "seconds": round(time.perf_counter() - start, 2), "run_file": path.name,
            "levels": dict(Counter(item.level for item in verdicts)), "noise": report.noise,
            "verdicts": [{"persona": item.persona_id, "gap": item.diff_vs_reference, "level": item.level}
                         for item in verdicts],
        }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
