# TransferPackage v1

Hermes rezervă în outbox o listă de versiuni și produce un singur fișier ZIP. Operatorul copiază fișierul între medii. Athena verifică local proveniența și integritatea octeților primiți. Semnătura identifică semnatarul care își asumă manifestul. Evaluarea afirmațiilor din text se desfășoară ulterior în Athena.

## Conținut și codificare

Un pachet conține exact patru fișiere la rădăcină. Ordinea intrărilor ZIP poate varia.

| Fișier | Conținut |
|---|---|
| `manifest.json` | Obiect UTF-8 cu `schema_version` egal cu întregul 1, `producer_id`, `package_id`, `dataset`, `key_id`, `created_at`, `counts` și `files`. |
| `sources.jsonl` | Câte o sursă cu ID, nume, tip, domenii și URL RSS opțional. |
| `articles.jsonl` | Câte o versiune imuabilă cu ID sursă, ID articol, ID versiune, URL colectat și canonic, text, SHA-256, titlu, metadate temporale și versiunea parserului. |
| `signature.sig` | Cei 64 de octeți binari ai semnăturii Ed25519 pentru conținutul exact al `manifest.json`. |

`manifest.counts` conține `sources` și `articles`. Fiecare element din `manifest.files` conține `path`, `size` în octeți și `sha256` în hexazecimale minuscule. Hash-ul fișierului include terminatorii de linie. Fiecare linie JSONL, inclusiv ultima, se încheie cu LF. În interiorul șirurilor JSON, caracterele de control se escapează conform JSON. Hash-ul textului se calculează separat pe șirul decodat, recodificat în UTF-8. Se păstrează spațiile, diacriticele, caracterele combinante și sfârșiturile de linie ale articolului. Calculul hash-ului nu introduce normalizare Unicode.

ID-urile documentare, de pachet și de producător sunt UUID-uri. Timpul utilizează formatul RFC 3339 în UTC cu `T`, sufix `Z` ori `+00:00` și cel mult șase zecimale pentru secunde. Timpul publicării și timpul modificării pot lipsi. `dataset` are valoarea `real` ori forma `demo:<scenariu>`. Prefixul demo identifică explicit date sintetice. Un pachet conține un singur dataset.

Schemele JSON Schema Draft 2020-12 sunt în [directorul de scheme](../packages/transfer_contract/schemas/). Receptorul aplică aceste scheme locale prin Draft202012Validator, apoi convertește și verifică modelele Pydantic. Verificări suplimentare acoperă semnătura, textul, referințele, limitele cumulate și unicitatea ID-urilor. Articolele trimit doar la surse incluse. În același lot, versiunile unui articol au aceeași sursă și același URL canonic. Alte versiuni de protocol, câmpurile suplimentare și cheile JSON duplicate se resping. Introducerea unei versiuni noi necesită un cititor compatibil în Athena înainte de exportul cu noua versiune.

## Profilul ZIP și limitele

Versiunea 1 folosește metoda ZIP standard `STORE` (0). Această alegere simplifică verificarea independentă a dimensiunii arhivei și a datelor citite. Parserul refuză compresia, criptarea, ZIP64, volumele multiple, directoarele, symlink-urile, intrările repetate, câmpurile suplimentare ZIP și comentariile. Numele acceptate formează o listă închisă. Cititorul nu extrage membri în sistemul de fișiere.

| Limită | Valoare |
|---|---|
| Arhivă | 32 MiB |
| Director central / manifest / semnătură | 4096 B / 16 KiB / 64 B |
| Cele două fișiere JSONL cumulat | 30 MiB de date efectiv citite |
| O linie JSONL | 2 MiB cu terminator |
| Surse / versiuni per pachet | 1–2.000 / 1–10.000 |
| Textul unei versiuni | 262.144 puncte de cod Unicode |
| Buget de timp pentru verificare | 120 s, verificat între rânduri și înainte de succes |

Schema declară și limite separate pentru metadate. Scriitorul emite liniile incremental, închide arhiva temporară, sincronizează fișierul și îl redeschide pentru verificare integrală. Redenumirea în destinație se face în același director, numai după succes. Verificarea unui lot reține mulțimi limitate de identificatori și o singură înregistrare procesată la un moment dat. Un utilizator al API-ului `verify_package` poate scrie rezultatele callback-urilor doar în staging privat. Un callback se poate executa înainte ca întregul lot să treacă verificarea. Apelantul publică rezultatele exclusiv după întoarcerea cu succes a funcției și abandonează staging-ul la eroare.

## Chei și verificare independentă

Pentru două directoare private ale operatorului, în afara clonei Git, se pot genera chei de dezvoltare astfel în PowerShell:

```powershell
$hermesKeys = Join-Path $env:LOCALAPPDATA 'HermesLab\signing'
$athenaTrust = Join-Path $env:LOCALAPPDATA 'AthenaLab\trust'
python -m packages.transfer_contract keygen --private-dir "$hermesKeys" --trust-dir "$athenaTrust" --key-id lab-01
python -m packages.transfer_contract verify "C:\Transfer\lot.zip" --trust-dir "$athenaTrust"
```

Într-un laborator Linux, aceeași comandă acceptă căi POSIX. Directorul privat aparține contului operatorului și necesită permisiuni restrictive, inclusiv ACL pentru contul Windows care îl folosește. Cheia Hermes are format PEM PKCS#8 necriptat și se montează numai unde se semnează. Athena primește separat cheia publică PEM SubjectPublicKeyInfo din directorul de încredere. Instalarea unei chei publice acordă încredere operatorului ei pentru declarațiile de producător și dataset din manifeste. Politica v1 folosește chei de încredere de laborator pentru întreaga instanță. Pentru mai mulți emitenți cu drepturi diferite trebuie introdusă o autorizare locală explicită per cheie, producător și dataset.

Comanda refuză suprascrierea cheilor și refuză directoare de chei suprapuse. Pentru rotație, operatorul instalează cheia publică cu un nou ID în Athena printr-un canal administrativ, confirmă amprenta printr-un canal independent, apoi configurează Hermes să folosească noul ID. Revocarea se face scoțând cheia din trust store. Pentru verificări istorice se păstrează separat instantanee controlate ale trust store-ului și momentul valabilității lor.

Receptorul parsează limitat manifestul pentru selecția cheii, verifică semnătura pe octeții originali, validează schema, apoi verifică payload-ul și referințele. Cheile dintr-un pachet nu participă la selecția semnatarului. Semnătura autentifică aceleași date indiferent de serializatorul folosit de producător dacă semnarea și verificarea folosesc octeții originali. Orice reformatare a manifestului după semnare invalidează semnătura.

## Idempotență și reluare

Identitatea lotului este perechea `(producer_id, package_id)`. Athena compară hash-ul manifestului în cazul unui lot deja cunoscut. Identitatea versiunii este perechea `(producer_id, revision_id)`. Refolosirea unui ID pentru alt conținut produce conflict. Păstrarea aceleiași versiuni în două loturi poate crea două proveniențe de import pentru același document. Ordinea importului nu reprezintă ordinea versiunilor. Hermes poate oferi din nou la descărcare același fișier finalizat.

Din rădăcina proiectului, `python -m pytest -q tests/test_contract.py` exercită scrierea, redeschiderea, semnarea și respingerea pachetelor invalide folosind chei efemere și scenariul sintetic [revizii](../fixtures/transfer/scenario.json). `python -m packages.transfer_contract schemas` regenerează schemele din modele.
