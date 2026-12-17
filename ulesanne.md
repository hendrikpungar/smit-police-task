# Andmeinseneri kodutöö
## Ülesande kirjeldus
Sulle on antud kolm CSV-faili, mis sisaldavad Londoni politsei andmeid registreeritud kuritegude, menetlustulemuste ning isikute läbiotsimise kohta.
Ülesande eesmärk on luua automatiseeritud andmetöötluslahendus, mis võimaldab andmeid regulaarselt importida, töödelda ning analüüsiks ette valmistada.

## andmed allalaadimiseks leiad siit:
    • https://www.kaggle.com/datasets/sohier/london-police-records/data?select=london-outcomes.csv
    • https://www.kaggle.com/datasets/sohier/london-police-records/data?select=london-stop-and-search.csv
    • https://www.kaggle.com/datasets/sohier/london-police-records/data?select=london-street.csv

## Ülesanded
1. Andmebaasi loomine ja andmete import
Loo PostgreSQL-i andmebaasi sobiv andmestruktuur. Määra tabelite andmetüübid ja võtmed. Impordi andmed CSV failidest Pythonis loodud lahenduse abil.
2. Andmekvaliteet
Tuvasta ja käsitle Pythonis andmekvaliteedi probleeme nii faili kui ka üksikute kirjete tasandil. Dokumenteeri tuvastatud probleemid ning põhjenda nende käsitlemiseks tehtud valikuid.
3. Automaatne andmeimport
Loo automatiseeritud lahendus, mis kontrollib iga kuu uute andmete olemasolu ning impordib need andmebaasi. Arvesta korduvate importide ja võimalike tõrgetega.
4. Impordi aruandlus
Loo lahendus, mille abil on võimalik saada igakuine ülevaade andmeimpordi tulemustest, sealhulgas imporditud andmete mahust, andmekvaliteedi probleemidest ja tekkinud vigadest.
5. Andmelettide loomine
Loo SQL-i abil päringud, mis võimaldavad vastata järgmistele küsimustele:
    • Kui palju kuritegusid registreeritakse kuude, piirkondade ja kuriteoliikide lõikes?
    • Kuidas on registreeritud kuritegude arv muutunud võrreldes eelmise aasta sama kuuga?
    • Kui suur osa identifikaatoriga kuritegudest on viinud süüdistuse esitamiseni?
    • Kui palju aega kulub keskmiselt kuriteo registreerimisest esimese menetlustulemuseni?
    • Kui suur osa läbiotsimistest lõpeb vahistamisega, lähtudes läbiotsimise eesmärgist?
6. Dokumentatsioon
Koosta lühike dokumentatsioon, mis sisaldab lahenduse kirjeldust, paigaldus- ja käivitusjuhiseid, tehtud tehnilisi valikuid ning teadaolevaid piiranguid.
7. AI kasutamine
Kirjelda, kas ja kuidas kasutasid kodutöös AI'd (mudel, skillid jne)

## Tehnilised nõuded
    • Andmebaas: PostgreSQL.
    • Andmeimport, andmekvaliteedi kontroll ja automatiseerimine: Python.
    • Muude töövahendite ja teekide valik on vaba.
    • Lahendus peab olema korratavalt käivitatav.
## Lahenduse esitamine
Esita lahenduse lähtekood, SQL-skriptid, vajalikud konfiguratsioonifailid ja dokumentatsioon.
    