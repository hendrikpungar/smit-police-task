-- Küsimus: kui palju kuritegusid registreeritakse kuude, piirkondade ja kuriteoliikide lõikes?
-- Piirkond on linnaosa: LSOA nimi ilma viimase osata ('Westminster 018C' -> 'Westminster').
-- Kui LSOA nimi puudub, on linnaosa 'Teadmata'.
-- Loendatakse kõik hõbekihi read, ka ID-ta read ja võimalikud kordused (vt README, andmekvaliteet).
select
    month,
    coalesce(regexp_replace(lsoa_name, '\s+\S+$', ''), 'Teadmata') as borough,
    crime_type,
    count(*) as crime_count
from {{ source('silver', 'street') }}
group by 1, 2, 3
