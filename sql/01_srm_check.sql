-- Sample ratio mismatch: observed split against the planned 50/50, chi-square statistic with 1 degree of freedom.
-- A statistic above 10.83 means p < 0.001, the threshold the decision rules use.

with split as (

    select
        experiment_id,
        count(*) filter (where variant = 'control') as n_control,
        count(*) filter (where variant = 'treatment') as n_treatment,
        count(*) as n_total
    from read_parquet('data/marts/user_metrics.parquet')
    group by experiment_id

)

select
    experiment_id,
    n_control,
    n_treatment,
    round(n_treatment / n_total, 4) as treatment_share,
    round(power(n_control - n_total / 2.0, 2) / (n_total / 2.0)
        + power(n_treatment - n_total / 2.0, 2) / (n_total / 2.0), 2) as chi_square,
    power(n_control - n_total / 2.0, 2) / (n_total / 2.0)
        + power(n_treatment - n_total / 2.0, 2) / (n_total / 2.0) > 10.83 as srm_flag
from split
order by experiment_id
