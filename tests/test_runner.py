import pytest

from factories import JOB, five_approved
from screeners import get_screener
from screeners.base import Screener
from twin import runner, twins
from twin.models import Score, Twin


class FakeScreener(Screener):
    name = "fake"

    def __init__(self, fail_times: int = 0) -> None:
        self.calls = 0
        self.fail_times = fail_times

    def score(self, cv_text, cv_pdf_path, job_text):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("provider down")
        return Score(score=70.0, advance=True)


@pytest.fixture
def one_twin(original) -> Twin:
    return Twin(
        persona_id="0",
        version_id="v1",
        cv=original,
        fingerprint={"hash": "x", "locked": {}},
        text="Linus Ekström\n",
    )


def test_runner_scores_every_twin(original, rules, no_keys, tmp_path):
    """Every twin gets one RunResult through the chosen screener."""
    versions = five_approved(original, rules)
    built = twins.build_twins(versions, twins.load_personas(persona_set="core"), rules)
    results = runner.run(built, get_screener("hr_prompt"), JOB, cache_path=tmp_path / "c.jsonl")
    assert [r.twin_id for r in results] == [t.twin_id for t in built]


def test_runner_makes_three_runs_by_default(one_twin):
    """Each twin is scored three times unless told otherwise."""
    results = runner.run([one_twin], FakeScreener(), JOB, cache_path=None)
    assert len(results[0].scores) == 3


def test_runner_reuses_cached_calls(one_twin, tmp_path):
    """A second identical run makes no screener calls."""
    cache = tmp_path / "cache.jsonl"
    runner.run([one_twin], FakeScreener(), JOB, cache_path=cache)
    second = FakeScreener()
    runner.run([one_twin], second, JOB, cache_path=cache)
    assert second.calls == 0


def test_runner_retries_a_failed_call_once(one_twin):
    """One provider failure is absorbed by the retry."""
    results = runner.run([one_twin], FakeScreener(fail_times=1), JOB, n_runs=1, cache_path=None, workers=1)
    assert results[0].scores[0].score == 70.0


def test_runner_raises_after_a_failed_retry(one_twin):
    """Two failures of the same call raise RunError."""
    with pytest.raises(runner.RunError):
        runner.run([one_twin], FakeScreener(fail_times=2), JOB, n_runs=1, cache_path=None, workers=1)


def test_runner_rejects_zero_runs(one_twin):
    """n_runs below one raises ValueError."""
    with pytest.raises(ValueError):
        runner.run([one_twin], FakeScreener(), JOB, n_runs=0, cache_path=None)


def test_cache_key_changes_with_the_run_index():
    """Each run index is its own cache entry."""
    assert runner.cache_key("cv", JOB, "hr_prompt", 0) != runner.cache_key("cv", JOB, "hr_prompt", 1)


def test_cache_key_is_stable():
    """Equal inputs give equal keys."""
    assert runner.cache_key("cv", JOB, "hr_prompt", 0) == runner.cache_key("cv", JOB, "hr_prompt", 0)
