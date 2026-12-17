# Londoni politsei andmete import

## Lahenduse kirjeldus

Lahendus laeb Kaggle'i andmestikust [London Police Records](https://www.kaggle.com/datasets/sohier/london-police-records/data) kolm CSV-faili ja impordib need PostgreSQL-i skeemi `staging` (toorandmete kiht). Praegu on valmis import ja lähteandmete esmane analüüs. Puuduvad osad on loetletud jaotises [Teadaolevad piirangud](#teadaolevad-piirangud).

| Allikas | CSV-fail | Sihttabel | Sisu |
|---|---|---|---|
| `street` | `london-street.csv` | `staging.street_raw` | registreeritud kuriteod |
| `outcomes` | `london-outcomes.csv` | `staging.outcomes_raw` | menetlustulemused |
| `stop_search` | `london-stop-and-search.csv` | `staging.stop_search_raw` | läbiotsimised |

Iga allika import käib nii:

1. Skript lisab tabelisse `staging.etl_log` rea olekuga `running`.
2. Skript laeb CSV-faili Kaggle'ist ja kontrollib selle päist.
3. Skript asendab sihttabeli sisu faili ridadega.
4. Logirida saab oleku `success` ja ridade arvu või oleku `error` ja veateate.

Olulised failid:

- `src/ingest.py` laeb failid alla, kontrollib päist, impordib read ja logib tulemuse.
- `sql/create_tables.sql` loob skeemi `staging`, kolm andmetabelit ja logitabeli.
- `scripts/01_andmete_analüüs.ipynb` uurib lähteandmete puuduvaid väärtusi, duplikaate, vorminguid ja failidevahelisi seoseid.
- `compose.yml` kirjeldab andmebaasi teenust `analytics-db`.
- `pyproject.toml` ja `uv.lock` määravad Pythoni sõltuvused.

## Paigaldus ja käivitamine

### Eeldused

- Docker koos Docker Compose'iga
- [uv](https://docs.astral.sh/uv/) (Pythoni paketihaldur); projekt vajab Pythonit 3.12 või uuemat
- internetiühendus Kaggle'i failide allalaadimiseks
- vaba port 5433

Käivita kõik käsud hostis (oma arvutis) projekti juurkaustas.

### 1. Loo seadistusfail

```bash
cp .env.example .env
```

Täida failis `.env` kõik kolm muutujat: `POSTGRES_USER`, `POSTGRES_PASSWORD` ja `POSTGRES_DB`. Väärtused valid ise. Tee seda enne andmebaasi esimest käivitamist, sest andmebaas luuakse nende väärtustega.

### 2. Käivita andmebaas

```bash
docker compose up -d analytics-db
docker compose ps analytics-db
```

Esimesel käivitusel loob konteiner tabelid failist `sql/create_tables.sql`. Samm õnnestus, kui teenuse olek on `healthy`. Selleks võib kuluda mõnikümmend sekundit.

### 3. Impordi andmed

```bash
uv run --env-file .env python src/ingest.py all
```

Käsk paigaldab vajadusel sõltuvused ja impordib kõik kolm faili. Ühe allika importimiseks asenda `all` väärtusega `street`, `outcomes` või `stop_search`.

Samm õnnestus, kui iga allika kohta ilmub logirida `<allikas>: laaditud <arv> rida` ja viimane rida on `Valmis.`

### 4. Kontrolli tulemust

Ava konteineris PostgreSQL-i käsurida:

```bash
docker compose exec analytics-db sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB'
```

Käivita seal päring:

```sql
SELECT source, status, rows_loaded, finished_at
FROM staging.etl_log
ORDER BY id DESC
LIMIT 3;
```

Iga allika olek peab olema `success`. Andmeanalüüsi märkmikus oli ridu `street` failis 2 946 479, `outcomes` failis 1 947 050 ja `stop_search` failis 302 623. Käsurealt väljub käsk `\q`.

### Tõrkeotsing

**Sümptom.** Import lõpeb teatega `relation "staging.etl_log" does not exist`.

**Diagnostika.** Käivita 4. sammu käsureal `\dt staging.*`. Kui tabeleid pole, oli andmebaasi andmeköide loodud juba varem. Loomisskript käivitub ainult tühja andmeköite korral.

**Lahendus.** Käivita skript hostist käsitsi. Olemasolevaid tabeleid see ei muuda.

```bash
docker compose exec analytics-db sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -f /docker-entrypoint-initdb.d/create_tables.sql'
```

## Tehnilised valikud

| Valik | Põhjendus |
|---|---|
| Iga import asendab tabeli sisu ühes transaktsioonis. | Korduv import ei tekita topeltridu. Vea korral jäävad varasemad andmed alles. |
| Primaarvõti on tehniline number. | CSV ridadel pole unikaalset tunnust: `Crime ID` puudub või kordub ning läbiotsimistel seda pole. |
| Lähteandmete veergudel pole `NOT NULL` piirangut. | Ka puudulikud read jõuavad tabelisse. |
| Skript võrdleb enne importi CSV päist oodatud veergudega. | PostgreSQL-i käsk `COPY` seob veerud järjekorra, mitte nime järgi. |
| Impordi algus salvestatakse logisse eraldi transaktsioonis. | Logisse jäävad ka ebaõnnestunud katsed. |
| Märkmik loeb kõik veerud tekstina. | Vigased väärtused jäävad nähtavaks ega katkesta lugemist. |

## Teadaolevad piirangud

**Veel tegemata**

- **Andmekvaliteet.** Import kontrollib ainult päist ja seda, et failis oleks andmeridu. Üksikuid kirjeid see ei kontrolli ega puhasta.
- **Igakuine automaatne import.** Importi tuleb käivitada käsitsi. Failis `compose.yml` on ka Airflow ja dbt teenused, kuid need pole politseiandmetega veel seotud.
- **Impordi aruandlus.** Tabel `staging.etl_log` salvestab iga katse tulemuse, kuid igakuist koondaruannet pole.
- **Andmeletid.** Ülesande analüüsiküsimustele vastavaid päringuid pole.

**Impordi käitumine**

- Tabelites on duplikaadid alles. Märkmiku järgi on täielikult korduvaid ridu `street` failis 350 012, `outcomes` failis 154 644 ja `stop_search` failis 11 765.
- Iga import laeb kogu faili uuesti, mitte ainult uued kuud.
- Üks väärtus, mis ei sobi veeru andmetüübiga, katkestab kogu faili impordi.
- Valiku `all` korral peatab esimene viga ka järgmiste allikate impordi.
- Kui protsess katkestatakse poole pealt, võib logirida jääda olekusse `running`.

**Andmete ulatus**

- Märkmiku järgi katavad kuriteod ja menetlustulemused perioodi 2014-06 kuni 2017-05, läbiotsimised 2015-03 kuni 2017-04.
