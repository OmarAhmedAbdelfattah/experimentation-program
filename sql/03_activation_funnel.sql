-- Activation funnel by experiment and arm. A user counts at a step only if every earlier step was reached.

with steps as (

    select
        experiment_id,
        variant,
        count(*) as signup,
        count(*) filter (where onboarding_complete = 1) as onboarding_complete,
        count(*) filter (where onboarding_complete = 1 and first_note = 1) as first_note,
        count(*) filter (where onboarding_complete = 1 and first_note = 1 and activation_14d = 1) as activated
    from read_parquet('data/marts/user_metrics.parquet')
    where experiment_id in ('EXP-01', 'EXP-02', 'EXP-03', 'EXP-04')
    group by all

),

long as (

    unpivot steps on signup, onboarding_complete, first_note, activated into name step value users

),

ordered as (

    select *, list_position(['signup', 'onboarding_complete', 'first_note', 'activated'], step) as step_order
    from long

)

select
    experiment_id,
    variant,
    step_order,
    step,
    users,
    round(users / first_value(users) over w, 4) as share_of_signups,
    round(users / lag(users) over w, 4) as step_conversion
from ordered
window w as (partition by experiment_id, variant order by step_order)
order by experiment_id, variant, step_order
