# %% [markdown]
# # 3. Novelty, peeking and the decisions
#
# Two traps that a single summary number hides: an effect that fades once users get used to the change, and a
# "significant" result that only exists because someone checked the dashboard every day and stopped at the first
# good-looking number.

# %%
import json
import os

import matplotlib.pyplot as plt
import pandas as pd

from expkit.query import ROOT, run_sql

os.chdir(ROOT)
weekly = pd.read_parquet("data/marts/weekly_effect.parquet")
weekly[weekly.experiment_id == "EXP-04"].round(4)

# %%
sql_weekly = run_sql("04_novelty_weekly.sql").set_index("week_number")
mart_w = weekly[weekly.experiment_id == "EXP-04"].set_index("week_number")
assert (sql_weekly.rel_lift - mart_w.rel_lift).abs().max() < 1e-3
fig, ax = plt.subplots(figsize=(8, 3.5))
ax.errorbar(mart_w.index, mart_w.rel_lift * 100, yerr=[(mart_w.rel_lift - mart_w.ci_low_rel) * 100,
                                                       (mart_w.ci_high_rel - mart_w.rel_lift) * 100], fmt="o-", capsize=4, label="measured")
ax.axhline(0, color="grey")
ax.set(xlabel="Week since assignment", ylabel="Lift in sessions (%)", title="EXP-04: the streak badge lift is gone by week 4")
ax.legend()
plt.show()

# %% [markdown]
# ## Peeking
# EXP-05 changes nothing (it is an A/A test in disguise). Its cumulative p-value still drops below 0.05 part-way
# through. Anyone who stopped on that day would have shipped a change with no effect. At the planned end date the
# result is clearly null.

# %%
cum = pd.read_parquet("data/marts/cumulative_daily.parquet").query("experiment_id == 'EXP-05'")
z = run_sql("05_peeking_daily.sql")
fig, ax = plt.subplots(figsize=(8, 3.5))
ax.plot(cum.day_number, cum.p_value, marker="o")
ax.axhline(0.05, color="red", ls="--", label="p = 0.05")
ax.set(xlabel="Day of test", ylabel="Cumulative p-value", yscale="log", title="EXP-05: a daily peek would have called a winner")
ax.legend()
plt.show()
z[z.z_score.abs() > 1.96]

# %% [markdown]
# How often does this happen in general? 1,000 simulated A/A tests with the same traffic and 21 daily looks:

# %%
import numpy as np

from expkit.stats import sequential_p_values

rng = np.random.default_rng(0)
n = np.full(21, 750)
peeks = [(sequential_p_values(rng.binomial(750, 0.12, 21), n, rng.binomial(750, 0.12, 21), n) < 0.05) for _ in range(1000)]
print(f"false winners if you stop at the first p < 0.05: {np.mean([p.any() for p in peeks]):.1%}")
print(f"false winners if you only look at the planned end: {np.mean([p[-1] for p in peeks]):.1%}")

# %% [markdown]
# ## Decisions
# Applied with the rules in `src/expkit/decide.py`, in order: broken split, guardrails, novelty, primary metric.

# %%
decisions = pd.read_parquet("data/marts/decisions.parquet")
pd.set_option("display.max_colwidth", 200)
decisions[["experiment_id", "name", "verdict", "reason", "first_day_a_peek_says_win"]]
