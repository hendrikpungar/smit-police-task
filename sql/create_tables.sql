-- Staging skeem ja tabelid
-- src/ingest.py laeb CSV-failide read siia muutmata kujul.
-- Väärtus, mis ei sobi veeru tüübiga, katkestab kogu faili impordi.
--
-- Võtmed: CSV ridadel pole unikaalset tunnust, seetõttu on primaarvõti tehniline number.
-- Andmeveergudel pole NOT NULL piiranguid. Kohustuslikke välju kontrollib src/clean.py.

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

-- Andmekvaliteedi kontrollide tulemused andmekuu kaupa (impordiaruande jaoks).
-- src/clean.py asendab tabeli sisu igal puhastusel koos hõbekihiga.
CREATE TABLE IF NOT EXISTS staging.quality_log (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    checked_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source      TEXT NOT NULL,
    month       DATE,               -- andmekuu esimene päev; NULL, kui kuu puudub või on vigane
    check_name  TEXT NOT NULL,
    row_count   BIGINT NOT NULL     -- probleemiga ridade arv
);

-- Hõbekiht: src/clean.py kirjutab siia puhastatud read.
-- Alles on ainult veerud, mida vajavad andmeletid.
CREATE SCHEMA IF NOT EXISTS silver;

-- Üks rida Crime ID ja kuriteoliigi kohta; ID-ta read on kõik alles.
-- Tabelid seotakse crime_id järgi kuldkihis. Välisvõtit pole, sest crime_id pole siin unikaalne
-- ja osa menetlustulemuste ID-sid kuritegude failis puudub.
CREATE TABLE IF NOT EXISTS silver.street (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    crime_id                TEXT,
    month                   DATE NOT NULL,      -- kuu esimene päev
    falls_within            TEXT,
    lsoa_name               TEXT,
    crime_type              TEXT NOT NULL,
    is_possible_duplicate   BOOLEAN NOT NULL,
    UNIQUE (crime_id, crime_type)               -- ID-ta ridu (NULL) see ei piira
);

-- Üks rida kuriteo, kuu ja menetlustulemuse kohta
CREATE TABLE IF NOT EXISTS silver.outcomes (
    crime_id                TEXT NOT NULL,
    month                   DATE NOT NULL,      -- kuu esimene päev
    outcome_type            TEXT NOT NULL,
    PRIMARY KEY (crime_id, month, outcome_type)
);

-- Kõik läbiotsimised on alles, võimalikud kordused on märgitud
CREATE TABLE IF NOT EXISTS silver.stop_search (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    searched_at             TIMESTAMPTZ NOT NULL,
    object_of_search        TEXT,
    outcome                 TEXT,
    is_possible_duplicate   BOOLEAN NOT NULL
);
