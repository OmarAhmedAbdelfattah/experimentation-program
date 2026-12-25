"""
Small, reusable experiment-analysis toolkit. Every function is covered by tests/test_stats.py.

Conventions: two-sided tests, alpha = 0.05, "lift" = treatment - control (absolute), "relative lift" = lift / control.
"""

from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass
class Result:
    control: float
    treatment: float
    lift: float
    rel_lift: float
    ci_low: float
    ci_high: float
    p_value: float

    @property
    def significant(self) -> bool:
        return self.p_value < 0.05


def sample_size_proportion(p_base: float, mde_abs: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Users per arm to detect an absolute change `mde_abs` from baseline rate `p_base` (two-sided z-test)."""
    p2 = p_base + mde_abs
    z_a, z_b = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    p_bar = (p_base + p2) / 2
    n = (z_a * np.sqrt(2 * p_bar * (1 - p_bar)) + z_b * np.sqrt(p_base * (1 - p_base) + p2 * (1 - p2))) ** 2 / mde_abs ** 2
    return int(np.ceil(n))


def sample_size_mean(sd: float, mde_abs: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Users per arm to detect a difference `mde_abs` in a mean with standard deviation `sd`."""
    z_a, z_b = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    return int(np.ceil(2 * ((z_a + z_b) * sd / mde_abs) ** 2))


def power_proportion(p_base: float, mde_abs: float, n_per_arm: int, alpha: float = 0.05) -> float:
    """Power of the two-proportion z-test at the given sample size."""
    p2 = p_base + mde_abs
    se = np.sqrt(p_base * (1 - p_base) / n_per_arm + p2 * (1 - p2) / n_per_arm)
    z_a = stats.norm.ppf(1 - alpha / 2)
    return float(stats.norm.cdf(abs(mde_abs) / se - z_a) + stats.norm.cdf(-abs(mde_abs) / se - z_a))


def power_mean(sd: float, mde_abs: float, n_per_arm: int, alpha: float = 0.05) -> float:
    """Power of a two-sample test on a mean (normal approximation)."""
    se = sd * np.sqrt(2 / n_per_arm)
    return float(stats.norm.cdf(abs(mde_abs) / se - stats.norm.ppf(1 - alpha / 2)))


def srm_test(n_control: int, n_treatment: int, expected_share: float = 0.5) -> float:
    """Sample ratio mismatch: chi-square p-value of the observed split against the planned one."""
    total = n_control + n_treatment
    expected = [total * (1 - expected_share), total * expected_share]
    return float(stats.chisquare([n_control, n_treatment], expected).pvalue)


def compare_proportions(x_c: int, n_c: int, x_t: int, n_t: int) -> Result:
    """Difference in conversion rates with a Wald confidence interval and a pooled z-test p-value."""
    p_c, p_t = x_c / n_c, x_t / n_t
    se = np.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)
    pooled = (x_c + x_t) / (n_c + n_t)
    se0 = np.sqrt(pooled * (1 - pooled) * (1 / n_c + 1 / n_t))
    z = (p_t - p_c) / se0 if se0 > 0 else 0.0
    lift = p_t - p_c
    return Result(p_c, p_t, lift, lift / p_c if p_c else np.nan, lift - 1.96 * se, lift + 1.96 * se,
                  float(2 * stats.norm.sf(abs(z))))


def compare_means(y_c: np.ndarray, y_t: np.ndarray) -> Result:
    """Welch's t-test and confidence interval on the difference in means."""
    y_c, y_t = np.asarray(y_c, float), np.asarray(y_t, float)
    m_c, m_t = y_c.mean(), y_t.mean()
    v_c, v_t = y_c.var(ddof=1) / len(y_c), y_t.var(ddof=1) / len(y_t)
    se = np.sqrt(v_c + v_t)
    df = (v_c + v_t) ** 2 / (v_c ** 2 / (len(y_c) - 1) + v_t ** 2 / (len(y_t) - 1))
    t_crit = stats.t.ppf(0.975, df)
    lift = m_t - m_c
    p = float(2 * stats.t.sf(abs(lift / se), df))
    return Result(m_c, m_t, lift, lift / m_c if m_c else np.nan, lift - t_crit * se, lift + t_crit * se, p)


def cuped(y: np.ndarray, x: np.ndarray) -> tuple[np.ndarray, float]:
    """
    CUPED: y_adj = y - theta * (x - mean(x)), theta = cov(y, x) / var(x), with x a pre-experiment covariate.
    theta must be estimated on both arms pooled, so the adjustment cannot create a difference between them.
    Returns the adjusted values and theta.
    """
    y, x = np.asarray(y, float), np.asarray(x, float)
    theta = np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1)
    return y - theta * (x - x.mean()), float(theta)


def variance_reduction(y: np.ndarray, x: np.ndarray) -> float:
    """Share of variance removed by CUPED, equal to corr(y, x)^2."""
    adj, _ = cuped(y, x)
    return float(1 - np.var(adj, ddof=1) / np.var(np.asarray(y, float), ddof=1))


def sequential_p_values(x_c: np.ndarray, n_c: np.ndarray, x_t: np.ndarray, n_t: np.ndarray) -> np.ndarray:
    """p-value of the cumulative comparison after each look; peeking means stopping at the first value < 0.05."""
    xc, nc, xt, nt = (np.cumsum(a) for a in (x_c, n_c, x_t, n_t))
    return np.array([compare_proportions(a, b, c, d).p_value for a, b, c, d in zip(xc, nc, xt, nt)])
