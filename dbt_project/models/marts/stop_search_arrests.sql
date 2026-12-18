-- Küsimus: kui suur osa läbiotsimistest lõpeb vahistamisega, lähtudes läbiotsimise eesmärgist?
-- Vahistamine = tulemus 'Suspect arrested'. Puuduv eesmärk on rühm 'Teadmata'.
-- Loendatakse kõik hõbekihi read, ka võimalikud kordused (vt README, andmekvaliteet).
select
    coalesce(object_of_search, 'Teadmata') as object_of_search,
    count(*) as searches,
    count(*) filter (where outcome = 'Suspect arrested') as arrests,
    round(100.0 * count(*) filter (where outcome = 'Suspect arrested') / count(*), 2) as arrest_pct
from {{ source('silver', 'stop_search') }}
group by 1
