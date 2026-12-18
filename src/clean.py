"""
Staging andmete puhastus hõbekihti (skeem silver).

Skript jätab välja read, mille kohustuslik väli puudub või on vigane, käsitleb kordusi,
valib andmelettide jaoks vajalikud veerud ja hoiatab puuduvate kuude eest.
Algsed read jäävad staging tabelitesse alles.

Kontrollide tulemused (probleemiga ridade arv andmekuu kaupa) jõuavad tabelisse
staging.quality_log ja käivituse tulemus tabelisse staging.etl_log (source = 'clean').

Iga käivitus asendab hõbekihi ja kontrollide tulemused ühes transaktsioonis: korduv
puhastus annab sama tulemuse ja vea korral jäävad varasemad andmed alles.

Kasutamine (projekti juurkaustas, pärast src/ingest.py käivitamist):
  uv run --env-file .env python src/clean.py
"""

import io
import logging
from datetime import date

import polars as pl

from ingest import SOURCES, get_connection, log_finish, log_start

logger = logging.getLogger(__name__)

# Rida, mille kohustuslik väli puudub või on vigane, jääb hõbekihist välja.
REQUIRED = {
    "street": ["month", "crime_type", "location"],
    "outcomes": ["crime_id", "month", "outcome_type"],
    "stop_search": ["searched_at", "outcome"],
}

QUALITY_COLUMNS = ["source", "month", "check_name", "row_count"]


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


def write_table(conn, table, df):
    """Asenda tabeli sisu. Ei kinnita transaktsiooni."""
    buffer = io.BytesIO()
    df.write_csv(buffer)
    buffer.seek(0)
    with conn.cursor() as cur:
        cur.execute(f"TRUNCATE {table} RESTART IDENTITY;")
        cur.copy_expert(f"COPY {table} ({', '.join(df.columns)}) FROM STDIN WITH (FORMAT csv, HEADER true);", buffer)


def parse_month(df):
    """Teisenda kuu YYYY-MM kuu esimeseks päevaks. Vigane väärtus muutub NULL-iks."""
    return df.with_columns((pl.col("month") + "-01").str.to_date("%Y-%m-%d", strict=False))


def month_of(name):
    """Rea andmekuu (kuu esimene päev). Läbiotsimistel võetakse kuu läbiotsimise ajast."""
    if name == "stop_search":
        return (pl.col("searched_at").str.slice(0, 7) + "-01").str.to_date("%Y-%m-%d", strict=False)
    return pl.col("month")


def record(issues, name, check, rows):
    """Lisa kontrolli tulemus impordiaruande jaoks: probleemiga ridade arv andmekuu kaupa."""
    if rows.height:
        issues.append(
            rows.group_by(month_of(name).alias("month"))
            .agg(pl.len().alias("row_count"))
            .with_columns(source=pl.lit(name), check_name=pl.lit(check))
            .select(QUALITY_COLUMNS)
        )


def reject_missing(name, df, issues):
    """Jäta välja read, mille kohustuslik väli on NULL, ja salvesta nende arv veeru kaupa."""
    for column in REQUIRED[name]:
        rejected = df.filter(pl.col(column).is_null())
        if rejected.height:
            logger.warning("%s: %d rida jäi välja, sest %s puudub või on vigane", name, rejected.height, column)
            record(issues, name, f"tagasi lükatud: {column} puudub või on vigane", rejected)
    return df.drop_nulls(REQUIRED[name])


def mark_repeats(df):
    """Lisa veerg is_possible_duplicate: kas täpselt samasugune rida on eespool juba olemas?"""
    return df.with_columns(is_possible_duplicate=pl.int_range(pl.len()).over(df.columns) > 0)


