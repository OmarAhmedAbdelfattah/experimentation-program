# %% [markdown]
# # 1. Sizing the tests and checking the split
#
# Five experiments ran on a note-taking app between March and June 2026. Before reading any result we ask two
# questions: was each test big enough to see
# the effect we cared about, and did the randomisation actually split users 50/50?

# %%
import json
import os

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from expkit.query import ROOT, run_sql
from expkit.stats import power_proportion, sample_size_proportion

os.chdir(ROOT)  # the notebook runs from notebooks/; data paths are relative to the project
pd.read_parquet("data/marts/dim_experiment.parquet")

# %% [markdown]
# ## Power and sample size
# The activation tests were planned to detect +2 points on a ~30% baseline at 80% power; checkout on a 12% baseline
# at +1.5 points; streaks a 5% relative change in weekly sessions.

# %%
power = pd.read_parquet("data/marts/power_plan.parquet")
power.round(3)

# %%
mdes = np.linspace(0.005, 0.05, 40)
fig, ax = plt.subplots(figsize=(8, 4))
for base in (0.12, 0.30):
    ax.plot(mdes * 100, [sample_size_proportion(base, m) for m in mdes], label=f"baseline {base:.0%}")
ax.set_yscale("log")
ax.set(xlabel="Minimum detectable effect (points)", ylabel="Users per arm (log scale)",
       title="Halving the detectable effect roughly quadruples the users needed")
ax.legend()
plt.show()

# %%
# what the activation tests could see with the traffic they got
n = int(power.loc[power.experiment_id == "EXP-01", "actual_per_arm"].iat[0])
pd.DataFrame({"mde_points": [1.0, 1.5, 2.0, 3.0],
              "power": [power_proportion(0.30, m / 100, n) for m in (1.0, 1.5, 2.0, 3.0)]}).round(3)

# %% [markdown]
# ## Sample ratio mismatch
# A chi-square test on the arm sizes. The decision rules use p < 0.001: noise rarely gets there, a broken
# assignment or logging path almost always does. The SQL version recomputes the statistic from user-level data.

# %%
srm = pd.read_parquet("data/marts/srm_check.parquet")
sql_srm = run_sql("01_srm_check.sql")
assert (srm.set_index("experiment_id").srm_flag == sql_srm.set_index("experiment_id").srm_flag).all()
srm.merge(sql_srm[["experiment_id", "chi_square"]], on="experiment_id").round(5)

# %%
daily = pd.read_parquet("data/marts/assignment_daily.parquet").query("experiment_id == 'EXP-03'")
wide = daily.pivot(index="day", columns="variant", values="users")
fig, ax = plt.subplots(figsize=(8, 3.5))
ax.plot(wide.index, wide.treatment / wide.sum(axis=1), marker="o")
ax.axhline(0.5, color="grey", ls="--")
ax.set(ylabel="Treatment share", title="EXP-03: treatment is short of users every single day, not just on one bad day")
plt.show()

# %%
n = wide.sum()
print(f"treatment is short by {n.control - n.treatment:,} users against control ({(n.control - n.treatment) / n.control:.1%})")
