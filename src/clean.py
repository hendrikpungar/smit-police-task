"""
Staging andmete puhastus hõbekihti (skeem silver).

Skript jätab välja read, mille kohustuslik väli puudub või on vigane, käsitleb kordusi,
valib andmelettide jaoks vajalikud veerud ja hoiatab puuduvate kuude eest.
Algsed read jäävad staging tabelitesse alles.

Iga käivitus asendab hõbekihi sisu ühes transaktsioonis: korduv puhastus annab sama
tulemuse ja vea korral jäävad varasemad andmed alles.

Kasutamine (projekti juurkaustas, pärast src/ingest.py käivitamist):
  uv run --env-file .env python src/clean.py
"""

import io
import logging

import polars as pl

from ingest import SOURCES, get_connection

logger = logging.getLogger(__name__)

# Rida, mille kohustuslik väli puudub või on vigane, jääb hõbekihist välja.
REQUIRED = {
    "street": ["month", "crime_type", "location"],
    "outcomes": ["crime_id", "month", "outcome_type"],
    "stop_search": ["searched_at", "outcome"],
}


def read_staging(conn, name):
    """Loe allika read. Väärtused on tekst PostgreSQL-i vormingus, näiteks kuu 2014-06-01."""
    columns = ", ".join(SOURCES[name]["columns"].values())
    buffer = io.BytesIO()
    with conn.cursor() as cur:
        cur.copy_expert(
            f"COPY (SELECT {columns} FROM {SOURCES[name]['table']}) TO STDOUT WITH (FORMAT csv, HEADER true);",
            buffer,
        )
    buffer.seek(0)
    return pl.read_csv(buffer, infer_schema=False)


def write_silver(conn, name, df):
    """Asenda hõbekihi tabeli sisu. Ei kinnita transaktsiooni."""
    buffer = io.BytesIO()
    df.write_csv(buffer)
    buffer.seek(0)
    with conn.cursor() as cur:
        cur.execute(f"TRUNCATE silver.{name} RESTART IDENTITY;")
        cur.copy_expert(
            f"COPY silver.{name} ({', '.join(df.columns)}) FROM STDIN WITH (FORMAT csv, HEADER true);", buffer
        )


def parse_month(df):
    """Teisenda kuu YYYY-MM kuu esimeseks päevaks. Vigane väärtus muutub NULL-iks."""
    return df.with_columns((pl.col("month") + "-01").str.to_date("%Y-%m-%d", strict=False))


def reject_missing(name, df):
    """Jäta välja read, mille kohustuslik väli on NULL, ja logi nende arv veeru kaupa."""
    for column in REQUIRED[name]:
        count = df[column].null_count()
        if count:
            logger.warning("%s: %d rida jäi välja, sest %s puudub või on vigane", name, count, column)
    return df.drop_nulls(REQUIRED[name])


def mark_repeats(df):
    """Lisa veerg is_possible_duplicate: kas täpselt samasugune rida on eespool juba olemas?"""
    return df.with_columns(is_possible_duplicate=pl.int_range(pl.len()).over(df.columns) > 0)


def clean_street(df):
    df = reject_missing("street", parse_month(mark_repeats(df)))

    # ID-ta kordused võivad olla eri juhtumid, sest allikas avaldab ligikaudse asukoha ja ainult kuu.
    without_id = df.filter(pl.col("crime_id").is_null())
    logger.info(
        "street: ID-ta ridu %d, neist võimalikke kordusi märgitud %d",
        without_id.height,
        without_id["is_possible_duplicate"].sum(),
    )

    with_id = df.filter(pl.col("crime_id").is_not_null())
    unique = with_id.unique(subset=["crime_id", "crime_type"]).with_columns(is_possible_duplicate=False)
    logger.info("street: sama ID ja liigiga kordusi eemaldatud %d", with_id.height - unique.height)

    return pl.concat([unique, without_id]).select(
        "crime_id", "month", "falls_within", "lsoa_name", "crime_type", "is_possible_duplicate"
    )


def clean_outcomes(df):
    df = reject_missing("outcomes", parse_month(df.select("crime_id", "month", "outcome_type")))
    unique = df.unique()
    logger.info("outcomes: kordusi eemaldatud %d", df.height - unique.height)
    return unique


def clean_stop_search(df):
    df = reject_missing("stop_search", mark_repeats(df))
    logger.info("stop_search: võimalikke kordusi märgitud %d", df["is_possible_duplicate"].sum())
    logger.info("stop_search: läbiotsimise eesmärk puudub %d real", df["object_of_search"].null_count())
    return df.select("searched_at", "object_of_search", "outcome", "is_possible_duplicate")


def check_months(cleaned):
    """Hoiata puuduvate kuude eest. Puhastust see ei peata."""
    months_per_source = {}
    for name, df in cleaned.items():
        date_column = "searched_at" if name == "stop_search" else "month"
        months_per_source[name] = set(df[date_column].cast(pl.String).str.slice(0, 7).unique().to_list())

    all_months = sorted(set().union(*months_per_source.values()))
    for name, months in months_per_source.items():
        # Allikas võib alata teistest hiljem, seega loeme puuduvaks ainult hilisemad kuud.
        missing = [month for month in all_months if month > min(months) and month not in months]
        if missing:
            logger.warning("%s: puuduvad kuud, mis on teistes failides olemas: %s", name, ", ".join(missing))


CLEANERS = {"street": clean_street, "outcomes": clean_outcomes, "stop_search": clean_stop_search}


def main():
    conn = get_connection()
    try:
        cleaned = {}
        for name, clean in CLEANERS.items():
            logger.info("%s: puhastan", name)
            cleaned[name] = clean(read_staging(conn, name))
        check_months(cleaned)

        for name, df in cleaned.items():
            write_silver(conn, name, df)
            logger.info("%s: tabelisse silver.%s kirjutatud %d rida", name, name, df.height)
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error("Puhastus ebaõnnestus, hõbekiht jäi muutmata: %s", e)
        raise
    finally:
        conn.close()

    logger.info("Valmis.")


if __name__ == "__main__":
    main()
