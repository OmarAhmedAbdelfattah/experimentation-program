-- Primary metric by arm with a 95% Wald interval on the absolute lift. EXP-04's primary is a mean (week-4 sessions),
-- so it is computed from the variance rather than p(1 - p).

with per_user as (

    select
        experiment_id,
        variant,
        case experiment_id
            when 'EXP-04' then sessions_w4
            when 'EXP-05' then purchased
            else activation_14d
        end as y
    from read_parquet('data/marts/user_metrics.parquet')

),

arms as (

    select experiment_id, variant, count(*) as n, avg(y) as mean_y, var_samp(y) as var_y
    from per_user
    group by all

),

wide as (

    select
        c.experiment_id,
        c.mean_y as control,
        t.mean_y as treatment,
        t.mean_y - c.mean_y as lift,
        sqrt(c.var_y / c.n + t.var_y / t.n) as se
    from arms c
    join arms t on t.experiment_id = c.experiment_id and t.variant = 'treatment'
    where c.variant = 'control'

)

select
    experiment_id,
    round(control, 4) as control,
    round(treatment, 4) as treatment,
    round(lift, 4) as lift,
    round(lift / control, 4) as rel_lift,
    round(lift - 1.96 * se, 4) as ci_low,
    round(lift + 1.96 * se, 4) as ci_high,
    abs(lift / se) > 1.96 as significant
from wide
order by experiment_id
