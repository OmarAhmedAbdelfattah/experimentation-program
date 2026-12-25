# %% [markdown]
# # 2. Results, CUPED and guardrails
#
# Every experiment is read the same way: the primary metric with a 95% interval, the same metric with CUPED
# (adjusted for each user's sessions in the 28 days before the test), guardrails that must not get worse, and the
# activation funnel to see where a change acts.

# %%
import os

import matplotlib.pyplot as plt
import pandas as pd

from expkit.query import ROOT, run_sql

os.chdir(ROOT)
results = pd.read_parquet("data/marts/experiment_results.parquet")
primary = results[(results.metric_role == "primary")]
primary.pivot_table(index="experiment_id", columns="method", values=["lift", "ci_low", "ci_high", "p_value"]).round(4)

# %% [markdown]
# The SQL read-out (`sql/02_primary_lift.sql`) recomputes the raw primary lift from user-level rows; it has to match.

# %%
sql_lift = run_sql("02_primary_lift.sql").set_index("experiment_id")
py_lift = primary[primary.method == "raw"].set_index("experiment_id")
check = pd.DataFrame({"python": py_lift.lift, "sql": sql_lift.lift}).round(4)
assert (check.python - check.sql).abs().max() < 1e-4
check

# %%
raw = primary[primary.method == "raw"].set_index("experiment_id")
fig, ax = plt.subplots(figsize=(8, 3.5))
ax.errorbar(raw.rel_lift * 100, raw.index, xerr=[(raw.lift - raw.ci_low) / raw.control * 100,
                                                 (raw.ci_high - raw.lift) / raw.control * 100], fmt="o", capsize=4)
ax.axvline(0, color="grey", ls="--")
ax.invert_yaxis()
ax.set(xlabel="Relative lift on the primary metric (%), 95% CI", title="Only EXP-01 and EXP-03 clear zero, and EXP-03 has a broken split")
plt.show()

# %% [markdown]
# ## CUPED
# The pre-period covariate explains part of the user-to-user variation, so the same test gets a tighter interval.
# A variance reduction of r means the test behaves as if it had 1 / (1 - r) times the traffic.

# %%
pd.read_parquet("data/marts/cuped_comparison.parquet").round(4)

# %% [markdown]
# ## Guardrails
# App crashes and notification unsubscribes within 14 days. A significant increase blocks a launch whatever the
# primary metric says.

# %%
guard = results[results.metric_role == "guardrail"]
guard.pivot_table(index="experiment_id", columns="metric", values=["control", "treatment", "p_value"]).round(4)

# %% [markdown]
# ## Activation funnel
# Where does EXP-01's checklist act? Compare step conversion by arm.

# %%
f = run_sql("03_activation_funnel.sql")
mart = pd.read_parquet("data/marts/activation_funnel.parquet")
assert (f.set_index(["experiment_id", "variant", "step"]).users
        == mart.set_index(["experiment_id", "variant", "step"]).users.reindex(f.set_index(["experiment_id", "variant", "step"]).index)).all()
f[f.experiment_id == "EXP-01"].pivot(index=["step_order", "step"], columns="variant", values=["users", "step_conversion"]).round(3)

# %%
e1 = f[f.experiment_id == "EXP-01"].pivot(index="step_order", columns="variant", values="share_of_signups")
ax = e1.plot(kind="bar", figsize=(8, 3.5), rot=0)
ax.set_xticklabels(["signup", "onboarding", "first note", "activated"])
ax.set(ylabel="Share of signups", title="EXP-01: the gap opens at the end of the funnel and holds")
plt.show()

# %% [markdown]
# ## Segments
# The win should not depend on one platform. Activation by platform and arm for EXP-01:

# %%
seg = pd.read_parquet("data/marts/results_by_platform.parquet").query("experiment_id == 'EXP-01'")
seg.pivot(index="platform", columns="variant", values="activation_14d").assign(
    lift_pts=lambda d: 100 * (d.treatment - d.control)).round(3)
