-- Staging skeem ja tabelid
-- src/ingest.py laeb CSV-failide read siia muutmata kujul.
--
-- Võtmed: CSV ridadel pole unikaalset tunnust, seetõttu on primaarvõti tehniline number.
-- Andmeveergudel pole NOT NULL piiranguid, et puudulikud read jõuaksid samuti tabelisse.

CREATE SCHEMA IF NOT EXISTS staging;

-- Registreeritud kuriteod (london-street.csv)
CREATE TABLE IF NOT EXISTS staging.street_raw (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    crime_id                TEXT,
    month                   TEXT,
    reported_by             TEXT,
    falls_within            TEXT,
    longitude               NUMERIC(9,6),
    latitude                NUMERIC(9,6),
    location                TEXT,
    lsoa_code               TEXT,
    lsoa_name               TEXT,
    crime_type              TEXT,
    last_outcome_category   TEXT,
    context                 TEXT,
    loaded_at               TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Menetlustulemused (london-outcomes.csv)
CREATE TABLE IF NOT EXISTS staging.outcomes_raw (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    crime_id                TEXT,
    month                   TEXT,
    reported_by             TEXT,
    falls_within            TEXT,
    longitude               NUMERIC(9,6),
    latitude                NUMERIC(9,6),
    location                TEXT,
    lsoa_code               TEXT,
    lsoa_name               TEXT,
    outcome_type            TEXT,
    loaded_at               TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Isikute ja sõidukite läbiotsimised (london-stop-and-search.csv)
CREATE TABLE IF NOT EXISTS staging.stop_search_raw (
    id                          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    search_type                 TEXT,
    searched_at                 TIMESTAMPTZ,
    part_of_policing_operation  BOOLEAN,
    policing_operation          TEXT,
    latitude                    NUMERIC(9,6),
    longitude                   NUMERIC(9,6),
    gender                      TEXT,
    age_range                   TEXT,
    self_defined_ethnicity      TEXT,
    officer_defined_ethnicity   TEXT,
    legislation                 TEXT,
    object_of_search            TEXT,
    outcome                     TEXT,
    outcome_linked_to_object    BOOLEAN,
    removal_of_more_clothing    BOOLEAN,
    loaded_at                   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Iga laadimiskatse tulemus, ka ebaõnnestunud katsed
CREATE TABLE IF NOT EXISTS staging.etl_log (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source          TEXT NOT NULL,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at     TIMESTAMPTZ,
    rows_loaded     BIGINT NOT NULL DEFAULT 0,
    status          TEXT NOT NULL DEFAULT 'running'
                    CHECK (status IN ('running', 'success', 'error')),
    error_msg       TEXT
);
