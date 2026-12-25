import numpy as np
import pytest

from expkit.stats import (compare_means, compare_proportions, cuped, power_mean, power_proportion, sample_size_mean,
                          sample_size_proportion, sequential_p_values, srm_test, variance_reduction)


def test_sample_size_proportion_textbook_case():
    # 10% -> 12% at 80% power, alpha 0.05: about 3,840 per arm
    assert 3800 <= sample_size_proportion(0.10, 0.02) <= 3900


def test_sample_size_and_power_agree():
    n = sample_size_proportion(0.20, 0.02)
    assert power_proportion(0.20, 0.02, n) == pytest.approx(0.8, abs=0.01)


def test_sample_size_mean():
    # sd 10, detect 1: 2 * (1.96 + 0.84)^2 * 100 = ~1,570 per arm
    assert 1560 <= sample_size_mean(10, 1) <= 1580


def test_mean_sample_size_and_power_agree():
    assert power_mean(10, 1, sample_size_mean(10, 1)) == pytest.approx(0.8, abs=0.01)


def test_smaller_effects_need_more_users():
    assert sample_size_proportion(0.1, 0.01) > 3 * sample_size_proportion(0.1, 0.02)


def test_srm_balanced_split_passes_and_skewed_split_fails():
    assert srm_test(10_000, 10_050) > 0.05
    assert srm_test(10_000, 9_400) < 0.001


def test_srm_respects_a_planned_uneven_split():
    assert srm_test(9_000, 1_000, expected_share=0.1) > 0.05


def test_compare_proportions_values():
    r = compare_proportions(100, 1000, 130, 1000)
    assert r.control == 0.10 and r.treatment == 0.13
    assert r.lift == pytest.approx(0.03)
    assert r.ci_low < 0.03 < r.ci_high
    assert r.significant


def test_compare_proportions_no_difference():
    r = compare_proportions(100, 1000, 100, 1000)
    assert r.lift == 0 and r.p_value == pytest.approx(1.0)


def test_compare_means_welch():
    r = compare_means(np.array([1.0, 2.0, 3.0, 4.0]), np.array([2.0, 3.0, 4.0, 5.0]))
    assert r.lift == pytest.approx(1.0)
    assert 0.2 < r.p_value < 0.5


def test_cuped_theta_and_mean_preserved():
    x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    y = 2 * x + np.array([0.1, -0.1, 0.0, 0.1, -0.1])
    adj, theta = cuped(y, x)
    assert theta == pytest.approx(2.0, abs=0.05)
    assert adj.mean() == pytest.approx(y.mean())
    assert adj.var() < y.var() / 50


def test_variance_reduction_equals_squared_correlation():
    rng = np.random.default_rng(1)
    x = rng.normal(size=5000)
    y = 0.6 * x + rng.normal(scale=0.8, size=5000)
    assert variance_reduction(y, x) == pytest.approx(np.corrcoef(x, y)[0, 1] ** 2, abs=1e-9)


def test_cuped_does_not_bias_the_lift():
    rng = np.random.default_rng(2)
    x = rng.normal(10, 3, 20_000)
    arm = rng.random(20_000) < 0.5
    y = x + 0.5 * arm + rng.normal(0, 1, 20_000)
    adj, _ = cuped(y, x)
    assert compare_means(adj[~arm], adj[arm]).lift == pytest.approx(0.5, abs=0.05)


def test_peeking_inflates_false_positives():
    # A/A tests with 20 daily looks: stopping at the first p < 0.05 fires far more often than 5%
    rng = np.random.default_rng(3)
    hits_peek, hits_end = 0, 0
    for _ in range(300):
        n = np.full(20, 500)
        p = sequential_p_values(rng.binomial(500, 0.1, 20), n, rng.binomial(500, 0.1, 20), n)
        hits_peek += (p < 0.05).any()
        hits_end += p[-1] < 0.05
    assert hits_peek / 300 > 0.12
    assert hits_end / 300 < 0.10
