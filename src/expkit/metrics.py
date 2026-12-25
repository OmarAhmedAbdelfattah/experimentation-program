"""
Metric definitions. One row per assigned user; every metric is counted only inside its window after assignment,
so users assigned late in a test are not penalised for having less time.
"""

import pandas as pd

ACTIVATION_WINDOW_DAYS = 14
GUARDRAIL_WINDOW_DAYS = 14
FUNNEL_STEPS = ["signup", "onboarding_complete", "first_note", "activated"]


def user_metrics(users: pd.DataFrame, events: pd.DataFrame, weekly: pd.DataFrame) -> pd.DataFrame:
    ev = events.merge(users[["experiment_id", "user_id", "assigned_at"]], on=["experiment_id", "user_id"])
    age_days = (ev.event_ts - ev.assigned_at).dt.total_seconds() / 86_400
    ev = ev[(age_days >= 0)]
    age_days = age_days[ev.index]

    def flag(name, window):
        hit = ev[(ev.event_name == name) & (age_days <= window)][["experiment_id", "user_id"]].drop_duplicates()
        return hit.assign(**{name: 1}).set_index(["experiment_id", "user_id"])[name]

    out = users.set_index(["experiment_id", "user_id"])
    for step in FUNNEL_STEPS[1:]:
        out[step] = flag(step, ACTIVATION_WINDOW_DAYS)
    out["crashed"] = flag("app_crash", GUARDRAIL_WINDOW_DAYS)
    out["unsubscribed"] = flag("notifications_unsubscribe", GUARDRAIL_WINDOW_DAYS)
    out["purchased"] = flag("purchase", 1)
    out = out.fillna({c: 0 for c in FUNNEL_STEPS[1:] + ["crashed", "unsubscribed", "purchased"]})

    wk = weekly.pivot_table(index=["experiment_id", "user_id"], columns="week_number", values="sessions", aggfunc="sum")
    wk.columns = [f"sessions_w{c}" for c in wk.columns]
    out = out.join(wk)
    week_cols = [c for c in out.columns if c.startswith("sessions_w")]
    out["sessions_28d"] = out[week_cols].sum(axis=1, min_count=1)
    out = out.reset_index()
    int_cols = FUNNEL_STEPS[1:] + ["crashed", "unsubscribed", "purchased"]
    out[int_cols] = out[int_cols].astype(int)
    return out.rename(columns={"activated": "activation_14d"})


def funnel(metrics: pd.DataFrame) -> pd.DataFrame:
    """Users reaching each step by experiment and variant; a step counts only if every earlier step was reached."""
    m = metrics.assign(signup=1)
    rows = []
    for (eid, variant), g in m.groupby(["experiment_id", "variant"]):
        reached = pd.Series(True, index=g.index)
        col_for = {"activated": "activation_14d"}
        for i, step in enumerate(FUNNEL_STEPS):
            reached &= g[col_for.get(step, step)].astype(bool)
            rows.append({"experiment_id": eid, "variant": variant, "step": step, "step_order": i + 1,
                         "users": int(reached.sum())})
    f = pd.DataFrame(rows)
    top = f[f.step_order == 1].set_index(["experiment_id", "variant"]).users
    f["share_of_signups"] = f.users / f.set_index(["experiment_id", "variant"]).index.map(top)
    f["step_conversion"] = f.users / f.groupby(["experiment_id", "variant"]).users.shift(1)
    return f
