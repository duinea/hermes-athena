# Evaluare reproductibilă

Din rădăcina proiectului, cu Python 3.12 și pachetele din `requirements.lock`, rulează `python -m pytest -q -rs`. Contractul folosește criptografie reală și chei efemere. Testele de semantică injectează explicit rezultate de extracție sau răspunsuri controlate. Rezultatele efective ale acestei execuții sunt în [starea implementării](IMPLEMENTATION_STATUS.md).

## Interfețe

Construiește fiecare aplicație cu `npm ci` și `npm run build` în directorul ei frontend. În `tests/ui` rulează `npm ci`, apoi `npm test` cu un browser Playwright instalat înainte de izolarea mediului. Variabila `PLAYWRIGHT_CHANNEL=chrome` selectează un Chrome instalat. Testele marcate fixture interceptează API-ul pentru a verifica interacțiunile, citatul Unicode și prezentarea erorilor. Testele live folosesc port-forward către UI, cu `UI_LIVE_ONLY=1`, `HERMES_UI_URL`, `HERMES_UI_USER`, `HERMES_UI_PASSWORD` și variabilele omoloage ATHENA. Verifică numele variabilelor în `tests/ui/live.spec.js`. Aceste teste nu auditează egress-ul hostului.

## Oracle și transferul real

Folosește câte o instanță de laborator dedicată testului. Testele creează date și joburi. Păstrează outbox-ul fără loturi concurente în testul complet.

* În podul Hermes cu dataset demo, `kubectl -n hermes exec deploy/worker -- env RUN_HERMES_ORACLE=1 python -m pytest -q tests/integration/test_hermes_versions.py` testează două revizii, recollectarea și outbox-ul în Oracle. Doar intrarea HTTP este un fixture explicit.
* În podul Athena, `kubectl -n athena exec deploy/worker -- env RUN_ATHENA_ORACLE=1 python -m pytest -q tests/integration/test_oracle_import.py` testează rollback după prima revizie, două ore de colectare separate prin 100 microsecunde, reimport între loturi și conflict de conținut. Testul intră direct în publicarea tranzacțională.
* De pe stația operatorului, `RUN_CLUSTER_TRANSFER=1 python -m pytest -s tests/integration/test_live_transfer.py` face o colectare reală, citește rezultatul, descarcă ZIP-ul și îl încarcă de trei ori. Necesită `ACCEPTANCE_ARTICLE_URL` autorizat, `HERMES_ACCOUNT` (admin), `ATHENA_ACCOUNT` (analist), `HERMES_PASSWORD` și `ATHENA_PASSWORD`. Endpoint-urile implicite sunt port-forward-urile pe 8101 și 8102. Cheile și parolele ajung prin mediul local. Raportul separă durata până la colectare, pregătirea exportului și timpul celor trei importuri.
* Joburile expun momentul înscrierii. `GET /api/jobs/{id}/attempts` dă începutul, sfârșitul și rezultatul fiecărei încercări. AnalysisRun conține timpul de după import. Download-ul și upload-ul făcute de operator au un interval necontrolat. Nu se deduce latență în timp real de la publicare până la evaluare.

## Benchmark AI

Fiecare linie din `fixtures/evaluation/annotations.jsonl` conține un document, datasetul, partiția, momentul evenimentului, grupul de copii, autorul adnotării, starea reviziei, textul și afirmațiile etalon cu citate exacte. Folosește `annotation_status=independently_reviewed` doar pentru un corpus real verificat uman independent și documentează originea adnotărilor. Scriptul respinge aceleași texte sau grupuri în ambele partiții și perioade de evaluare suprapuse cu dezvoltarea.

```sh
kubectl -n athena exec deploy/worker -- python -m scripts.benchmark fixtures/evaluation/annotations.jsonl --partition evaluation
```

Rulează când workerul nu are alte lucrări de analiză. Se compară exact subiectul/obiectul, predicatul, calificările și citatul. Se raportează afirmațiile corecte, suplimentare și omise, validarea schemei și a dovezilor, timpul, maximul alocărilor Python și octeții VRAM raportați de Ollama pentru model. Ultimele două sunt observații distincte, cu domenii de măsurare diferite. Erorile de schemă ori ancorare rămân vizibile. Un rezultat de abstinență poate fi o omisiune față de etalon.

Exemplele furnizate sunt sintetice. Un corpus statistic reprezentativ și o estimare de acuratețe necesită adnotări independente, evaluarea dezacordurilor și un protocol experimental. Inferența și benchmark-ul cu model real din pod rămân de executat.
