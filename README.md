# Londoni politsei andmete import

## Lahenduse kirjeldus

Lahendus laeb Kaggle'i andmestikust [London Police Records](https://www.kaggle.com/datasets/sohier/london-police-records/data) kolm CSV-faili ja impordib need PostgreSQL-i skeemi `staging` (toorandmete kiht). Praegu on valmis import ja andmete puhastus hõbekihti (skeem `silver`). Lähteandmetes leitud probleemid ja nende käsitlus on kirjas jaotises [Andmekvaliteet](#andmekvaliteet). Puuduvad osad on loetletud jaotises [Teadaolevad piirangud](#teadaolevad-piirangud).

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
- `src/clean.py` kontrollib ja puhastab `staging` andmed ning kirjutab need skeemi `silver`.
- `sql/create_tables.sql` loob skeemid `staging` ja `silver`, nende tabelid ja logitabeli.
- `compose.yml` kirjeldab andmebaasi teenust `analytics-db`.
- `pyproject.toml` ja `uv.lock` määravad Pythoni sõltuvused.

### Andmekvaliteet

Andmekvaliteeti kontrollivad kaks skripti:

- `src/ingest.py` kontrollib faili. Vigane fail jääb laadimata.
- `src/clean.py` kontrollib kirjeid pärast laadimist, teel `staging` kihist hõbekihti.

Käsitluse põhimõtted:

- `staging` tabelid hoiavad toorandmeid muutmata kujul, kuid veergudel on andmetüübid.
- Kirje jääb hõbekihist välja ainult siis, kui kohustuslik väli puudub või on vigane. Muud probleemid saavad märke või jäävad nähtavaks.
- Hõbekihti jõuavad ainult veerud, mida vajavad andmeletid (ülesanne 5).

#### Faili tasand

| Probleem | Käsitlus | Põhjendus |
|---|---|---|
| Päise veerud või nende järjekord ei vasta oodatule. | Import katkeb. | PostgreSQL-i käsk `COPY` seob veerud järjekorra järgi. Vale järjekord paneks väärtused valedesse veergudesse. |
| Failis pole ühtegi andmerida. | Import katkeb. | Tühi fail kustutaks tabelist varasemad andmed. |
| Real on vale arv veerge või väärtus ei sobi veeru tüübiga, näiteks koordinaat pole arv. | Import katkeb (PostgreSQL `COPY`). | Vigane fail ei jõua tabelisse poolikult. Veateade nimetab rea ja veeru, näiteks `COPY street_raw, line 3, column longitude: "abc"`. Andmetehnik parandab vea ja käivitab impordi uuesti. |
| Allikast puudub kuu, mis on teistes failides olemas. | Hoiatus logis, puhastus jätkub. | `stop_search` failis puudub 2017-05. Peatamine takistaks iga puhastust, kuigi ülejäänud andmed on korras. |

Kui import katkeb, jäävad tabelisse varasemad andmed ning `staging.etl_log` saab oleku `error` ja veateate.

#### Kirje tasand

Arvud on mõõdetud Kaggle'i andmestiku versiooni 1 põhjal.

| Allikas | Probleem | Ridu | Käsitlus | Põhjendus |
|---|---|---|---|---|
| kõik | Kohustuslik väli puudub või kuu pole kujul `YYYY-MM`. Kohustuslikud väljad: `street` puhul kuu, kuriteoliik ja asukoht (`location`); `outcomes` puhul `Crime ID`, kuu ja menetlustulemus; `stop_search` puhul aeg ja tulemus. | 0 | Rida jääb hõbekihist välja. | Ilma nende väljadeta ei saa rida analüüsis kasutada. Praegustes andmetes selliseid ridu pole, kuid uutes kuudes võib neid olla. |
| `street` | `Crime ID`-ga rida kordub täpselt. | 27 951 | Kordus eemaldatakse. | Sama ID-ga kuritegu on registreeritud üks kord. |
| `street` | Sama ID ja kuriteoliigiga read erinevad ainult viimase menetlusoleku poolest. | 49 507 | Alles jääb üks rida. | Olek pole hõbekihis. Menetlustulemused tulevad failist `outcomes`. |
| `street` | Samal `Crime ID`-l on mitu kuriteoliiki. | 18 588 ID-d | Iga liik jääb alles. Võti on `crime_id` + `crime_type`. | Pole teada, milline liik on õige. Ühe valimine muudaks liikide kaupa loendamist. |
| `street` | `Crime ID` puudub. Kõik sellised read on liigiga `Anti-social behaviour`. | 708 264 | Read jäävad alles. | Need on registreeritud juhtumid ja kuuluvad kuude, piirkondade ja liikide kaupa loendamisse. |
| `street` | ID-ta rida kordub täpselt. | 322 061 | Rida jääb alles märkega `is_possible_duplicate`. | Allikas avaldab ainult kuu ja ligikaudse asukoha, seega võivad eri juhtumid välja näha ühesugused. |
| `street` | Piirkond (`lsoa_name`) puudub. | 34 678 | Väärtus jääb tühjaks. | Kuritegu on registreeritud ka siis, kui asukoht pole teada. |
| `outcomes` | Rida kordub täpselt. | 154 644 | Kordus eemaldatakse. | Sama kuriteo sama tulemus samas kuus on üks sündmus. |
| `outcomes` | Kuritegu puudub failist `street`. | 24 032 ID-d | Read jäävad alles. | Kohustuslikud väljad on olemas, seega rida tagasi ei lükata. Neist ID-dest 96% esimene tulemus on 2014. aastal, andmestiku alguses. |
| `outcomes` | Esimene menetlustulemus on varasem kui kuriteo kuu. | 832 ID-d | Read jäävad alles. | Mõjutab küsimust registreerimisest esimese tulemuseni kuluva aja kohta. Käsitlus otsustatakse andmelettide juures. |
| `stop_search` | Rida kordub täpselt. | 11 765 | Rida jääb alles märkega `is_possible_duplicate`. | Läbiotsimistel pole tunnust ja 77% kellaaegadest on viie minuti kordsed. Kaks eri läbiotsimist võivad välja näha ühesugused. |
| `stop_search` | Läbiotsimise eesmärk puudub. | 86 467 | Rida jääb alles, väärtus jääb tühjaks. | Rida on muus osas korras. Tagasilükkamine vähendaks läbiotsimisi 29%. |
| kõik | Koordinaadid puuduvad (`street` 34 678, `outcomes` 31 940, `stop_search` 192 008 rida) või asuvad Londonist kaugel. | – | Koordinaadid hõbekihti ei jõua. | Andmeletid ei vaja koordinaate. Piirkonna annavad veerud `falls_within` ja `lsoa_name`. |