def clean_street(df, issues):
    df = reject_missing("street", parse_month(mark_repeats(df)), issues)

    # ID-ta kordused võivad olla eri juhtumid, sest allikas avaldab ligikaudse asukoha ja ainult kuu.
    without_id = df.filter(pl.col("crime_id").is_null())
    repeats = without_id.filter(pl.col("is_possible_duplicate"))
    logger.info("street: ID-ta ridu %d, neist võimalikke kordusi märgitud %d", without_id.height, repeats.height)
    record(issues, "street", "ID-ta rida kordub, märgitud võimalikuks korduseks", repeats)

    with_id = df.filter(pl.col("crime_id").is_not_null())
    is_first = pl.struct("crime_id", "crime_type").is_first_distinct()
    removed = with_id.filter(~is_first)
    logger.info("street: sama ID ja liigiga kordusi eemaldatud %d", removed.height)
    record(issues, "street", "sama ID ja liigiga kordus eemaldatud", removed)

    unique = with_id.filter(is_first).with_columns(is_possible_duplicate=False)
    return pl.concat([unique, without_id]).select(
        "crime_id", "month", "falls_within", "lsoa_name", "crime_type", "is_possible_duplicate"
    )


def clean_outcomes(df, issues):
    df = reject_missing("outcomes", parse_month(df.select("crime_id", "month", "outcome_type")), issues)
    is_first = pl.struct(pl.all()).is_first_distinct()
    removed = df.filter(~is_first)
    logger.info("outcomes: kordusi eemaldatud %d", removed.height)
    record(issues, "outcomes", "kordus eemaldatud", removed)
    return df.filter(is_first)


def clean_stop_search(df, issues):
    df = reject_missing("stop_search", mark_repeats(df), issues)

    repeats = df.filter(pl.col("is_possible_duplicate"))
    logger.info("stop_search: võimalikke kordusi märgitud %d", repeats.height)
    record(issues, "stop_search", "rida kordub, märgitud võimalikuks korduseks", repeats)

    no_object = df.filter(pl.col("object_of_search").is_null())
    logger.info("stop_search: läbiotsimise eesmärk puudub %d real", no_object.height)
    record(issues, "stop_search", "läbiotsimise eesmärk puudub", no_object)

    return df.select("searched_at", "object_of_search", "outcome", "is_possible_duplicate")


def check_months(cleaned, issues):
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
            issues.append(
                pl.DataFrame(
                    {
                        "source": [name] * len(missing),
                        "month": [date.fromisoformat(f"{month}-01") for month in missing],
                        "check_name": ["kuu andmed puuduvad, teistes failides on olemas"] * len(missing),
                        "row_count": [0] * len(missing),
                    }
                )
            )


CLEANERS = {"street": clean_street, "outcomes": clean_outcomes, "stop_search": clean_stop_search}


def run_clean(conn):
    """Puhasta kõik allikad ja kirjuta tulemus koos kontrollide tulemuste ja logireaga."""
    log_id = log_start(conn, "clean")

    try:
        cleaned, issues = {}, []
        for name, clean in CLEANERS.items():
            logger.info("%s: puhastan", name)
            cleaned[name] = clean(read_staging(conn, name), issues)
        check_months(cleaned, issues)

        for name, df in cleaned.items():
            write_table(conn, f"silver.{name}", df)
            logger.info("%s: tabelisse silver.%s kirjutatud %d rida", name, name, df.height)

        quality = pl.concat(issues, how="vertical_relaxed") if issues else pl.DataFrame(schema=QUALITY_COLUMNS)
        write_table(conn, "staging.quality_log", quality)
        logger.info("Kontrollide tulemused: tabelisse staging.quality_log kirjutatud %d rida", quality.height)

        # Hõbekiht, kontrollide tulemused ja logi olek "success" kinnitatakse koos.
        log_finish(conn, log_id, "success", rows_loaded=sum(df.height for df in cleaned.values()))

    except Exception as e:
        conn.rollback()
        logger.error("Puhastus ebaõnnestus, hõbekiht jäi muutmata: %s", e)
        log_finish(conn, log_id, "error", error_msg=str(e))
        raise


def main():
    conn = get_connection()
    try:
        run_clean(conn)
    finally:
        conn.close()

    logger.info("Valmis.")


if __name__ == "__main__":
    main()
