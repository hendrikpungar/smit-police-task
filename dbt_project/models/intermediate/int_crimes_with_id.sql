-- Üks rida identifikaatoriga kuriteo kohta.
-- Hõbekihis võib ühel ID-l olla mitu kuriteoliiki. Kuu ei erine ID piires (vt README),
-- seega koondamine ei muuda kuriteo kuud. Menetlustulemustega ühendatakse see mudel,
-- et mitme liigiga kuriteo tulemused ei korduks.
select
    crime_id,
    min(month) as month
from {{ source('silver', 'street') }}
where crime_id is not null
group by crime_id
