-- Küsimus: kui suur osa identifikaatoriga kuritegudest on viinud süüdistuse esitamiseni?
-- Süüdistus = menetlustulemus 'Suspect charged' või 'Suspect charged as part of another case'.
-- Nimetaja on kuritegude failis olevad ID-d. Menetlustulemused, mille ID-d kuritegude failis pole, jäävad välja.
with charged as (
    select distinct crime_id
    from {{ source('silver', 'outcomes') }}
    where outcome_type in ('Suspect charged', 'Suspect charged as part of another case')
)

select
    count(*) as crimes_with_id,
    count(charged.crime_id) as crimes_charged,
    round(100.0 * count(charged.crime_id) / count(*), 2) as charged_pct
from {{ ref('int_crimes_with_id') }} as crimes
left join charged
    on charged.crime_id = crimes.crime_id
