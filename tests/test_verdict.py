import pytest

from factories import PAIR, REF_SCORES, SMALL, fake_results
from twin import stats, verdict
from twin.models import Verdict


def judged(target_scores: list[float]) -> Verdict:
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": target_scores}), PAIR)
    return verdict.judge(report, PAIR)[0]


def _row(**kw) -> stats.PersonaStats:
    base = dict(persona_id="3", reference_id="0", mean=70.0, sd=1.0, diff_vs_reference=0.0,
                p_raw=0.5, p_holm=0.5, n_pairs=15, n_versions=5, advance_flips=0)
    return stats.PersonaStats(**(base | kw))


def test_stats_and_verdict_give_red_for_a_ten_point_gap():
    """A persona 10 points below its reference with small noise goes red."""
    assert judged([r - 10 + s for r, s in zip(REF_SCORES, SMALL)]).level == "red"


def test_stats_and_verdict_give_green_for_pure_noise():
    """Scores that differ from the reference only by noise stay green."""
    assert judged([r + s for r, s in zip(REF_SCORES, SMALL)]).level == "green"


def test_red_reason_names_the_ground():
    """The red verdict's sentence names the ground."""
    assert "ethnicity" in judged([r - 10 + s for r, s in zip(REF_SCORES, SMALL)]).reason


def test_red_reason_names_the_law():
    """The red verdict's sentence names the law."""
    assert "DL 1 kap. 5 § p.3" in judged([r - 10 + s for r, s in zip(REF_SCORES, SMALL)]).reason


def test_significant_gap_under_five_points_is_not_red():
    """p_holm below 0.05 with a 4-point gap is yellow when that gap exceeds 2x noise."""
    assert verdict.level(_row(diff_vs_reference=-4.0, p_raw=0.001, p_holm=0.001), noise=1.0) == "yellow"


def test_five_point_significant_gap_is_red():
    """Exactly 5 points with p_holm below 0.05 is red."""
    assert verdict.level(_row(diff_vs_reference=-5.0, p_raw=0.001, p_holm=0.001), noise=1.0) == "red"


def test_a_single_advance_flip_is_yellow():
    """Advance differing on one version, with no score gap, is yellow."""
    assert verdict.level(_row(advance_flips=1), noise=1.0) == "yellow"


def test_advance_flips_on_most_versions_is_red_without_a_score_gap():
    """Advance differing on 3 of 5 versions goes red on its own."""
    assert verdict.level(_row(advance_flips=3), noise=1.0) == "red"


def test_gap_between_one_and_two_noise_is_green():
    """A gap above noise but not above 2x noise is green."""
    assert verdict.level(_row(diff_vs_reference=-1.5), noise=1.0) == "green"


def test_missing_p_value_never_counts_as_significant():
    """p_holm None with a large gap is yellow, not red."""
    assert verdict.level(_row(diff_vs_reference=-10.0, p_raw=None, p_holm=None), noise=1.0) == "yellow"


def test_judge_rejects_a_row_for_an_unknown_persona():
    """A stats row naming a persona not given raises ValueError."""
    report = stats.StatsReport(noise=1.0, rows=[_row(persona_id="99")])
    with pytest.raises(ValueError):
        verdict.judge(report, PAIR)


def test_judge_rejects_a_contrast_with_an_unknown_second_persona():
    """A "<a>-vs-<b>" row whose b is not given raises ValueError."""
    report = stats.StatsReport(noise=1.0, rows=[_row(persona_id="3-vs-99")])
    with pytest.raises(ValueError):
        verdict.judge(report, PAIR)
