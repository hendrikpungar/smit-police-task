"""
Londoni politsei andmete igakuine import.

Sammud:
  ingest  — lisab staging kihti kuud, mis on failis olemas, kuid andmebaasist puuduvad
  clean   — ehitab hõbekihi staging kihist uuesti üles ja salvestab kontrollide tulemused
  dbt_run — ehitab kuldkihi (andmeletid ja impordiaruanne, skeem marts) uuesti üles

Kõik sammud käivitavad samu käske, mida saab käivitada ka käsitsi (vt README).
Korduv käivitus on ohutu: ingest ei lisa juba olemas olevaid kuid uuesti,
clean ja dbt_run asendavad oma tabelite sisu.
"""

from datetime import timedelta

import pendulum

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag

# compose.yml seob projekti kaustad src ja dbt_project siia
SRC_DIR = "/opt/airflow/src"
DBT_DIR = "/opt/airflow/dbt_project"


@dag(
    dag_id="london_police_import",
    schedule="@monthly",
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    # Kaks samaaegset käivitust võiksid lisada sama uue kuu kaks korda.
    max_active_runs=1,
    # Ajutise tõrke (nt võrk või andmebaas) korral proovitakse sammu uuesti.
    default_args={"retries": 2, "retry_delay": timedelta(minutes=1)},
    tags=["london_police"],
)
def london_police_import():
    ingest = BashOperator(task_id="ingest", bash_command=f"python {SRC_DIR}/ingest.py all")
    clean = BashOperator(task_id="clean", bash_command=f"python {SRC_DIR}/clean.py")
    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=f"dbt run --project-dir {DBT_DIR} --profiles-dir {DBT_DIR}",
    )

    ingest >> clean >> dbt_run


london_police_import()
