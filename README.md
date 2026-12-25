# Experimentation program: five A/B tests, read the way they should be read

**Business question.** A product team ran five experiments on a note-taking app in spring 2026. Which changes
should ship? More generally, what does a trustworthy read-out need beyond "p < 0.05"?

![Experiment review dashboard](docs/images/dashboard.png)

## Background

I have run pilots and A/B tests for promotions and CRM journeys, and the hard part is rarely the t-test. It is
the test stopped early because the dashboard looked good, the arm with fewer users than it should have, the lift
that is gone after the first week. The five experiments here each carry one of those problems, the way I have met them
in real pilots, plus a small toolkit that runs the same checks on every test before anyone reads the result.

## Data

App events from five experiments on a note-taking app, in `data/raw/`. No real users: the data is modelled on the
event exports I have worked with.

| File | Rows | What it is |
|---|---|---|
| `data/raw/users.parquet` | 164,730 | One row per assigned user: experiment, arm, assignment time, platform, sessions in the 28 days *before* the test |
| `data/raw/events.parquet` | 385,850 | Funnel events (signup, onboarding_complete, first_note, activated), guardrail events (app_crash, notifications_unsubscribe), checkout events |
| `data/raw/sessions_weekly.parquet` | 532,920 | Sessions per user in each of the 4 weeks after assignment |

The five experiments:

| ID | Change | Primary metric |
|---|---|---|
| EXP-01 | Onboarding checklist | 14-day activation |
| EXP-02 | Dark-mode default | 14-day activation |
| EXP-03 | One-page signup | 14-day activation |
| EXP-04 | Streak badges | weekly sessions |
| EXP-05 | Checkout button copy | checkout conversion |

## Approach

The read-out lives in `src/expkit/`, a small reusable package with tests for every function:

- `stats.py`: sample size and power (proportions and means), SRM chi-square, two-proportion z-test with a Wald interval, Welch's t-test, **CUPED** (θ estimated on both arms pooled), and sequential p-values for the peeking analysis.
- `metrics.py`: metric definitions. Every metric is counted inside a fixed window after assignment (14 days for activation and guardrails), so users who joined late in a test are not penalised. A funnel step counts only if every earlier step happened.
- `decide.py`: the written decision rules, applied in a fixed order. (1) An SRM (p < 0.001) invalidates the test. (2) A guardrail that gets significantly worse blocks launch. (3) An effect that exists only in week 1 is novelty. (4) Otherwise, ship only if the primary metric wins at the planned end date.

SQL (`sql/`, CTE-based, run by DuckDB) recomputes the SRM check, the primary lifts, the funnel, the weekly novelty curve and the daily peeking z-scores from user-level data. The notebooks assert that the SQL agrees with Python.

## Findings

**Power.** Each activation test was sized for +2 pts on a ~31.6% baseline (8,627 users per arm at 80% power) and got about 19,500 per arm. Power was therefore 98.8% for +2 pts and 89.5% for +1.5 pts, so EXP-02's null is a real null, not an underpowered test.

| ID | Result | Verdict |
|---|---|---|
| EXP-01 | Activation 31.64% → 35.15%: **+3.51 pts (+11.1%)**, 95% CI +2.58 to +4.44 pts, p < 1e-10. Guardrails flat (crashes p = 0.23, unsubscribes p = 0.91). The lift holds on every platform (Android +3.9, iOS +3.4, web +3.1 pts) | **Ship** |
| EXP-02 | +0.45 pts, CI −0.48 to +1.37, p = 0.34 | **Keep control** |
| EXP-03 | Treatment has 48.2% of users instead of 50%: SRM p = 2.3e-12 (about 1,370 fewer users than control, and every day, not one bad day: a logging bug in the new signup page). The biased read says sessions are up 2.9% (significant). Because the missing users were the least engaged, CUPED on pre-period sessions shrinks that to +0.9% (not significant) | **Invalid: fix logging, rerun** |
| EXP-04 | Sessions lift by week since assignment: **+16.1%, +3.9%, +0.3%, −0.6%**. Week 4 p = 0.67. A 28-day total would show a "significant" +5.1%, which is exactly the trap. Unsubscribes 1.95% → 2.77% (+0.82 pts, p = 0.0004) | **Do not ship** |
| EXP-05 | On day 6 the dashboard said treatment +12.8% (12.94% vs 11.48%, p = 0.034). At the planned day 21: +0.40 pts, p = 0.28 | **Keep control** |

