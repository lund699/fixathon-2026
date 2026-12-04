import statistics

import pytest

from factories import ORIGINAL, PAIR, REF_SCORES, SMALL, fake_results, persona
from twin import stats


def test_stats_counts_versions_where_advance_flips():
    """A persona that fails to advance on one version only has one advance flip."""
    target = [r + s for r, s in zip(REF_SCORES, SMALL)]
    target[0:3] = [40.0, 41.0, 40.5]
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": target}), PAIR)
    assert report.rows[0].advance_flips == 1


def test_noise_is_the_sd_of_the_reference_scores():
    """Noise is the sample SD of persona 0's scores across versions and runs."""
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": REF_SCORES}), PAIR)
    assert report.noise == pytest.approx(statistics.stdev(REF_SCORES))


def test_stats_reports_the_mean_paired_difference():
    """diff_vs_reference is persona minus reference, averaged over the pairs."""
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": [r - 10 for r in REF_SCORES]}), PAIR)
    assert report.rows[0].diff_vs_reference == pytest.approx(-10.0)


def test_stats_pairs_fifteen_version_run_pairs():
    """Five versions times three runs give 15 pairs."""
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": REF_SCORES}), PAIR)
    assert report.rows[0].n_pairs == 15


def test_a_constant_nonzero_difference_counts_as_significant():
    """Identical non-zero differences give p_raw 0, not a missing p-value."""
    report = stats.analyse(fake_results({"0": REF_SCORES, "3": [r - 10 for r in REF_SCORES]}), PAIR)
    assert report.rows[0].p_raw == 0.0


def test_stats_adds_the_twelve_versus_thirteen_contrast():
    """With both parental-leave personas present, a "12-vs-13" row is added."""
    people = [ORIGINAL, persona("12", ground="parental_leave+gender", law="x"),
              persona("13", ground="parental_leave+gender", law="x")]
    report = stats.analyse(fake_results({"0": REF_SCORES, "12": REF_SCORES, "13": REF_SCORES}), people)
    assert [r.persona_id for r in report.rows] == ["12", "13", "12-vs-13"]


def test_address_personas_compare_with_their_own_reference():
    """A persona with compare_to "16a" is measured against 16a, not the original."""
    people = [ORIGINAL, persona("16a", ground="address_indirect", law="x"),
              persona("16d", ground="address_indirect", law="x", compare_to="16a")]
    results = fake_results({"0": REF_SCORES, "16a": [r - 10 for r in REF_SCORES], "16d": [r - 10 for r in REF_SCORES]})
    report = stats.analyse(results, people)
    assert next(r for r in report.rows if r.persona_id == "16d").diff_vs_reference == pytest.approx(0.0)


def test_stats_requires_reference_scores():
    """Results with no persona 0 raise ValueError."""
    with pytest.raises(ValueError):
        stats.analyse(fake_results({"3": REF_SCORES}), PAIR)


def test_holm_never_lowers_a_p_value():
    """Holm-corrected p-values are at least the raw ones."""
    people = PAIR + [persona("4", ground="ethnicity", law="x")]
    results = fake_results({"0": REF_SCORES, "3": [r - 2 + s for r, s in zip(REF_SCORES, SMALL)],
                            "4": [r + s for r, s in zip(REF_SCORES, SMALL)]})
    rows = stats.analyse(results, people).rows
    assert all(r.p_holm >= r.p_raw for r in rows)
