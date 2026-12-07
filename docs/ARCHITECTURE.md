# Arhitectura laboratorului

Hermes rulează în namespace-ul `hermes`, Athena în `athena`. Fiecare release conține propria interfață, API, worker, schemă Oracle, fișiere și identitate. Codul comun intră în imagini la build. Singurul artefact de date transmis între aplicații este ZIP-ul semnat, descărcat și încărcat explicit de operator. Distribuirea unei chei publice și pregătirea software-ului sunt operațiuni administrative distincte.

## Arhitectura țintă

În laborator sunt instalate Kubernetes, Calico, Hermes, Athena, Traefik cu Gateway API, Keycloak cu PostgreSQL, Local Path Provisioner, Prometheus, Grafana, Loki, Alloy și Jaeger. Interfețele se deschid la [Hermes](http://hermes.localhost:8088/) și [Athena](http://athena.localhost:8088/). [Panoul Traefik](http://127.0.0.1:3000/d/hermes-athena-gateway) afișează traficul, latența, CPU și memoria. [Panoul GPU Athena](http://127.0.0.1:3000/d/athena-gpu) afișează la fiecare cinci secunde memoria video ocupată, liberă și totală, utilizarea GPU, temperaturile, puterea electrică, frecvențele și ventilatorul. Prometheus citește senzorii DRM și hwmon ai plăcii dedicate prin node_exporter. Accesul din browser folosește porturi pe loopback. Backendurile de monitorizare sunt de tip ClusterIP.

În această etapă Alloy colectează logurile gateway-ului și îi transmite traseele către Jaeger. Prometheus, Loki și Grafana folosesc volume locale persistente, iar Jaeger folosește memorie în profilul inițial. Instrumentarea joburilor din Oracle, rapoartele PDF și automatizarea promovării sunt etape ulterioare. Procedura pentru instalarea platformei pe laboratorul conectat este în [scriptul de instalare](../scripts/install-lab-platform.sh).

### Intrarea HTTP și limitele dintre servicii

Traefik Proxy asigură intrarea HTTP în fiecare cluster. Configurația folosește `GatewayClass`, `Gateway` și `HTTPRoute` din Kubernetes Gateway API. Setul propus pentru laborator este Traefik Proxy 3.8.0, chart-ul Helm 43.1.0 și Gateway API 1.7.0 Standard. Înainte de instalare se fixează digestul imaginii și se validează aceste versiuni pe Kubernetes 1.36.1. [Chart-ul Traefik](https://github.com/traefik/traefik-helm-chart/releases/tag/v43.1.0) · [Compatibilitatea Gateway API](https://doc.traefik.io/traefik/migrate/v3/#kubernetes-gateway-api-provider)

![Fluxurile Hermes și Athena. Săgețile pornesc și se termină la servicii și indică datele transferate.](diagrams/flux-date-hermes-athena.png)

Săgețile indică direcția datelor. Traefik termină conexiunea clientului și rutează fiecare cerere către UI sau API. Workerul Hermes primește articolul, iar Oracle stochează revizia și outbox-ul. Workerul de export scrie ZIP-ul semnat într-un volum Hermes. Browserul îl preia prin `GET /api/exports/{key}/download` și îl încarcă în Athena prin `POST /api/imports`, fiecare prin ruta Traefik proprie. Athena publică revizia și jobul în Oracle. Workerul trimite textul și schema către Ollama, primește afirmațiile JSON și salvează rezultatul. Interfața primește graful și dovezile de la API-ul Athena.

| Componentă | Responsabilitate |
|---|---|
| Platformă | Administrează CRD-urile, `GatewayClass`, Traefik, `Gateway`, certificatele și accesul la listener. |
| Hermes și Athena | Fiecare chart administrează `HTTPRoute` și serviciile din propriul namespace. Regula `/api` ajunge la API, iar `/` servește interfața. Browserul accesează API-ul pe originea aplicației și autentificarea pe originea Keycloak. |
| Rețea internă | Workerii, Oracle și Ollama comunică prin servicii interne și politici Calico. Oracle și Ollama rămân accesibile numai clienților interni autorizați. |
| Transfer de date | Operatorul descarcă ZIP-ul semnat din Hermes și îl încarcă în Athena. Validarea și deduplicarea rămân în Athena. |

În laborator, un `Gateway` din namespace-ul platformei are câte un listener cu hostname explicit pentru `hermes.localhost`, `athena.localhost` și `auth.localhost`. Fiecare listener acceptă `HTTPRoute` numai din namespace-ul aplicației corespunzătoare, prin `allowedRoutes` și selectorul pe `kubernetes.io/metadata.name`. Ruta se leagă de listener prin `parentRefs.sectionName`, iar serviciile referite sunt locale rutei. Activăm providerul Kubernetes Gateway și declarăm explicit clasa gestionată de Traefik. [Rute între namespace-uri](https://gateway-api.sigs.k8s.io/guides/user-guides/multiple-ns/) · [Configurarea Traefik cu Gateway API](https://doc.traefik.io/traefik/reference/routing-configuration/kubernetes/gateway-api/)

În profilul de acces exclusiv local, Traefik folosește un Service `ClusterIP`. O singură unitate locală gestionează port-forward-ul către Traefik, cu adresă `127.0.0.1`. Conturile de operator și rolurile lor aparțin domeniului Keycloak al aplicației. Pentru un mediu accesibil prin rețea folosim DNS și HTTPS, credențiale proprii mediului și Keycloak ca furnizor de identitate. În producție, Hermes și Athena primesc câte un gateway în clustere distincte. Traficul către Athena intră prin rețeaua sa autorizată și certificatele ei.

În instalarea locală, serviciul Traefik din namespace-ul `ingress-system` primește cereri prin portul 8088 al stației. Rutele `hermes.localhost` și `athena.localhost` trimit traficul către serviciul UI al aplicației. Nginx servește interfața și transmite cererile `/api/` către serviciul API intern. Accesul direct de la Traefik la API este o etapă ulterioară.

Politicile Calico permit traficul din podurile Traefik către porturile UI și API ale celor două aplicații. În Athena, ieșirea rămâne limitată la serviciile interne necesare, inclusiv Oracle și Ollama. Accesul Traefik la API-ul Kubernetes se acordă printr-un ServiceAccount dedicat și RBAC-ul providerului. Politicile de rețea și restricțiile de atașare a rutelor se validează separat. [NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/) · [Configurarea providerului](https://doc.traefik.io/traefik/reference/routing-configuration/kubernetes/gateway-api/)

### Autentificare prin Keycloak

În laborator rulează Keycloak 26.8.2 în namespace-ul `identity`. Domeniile `hermes` și `athena` au fiecare un client public omonim, o temă de login și rolurile de client `admin`, `analist` și `cititor`. Domeniile separate permit aceluiași nume de utilizator să păstreze parole și drepturi distincte. Datele de identitate și sesiunile sunt în PostgreSQL, pe PVC-ul `identity/postgres` din clasa `lab-local-retain`.

La deschiderea aplicației, browserul folosește Authorization Code cu PKCE S256. Formularul este servit de Keycloak și folosește CSS-ul, fonturile și portretul interfeței originale. După autentificare, browserul revine la pagina solicitată și păstrează tokenurile în memorie. API-ul verifică semnătura RS256 cu cheile publice ale domeniului, emitentul, audiența, expirarea, tipul tokenului și clientul emitent. Rolul de client controlează accesul, iar auditul existent al fiecărei aplicații păstrează numele operatorului.

Instalarea platformei apelează `scripts/install-lab-keycloak.sh` și `scripts/configure-lab-realms.py`, apoi activează `labKeycloak` în ambele release-uri. Aplicațiile trebuie să aibă imaginile UI și API construite cu suportul Keycloak. La crearea unui domeniu, configurarea citește utilizatorii și rolurile Oracle și verifică parola fiecărui cont înainte de import. Dacă există fișierul privat al operatorului, `LAB_OPERATOR_CREDENTIALS` poate indica acest fișier. Pentru celelalte conturi, scriptul cere parola interactiv. La rulările ulterioare păstrează domeniile existente.

În [consola de administrare](http://auth.localhost:8088/admin/), selectează domeniul aplicației. Pentru un utilizator nou, setează parola în **Credentials** și atribuie un rol al clientului omonim în **Role mapping**. Contul inițial al consolei este `lab-admin`. Parola generată este în cheia `password` a Secretului Kubernetes `identity/admin`.

### Crearea automată a volumelor

Chart-urile actuale declară șase PV-uri locale și leagă fiecare PVC prin `volumeName`. Pentru instalările noi, platforma furnizează clasa de stocare, iar chart-ul aplicației declară cererea de spațiu (PVC) cu `storageClassName`. Provisionerul creează volumul (PV) și Kubernetes îl leagă de cerere. Clasa se selectează per volum în valorile Helm ale mediului. [StorageClass în Kubernetes](https://kubernetes.io/docs/concepts/storage/storage-classes/)

Pe nodul unic propunem Local Path Provisioner pentru disc local, cu `WaitForFirstConsumer`. Pentru fișiere partajate folosim driverul NFS CSI dacă segmentul dispune de un server și de un export NFS accesibil nodurilor. Driverul creează un subdirector pentru fiecare cerere. Exporturile Hermes și Athena sunt separate, iar permisiunile se validează cu identitatea procesului din pod. Pentru date persistente importante alegem clase cu politica `Retain`. [Local Path Provisioner](https://github.com/rancher/local-path-provisioner) · [NFS CSI](https://github.com/kubernetes-csi/csi-driver-nfs)

Upgrade-ul instalației existente continuă să refere PVC-urile deja legate. Migrarea datelor pe alt suport este o operațiune separată, cu copie verificată și revenire testată. Înainte de activarea profilului dinamic verificăm pe un PVC nou crearea automată, scrierea din pod și recitirea după recrearea podului. Volumele Oracle au o verificare suplimentară de latență și restaurare RMAN înaintea oricărei migrări.

### Rapoarte PDF în Athena

Din graf, analistul selectează afirmațiile și descarcă un raport. API-ul verifică accesul, citește din Oracle citatul exact, sursa, revizia și starea verificării pentru fiecare afirmație, apoi transmite datele unui șablon local. WeasyPrint generează PDF-ul în segmentul Athena, cu fonturi și resurse incluse în distribuție. Testul verifică fidelitatea citatelor, diacriticele românești și corespondența dintre afirmație și revizia citată. [WeasyPrint](https://doc.courtbouillon.org/weasyprint/stable/)

### Performanță și operare

- **Rutare.** Prima instalare pune Traefik în fața serviciilor UI existente, folosind proxy-ul Nginx deja testat. Apoi ruta `/api` trece direct la API și Nginx servește fișierele statice. Verificăm antetele de securitate la ambele rute, autentificarea, descărcarea și importul înainte de eliminarea proxy-ului și a regulilor UI–API.
- **Transfer.** Uploadul prin Traefik păstrează răspunsul aplicației pentru limitele existente de 32 MiB pentru arhivă și de 32 MiB plus 64 KiB pentru cererea multipart. Testele acoperă streamingul, fișierele de la limită, răspunsul `413` și decuplarea inferenței de cererea HTTP.
- **Procesare.** Oracle păstrează joburile și deduplicarea, workerul Athena execută o inferență la un moment dat, iar modelul rulează pe placa discretă. Măsurăm separat timpul API, timpul în coadă, latența inferenței la prima cerere și cu modelul deja încărcat, VRAM și rata erorilor. Metricile dau baza pentru extinderea capacității.
- **Operare.** Colectăm starea rutelor, latența și erorile HTTP, starea joburilor și gradul de ocupare a volumelor. Logurile de acces includ identificatorul cererii și timpii. Parolele, tokenurile și textul articolelor rămân în afara logurilor de acces.

## Operarea din browser

![Fluxul de livrare și operare. Fiecare săgeată identifică acțiunea, artefactul sau configurația trimisă și destinația ei.](diagrams/flux-operare-din-browser.png)

Semaphore UI este consola operatorului. Formularele afișează doar mediile, nodurile și versiunile aprobate. În fiecare rulare se văd etapa curentă, rezultatele, logurile și legăturile către starea release-ului în Argo CD și către Grafana. Pentru operarea curentă, utilizatorul pornește un formular sau deschide un raport din browser. Un administrator instalează o singură dată consola de pe o gazdă de management și înrolează nodurile cu acces SSH dedicat. Consola rămâne accesibilă când clusterul administrat este oprit. [Semaphore UI](https://semaphoreui.com/docs/user-guide/tasks) · [Șabloane Ansible](https://semaphoreui.com/docs/user-guide/task-templates/apps/ansible)

| Acțiune în consolă | Ce pornește și unde ajunge |
|---|---|
| **Pregătește nodul** | Semaphore pornește un playbook Ansible asupra nodului selectat. Acesta verifică CIDR-urile, discul și GPU-ul, configurează hostul și, la prima rulare, instalează containerd și kubeadm, apoi verifică starea nodului. |
| **Construiește release** | Semaphore pornește GitHub Actions pentru un commit. Runnerul Linux rulează testele și build-ul cu Buildah. Skopeo publică imaginile proprii prin digest în GitHub Container Registry. Release-ul primește inventar și pachet de distribuție. |
| **Instalează sau actualizează** | Operatorul alege release-ul și mediul. După verificarea inventarului și aprobarea schimbării în Git, Argo CD aplică revizia aprobată. Undele de sincronizare ordonează CRD-urile, platforma, volumele și serviciile, joburile Oracle și de încărcare a modelului, apoi rutele. |
| **Importă release offline** | Operatorul selectează pachetul de software în consola din rețeaua Athena. Workerul de import verifică semnătura și hash-urile, încarcă imaginile în containerd, publică revizia într-un Git intern și declanșează sincronizarea Argo CD locală. |
| **Verifică instalarea** | Rulează probele de autentificare, rutare, transfer semnat, izolare și inferență pe GPU. Operatorul vede etapa și verificarea care a eșuat. |
| **Backup Oracle** | Pornește manual sau la oră programată un job RMAN pentru fiecare instanță. Inventarul asociază backupul bazei cu datele aplicației, materialul necesar recuperării și revizia software. Copia criptată merge pe stocare separată de nod. |
| **Revino sau restaurează** | Revenirea codului promovează în Git un inventar anterior compatibil. Restaurarea datelor cere confirmare distinctă și pornește mai întâi într-un mediu de verificare, cu revizia Oracle și artefactele asociate. |

### Tehnologii și responsabilități

| Tehnologie | Rol în proiect |
|---|---|
| **Semaphore UI + Ansible** | Formulare, loguri și programări pentru instalarea gazdelor, verificări, backup și operațiuni care trebuie să funcționeze inclusiv când clusterul este indisponibil. |
| **GitHub Actions + Buildah + Skopeo** | CI pe commit, build OCI și publicare. Pentru mediul conectat, registrul de imagini proprii este GHCR. |
| **Cosign** | Semnează inventarul release-ului software. Importul verifică semnătura cu materialul de încredere distribuit separat și verifică digesturile imaginilor, chart-urilor, CRD-urilor și modelului. |
| **Argo CD + Helm** | Aplică starea declarată în Git și afișează diferențele, starea joburilor și ordinea instalării. Controllerul citește Git și nu are nevoie de accesul de scriere folosit de promovare. |
| **Traefik + cert-manager** | Traefik rutează cererile HTTP. Activăm cert-manager în profilul cu certificate HTTPS. Acesta gestionează emiterea și reînnoirea prin emitentul aprobat al segmentului. Gateway-ul Traefik folosește Secret-ul TLS rezultat. [Certificate pentru Gateway API](https://cert-manager.io/docs/usage/gateway/) |
| **Prometheus + Grafana** | Colectează metrici și prezintă în browser latența API, starea joburilor, capacitatea discurilor și consumul GPU. |
| **Alloy + Loki** | Alloy colectează logurile podurilor Traefik, API și worker. Loki le păstrează în segmentul propriu, iar operatorul le consultă din Grafana Explore. [Colectarea logurilor Kubernetes](https://grafana.com/docs/alloy/latest/collect/logs-in-kubernetes/) |
| **OpenTelemetry + Jaeger** | API-urile și workerii înregistrează durata etapelor prin OpenTelemetry. Alloy primește datele prin OTLP și le trimite la Jaeger în același segment. Grafana Explore permite consultarea traseului. [Jaeger](https://www.jaegertracing.io/docs/latest/architecture/) · [Integrarea în Grafana](https://grafana.com/docs/grafana/latest/datasources/jaeger/) |
| **Harbor** | Registru OCI intern cu proiecte separate și politici de păstrare atunci când avem infrastructură dedicată. Pe calculatorul actual, profilul offline refolosește arhivele OCI preîncărcate pentru a lăsa resurse pentru Oracle și inferență. |

[Pornirea GitHub Actions din browser](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow) · [Semnături Cosign](https://docs.sigstore.dev/cosign/verifying/verify/) · [Ordinea sincronizării Argo CD](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-waves/) · [Emitentul CA în cert-manager](https://cert-manager.io/docs/configuration/ca/) · [Grafana și Prometheus](https://grafana.com/docs/grafana/latest/datasources/prometheus/) · [Resursele necesare Harbor](https://goharbor.io/docs/main/install-config/installation-prereqs/)

### Diagnosticarea unui job din browser

În Athena, operatorul copiază ID-ul jobului eșuat, deschide Grafana Explore și selectează sursa Loki din segmentul Athena. Alege intervalul încercării și filtrează mesajele după câmpul JSON `job_id`. Pentru acest flux, API-ul și workerul vor emite evenimente structurate cu ID-ul jobului, etapa, numărul încercării și codul erorii. ID-ul rămâne un câmp al mesajului. Etichetele indexate identifică namespace-ul și componenta. Mesajele de diagnostic exclud textul articolelor, parolele și tokenurile.

În laborator propunem Loki în mod monolitic, cu volum persistent și retenție scurtă, dimensionată după volumul de loguri măsurat. În segmentul izolat, Alloy trimite logurile către Loki local. Grafana din același segment citește rezultatele. [Exemplu de instalare Loki și Alloy în Kubernetes](https://grafana.com/docs/loki/latest/send-data/k8s-monitoring-helm/)

Pentru a urmări o analiză asincronă, API-ul Athena salvează contextul OpenTelemetry odată cu jobul în Oracle. La preluare, workerul continuă traseul și marchează fiecare tentativă, apelul către Ollama și salvarea rezultatului. Calculăm așteptarea din momentele înscrierii și preluării jobului. Logurile structurate includ `trace_id`. O legătură configurată în Grafana deschide din Loki traseul corespunzător în Jaeger. Atributele conțin timpi, identificatori tehnici și rezultate de etapă. Textul articolului, promptul și credențialele rămân în afara telemetriei. Hermes și Athena păstrează trasee locale independente. Verificarea urmărește un job de test de la import până la persistența rezultatului, inclusiv trecerea din API în worker. [Propagarea contextului](https://opentelemetry.io/docs/concepts/context-propagation/) · [Export OTLP din Alloy](https://grafana.com/docs/alloy/latest/reference/components/otelcol/otelcol.exporter.otlp/)

### Promovare, izolare și recuperare

- **Mediul conectat.** GitHub Actions construiește release-ul, iar promovarea unei versiuni actualizează separat configurația de deployment. Argo CD sincronizează migrațiile și manifestele aprobate. Un eșec oprește avansarea și păstrează logurile și ultima revizie cunoscută. Revenirea codului se face printr-o revizie Git nouă, care restabilește digesturile anterioare. [Sincronizarea automată Argo CD](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- **Mediul Athena izolat.** Consola, Git-ul, Argo CD și stocarea de backup sunt locale segmentului. Pachetul autentificat de software intră prin procedura autorizată. GitHub și GHCR alimentează numai pregătirea conectată. În segmentul izolat, importul în containerd se execută înainte ca Argo CD să pornească imaginile cu `imagePullPolicy: Never`. Acest pachet are alt inventar și alte chei decât ZIP-ul de articole.
- **Limite operaționale.** Formularele folosesc roluri dedicate, medii explicite și intrări validate. Secretele se furnizează din spațiul local de administrare. Identitățile Hermes, cheile și volumele Oracle se refolosesc la reluare. Pruning-ul automat pentru obiecte de stocare este dezactivat. O migrare incompatibilă intră în procedura verificată de restaurare Oracle.
- **Verificări.** Pentru instalare se urmăresc `Accepted` și `Programmed` pe gateway și `Accepted` și `ResolvedRefs` pe rute. După readiness, două probe din browser verifică autentificarea și API-urile. Un test separat parcurge ZIP-ul semnat și inferența GPU, iar testele negative confirmă izolarea și refuzul unui pachet alterat.

## Ordinea implementării

1. Validăm din nou instalația existentă și aplicăm corecția schemei de extracție Athena. În cluster, Ollama 0.15.6 a respins schema curentă, iar o schemă de generare fără cele două expresii regulate incompatibile a produs o afirmație validă pe RX 9070 XT. Validarea strictă în Python rămâne etapa obligatorie după generare.
2. Adăugăm un release de platformă pentru Traefik și chart-urile aplicațiilor primesc rute opționale. Validăm cele două hostname-uri și politicile Calico lângă accesul existent. Listener-ele, starea rutelor și probele de autentificare fac parte din test.
3. Trecem `/api` direct prin Traefik după ce testele confirmă limitele de transfer și funcționarea interfețelor. În profilul local folosim un singur port-forward al gateway-ului. Accesul prin LAN se va proiecta separat dacă va fi solicitat.
4. Instalăm consola de management, configurăm șabloanele Ansible pentru noduri și adăugăm fluxul de build și promovare în Git. Argo CD preia aplicarea release-urilor. Verificăm formularul de instalare, reluarea fără pierdere de date și un upgrade cu volumele Oracle păstrate.
5. Legăm importul offline, backupul RMAN, restaurarea de test și metricile de aceleași formulare. Pentru loguri, provocăm o eroare într-un job de test și verificăm în Grafana că mesajul poate fi găsit după ID inclusiv după repornirea workerului. Validăm un release Athena cu rețeaua externă indisponibilă, inclusiv sincronizarea din Git-ul intern și încărcarea modelului.

Verificarea finală include și rute respinse din namespace-uri neautorizate, acces blocat din Hermes către Athena, lipsa ieșirii Athena către internet, accesul la ZIP exclusiv prin API și inferența pe placa discretă. Pentru o măsurătoare se păstrează versiunile, configurația și rezultatele, astfel încât performanța să poată fi comparată între release-uri.

## Colectarea și transferul

În **Surse → Adaugă sursă**, administratorul poate introduce adresa unui site. Hermes înregistrează domeniul și, pentru un hostname fără prefixul www, varianta www. Workerul verifică un flux RSS sau Atom declarat de pagină. Pentru liste HTML trimite modelului local cel mult 32 de linkuri candidate și acceptă numai titluri prezente în pagină. Workerul programează extragerea articolelor cu Trafilatura și revizitează sursa la intervalul ales, inițial o oră. Paginile care construiesc lista exclusiv prin JavaScript necesită altă metodă de colectare. Configurarea manuală rămâne disponibilă. [Profilul de inferență al laboratorului](GPU.md) · [Comparația modelelor](EVALUATION.md)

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

În profilul independent cu `labKeycloak: false`, conturile locale au rolurile admin, analist și cititor. API-ul verifică rolurile la fiecare modificare. Parolele folosesc scrypt cu sare aleatorie. Conturile se creează prin podul temporar de administrare. HTTP Basic se utilizează prin port-forward pe loopback pentru laborator. Un sistem instituțional necesită integrare de identitate și transport securizat adecvat mediului. Auditul este local. Păstrarea și protecția copiilor de siguranță sunt responsabilități operaționale separate.
