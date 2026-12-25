# Spring 2026 experiments: what to ship

**To:** Head of Product  **Re:** Decisions on the five experiments run March–June 2026

## What we found

| Change | Result | Decision |
|---|---|---|
| Onboarding checklist | **11% more new users activate** (31.6% → 35.2%). No increase in crashes or unsubscribes, and it works on iOS, Android and web | **Ship** |
| Dark mode by default | No difference | Keep as is |
| One-page signup | The test was broken: the new form failed to record about 6% of its users, all of them low-engagement. The results are biased and cannot be used | **Fix and rerun** |
| Streak badges | Usage jumped 16% in the first week, then fell back to normal by week 4. Notification unsubscribes rose 42% | **Do not ship** |
| Checkout button copy | No difference. On day 6 it looked like a 13% win, but that was noise | Keep as is |

## What to do

1. **Roll out the onboarding checklist to everyone.**
2. **Fix the tracking on the one-page signup** and run that test again for 2 weeks.
3. **Drop streak badges** in their current form. If we try again, test them without the extra notifications.
4. **Change how we run tests:** agree the sample size and end date before launch, and decide only at the end. Stopping when the numbers first look good produces false winners about **1 time in 4**; waiting for the planned end brings that down to **1 in 20**.

## Impact

- Onboarding checklist: **+3.5 percentage points activation, about +11% activated users**. At our current signup volume, that is roughly 11 extra activated users for every 100 we activate today, with no extra spend.
- Avoided mistakes: shipping streak badges would have added notification fatigue for no lasting usage gain, and shipping the button copy on day 6 would have claimed a win that does not exist.
- Using the "pre-test behaviour" adjustment (CUPED) on engagement metrics gives the same certainty with about **half the traffic**, so engagement tests can finish in roughly half the time.

## Risks

- The checklist effect was measured over 14 days. Long-term retention of these extra activated users is not yet proven.
- The one-page signup may still turn out to be a win. We simply cannot tell from broken data.

## What to measure next

- 30- and 60-day retention of users who joined with the checklist versus before it.
- A sample-ratio check on every running test, every day.
- For the signup rerun: activation and signup completion, with the logging bug fixed and verified on day 1.
