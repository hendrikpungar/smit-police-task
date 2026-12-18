-- Küsimus: kui palju aega kulub keskmiselt kuriteo registreerimisest esimese menetlustulemuseni?
-- Allikas annab ainult kuu, seega on aeg kuudes ja täpsus üks kuu.
-- Kuriteod, mille esimene tulemus on varasem kui kuriteo kuu, jäävad keskmisest välja (andmeviga, vt README).
-- Nende arv on veerus crimes_excluded.
with first_outcome as (
    select crime_id, min(month) as first_outcome_month
    from {{ source('silver', 'outcomes') }}
    group by crime_id
),

months_between as (
    select
        (extract(year from f.first_outcome_month) * 12 + extract(month from f.first_outcome_month))
        - (extract(year from c.month) * 12 + extract(month from c.month)) as months_to_first_outcome
    from {{ ref('int_crimes_with_id') }} as c
    join first_outcome as f
        on f.crime_id = c.crime_id
)

select
    count(*) filter (where months_to_first_outcome >= 0) as crimes_with_outcome,
    round(avg(months_to_first_outcome) filter (where months_to_first_outcome >= 0), 2) as avg_months,
    count(*) filter (where months_to_first_outcome < 0) as crimes_excluded
from months_between
