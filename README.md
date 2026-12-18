# Londoni politsei andmete import

## Lahenduse kirjeldus

Lahendus laeb Kaggle'i andmestikust [London Police Records](https://www.kaggle.com/datasets/sohier/london-police-records/data) kolm CSV-faili, impordib need PostgreSQL-i, puhastab need ja ehitab neist andmeletid. Töövoogu juhib Airflow. Lahendus kasutab medaljonarhitektuur, mis on andmete organiseerimise muster kolme kihiga: bronze (toorandmed, "as-is"), silver (puhastatud, normaliseeritud), gold (ärikasutuseks valmis mudelid, aggregatsioonid).  

Andmed liiguvad läbi kolme kihi:

| Kiht | Skeem | Kes täidab | Sisu |
|---|---|---|---|
| toorandmed | `staging` | `src/ingest.py` | CSV read muutmata kujul, impordilogi ja kontrollide tulemused |
| hõbekiht | `silver` | `src/clean.py`| puhastatud read, ainult andmelettide jaoks vajalikud veerud |
| kuldkiht | `marts`, `intermediate` | dbt (SQL-teisenduste tööriist) | andmeletid ja impordiaruanne |

| Allikas | CSV-fail | Sihttabel | Sisu |
|---|---|---|---|
| `street` | `london-street.csv` | `staging.street_raw` | registreeritud kuriteod |
| `outcomes` | `london-outcomes.csv` | `staging.outcomes_raw` | menetlustulemused |
| `stop_search` | `london-stop-and-search.csv` | `staging.stop_search_raw` | läbiotsimised |

Iga allika import käib nii:

1. Skript lisab tabelisse `staging.etl_log` rea olekuga `running`.
2. Skript laeb CSV-faili Kaggle'ist ja kontrollib selle päist.
3. Skript leiab kuud, mis on failis olemas, kuid sihttabelis puuduvad, ja lisab ainult nende kuude read. Kui uusi kuid pole, ei lisata midagi.
4. Logirida saab oleku `success` ja lisatud ridade arvu või oleku `error` ja veateate.

Kuu loetakse `street` ja `outcomes` failis veerust `Month`, `stop_search` failis läbiotsimise ajast (`Date`, UTC). Iga allikas laaditakse ühes transaktsioonis.

Pärast importi ehitab `src/clean.py` hõbekihi kõigi `staging` ridade põhjal iga kord tervikuna uuesti. Samas transaktsioonis kirjutab see kontrollide tulemused tabelisse `staging.quality_log` ja oma käivituse tulemuse tabelisse `staging.etl_log` (`source = 'clean'`).

Seejärel ehitab dbt hõbekihist andmeletid ja impordiaruande.

Airflow töövoog `london_police_import` käivitab sammud järjest: `ingest` (`src/ingest.py all`), `clean` (`src/clean.py`) ja `dbt_run` (`dbt run`). Töövoog on ajastatud kord kuus (`@monthly`), kuid selle saab käivitada ka Airflow veebiliidesest.

Olulised failid:

- `src/ingest.py` laeb failid alla, kontrollib päist, lisab uued kuud ja logib tulemuse.
- `src/clean.py` kontrollib ja puhastab `staging` andmed, kirjutab need skeemi `silver` ja salvestab kontrollide tulemused.
- `dags/london_police_import.py` kirjeldab Airflow töövoogu.
- `sql/create_tables.sql` loob skeemid `staging` ja `silver`, nende tabelid ning logi- ja kontrollitabeli.
- `dbt_project/models/` sisaldab andmelettide ja impordiaruande SQL-päringuid.
- `compose.yml` kirjeldab analüütika andmebaasi `analytics-db`, Airflow teenuseid ja nende metaandmebaasi `airflow-db` ning dbt teenust.
- `pyproject.toml` ja `uv.lock` määravad käivitatavate skriptide Pythoni sõltuvused.
- `scripts/01_andmete_analüüs.ipynb` sisaldab lähteandmete analüüsi.

### Andmekvaliteet