Puhastuse ajal näitab `src/clean.py` olulisemate kontrollide tulemusi logis.

#### Tabelite sidumine

Menetlustulemused seotakse kuritegudega veeru `crime_id` järgi. Välisvõtit (*foreign key*, andmebaasi seosepiirang) pole kahel põhjusel. Esiteks pole `crime_id` tabelis `silver.street` unikaalne, sest ühel ID-l võib olla mitu kuriteoliiki. Teiseks puudub osa menetlustulemuste ID-dest kuritegude failis.

Ühendamisel tuleb kuriteod enne koondada üheks reaks ID kohta. Muidu korduvad mitme liigiga kuritegude tulemused. Kuu ja piirkond ei erine ühegi ID piires.

Analüüsi märkmikku repos pole.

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

Täida failis `.env` kolm muutujat: `POSTGRES_USER`, `POSTGRES_PASSWORD` ja `POSTGRES_DB`. Väärtused valid ise. Tee seda enne andmebaasi esimest käivitamist, sest andmebaas luuakse nende väärtustega.

Muutujad `AIRFLOW_UID`, `AIRFLOW_USER`, `AIRFLOW_PASSWORD` ja `AIRFLOW_DB` võid jätta tühjaks. Neid kasutavad ainult Airflow (töövoogude ajastaja) teenused, mida import ei vaja.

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

### 4. Puhasta andmed

Eeldus: 3. samm on õnnestunud.

```bash
uv run --env-file .env python src/clean.py
```

Käsk puhastab kõik kolm allikat ja asendab hõbekihi tabelite sisu ühes transaktsioonis. Samm õnnestus, kui logis on read `street: tabelisse silver.street kirjutatud 2869021 rida`, `outcomes: … 1792406 rida`, `stop_search: … 302623 rida` ja viimane rida on `Valmis.` Hoiatus `stop_search: puuduvad kuud … 2017-05` on oodatud.

### 5. Kontrolli tulemust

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

Iga allika olek peab olema `success`. Lähteandmete analüüsi ajal oli ridu `street` failis 2 946 479, `outcomes` failis 1 947 050 ja `stop_search` failis 302 623. Käsurealt väljub käsk `\q`.

### Tõrkeotsing

**Sümptom.** Import või puhastus lõpeb teatega `relation "staging.etl_log" does not exist` või `relation "silver.street" does not exist`.

**Diagnostika.** Käivita 5. sammu käsureal `\dt staging.*` ja `\dt silver.*`. Kui tabeleid pole, oli andmebaasi andmeköide loodud juba varem. Loomisskript käivitub ainult tühja andmeköite korral.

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
| `staging` veergudel on andmetüübid ja fail laaditakse otse käsuga `COPY`. | Vigane fail ei jõua tabelisse poolikult. Kirjeid kontrollib Python pärast laadimist (`src/clean.py`). |
| Puhastus asendab kõigi hõbekihi tabelite sisu ühes transaktsioonis. | Korduv puhastus annab sama tulemuse. Vea korral jääb alles eelmine seis. |
| Skript võrdleb enne importi CSV päist oodatud veergudega. | PostgreSQL-i käsk `COPY` seob veerud järjekorra, mitte nime järgi. |
| Impordi algus salvestatakse logisse eraldi transaktsioonis. | Logisse jäävad ka ebaõnnestunud katsed. |

## Teadaolevad piirangud

**Veel tegemata**

- **Kvaliteedikontrolli tulemused.** Tulemused on ainult logis. Andmebaasi neid ei salvestata.
- **Igakuine automaatne import.** Import tuleb käivitada käsitsi. Failis `compose.yml` on ka Airflow ja dbt (SQL-teisenduste tööriist) teenused, kuid need pole politseiandmetega veel seotud.
- **Impordi aruandlus.** Tabel `staging.etl_log` salvestab iga katse tulemuse, kuid igakuist koondaruannet pole.
- **Andmeletid.** Ülesande analüüsiküsimustele vastavaid päringuid pole.
- **AI kasutamine.** Ülesande 7. punkti kirjeldus on lisamata.

**Impordi käitumine**

- Iga import asendab kogu tabeli sisu, mitte ei lisa ainult uusi kuid.
- Rida, millel on vale arv veerge või väärtus, mis ei sobi veeru tüübiga, katkestab kogu faili impordi.
- Puhastus loeb iga allika tervikuna mällu.
- Valiku `all` korral peatab esimene viga ka järgmiste allikate impordi.
- Kui protsess katkestatakse poole pealt, võib logirida jääda olekusse `running`.

**Andmete ulatus**

- Lähteandmete analüüsi järgi katavad kuriteod ja menetlustulemused perioodi 2014-06 kuni 2017-05, läbiotsimised 2015-03 kuni 2017-04.