- **Peeking, in general.** 1,000 simulated A/A tests with the same traffic and 21 daily looks: stopping at the first p < 0.05 declares a false winner **26.6%** of the time, against **4.9%** when looking only at the planned end.
- **CUPED.** On 28-day sessions, the pre-period covariate removes 52–55% of the variance, so intervals are about 30% narrower, equivalent to **2.1–2.2× the traffic**. On activation it removes only 7%, and on checkout nothing (pre-period sessions do not predict checkout). CUPED helps only when the covariate predicts the metric.
- **Multiple guardrails.** Eight guardrail tests at α = 0.05 give about a one-in-three chance (1 − 0.95⁸ = 34%) that at least one fires by chance. In practice, read a single marginal guardrail breach as a signal to look closer, not an automatic veto.

## Recommendation

1. **Ship the onboarding checklist (EXP-01):** about 11% more new users activate, with no cost to stability or notifications.
2. **Do not ship streak badges (EXP-04):** the engagement lift is gone within a month and notification unsubscribes rise 42%.
3. **Fix assignment logging for the one-page signup and rerun EXP-03.** The current data cannot be trusted either way.
4. **Keep dark mode and the button copy as they are** (no effect).
5. **Process:** fix each test's sample size and end date before launch, put an SRM check on every dashboard, and apply CUPED to engagement metrics by default.

## Dashboard (Metabase, dashboards as code)

The full dashboard is shown at the top of this README.

`docker compose up -d` starts Postgres (host port **5433**) and Metabase (**3000**). `scripts/load_postgres.py` loads every mart into the `marts` schema. `scripts/setup_metabase.py` runs first-time setup through the API, connects the database, and creates or updates every question in `metabase/questions/*.json` and the dashboard in `metabase/dashboards/experiment_review.json`. It matches objects by name, so it is safe to rerun.

The open-source edition of Metabase has **no serialization** (export/import of questions and dashboards is a paid feature). That is why the dashboard is defined as JSON plus an API script, rather than as an export.

Dashboard "Experiment review": decision per experiment; primary lift with CI (raw and CUPED); treatment share and daily share for the SRM; EXP-05 cumulative p-value by day; EXP-04 lift by week; EXP-01 funnel by arm; CUPED interval widths; guardrails; power plan vs actual traffic.

Validation: every question was run through the API (`make verify`), and the dashboard matches the notebooks.

| Check | Notebook | Metabase |
|---|---|---|
| EXP-01 activation, control → treatment | 31.64% → 35.15% | 0.3164 → 0.3515 |
| EXP-01 lift CI | +0.0258 to +0.0444 | +0.0258 to +0.0444 |
| EXP-03 treatment share | 48.20% | 48.2% |
| EXP-04 weekly lift | 16.06 / 3.85 / 0.28 / −0.57% | 16.06 / 3.85 / 0.28 / −0.57% |
| EXP-05 cumulative p, day 6 / day 21 | 0.0335 / 0.2767 | 0.0335 / 0.2767 |
| EXP-04 unsubscribes | 1.95% → 2.77% | 1.95 → 2.77% |
| Power, EXP-01 | 98.8% | 98.8% |

Running the setup script a second time updates the same 10 questions and dashboard rather than creating copies.

## Limitations and next steps

- Each test here has one dominant problem. Real tests often have several at once.
- The read-out is fixed-horizon. The sequential p-values are only there to show the cost of peeking; there is no
  always-valid sequential test for stopping early on purpose.
- Randomisation is by user. Many retail and F&B tests are run by store or area, which needs a different design.

Next steps:

- Group-sequential or mSPRT boundaries, for tests that really need to stop early.
- Store-level pilots: cluster-randomised designs and synthetic control.
- An experiment registry: hypothesis, metric, sample size and end date recorded before launch.

## Reproduce

```bash
make all          # events -> marts -> tests -> executed notebooks
make up load dashboards verify
make down         # stops the stack; volumes are kept
```

## Layout

```
src/expkit/     stats.py, metrics.py, decide.py (the reusable part), marts.py, query.py
sql/            CTE-based checks over the marts (DuckDB)
notebooks/      01 power and SRM, 02 results/CUPED/guardrails/funnel, 03 novelty/peeking/decisions (executed)
tests/          test_stats.py (every statistical function), test_metrics_and_decisions.py (metric windows, funnel, rules, the five read-outs)
metabase/       questions and dashboard as JSON
scripts/        Postgres loader and idempotent Metabase setup
```
