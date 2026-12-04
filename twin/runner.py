"""Scores every twin N times through one screener: thread pool, one retry, JSONL cache.

Owner: B.
"""

from collections.abc import Callable
from pathlib import Path

from screeners.base import Screener
from twin.models import RunResult, Twin

DEFAULT_RUNS = 3
WORKERS = 16
CACHE_PATH = Path(__file__).resolve().parent.parent / "results" / "cache.jsonl"


class RunError(Exception):
    """A screener call failed twice. str(error) names the twin and the screener."""


def cache_key(cv_text: str, job_text: str, screener_name: str, run_index: int) -> str:
    """Stable key for one call; equal inputs give equal keys, any changed input a new key."""
    raise NotImplementedError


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
    raise NotImplementedError
