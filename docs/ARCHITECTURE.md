# Arhitectura laboratorului

Hermes rulează în namespace-ul `hermes`, Athena în `athena`. Fiecare release conține propria interfață, API, worker, schemă Oracle, fișiere și identitate. Codul comun intră în imagini la build. Singurul artefact de date transmis între aplicații este ZIP-ul semnat, descărcat și încărcat explicit de operator. Distribuirea unei chei publice și pregătirea software-ului sunt operațiuni administrative distincte.

## Colectarea și transferul

Un administrator înscrie o sursă cu domenii exacte. Un analist cere colectarea, iar CronJob-ul Hermes poate înscrie URL-uri din RSS. Workerul rezolvă domeniul, verifică toate adresele, fixează IP-ul conexiunii, păstrează verificarea TLS după hostname și repetă verificările după redirect. Consultă robots.txt și folosește un rând Oracle per domeniu pentru limitarea cererilor. Un domeniu nou sau redirectat trebuie permis în configurarea sursei. Colectorul acceptă răspunsuri HTTP necomprimate, cu limite de volum și timp.

Identitatea articolului se bazează pe sursă și URL canonic. Fiecare conținut distinct are o revizie, text exact și hash. Orele fără fus determinabil rămân necunoscute. Un HTML cu aceeași amprentă în două publicații păstrează cele două articole. Sursa, metadatele și textul sunt consultabile independent de pagina web originală.

Oracle salvează revizia și outbox-ul în aceeași tranzacție. O rezervare blochează cel mult 14 rânduri din outbox și fixează membrii, metadatele surselor, emitentul, datasetul și cheia de semnare. Identitatea emitentului și datasetul sunt legate de baza Hermes la migrare. Pentru scenarii sintetice se folosește o bază Hermes dedicată. Cheile istorice necesare joburilor în așteptare trebuie păstrate până la finalizarea lor. Scrierea într-un fișier temporar urmată de verificare și redenumire precedă starea disponibilă pentru descărcare.

Athena verifică pachetul și scrie staging privat pe disc. O tranzacție publică lotul, proveniențele, reviziile noi și joburile inițiale de analiză. Unicitatea se impune la producător/pachet, producător/articol și producător/revizie. Tabelele de legătură păstrează pachetele multiple în care apare o revizie. Citirea normală trece prin `published_docs`. Versiunile se ordonează după momentul colectării din pachet. Conflictele și încercările de import rămân vizibile. Detaliile criptografice sunt în [protocol](TRANSFER_PROTOCOL.md).

## Joburile

Oracle conține payload-ul, cheia de deduplicare, starea, tentativele și termenul lease-ului. Workerul revendică rânduri cu `FOR UPDATE SKIP LOCKED`, reînnoiește lease-ul și verifică tokenul proprietarului înaintea efectelor durabile. Încheierea cu succes și publicarea efectelor finale folosesc aceeași tranzacție. O eroare permite cel mult trei tentative, cu backoff. Operatorul poate relansa un job eșuat. Fiecare încercare are timpi proprii. Un crash înaintea finalizării poate lăsa un fișier de lucru pe disc. Istoricul Oracle stabilește ce fișier este disponibil.

## Analiza și proiecția în graf

Un singur worker Athena cere ieșire JSON Schema de la Ollama prin Service-ul intern. API-ul de stare consultă același Service. Articolul nu primește instrumente sau credențiale. Schema, setările, promptul, versiunea runtime, cuantizarea și digestul modelului sunt asociate rulării. Inferența are loc după eliberarea conexiunii Oracle. Orice fragment invalid invalidează rularea. Limitele produc o eroare explicită. Fereastra de 1.800 de caractere se suprapune cu următoarea pe 250 de caractere. Documentul și citatele folosesc puncte de cod Unicode, intervale cu capăt exclus și text fără normalizare ulterioară.

Modelul propune afirmații. Backendul marchează ancorarea exactă, păstrează modalitatea, negația, atribuirea, data sau intervalul evenimentului și verifică semantic propozițiile românești cu reguli conservatoare. Regula ro-1 compară enunțul întreg, ordinea participanților, predicatul și calificările. În afara regulii, un analist poate accepta sau respinge lectura citatului. Ambele căi de validare permit comparația cu referințe. O referință necesită proveniență și justificare. Pentru OSINT revizuit se cer hash-urile originilor. Prima importare a unei știri nu o promovează la referință.

Entitățile identificate explicit folosesc o cheie în interiorul datasetului și tipului. O mențiune fără identificator rămâne locală documentului și poziției. Căutarea pe nume sau alias oferă candidați. Utilizatorul poate lega sau revoca o referință cu autor și motiv. Aceste legături sunt decizii versionate, iar revocarea declanșează reevaluarea. Contractele și proiectele au noduri proprii. Sumele sunt Decimal și au și coloană Oracle NUMBER cu monedă și TVA. Obiectele valorice apar ca noduri de afișare ale afirmației.

Tabelele `analysis_runs`, `claims`, `mentions`, `evidence`, `reference_records`, `assessments`, `reviews` și `entity_matches` păstrează istoricul. Graful proiectează ultima rulare finalizată per revizie. Până la revizie, o muchie este marcată de revizuit. Respingerea o elimină din graful curent. Reanaliza reușită schimbă proiecția și păstrează rularea precedentă. Referințele noi produc evaluări noi. API-ul limitează vecinătatea la 100 de muchii pe pagină și semnalează continuarea. Fiecare muchie păstrează traseul către document, offseturi și versiunile referințelor efectiv folosite.

## Adaptorul de referințe

`ReferenceRepository.lookup` citește un set limitat de înregistrări după dataset, identificator sau nume, tip, predicat, timp și cutoff. Adaptorul local folosește bind-uri Oracle. Pentru o integrare instituțională viitoare se cer un cont separat cu drept SELECT, identificatori stabili, semantica snapshot-ului, intervale de valabilitate și proveniență. Acestea trebuie stabilite cu proprietarul datelor. Adaptorul livrează înregistrări limitate către evaluator. Toate deciziile și scrierile aparțin Oracle Athena. Niciun tabel guvernamental real nu a fost configurat.

## Acces și limite

Conturile locale au rolurile admin, analist și cititor. API-ul verifică rolurile la fiecare modificare. Parolele folosesc scrypt cu sare aleatorie. Conturile se creează prin podul temporar de administrare. HTTP Basic se utilizează prin port-forward pe loopback pentru laborator. Un sistem instituțional necesită integrare de identitate și transport securizat adecvat mediului. Auditul este local. Păstrarea și protecția copiilor de siguranță sunt responsabilități operaționale separate.
