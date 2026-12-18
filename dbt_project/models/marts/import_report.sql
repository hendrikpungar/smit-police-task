-- Igakuine impordiaruanne: üks rida kuu, allika ja näitaja kohta.
--   maht      — imporditud read (staging) ja puhastatud read (silver) andmekuu järgi
--   kvaliteet — src/clean.py kontrollide tulemused andmekuu järgi (staging.quality_log)
--   viga      — ebaõnnestunud käivitused käivituse kuu järgi, sest vea hetkel pole andmekuu teada
-- Vaade, mitte tabel: aruanne näitab alati andmebaasi praegust seisu, ka siis, kui dbt pärast viga ei käivitunud.
{{ config(materialized='view') }}

with staging_rows as (
    select 'street' as source, month, count(*) as value
    from {{ source('staging', 'street_raw') }}
    group by month
    union all
    select 'outcomes', month, count(*)
    from {{ source('staging', 'outcomes_raw') }}
    group by month
    union all
    select 'stop_search', to_char(searched_at at time zone 'UTC', 'YYYY-MM'), count(*)
    from {{ source('staging', 'stop_search_raw') }}
    group by 2
),

silver_rows as (
    select 'street' as source, to_char(month, 'YYYY-MM') as month, count(*) as value
    from {{ source('silver', 'street') }}
    group by 2
    union all
    select 'outcomes', to_char(month, 'YYYY-MM'), count(*)
    from {{ source('silver', 'outcomes') }}
    group by 2
    union all
    select 'stop_search', to_char(searched_at at time zone 'UTC', 'YYYY-MM'), count(*)
    from {{ source('silver', 'stop_search') }}
    group by 2
)

select month, source, 'maht' as category, 'imporditud ridu (staging)' as metric, value
from staging_rows

union all

select month, source, 'maht', 'puhastatud ridu (silver)', value
from silver_rows

union all

select to_char(month, 'YYYY-MM'), source, 'kvaliteet', check_name, row_count
from {{ source('staging', 'quality_log') }}

union all

select to_char(started_at at time zone 'UTC', 'YYYY-MM'), source, 'viga', error_msg, count(*)
from {{ source('staging', 'etl_log') }}
where status = 'error'
group by 1, 2, 4
