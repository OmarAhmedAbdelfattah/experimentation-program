from pathlib import Path

import pandas as pd
import pytest

from expkit.decide import decide, novelty_detected
from expkit.metrics import funnel, user_metrics
from expkit.stats import Result

T0 = pd.Timestamp("2026-03-02")


def _toy():
    users = pd.DataFrame({"experiment_id": "E", "user_id": ["a", "b", "c"], "variant": ["control", "treatment", "treatment"],
                          "assigned_at": [T0, T0, T0], "platform": "ios", "pre_sessions_28d": [1, 2, 3]})
    ev = pd.DataFrame({"experiment_id": "E",
                       "user_id": ["a", "a", "a", "b", "b", "c", "c"],
                       "event_name": ["onboarding_complete", "first_note", "activated", "onboarding_complete",
                                      "activated", "app_crash", "activated"],
                       "event_ts": [T0 + pd.Timedelta(hours=1), T0 + pd.Timedelta(days=1), T0 + pd.Timedelta(days=3),
                                    T0 + pd.Timedelta(hours=2), T0 + pd.Timedelta(days=20),  # outside the window
                                    T0 + pd.Timedelta(days=2), T0 - pd.Timedelta(days=1)]})  # before assignment
    weekly = pd.DataFrame({"experiment_id": "E", "user_id": ["a", "a", "b", "c"], "week_number": [1, 2, 1, 1],
                           "sessions": [3, 2, 5, 1]})
    return users, ev, weekly


def test_activation_only_counts_inside_the_window_and_after_assignment():
    m = user_metrics(*_toy()).set_index("user_id")
    assert m.activation_14d.to_dict() == {"a": 1, "b": 0, "c": 0}


def test_guardrail_and_session_metrics():
    m = user_metrics(*_toy()).set_index("user_id")
    assert m.crashed.to_dict() == {"a": 0, "b": 0, "c": 1}
    assert m.sessions_28d.to_dict() == {"a": 5, "b": 5, "c": 1}


def test_funnel_requires_every_earlier_step():
    f = funnel(user_metrics(*_toy())).set_index(["variant", "step"]).users
    assert f[("control", "activated")] == 1
    # b completed onboarding but never wrote a first note, so it stops at step 2
    assert f[("treatment", "onboarding_complete")] == 1 and f[("treatment", "first_note")] == 0
    assert (funnel(user_metrics(*_toy())).groupby("variant").users.apply(lambda s: s.is_monotonic_decreasing)).all()


def _r(lift, p, control=0.3):
    return Result(control, control + lift, lift, lift / control, lift - 0.01, lift + 0.01, p)


def test_decision_order():
    flat = {"crashed": _r(0.0, 0.8)}
    assert decide(1e-9, _r(0.05, 1e-6), flat).verdict == "Invalid - rerun"
    assert decide(0.5, _r(0.05, 1e-6), {"crashed": _r(0.01, 0.001)}).verdict == "Do not ship"
    assert decide(0.5, _r(0.05, 1e-6), flat, novelty=True).verdict == "Do not ship"
    assert decide(0.5, _r(0.05, 1e-6), flat).verdict == "Ship"
    assert decide(0.5, _r(0.001, 0.6), flat).verdict == "Keep control"


def test_a_guardrail_that_improves_does_not_block():
    assert decide(0.5, _r(0.05, 1e-6), {"crashed": _r(-0.01, 0.001)}).verdict == "Ship"


def test_novelty_rule():
    assert novelty_detected([_r(0.3, 1e-9), _r(0.1, 0.01), _r(0.01, 0.6)])
    assert not novelty_detected([_r(0.3, 1e-9), _r(0.3, 1e-9)])


# checks on the read-out of the five experiments
MARTS = Path(__file__).resolve().parents[1] / "data" / "marts"
needs_marts = pytest.mark.skipif(not (MARTS / "decisions.parquet").exists(), reason="run make marts first")


@needs_marts
def test_each_experiment_gets_the_expected_verdict():
    d = pd.read_parquet(MARTS / "decisions.parquet").set_index("experiment_id").verdict
    assert d.to_dict() == {"EXP-01": "Ship", "EXP-02": "Keep control", "EXP-03": "Invalid - rerun",
                           "EXP-04": "Do not ship", "EXP-05": "Keep control"}


@needs_marts
def test_the_winner_is_clear_of_zero():
    r = pd.read_parquet(MARTS / "experiment_results.parquet")
    row = r[(r.experiment_id == "EXP-01") & (r.metric == "activation_14d") & (r.method == "raw")].iloc[0]
    assert 0 < row.ci_low < row.ci_high
    assert row.ci_low < 0.0351 < row.ci_high


@needs_marts
def test_srm_is_flagged_only_for_exp_03():
    s = pd.read_parquet(MARTS / "srm_check.parquet").set_index("experiment_id").srm_flag
    assert s[s].index.tolist() == ["EXP-03"]


@needs_marts
def test_novelty_fades():
    w = pd.read_parquet(MARTS / "weekly_effect.parquet").query("experiment_id == 'EXP-04'").set_index("week_number")
    assert w.loc[1, "significant"] and not w.loc[4, "significant"]
    assert w.loc[1, "rel_lift"] > 3 * w.loc[4, "rel_lift"]


@needs_marts
def test_peeking_would_have_called_a_false_winner():
    d = pd.read_parquet(MARTS / "decisions.parquet").set_index("experiment_id")
    assert d.loc["EXP-05", "first_day_a_peek_says_win"] is not None
    assert d.loc["EXP-05", "primary_p_value"] > 0.05


@needs_marts
def test_cuped_never_widens_an_interval():
    c = pd.read_parquet(MARTS / "cuped_comparison.parquet")
    assert (c.ci_width_cuped <= c.ci_width_raw + 1e-9).all()
    assert (c[c.metric == "sessions_28d"].variance_reduction > 0.3).all()


@needs_marts
def test_cuped_leaves_valid_estimates_where_they_were():
    # with a healthy split the adjustment only removes noise; under SRM (EXP-03) it also removes bias, so it moves
    ok = pd.read_parquet(MARTS / "srm_check.parquet").query("not srm_flag").experiment_id
    r = pd.read_parquet(MARTS / "experiment_results.parquet").query("experiment_id in @ok")
    r = r[r.metric_role != "guardrail"].pivot_table(index=["experiment_id", "metric"], columns="method", values="lift")
    width = pd.read_parquet(MARTS / "cuped_comparison.parquet").set_index(["experiment_id", "metric"]).ci_width_raw
    assert ((r.cuped - r.raw).abs() < width.reindex(r.index) / 2).all()
