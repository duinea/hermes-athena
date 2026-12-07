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

Exemplele furnizate sunt sintetice. Un corpus statistic reprezentativ și o estimare de acuratețe necesită adnotări independente, evaluarea dezacordurilor și un protocol experimental.

### Comparație locală pe RX 9070 XT

Pe 7 decembrie 2026 am comparat trei modele Ollama, toate în cuantizare Q4_K_M, cu un context de 8192 de tokeni și temperatură zero. Pentru Qwen3 am folosit `think=false`. Un text primește un punct dacă toate afirmațiile validate de Athena corespund etalonului, inclusiv citatul exact, și nu apar afirmații suplimentare. Pentru textele fără o relație explicită, rezultatul așteptat este o listă goală de afirmații.

| Model | extract-v1, 6 texte | extract-v2, aceleași 6 texte | extract-v2, 3 texte noi |
|---|---:|---:|---:|
| Qwen2.5 7B Instruct | 0/6 | 1/6 | 1/3 |
| Qwen2.5 14B Instruct | 1/6 | 5/6 | 2/3 |
| Qwen3 14B | 1/6 | 5/6 | 2/3 |

Instrucțiunile experimentale precizează cum se referă o afirmație la identificatorii locali ai entităților, cum se marchează modalitatea și ce text se copiază drept citat. Ele includ un exemplu de JSON pentru localizarea unui proiect. Cu aceste instrucțiuni, Qwen2.5 14B a identificat corect contractul negat, dar a citat doar o parte din propoziția etalon. Pentru funcția unei persoane, Qwen3 14B a produs o extracție respinsă la validare. Toate trei au ratat condiționalul din „Institutul Plop ar semna contractul Dunărea.” Cele nouă texte sunt sintetice și scurte. Performanța pe articole reale rămâne de măsurat.

## Selecția articolelor pentru Hermes

Pe cinci liste sintetice în română, cu 32 de linkuri și 11 articole, am comparat Gemma 3 4B Instruct Q4_K_M cu ReaderLM-v2 1.5B Q8_0. Am folosit aceleași etichete și căi, schema JSON de selecție, temperatură zero și context de 8192. Primele trei liste au servit și la ajustarea promptului. Ultimele două conțin patru articole, identificate toate de Gemma. Setul verifică selecția linkurilor după text și cale. Rezultatele pe publicații noi pot diferi. [Exemplele adnotate](../fixtures/evaluation/collection-links.json)

| Model | Articole găsite din 11 | Alte linkuri selectate |
|---|---:|---:|
| Gemma 3 4B | 11 | 1 |
| ReaderLM-v2 | 3 | 3 |

Pentru un site cu Atom, proba din worker a pornit de la `https://go.dev/blog/`, a descoperit zece articole și a scris în Oracle o revizie de 18.290 de caractere, cu intrare în outbox. Pe pagina HTML `https://paulgraham.com/articles.html`, Hermes a selectat 32 de linkuri și a salvat o revizie de 1.013 caractere. Tranzacțiile celor două probe au fost anulate după verificarea programării următoare.

Cu promptul final, pe lista de 12 linkuri, Gemma a identificat patru articole. Pe Ryzen 7 9800X3D, limitat la șase CPU în pod, selecția a durat 10,14 s la prima cerere și 5,10–5,23 s cu modelul încărcat. Pe RX 9070 XT a durat 2,73–4,10 s la prima cerere dintr-un job și 0,97–1,00 s la repetarea aceleiași cereri în job. Măsurarea include apelul la model și validarea răspunsului. Timpul de descărcare de pe site se adaugă separat. În proba de concurență, deținătorul a fost pe rând Hermes și Athena. Ollama a raportat 3.937.853.767 octeți VRAM pentru Gemma și 10.878.346.853 pentru Qwen. În Oracle, un job Athena înscris în timpul rezervării Hermes a rămas în starea `pending` cu zero încercări, apoi a trecut prin `running` și `done` cu o singură încercare. La sfârșit lista modelelor rezidente era goală.
