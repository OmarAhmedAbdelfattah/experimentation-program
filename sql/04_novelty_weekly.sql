-- Sessions per user by week since assignment. A real improvement holds its lift; novelty decays toward zero.

with weekly as (

    unpivot (
        select experiment_id, variant, sessions_w1, sessions_w2, sessions_w3, sessions_w4
        from read_parquet('data/marts/user_metrics.parquet')
        where experiment_id = 'EXP-04'
    ) on sessions_w1, sessions_w2, sessions_w3, sessions_w4 into name week value sessions

),

arms as (

    select week, variant, avg(sessions) as mean_sessions
    from weekly
    group by all

)

select
    cast(right(week, 1) as integer) as week_number,
    round(max(mean_sessions) filter (where variant = 'control'), 3) as control,
    round(max(mean_sessions) filter (where variant = 'treatment'), 3) as treatment,
    round(max(mean_sessions) filter (where variant = 'treatment')
        / max(mean_sessions) filter (where variant = 'control') - 1, 4) as rel_lift
from arms
group by week
order by week_number
