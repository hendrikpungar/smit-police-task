"""
Londoni politsei CSV-failide import PostgreSQL-i staging skeemi.

Failid laetakse alla Kaggle ja read
kopeeritakse muutmata kujul. Tabelid loob sql/create_tables.sql.

Iga käivitus asendab tabeli sisu ühes transaktsioonis: korduv import ei tekita
topeltridu ja vea korral jäävad varasemad andmed alles.

Kasutamine (projekti juurkaustas):
  uv run --env-file .env python src/ingest.py all
  uv run --env-file .env python src/ingest.py street
"""

import argparse
import csv
import logging
import os

import kagglehub
import psycopg2

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

DATASET = "sohier/london-police-records"

# Iga allika kohta: CSV-fail, sihttabel ja vastavus "CSV veerg -> tabeli veerg".
# Veergude järjekord peab olema sama mis CSV-failis.
SOURCES = {
    "street": {
        "file": "london-street.csv",
        "table": "staging.street_raw",
        "columns": {
            "Crime ID": "crime_id",
            "Month": "month",
            "Reported by": "reported_by",
            "Falls within": "falls_within",
            "Longitude": "longitude",
            "Latitude": "latitude",
            "Location": "location",
            "LSOA code": "lsoa_code",
            "LSOA name": "lsoa_name",
            "Crime type": "crime_type",
            "Last outcome category": "last_outcome_category",
            "Context": "context",
        },
    },
    "outcomes": {
        "file": "london-outcomes.csv",
        "table": "staging.outcomes_raw",
        "columns": {
            "Crime ID": "crime_id",
            "Month": "month",
            "Reported by": "reported_by",
            "Falls within": "falls_within",
            "Longitude": "longitude",
            "Latitude": "latitude",
            "Location": "location",
            "LSOA code": "lsoa_code",
            "LSOA name": "lsoa_name",
            "Outcome type": "outcome_type",
        },
    },
    "stop_search": {
        "file": "london-stop-and-search.csv",
        "table": "staging.stop_search_raw",
        "columns": {
            "Type": "search_type",
            "Date": "searched_at",
            "Part of a policing operation": "part_of_policing_operation",
            "Policing operation": "policing_operation",
            "Latitude": "latitude",
            "Longitude": "longitude",
            "Gender": "gender",
            "Age range": "age_range",
            "Self-defined ethnicity": "self_defined_ethnicity",
            "Officer-defined ethnicity": "officer_defined_ethnicity",
            "Legislation": "legislation",
            "Object of search": "object_of_search",
            "Outcome": "outcome",
            "Outcome linked to object of search": "outcome_linked_to_object",
            "Removal of more than just outer clothing": "removal_of_more_clothing",
        },
    },
}


def get_connection():
    """Loo andmebaasiühendus keskkonnamuutujate põhjal.

    Vaikimisi host ja port sobivad käivitamiseks oma arvutist (vt compose.yml).
    """
    required = ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise SystemExit(f"Puuduvad keskkonnamuutujad: {', '.join(missing)}. Kontrolli .env faili.")

    return psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=os.environ.get("POSTGRES_PORT", "5433"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
        client_encoding="UTF8",
    )


def log_start(conn, source):
    """Salvesta laadimise algus eraldi transaktsioonis ja tagasta logirea ID."""
    with conn.cursor() as cur:
        cur.execute("INSERT INTO staging.etl_log (source) VALUES (%s) RETURNING id;", (source,))
        log_id = cur.fetchone()[0]
    conn.commit()
    return log_id


def log_finish(conn, log_id, status, rows_loaded=0, error_msg=None):
    """Uuenda logirida ja kinnita pooleliolev transaktsioon.

    """
    with conn.cursor() as cur:
        cur.execute(
            """UPDATE staging.etl_log
               SET finished_at = clock_timestamp(), rows_loaded = %s, status = %s, error_msg = %s
               WHERE id = %s;""",
            (rows_loaded, status, error_msg, log_id),
        )
    conn.commit()


def check_header(path, expected):
    """Kontrolli, et CSV veerud ja nende järjekord vastaksid ootusele.

    COPY seob veerud järjekorra, mitte nime järgi.
    """
    with open(path, encoding="utf-8", newline="") as f:
        header = next(csv.reader(f), [])
    if header != expected:
        raise ValueError(f"Ootamatu CSV päis failis {path}. Oodatud: {expected}, leitud: {header}")


def copy_csv(conn, path, table, columns):
    """Asenda tabeli sisu CSV ridadega ja tagasta ridade arv. Ei kinnita transaktsiooni."""
    with conn.cursor() as cur, open(path, "rb") as f:
        cur.execute(f"TRUNCATE {table} RESTART IDENTITY;")
        cur.copy_expert(
            f"COPY {table} ({', '.join(columns)}) FROM STDIN WITH (FORMAT csv, HEADER true);", f
        )
        rows = cur.rowcount
    if rows == 0:
        raise ValueError(f"Failis {path} pole ühtegi andmerida.")
    return rows


def load_source(conn, name):
    """Lae üks CSV-fail alla ja impordi see staging tabelisse."""
    source = SOURCES[name]
    log_id = log_start(conn, name)

    try:
        logger.info("%s: laen faili %s", name, source["file"])
        path = kagglehub.dataset_download(DATASET, path=source["file"])
        check_header(path, list(source["columns"]))

        logger.info("%s: kopeerin read tabelisse %s", name, source["table"])
        rows = copy_csv(conn, path, source["table"], source["columns"].values())
        # Andmed ja logi olek "success" kinnitatakse koos.
        log_finish(conn, log_id, "success", rows_loaded=rows)
        logger.info("%s: laaditud %d rida", name, rows)

    except Exception as e:
        conn.rollback()
        logger.error("%s: laadimine ebaõnnestus: %s", name, e)
        log_finish(conn, log_id, "error", error_msg=str(e))
        raise


def main():
    parser = argparse.ArgumentParser(description="Londoni politsei CSV-failide import PostgreSQL-i.")
    parser.add_argument("source", choices=[*SOURCES, "all"], help="Imporditav allikas või kõik korraga")
    args = parser.parse_args()

    names = list(SOURCES) if args.source == "all" else [args.source]

    conn = get_connection()
    try:
        for name in names:
            load_source(conn, name)
    finally:
        conn.close()

    logger.info("Valmis.")


if __name__ == "__main__":
    main()
