-- Küsimus: kuidas on registreeritud kuritegude arv muutunud võrreldes eelmise aasta sama kuuga?
-- Võrdlus on kogu andmestiku (London) kuu summa. Esimese andmeaasta kuudel võrdlusandmeid pole (NULL).
-- Eelmise aasta kuu leitakse kuupäeva järgi, mitte rea järjekorra järgi, nii et puuduv kuu ei nihuta võrdlust.
with monthly as (
    select month, sum(crime_count) as crime_count
    from {{ ref('crimes_monthly') }}
    group by month
)

select
    cur.month,
    cur.crime_count,
    prev.crime_count as crime_count_prev_year,
    cur.crime_count - prev.crime_count as change,
    round(100.0 * (cur.crime_count - prev.crime_count) / prev.crime_count, 1) as change_pct
from monthly as cur
left join monthly as prev
    on prev.month = (cur.month - interval '1 year')::date
