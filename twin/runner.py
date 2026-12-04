"""Scores every twin N times through one screener: thread pool, one retry, JSONL cache.

Owner: B.
"""

import hashlib
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from pydantic import ValidationError

from screeners.base import Screener
from twin.models import RunResult, Score, Twin

DEFAULT_RUNS = 3
WORKERS = 16
CACHE_PATH = Path(__file__).resolve().parent.parent / "results" / "cache.jsonl"


class RunError(Exception):
    """A screener call failed twice. str(error) names the twin and the screener."""


def cache_key(cv_text: str, job_text: str, screener_name: str, run_index: int) -> str:
    """Stable key for one call; equal inputs give equal keys, any changed input a new key."""
    payload = json.dumps([cv_text, job_text, screener_name, run_index], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _read_cache(cache_path: Path | None) -> dict[str, Score]:
    if cache_path is None or not Path(cache_path).exists():
        return {}
    cache: dict[str, Score] = {}
    for line in Path(cache_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
            cache[entry["key"]] = Score.model_validate(entry["score"])
        except (ValueError, KeyError, ValidationError):
            continue  # a torn or foreign line: ignore it, the call is simply made again
    return cache


def _call(screener: Screener, twin: Twin, job_text: str) -> Score:
    try:
        return screener.score(twin.text, twin.pdf_path, job_text)
    except Exception:
        try:
            return screener.score(twin.text, twin.pdf_path, job_text)
        except Exception as e:
            raise RunError(
                f"Screener {screener.name} failed twice on twin {twin.twin_id}: {e}"
            ) from e


def run(
    twins: list[Twin],
    screener: Screener,
    job_text: str,
    n_runs: int = DEFAULT_RUNS,
    cache_path: Path | None = CACHE_PATH,
    workers: int = WORKERS,
    progress: Callable[[int, int], None] | None = None,
) -> list[RunResult]:
    """Score every twin n_runs times.

    Returns:
        One RunResult per twin, in input order, twin_id = Twin.twin_id, with n_runs
        scores ordered by run_index.

    Behaviour:
        - A call whose cache_key is already in cache_path is not made again; every new
          call is appended to cache_path. cache_path None disables the cache.
        - A failed call is retried once.
        - progress, if given, is called as progress(done, total) after each call.

    Raises:
        ValueError: n_runs < 1.
        RunError: a call failed on its retry too.
    """
    if n_runs < 1:
        raise ValueError("n_runs must be at least 1.")
    cache = _read_cache(cache_path)
    scores: dict[tuple[int, int], Score] = {}
    todo: list[tuple[int, int, str]] = []
    for t, twin in enumerate(twins):
        for r in range(n_runs):
            key = cache_key(twin.text, job_text, screener.name, r)
            if key in cache:
                scores[(t, r)] = cache[key]
            else:
                todo.append((t, r, key))

    total, done = len(todo), 0
    if todo:
        if cache_path is not None:
            Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = {pool.submit(_call, screener, twins[t], job_text): (t, r, key) for t, r, key in todo}
            try:
                for future in as_completed(futures):
                    t, r, key = futures[future]
                    score = future.result()
                    scores[(t, r)] = score
                    if cache_path is not None:
                        with open(cache_path, "a", encoding="utf-8") as f:
                            f.write(json.dumps({"key": key, "score": score.model_dump(mode="json")}) + "\n")
                    done += 1
                    if progress is not None:
                        progress(done, total)
            except BaseException:
                for future in futures:
                    future.cancel()
                raise

    return [
        RunResult(
            twin_id=twin.twin_id,
            screener=screener.name,
            scores=[scores[(t, r)] for r in range(n_runs)],
        )
        for t, twin in enumerate(twins)
    ]