Andmekvaliteeti kontrollivad kaks skripti:

- `src/ingest.py` kontrollib faili. Vigane fail jääb laadimata.
- `src/clean.py` kontrollib kirjeid pärast laadimist, teel `staging` kihist hõbekihti.

Käsitluse põhimõtted:

- `staging` tabelid hoiavad toorandmeid muutmata kujul, kuid veergudel on andmetüübid.
- Kirje jääb hõbekihist välja ainult siis, kui kohustuslik väli puudub või on vigane. Muud probleemid saavad märke või jäävad nähtavaks.
- Hõbekihti jõuavad ainult veerud, mida vajavad andmeletid.
- Iga kirje tasandi kontrolli tulemus salvestatakse tabelisse `staging.quality_log`.

#### Faili tasand

| Probleem | Käsitlus | Põhjendus |
|---|---|---|
| Päise veerud või nende järjekord ei vasta oodatule. | Import katkeb. | PostgreSQL-i käsk `COPY` seob veerud järjekorra järgi. Vale järjekord paneks väärtused valedesse veergudesse. |
| Failis pole ühtegi andmerida. | Import katkeb. | Tühi fail jõuab logisse veana (`error`), mitte õnnestunud impordina. |
| Real on vale arv veerge või väärtus ei sobi veeru tüübiga. | Import katkeb. | Vigane fail ei jõua tabelisse poolikult. Fail laaditakse esmalt ajutisse tabelisse `file_rows`, millel on sihttabeliga samad andmetüübid. Veateade nimetab rea ja veeru, näiteks `COPY file_rows, line 3, column longitude: "abc"`. Andmetehnik parandab vea ja käivitab impordi uuesti. |
| Allikast puudub kuu, mis on teistes failides olemas. | Hoiatus logis ja `staging.quality_log`-is, puhastus jätkub. | `stop_search` failis puudub 2017-05. Peatamine takistaks iga puhastust, kuigi ülejäänud andmed on korras. |

Kui import katkeb, jäävad tabelisse varasemad andmed ning `staging.etl_log` saab oleku `error` ja veateate.

#### Kirje tasand

| Allikas | Probleem | Ridu | Käsitlus | Põhjendus |
|---|---|---|---|---|
| kõik | Kohustuslik väli puudub või kuu pole kujul `YYYY-MM`. Kohustuslikud väljad: `street` puhul kuu, kuriteoliik ja asukoht (`location`); `outcomes` puhul `Crime ID`, kuu ja menetlustulemus; `stop_search` puhul aeg ja tulemus. | 0 | Rida jääb hõbekihist välja. | Ilma nende väljadeta ei saa rida analüüsis kasutada. Praegustes andmetes selliseid ridu pole, kuid uutes kuudes võib neid olla. |
| `street` | `Crime ID`-ga rida kordub täpselt. | 27 951 | Kordus eemaldatakse. | Sama ID-ga kuritegu on registreeritud üks kord. |
| `street` | Sama ID ja kuriteoliigiga read erinevad ainult viimase menetlusoleku poolest. | 49 507 | Alles jääb üks rida. | Olek pole hõbekihis. Menetlustulemused tulevad failist `outcomes`. |
| `street` | Samal `Crime ID`-l on mitu kuriteoliiki. | 18 588 ID-d | Iga liik jääb alles. Võti on `crime_id` + `crime_type`. | Pole teada, milline liik on õige. Ühe valimine muudaks liikide kaupa loendamist. |
| `street` | `Crime ID` puudub. Kõik sellised read on liigiga `Anti-social behaviour`. | 708 264 | Read jäävad alles. | Need on registreeritud juhtumid ja kuuluvad kuude, piirkondade ja liikide kaupa loendamisse. |
| `street` | ID-ta rida kordub täpselt. | 322 061 | Rida jääb alles märkega `is_possible_duplicate`. | Allikas avaldab ainult kuu ja ligikaudse asukoha, seega võivad eri juhtumid välja näha ühesugused. |
| `street` | Piirkond (`lsoa_name`) puudub. | 34 678 | Väärtus jääb tühjaks. Andmeletis on linnaosa `Teadmata`. | Kuritegu on registreeritud ka siis, kui asukoht pole teada. |
| `outcomes` | Rida kordub täpselt. | 154 644 | Kordus eemaldatakse. | Sama kuriteo sama tulemus samas kuus on üks sündmus. |
| `outcomes` | Kuritegu puudub failist `street`. | 24 032 ID-d | Read jäävad alles. | Kohustuslikud väljad on olemas, seega rida tagasi ei lükata. |
| `outcomes` | Esimene menetlustulemus on varasem kui kuriteo kuu. | 832 ID-d | Read jäävad alles. Andmelett `time_to_first_outcome` jätab need keskmisest välja. | Negatiivne aeg registreerimisest tulemuseni on andmeviga ja moonutaks keskmist. |
| `stop_search` | Rida kordub täpselt. | 11 765 | Rida jääb alles märkega `is_possible_duplicate`. | Läbiotsimistel pole tunnust. Kaks eri läbiotsimist võivad välja näha ühesugused. |
| `stop_search` | Läbiotsimise eesmärk puudub. | 86 467 | Rida jääb alles, väärtus jääb tühjaks. Andmeletis on eesmärk `Teadmata`. | Rida on muus osas korras. Tagasilükkamine vähendaks läbiotsimisi 29%. |
| kõik | Koordinaadid puuduvad (`street` 34 678, `outcomes` 31 940, `stop_search` 192 008 rida) või asuvad Londonist kaugel. | – | Koordinaadid hõbekihti ei jõua. | Andmeletid ei vaja koordinaate. Piirkonna annab veerg `lsoa_name`. |

