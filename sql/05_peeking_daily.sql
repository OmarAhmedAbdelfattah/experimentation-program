-- What a daily dashboard refresh would have shown for EXP-05: cumulative conversion by arm and the z-score.
-- |z| > 1.96 on any single day is what tempts a team to stop early.

with daily as (

    select
        date_trunc('day', assigned_at) as day,
        variant,
        count(*) as users,
        sum(purchased) as buyers
    from read_parquet('data/marts/user_metrics.parquet')
    where experiment_id = 'EXP-05'
    group by all

),

cumulative as (

    select
        day,
        variant,
        sum(users) over (partition by variant order by day) as users,
        sum(buyers) over (partition by variant order by day) as buyers
    from daily

),

wide as (

    select
        c.day,
        c.buyers / c.users as control_rate,
        t.buyers / t.users as treatment_rate,
        (c.buyers + t.buyers) / (c.users + t.users) as pooled,
        c.users as n_c,
        t.users as n_t
    from cumulative c
    join cumulative t on t.day = c.day and t.variant = 'treatment'
    where c.variant = 'control'

)

select
    row_number() over (order by day) as day_number,
    day,
    round(control_rate, 4) as control_rate,
    round(treatment_rate, 4) as treatment_rate,
    round((treatment_rate - control_rate) / sqrt(pooled * (1 - pooled) * (1.0 / n_c + 1.0 / n_t)), 3) as z_score
from wide
order by day
