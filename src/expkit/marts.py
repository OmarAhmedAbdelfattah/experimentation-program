"""Reads the raw app events, applies the metric definitions and decision rules, and writes the marts."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from expkit.decide import SRM_ALPHA, decide, novelty_detected
from expkit.metrics import funnel, user_metrics
from expkit.stats import (Result, compare_means, compare_proportions, cuped, power_mean, power_proportion, sample_size_mean,
                          sample_size_proportion, sequential_p_values, srm_test, variance_reduction)

ROOT = Path(__file__).resolve().parents[2]
RAW, MARTS = ROOT / "data" / "raw", ROOT / "data" / "marts"
PRIMARY = {"EXP-01": "activation_14d", "EXP-02": "activation_14d", "EXP-03": "activation_14d",
           "EXP-04": "sessions_w4", "EXP-05": "purchased"}
PLANNED_MDE = {"activation_14d": 0.02, "purchased": 0.015, "sessions_w4": 0.05}  # sessions: relative
GUARDRAILS = ["crashed", "unsubscribed"]
BINARY = {"activation_14d", "purchased", "crashed", "unsubscribed"}


def _compare(g: pd.DataFrame, metric: str) -> Result:
    c, t = g[g.variant == "control"][metric], g[g.variant == "treatment"][metric]
    if metric in BINARY:
        return compare_proportions(int(c.sum()), len(c), int(t.sum()), len(t))
    return compare_means(c.to_numpy(), t.to_numpy())


def _compare_cuped(g: pd.DataFrame, metric: str) -> tuple[Result, float, float, float]:
    """CUPED result, theta, variance reduction, and the raw CI width from the same Welch test (like for like)."""
    y = g[metric].to_numpy(dtype=float)
    adj, theta = cuped(y, g.pre_sessions_28d.to_numpy())
    arm = (g.variant == "treatment").to_numpy()
    raw = compare_means(y[~arm], y[arm])
    return compare_means(adj[~arm], adj[arm]), theta, variance_reduction(y, g.pre_sessions_28d), raw.ci_high - raw.ci_low


def _row(eid, metric, role, method, r: Result, g) -> dict:
    return {"experiment_id": eid, "metric": metric, "metric_role": role, "method": method,
            "control": r.control, "treatment": r.treatment, "lift": r.lift, "rel_lift": r.rel_lift,
            "ci_low": r.ci_low, "ci_high": r.ci_high, "p_value": r.p_value, "significant": r.significant,
            "n_control": int((g.variant == "control").sum()), "n_treatment": int((g.variant == "treatment").sum())}


def build() -> dict:
    MARTS.mkdir(parents=True, exist_ok=True)
    users = pd.read_parquet(RAW / "users.parquet")
    events = pd.read_parquet(RAW / "events.parquet")
    weekly = pd.read_parquet(RAW / "sessions_weekly.parquet")
    catalog = pd.read_parquet(RAW / "experiments.parquet")
    m = user_metrics(users, events, weekly)
    m.to_parquet(MARTS / "user_metrics.parquet", index=False)

    results, srm_rows, power_rows, cum_rows, week_rows, cuped_rows, decisions = [], [], [], [], [], [], []
    for exp in catalog.itertuples():
        eid, g = exp.experiment_id, m[m.experiment_id == exp.experiment_id]
        n_c, n_t = int((g.variant == "control").sum()), int((g.variant == "treatment").sum())
        srm_p = srm_test(n_c, n_t)
        srm_rows.append({"experiment_id": eid, "n_control": n_c, "n_treatment": n_t, "treatment_share": n_t / (n_c + n_t),
                         "srm_p_value": srm_p, "srm_flag": srm_p < SRM_ALPHA})

        primary_metric = PRIMARY[eid]
        primary = _compare(g, primary_metric)
        results.append(_row(eid, primary_metric, "primary", "raw", primary, g))
        cu, theta, vr, raw_width = _compare_cuped(g, primary_metric)
        results.append(_row(eid, primary_metric, "primary", "cuped", cu, g))
        cuped_rows.append({"experiment_id": eid, "metric": primary_metric, "theta": theta, "variance_reduction": vr,
                           "ci_width_raw": raw_width, "ci_width_cuped": cu.ci_high - cu.ci_low,
                           "equivalent_traffic_multiplier": 1 / (1 - vr)})
        guard = {}
        if eid != "EXP-05":
            for gm in GUARDRAILS:
                guard[gm] = _compare(g, gm)
                results.append(_row(eid, gm, "guardrail", "raw", guard[gm], g))
            sec = _compare(g, "sessions_28d")
            results.append(_row(eid, "sessions_28d", "secondary", "raw", sec, g))
            sec_cu, theta_s, vr_s, raw_width_s = _compare_cuped(g, "sessions_28d")
            results.append(_row(eid, "sessions_28d", "secondary", "cuped", sec_cu, g))
            cuped_rows.append({"experiment_id": eid, "metric": "sessions_28d", "theta": theta_s, "variance_reduction": vr_s,
                               "ci_width_raw": raw_width_s, "ci_width_cuped": sec_cu.ci_high - sec_cu.ci_low,
                               "equivalent_traffic_multiplier": 1 / (1 - vr_s)})

        # week-by-week effect on sessions: the novelty check
        wk_results = []
        for w in (1, 2, 3, 4):
            col = f"sessions_w{w}"
            if col in g and g[col].notna().all():
                r = _compare(g, col)
                wk_results.append(r)
                week_rows.append({"experiment_id": eid, "week_number": w, "control": r.control, "treatment": r.treatment,
                                  "rel_lift": r.rel_lift, "ci_low_rel": r.ci_low / r.control, "ci_high_rel": r.ci_high / r.control,
                                  "p_value": r.p_value, "significant": r.significant})
        novelty = eid == "EXP-04" and novelty_detected(wk_results)

        # power: what the test was sized for versus what it got
        base = primary.control
        if primary_metric in BINARY:
            mde = PLANNED_MDE[primary_metric]
            need = sample_size_proportion(base, mde)
            achieved = power_proportion(base, mde, min(n_c, n_t))
            mde_label = f"+{mde * 100:.1f} pts"
        else:
            sd = g[g.variant == "control"][primary_metric].std()
            mde = PLANNED_MDE[primary_metric] * base
            need = sample_size_mean(sd, mde)
            achieved = power_mean(sd, mde, min(n_c, n_t))
            mde_label = f"+{PLANNED_MDE[primary_metric]:.0%} relative"
        power_rows.append({"experiment_id": eid, "primary_metric": primary_metric, "baseline": base, "planned_mde": mde_label,
                           "required_per_arm": need, "actual_per_arm": min(n_c, n_t), "achieved_power": achieved,
                           "days_needed": int(np.ceil(2 * need / exp.users_per_day)), "days_run": exp.days})

        # cumulative daily read-out: what someone refreshing the dashboard every morning would have seen
        first_peek_win = None
        if primary_metric in BINARY:
            d = g.assign(day=g.assigned_at.dt.normalize()).groupby(["day", "variant"])[primary_metric].agg(["sum", "count"]).unstack()
            p = sequential_p_values(*(d[(a, v)].to_numpy() for v in ("control", "treatment") for a in ("sum", "count")))
            cs = d.cumsum()
            for i, day in enumerate(d.index):
                rate_c = cs.loc[day, ("sum", "control")] / cs.loc[day, ("count", "control")]
                rate_t = cs.loc[day, ("sum", "treatment")] / cs.loc[day, ("count", "treatment")]
                cum_rows.append({"experiment_id": eid, "day": day, "day_number": i + 1, "control_rate": rate_c,
                                 "treatment_rate": rate_t, "lift": rate_t - rate_c, "p_value": p[i],
                                 "users": int(cs.loc[day, ("count", "control")] + cs.loc[day, ("count", "treatment")])})
                if first_peek_win is None and p[i] < 0.05 and rate_t > rate_c:
                    first_peek_win = i + 1

        dec = decide(srm_p, primary, guard, novelty)
        decisions.append({"experiment_id": eid, "name": exp.name, "primary_metric": primary_metric, "verdict": dec.verdict,
                          "reason": dec.reason, "primary_rel_lift": primary.rel_lift, "primary_p_value": primary.p_value,
                          "srm_p_value": srm_p, "first_day_a_peek_says_win": first_peek_win,
                          "planned_days": exp.days})

    pd.DataFrame(results).to_parquet(MARTS / "experiment_results.parquet", index=False)
    pd.DataFrame(srm_rows).to_parquet(MARTS / "srm_check.parquet", index=False)
    pd.DataFrame(power_rows).to_parquet(MARTS / "power_plan.parquet", index=False)
    pd.DataFrame(cum_rows).to_parquet(MARTS / "cumulative_daily.parquet", index=False)
    pd.DataFrame(week_rows).to_parquet(MARTS / "weekly_effect.parquet", index=False)
    pd.DataFrame(cuped_rows).to_parquet(MARTS / "cuped_comparison.parquet", index=False)
    dec_df = pd.DataFrame(decisions)
    dec_df.to_parquet(MARTS / "decisions.parquet", index=False)
    funnel(m[m.experiment_id.isin(["EXP-01", "EXP-02", "EXP-03", "EXP-04"])]).to_parquet(MARTS / "activation_funnel.parquet", index=False)

    daily = users.assign(day=users.assigned_at.dt.normalize()).groupby(["experiment_id", "day", "variant"]).size()
    daily.rename("users").reset_index().to_parquet(MARTS / "assignment_daily.parquet", index=False)
    by_platform = m.groupby(["experiment_id", "platform", "variant"]).agg(users=("user_id", "size"),
                                                                       activation_14d=("activation_14d", "mean")).reset_index()
    by_platform.to_parquet(MARTS / "results_by_platform.parquet", index=False)
    catalog.to_parquet(MARTS / "dim_experiment.parquet", index=False)

    summary = {"decisions": dec_df.set_index("experiment_id")[["verdict", "primary_rel_lift", "primary_p_value",
                                                               "first_day_a_peek_says_win"]].to_dict(orient="index"),
               "users": int(len(users)), "events": int(len(events))}
    (MARTS / "summary.json").write_text(json.dumps(summary, indent=2, default=float))
    print(json.dumps(summary, indent=2, default=float))
    return summary


if __name__ == "__main__":
    build()