Puhastuse ajal näitab `src/clean.py` olulisemate kontrollide tulemusi logis.

#### Tabelite sidumine

Menetlustulemused seotakse kuritegudega veeru `crime_id` järgi. Välisvõtit pole kahel põhjusel. Esiteks pole `crime_id` tabelis `silver.street` unikaalne, sest ühel ID-l võib olla mitu kuriteoliiki. Teiseks puudub osa menetlustulemuste ID-dest kuritegude failis.

Ühendamisel koondatakse kuriteod enne üheks reaks ID kohta (dbt mudel `intermediate.int_crimes_with_id`). Muidu korduksid mitme liigiga kuritegude tulemused. Kuu ja piirkond ei erine ühegi ID piires.

### Impordiaruanne

Vaade `marts.import_report` annab igakuise ülevaate impordi tulemustest. Iga rida on üks näitaja ühe kuu ja allika kohta.

| Veerg | Sisu |
|---|---|
| `month` | kuu kujul `YYYY-MM` |
| `source` | `street`, `outcomes`, `stop_search` või `clean` |
| `category` | `maht`, `kvaliteet` või `viga` |
| `metric` | näitaja nimi: mahu puhul kiht, kvaliteedi puhul kontroll, vea puhul veateade |
| `value` | ridade arv; vea puhul vigade arv |

| Kategooria | Andmed | Kuu tähendus |
|---|---|---|
| `maht` | imporditud ridu (`staging` tabelid) ja puhastatud ridu (`silver` tabelid) | andmekuu |
| `kvaliteet` | probleemiga ridade arv kontrolli kaupa (`staging.quality_log`) | andmekuu; tühi, kui rea kuu puudub või on vigane |
| `viga` | ebaõnnestunud impordi- ja puhastuskatsed (`staging.etl_log`, olek `error`) | käivituse kuu, sest vea hetkel pole andmekuu teada |

Aruanne on vaade, mitte tabel. Seega näitab see alati andmebaasi praegust seisu, ka siis, kui töövoog katkes enne dbt sammu. Päringu näide on 8. sammus.

### Andmeletid

dbt loob skeemi `marts` iga analüüsiküsimuse jaoks ühe tabeli. Need tuginevad hõbekihile.

| Küsimus | Tabel | Arvutus |
|---|---|---|
| Kui palju kuritegusid registreeritakse kuude, piirkondade ja kuriteoliikide lõikes? | `marts.crimes_monthly` | Ridade arv kuu, linnaosa ja kuriteoliigi kaupa. Linnaosa on LSOA nimi ilma viimase osata. Puuduv LSOA nimi annab linnaosa `Teadmata`. |
| Kuidas on registreeritud kuritegude arv muutunud võrreldes eelmise aasta sama kuuga? | `marts.crimes_yoy` | Kogu andmestiku kuu summa ja selle muutus eelmise aasta sama kuuga võrreldes. Esimese aasta kuudel võrdlust pole. |
| Kui suur osa identifikaatoriga kuritegudest on viinud süüdistuse esitamiseni? | `marts.charge_rate` | Osa kuritegude failis olevatest ID-dest, millel on menetlustulemus `Suspect charged` või `Suspect charged as part of another case`. |
| Kui palju aega kulub keskmiselt kuriteo registreerimisest esimese menetlustulemuseni? | `marts.time_to_first_outcome` | Keskmine kuude arv kuriteo kuust esimese menetlustulemuse kuuni. Negatiivse vahega kuriteod jäävad välja, nende arv on veerus `crimes_excluded`. |
| Kui suur osa läbiotsimistest lõpeb vahistamisega, lähtudes läbiotsimise eesmärgist? | `marts.stop_search_arrests` | Tulemuse `Suspect arrested` osakaal läbiotsimise eesmärgi kaupa. Puuduv eesmärk on rühm `Teadmata`. |

`marts.crimes_monthly` ja `marts.stop_search_arrests` loendavad kõik hõbekihi read, ka võimalikud kordused (`is_possible_duplicate`). Põhjendus on jaotises [Kirje tasand](#kirje-tasand).

## Paigaldus ja käivitamine

### Eeldused

- Docker
- [uv](https://docs.astral.sh/uv/); projekt vajab Pythonit 3.12 või uuemat
- internetiühendus Kaggle failide allalaadimiseks
- vaba port 5433; Airflow jaoks ka pordid 8080 ja 18080

Käivita kõik käsud hostis projekti juurkaustas. Airflow sammud tehakse veebiliideses.

Lahenduse saab käivitada kahel viisil: käsitsi sammudega 2–8 või Airflow kaudu sammudega 2 ja 9.

### 1. Loo seadistusfail

```bash
cp .env.example .env
```

Täida failis `.env` viis kohustuslikku muutujat. Väärtused valid ise.

- `POSTGRES_USER`, `POSTGRES_PASSWORD` ja `POSTGRES_DB`: analüütika andmebaasi kasutaja, parool ja andmebaas.
- `AIRFLOW_USER` ja `AIRFLOW_PASSWORD`: Airflow veebiliidese kasutaja ja Airflow metaandmebaasi kasutaja. Kui need puuduvad, annab `docker compose` vea teatega `Lisa .env faili AIRFLOW_USER`.

Tee seda enne andmebaaside esimest käivitamist, sest andmebaasid luuakse nende väärtustega.

`AIRFLOW_UID` ja `AIRFLOW_DB` võid jätta tühjaks. Siis kasutab `compose.yml` väärtusi `50000` ja `airflow`.

### 2. Käivita andmebaas

```bash
docker compose up -d analytics-db
docker compose ps analytics-db
```

Esimesel käivitusel loob konteiner tabelid failist `sql/create_tables.sql`. Samm õnnestus, kui teenuse olek on `healthy`. Selleks võib kuluda mõnikümmend sekundit.

Esimesel käivitusel kontrolli ka konteineri logi:

```bash
docker logs london-police-analytics-db
```

Andmebaas on valmis, kui pärast rida `PostgreSQL init process complete` on rida `database system is ready to accept connections`.

### 3. Paigalda Pythoni sõltuvused

Kontrolli esmalt, et uv on paigaldatud: `uv --version` väljastab versiooninumbri.

```bash
uv sync
```

Käsk loob projekti kausta virtuaalkeskkonna `.venv` ja paigaldab sinna failis `uv.lock` kirjas olevad paketid. Kui sobivat Pythoni versiooni pole, laadib uv selle alla. Seda keskkonda kasutavad sammude 4 ja 5 skriptid ning märkmik `scripts/01_andmete_analüüs.ipynb`.

Samm õnnestus, kui väljundis on rida `Resolved <arv> packages` ja käsk lõpeb veateateta. Esimesel käivitusel on ka rida `Installed <arv> packages`.

### 4. Impordi andmed

```bash
uv run --env-file .env python src/ingest.py all
```

Käsk impordib kõik kolm faili. Ühe allika importimiseks asenda `all` väärtusega `street`, `outcomes` või `stop_search`.

Samm õnnestus, kui iga allika kohta ilmub logirida `<allikas>: laaditud <arv> rida` ja viimane rida on `Valmis.` Enne seda nimetab rida `<allikas>: uued kuud …` lisatud kuud.

Käsku võib korrata. Kui uusi kuid pole, on logis `<allikas>: uusi kuid pole` ja `<allikas>: laaditud 0 rida`.

### 5. Puhasta andmed

Eeldus: 4. samm on õnnestunud.

```bash
uv run --env-file .env python src/clean.py
```

Käsk puhastab kõik kolm allikat ning asendab hõbekihi tabelite ja tabeli `staging.quality_log` sisu ühes transaktsioonis. Samm õnnestus, kui logis on read `street: tabelisse silver.street kirjutatud 2869021 rida`, `outcomes: … 1792406 rida`, `stop_search: … 302623 rida`, `Kontrollide tulemused: tabelisse staging.quality_log kirjutatud 144 rida` ja viimane rida on `Valmis.` Hoiatus `stop_search: puuduvad kuud … 2017-05` on oodatud.

### 6. Ehita andmeletid

Eeldus: 5. samm on õnnestunud.

```bash
docker compose build dbt
docker compose run --rm dbt -c "dbt run --profiles-dir ."
```

Käsk käivitab dbt eraldi konteineris. dbt loob skeemidesse `intermediate` ja `marts` vaated ja tabelid. Samm õnnestus, kui väljundi lõpus on `Completed successfully` ja `PASS=7 WARN=0 ERROR=0 SKIP=0 NO-OP=0 TOTAL=7`.

### 7. Kontrolli impordi tulemust

Ava konteineris PostgreSQL-i käsurida:

```bash
docker compose exec analytics-db sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB'
```

Käivita seal päring:

```sql
SELECT source, status, rows_loaded, finished_at
FROM staging.etl_log
ORDER BY id DESC
LIMIT 4;
```

Iga rea olek peab olema `success`. Esimesel impordil tühja andmebaasi on `rows_loaded` väärtus `street` puhul 2 946 479, `outcomes` puhul 1 947 050 ja `stop_search` puhul 302 623. Korduval impordil on see 0. Rida `clean` näitab hõbekihi ridade koguarvu 4 964 050. Käsurealt väljub käsk `\q`.

### 8. Vaata aruannet ja andmelette

Eeldus: 6. samm on õnnestunud. Käivita päringud 7. sammu käsureal.

Ühe kuu impordiaruanne:

```sql
SELECT source, category, metric, value
FROM marts.import_report
WHERE month = '2017-05'
ORDER BY source, category, metric;
```

Tulemuses on iga allika kohta mahu read. Real `stop_search | kvaliteet | kuu andmed puuduvad, teistes failides on olemas` on näha, et läbiotsimiste failist puudub 2017-05.

Andmeletid:

```sql
SELECT * FROM marts.crimes_monthly ORDER BY month, borough, crime_type LIMIT 10;
SELECT * FROM marts.crimes_yoy ORDER BY month;
SELECT * FROM marts.charge_rate;
SELECT * FROM marts.time_to_first_outcome;
SELECT * FROM marts.stop_search_arrests ORDER BY searches DESC;
```

### 9. Käivita kogu töövoog Airflow's

Airflow käivitab samad käsud (`src/ingest.py all`, `src/clean.py` ja `dbt run`) oma konteineris. Sammusid 3–6 pole selleks vaja teha.

Eeldus: 1. samm on tehtud.

Käivita hostis kõik teenused ja kontrolli nende olekut:

```bash
docker compose up -d
docker compose ps
```

Samm õnnestus, kui `airflow-apiserver`, `airflow-scheduler` ja `airflow-dag-processor` olek on `healthy`. Esimesel käivitusel paigaldavad Airflow konteinerid Pythoni paketid (dbt, kagglehub, polars), seega võib see võtta mõne minuti.

Seejärel tee veebiliideses järgmist:

1. Ava http://localhost:8080 ja logi sisse failis `.env` olevate `AIRFLOW_USER` ja `AIRFLOW_PASSWORD` väärtustega.
2. Leia DAG `london_police_import` ja lülita see sisse. Uued DAG-id on vaikimisi pausil (`compose.yml`: `AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION`). Sisselülitamisel käivitub kohe üks ajastatud käivitus, sest Airflow käivitab viimase ajastusvahemiku ka siis, kui `catchup=False`.
3. Uue käivituse alustamiseks vajuta **Trigger**. Kui eelmine käivitus veel käib, ootab uus järjekorras.
4. Ava **Grid** vaade, vali samm ja ava **Logs**.

Samm õnnestus, kui `ingest`, `clean` ja `dbt_run` on rohelised (`success`). Sammu `ingest` logis on iga allika kohta `uued kuud …` või `uusi kuid pole`. Tulemust kontrolli sammudega 7 ja 8.

### Tõrkeotsing

#### Import katkeb kohe pärast andmebaasi esimest käivitust

**Sümptom.** Import lõpeb teatega `server closed the connection unexpectedly`.

**Diagnostikasammud.** Vaata konteineri logi: `docker logs london-police-analytics-db`. Esimesel käivitusel jooksevad loomisskriptid ajutises serveris, mis ei kuula TCP-porti.

**Lahendus.** Oota, kuni logis on pärast rida `PostgreSQL init process complete` rida `database system is ready to accept connections`. Seejärel käivita import uuesti.

#### Tabelid puuduvad

**Sümptom.** Import, puhastus või dbt lõpeb teatega `relation "staging.etl_log" does not exist`, `relation "silver.street" does not exist` või `relation "staging.quality_log" does not exist`.

**Diagnostikasammud.** Käivita 7. sammu käsureal `\dt staging.*` ja `\dt silver.*`. Kui tabeleid pole, oli andmebaasi andmeköide loodud juba varem. Loomisskript käivitub ainult tühja andmeköite korral.

**Lahendus.** Käivita skript hostist käsitsi. Olemasolevaid tabeleid see ei muuda, puuduvad tabelid luuakse.

```bash
docker compose exec analytics-db sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -f /docker-entrypoint-initdb.d/create_tables.sql'
```

#### Faili `sql/create_tables.sql` muudatus ei jõua andmebaasi

**Sümptom.** Tabeli veerud või tüübid ei vasta failile `sql/create_tables.sql`.

**Diagnostikasammud.** Loomisskript käivitub ainult tühja andmeköite korral ja `CREATE TABLE IF NOT EXISTS` ei muuda olemasolevat tabelit. Võrdle 7. sammu käsureal tabelite veerge failiga:

```sql
SELECT table_schema, table_name, column_name, data_type
FROM information_schema.columns
WHERE table_schema IN ('staging', 'silver')
ORDER BY table_schema, table_name, ordinal_position;
```

**Lahendus.** Loo analüütika andmebaas uuesti. NB! See kustutab kõik analüütika andmed. Pärast seda tee uuesti sammud 2 ja 4–6 või 9.

```bash
docker compose rm -sf analytics-db
docker volume rm smit-police-task_analytics-db-volume
docker compose up -d analytics-db
```

#### dbt annab vea `The 'postgres' adapter is not yet supported`

**Sümptom.** Airflow samm `dbt_run` või 6. samm lõpeb selle teatega.

**Diagnostikasammud.** Kontrolli dbt versiooni: `docker exec london-police-airflow-scheduler dbt --version`. Kui versioon on 2.x, on paigaldunud dbt-core 2.0 eelversioon, mis Postgresi ei toeta.

**Lahendus.** `compose.yml` ja `Dockerfile.dbt` kinnitavad versiooni `dbt-core==1.10.23`. Kui muutsid failis `.env` muutujat `_PIP_ADDITIONAL_REQUIREMENTS`, lisa sinna sama kinnitus. Seejärel loo konteinerid uuesti: `docker compose up -d` (Airflow) või `docker compose build dbt` (dbt teenus).

#### Airflow ei lase sisse logida

**Sümptom.** Pärast `AIRFLOW_USER` või `AIRFLOW_PASSWORD` muutmist failis `.env` ei saa Airflow veebiliidesesse sisse logida.

**Diagnostikasammud.** Airflow loob veebiliidese kasutaja ainult siis, kui seda veel pole. Faili `.env` muutmine olemasolevat kasutajat ei muuda.

**Lahendus.** Kustuta vana kasutaja ja käivita Airflow seadistus uuesti. Asenda `<vana kasutaja>` varasema kasutajanimega.

```bash
docker exec london-police-airflow-scheduler airflow users delete -u <vana kasutaja>
docker compose run --rm airflow-init
```

## Tehnilised valikud

| Valik | Põhjendus |
|---|---|
| Kolm kihti: `staging`, `silver`, `marts`. Python laeb ja puhastab, dbt ehitab kuldkihi, Airflow koordineerib. | Ülesanne nõuab importi ja andmekvaliteedi käsitlust Pythonis. Andmeletid on SQL-päringud ja dbt hoiab need eraldi failides koos sõltuvustega. |
| Import lisab ainult kuud, mis on failis olemas, kuid `staging` tabelis puuduvad. | Ülesanne nõuab uute andmete importimist. Korduv import ei tekita topeltridu. |
| Iga allikas laaditakse ühes transaktsioonis. | Vea korral jäävad varasemad andmed alles. |
| Primaarvõti on tehniline number. | CSV ridadel pole unikaalset tunnust: `Crime ID` puudub või kordub ning läbiotsimistel seda pole. |
| Lähteandmete veergudel pole `NOT NULL` piirangut. | Ka puudulikud read jõuavad tabelisse. |
| `staging` veergudel on andmetüübid ja fail laaditakse otse käsuga `COPY`. | Vigane fail ei jõua tabelisse poolikult. Kirjeid kontrollib Python pärast laadimist (`src/clean.py`). |
| Puhastus asendab hõbekihi ja kontrollide tulemused ühes transaktsioonis. | Korduv puhastus annab sama tulemuse. Vea korral jääb alles eelmine seis ja järgmine käivitus ehitab hõbekihi tervikuna uuesti. |
| Skript võrdleb enne importi CSV päist oodatud veergudega. | PostgreSQL-i käsk `COPY` seob veerud järjekorra, mitte nime järgi. |
| Impordi algus salvestatakse logisse eraldi transaktsioonis. | Logisse jäävad ka ebaõnnestunud katsed. |
| Impordiaruanne on andmekuu kaupa. Vead on käivituse kuu kaupa. | Igakuine import toob uue andmekuu, seega näitab aruanne selle kuu mahtu ja kvaliteeti. Vea hetkel andmekuud veel ei teata. |
| Andmelettide tabelid luuakse igal `dbt run` käivitusel uuesti. | Andmemaht on väike (alla 5 miljoni rea) ja täielik ümberehitus annab alati hõbekihiga kooskõlas tulemuse. |
| Piirkond on linnaosa, mitte `falls_within`. | `falls_within` väärtusi on kaks (Metropolitan Police Service ja City of London Police), seega piirkondade kaupa jaotus jääks sisutuks. |
| Töövoogu juhib Airflow. Selle sammud käivitavad samu käske, mida saab käivitada ka käsitsi. | Airflow veebiliideses on näha käivituste ajalugu. Töövoog on Pythoni kood. |
| Töövoog lubab korraga ühe käivituse (`max_active_runs=1`). | Kaks samaaegset käivitust võiksid lisada sama uue kuu kaks korda. |
| Ebaõnnestunud sammu proovitakse uuesti kaks korda minutilise vahega (`retries=2`). | Ajutine tõrge, näiteks võrgu- või andmebaasiviga, ei katkesta töövoogu kohe. |
| `dbt-core` versioon on kinnitatud (`1.10.23`). | Kinnitamata paigaldub dbt-core 2.0 eelversioon, mis Postgresi ei toeta. |

## Teadaolevad piirangud

**Impordi käitumine**

- Import võrdleb ainult kuid. Kui kuu on `staging` tabelis juba olemas, ei lisata selle kuu uusi ega muudetud ridu.
- Rida, millel on vale arv veerge või väärtus, mis ei sobi veeru tüübiga, katkestab kogu faili impordi.
- Puhastus loeb iga allika tervikuna mällu.
- Valiku `all` korral peatab esimene viga ka järgmiste allikate impordi.
- Kui protsess katkestatakse poole pealt, võib logirida jääda olekusse `running`.
- Airflow hoiab Kaggle'i failide vahemälu konteineri sees. Konteineri uuesti loomisel laaditakse umbes 1,2 GB uuesti alla ja esimene käivitus kestab umbes minuti kauem.
- Allikas on Kaggle'i staatiline andmestik. „Uued andmed“ tähendab kuud, mis on failis olemas, kuid andmebaasis veel puuduvad.

**Aruandlus**

- `staging.quality_log` näitab viimase puhastuse tulemusi. Varasemate puhastuste tulemusi ei säilitata.
- dbt sammu vead on näha Airflow logis, kuid mitte tabelis `staging.etl_log` ega impordiaruandes.

**Andmeletid**

- Allikas annab ainult kuu, seega on aeg registreerimisest esimese tulemuseni kuu täpsusega.
- Andmestiku viimaste kuude kuritegudel pole veel kõiki menetlustulemusi. See vähendab süüdistuste osakaalu ja pikemaid menetlusaegu.
- `marts.charge_rate` loeb süüdistuseks ainult tulemused `Suspect charged` ja `Suspect charged as part of another case`. Kohtutulemused (näiteks `Offender sent to prison`) ilma süüdistuse reata ei lähe arvesse.

**Andmete ulatus**

- Lähteandmete analüüsi järgi katavad kuriteod ja menetlustulemused perioodi 2014-06 kuni 2017-05, läbiotsimised 2015-03 kuni 2017-04.

## AI kasutamine

Lahenduse loomisel kasutasin AI-assistenti Claude Code (VS Code laiendus) ja Claude Desktop versiooni.

- **Mudel.** Claude Opus 5.5.
- **Tööjaotus.** Failis `AGENTS.md` on reeglid: disaini- ja arhitektuuriotsused teen mina, AI kirjutab koodi ja vaidleb vastu, kui valik on küsitav. AI esitas lahtised küsimused (näiteks kuidas käsitleda kordusi või mida lugeda piirkonnaks) koos ettepanekuga ja otsuse tegin mina.
- **Seadistus.** `AGENTS.md` määrab ka keele, stiili ja koodi kvaliteedi ootused (idempotentsus, logimine, saladuste haldus). Claude Code'i mälu hoidis vestluste vahel kinnitatud disainiotsuseid.
- **Alamagent.** `.claude/agents/dokumenteerija.md` kirjeldab dokumenteerija agenti, mis hoiab README koodiga kooskõlas.

## Muu oluline teave

- Arhitektuuri jaoks kasutasin inspiratsiooniks [andmeinseneeria](https://github.com/hendrikpungar/ut-andmeinseneeria-2026) repot ning enda varasemaid kursutööde faile. Näiteks `compose.yml` oli peaeegu 1:1 kopeeritav.

