# Starea implementării — 4 decembrie 2026

**Codul și verificările locale sunt disponibile. Acceptanța integrală în Kubernetes rămâne deschisă.** În această sesiune nu a fost disponibil un context către un cluster kubeadm. Nu există un rezultat de integrare Oracle sau o măsurătoare GPU în pod.

## Specificații și diferențe identificate

Am citit integral `KUBERNETES_STANDARD.md`, `CODEX_KUBERNETES_MIGRATION_PROMPT.md` și specificația funcțională transmisă ca atașament. Cele două atașamente primite au SHA-256 identic `f1f71192e2e5d5620f2a49986ecb78091c6625ba7f775d7b4a85e2de2023260d`. La inspecția finală, directorul proiectului conținea fișierul de pornire `HERMES_ATHENA_CODEX_PROMPT.md.txt` de 389 B. Fișierul separat cu numele exact `HERMES_ATHENA_CODEX_PROMPT.md` descris drept revizia 2 nu era prezent. Documentul reatașat păstrează vechile cerințe de infrastructură. Am aplicat instrucțiunea explicită a utilizatorului privind prevalența standardului Kubernetes; nu am inventat conținut pentru revizia absentă.

| Diferență | Implementare |
|---|---|
| Rulare și build din specificația inițială | Două chart-uri Helm, kubeadm upstream, containerd cu CRI, Calico, Containerfiles pentru Buildah, transport și inspectare Skopeo. |
| Runtime AI pe host în proiectarea inițială | Ollama în Athena, Service ClusterIP, profil GPU cu o placă și rollout Recreate. Profilul CPU este o alegere explicită pentru cluster. |
| Separarea serviciilor și a datelor | Namespace-uri, conturi, politici, volume și două instanțe Oracle independente. Transferul de știri folosește exclusiv fișierul semnat. |
| Volume și reluare după întrerupere | Local PV, node affinity și Retain; migrare prin Job, outbox atomic, lease cu token de proprietate, încercări persistente și staging privat. |
| Identitatea și proveniența | Emitent/dataset fixate în Oracle Hermes, cheia și membrii lotului fixați la rezervare; verificare articol/sursă/dataset între pachete, istoric de revizii și de decizii. |
| Funcționarea offline | Imagini selectate prin digest, inventar după build, model preluat și verificat, volum de model separat, profil Athena Never și verificări distincte pentru poduri, runtime și browser. |

La prima inspecție proiectul conținea un fișier de pornire, fără cod și fără istoric Git. S-a inițializat repository-ul. Înainte de primirea standardului nou, inspecția vechiului mediu a executat `docker desktop start --timeout 60`, care a raportat inițializare. Nu s-au construit sau rulat componente ale proiectului prin acel runtime. Verificarea read-only ulterioară prin CIM a găsit zero procese și servicii Windows cu numele Docker. Scripturile de build/deploy livrate folosesc Buildah, Skopeo și containerd.

## Implementat în aplicații

Hermes include administrarea surselor, colectare HTML/RSS cu controale de domeniu/IP/redirect și robots.txt, istoric de articole, outbox, semnare Ed25519 și redescărcare. Athena include centru de import, publicare atomică, documente și joburi, adaptor Ollama local, prompt și schemă versionate, mențiuni cu offseturi Unicode, integrarea referințelor de dezvoltare, decizii corectabile și graf Cytoscape paginat. Scorurile M/A și C/A, martorii opuși și versiunile evaluărilor se păstrează separat. Proiectul include conturi cu roluri, audit și benchmark pentru corpus adnotat.

Regulile automate de validare semantică acoperă un vocabular românesc restrâns. Restul propunerilor necesită verificarea citatului de către analist înainte de punctare. Similaritatea textuală servește căutării. Persoanele omonime fără identificatori nu se unesc automat. Recunoașterea automată a republicărilor este limitată la text identic; pentru proveniențe derivate se folosesc și hash-urile declarate ale originilor. Integrarea guvernamentală rămâne un contract read-only documentat.

## Teste unitare și contract

`python -m pytest -q -rs` în Python 3.12.14 a produs **58 trecute, 3 omise**. Cele trei teste omise sunt integrarea Oracle Hermes, integrarea Oracle Athena și transferul de la articol public între cele două release-uri. Starlette TestClient a emis un avertisment de deprecere pentru un alias AnyIO. `python -m pip check` a trecut. Compilarea modulelor Python a trecut.

S-au executat Ed25519 real, verificarea manifestului, JSON Schema, citirea limitată a ZIP-ului, respingerea cheilor necunoscute și a conținutului modificat, ancorarea Unicode, politica de comparabilitate, separarea dataseturilor și un traseu sintetic de la pachet semnat până la evaluarea cu referință. Ultimul test injectează rezultatul extracției. Formula a dat 50/100 și acoperire 75% în cazul cu două verificări susținute din patru și trei verificări acoperite.

## Interfețe și Playwright

Ambele `npm run build` au trecut cu TypeScript și Vite. Rularea din `tests/ui` cu `PLAYWRIGHT_CHANNEL=chrome` și `npm test` a produs **4 teste trecute, 2 live omise**. Printre acțiunile verificate sunt încărcarea ZIP, clickul pe nod și muchie, evidențierea după un emoji și consultarea referinței. Cele patru teste folosesc API interceptat cu fixtures. Testele live solicită conturi și port-forward către serviciile reale.

## Chart-uri

`scripts/validate-charts.ps1 -Helm <helm.exe> -Kubeconform <kubeconform.exe>` a executat Helm 3.22.1 lint strict, randare și Kubeconform 0.7.0 strict cu schema Kubernetes 1.36.0. Pentru imaginile locale încă neconstruite s-au furnizat digesturi de fixture exclusiv la randare.

| Profil | Resurse valide | Invalide / erori / omise |
|---|---:|---|
| Hermes | 29 / 29 | 0 / 0 / 0 |
| Athena GPU | 39 / 39 | 0 / 0 / 0 |
| Athena CPU offline | 39 / 39 | 0 / 0 / 0 |

În profilul offline s-a verificat și valoarea Never pentru politicile de pull. ShellCheck a trecut la severitatea warning pentru cele 11 scripturi Bash.

## Build OCI și deploy real

**Neexecutate.** Windows 11 Pro build 26300, Ryzen 7 9800X3D, RX 9070 XT, aproximativ 31 GiB RAM fizici. Clientul kubectl nu are context configurat. Buildah, Skopeo și un nod Linux cu kubeadm/containerd nu sunt disponibile pe această gazdă. Pachetele OCI specifice aplicațiilor, inventarul digesturilor rezultate din build și admiterea de către API server urmează să fie produse pe laborator. Comenzile de pregătire, server-side dry-run și instalare sunt în [ghidul Kubernetes](KUBERNETES.md).

## Integrare Oracle

**Neexecutată.** Există migrații, două StatefulSet-uri și trei teste opt-in pentru serviciile reale. După instalare, rulează comenzile din [evaluare](EVALUATION.md). Acestea verifică inclusiv recollectarea, textul și proveniența în Oracle, publicarea întreruptă, ordinea inversă și trei importuri ale aceluiași fișier. Conectarea Thin, executarea SQL și timpii de procesare trebuie confirmați în podurile reale.

## Persistență după restart și restaurare

**Neexecutate.** Pe release-uri de laborator cu o revizie cunoscută, `bash scripts/check-persistence.sh hermes "$CTX" REVISION_ID` și `bash scripts/check-persistence.sh athena "$CTX" DOCUMENT_ID` repornesc intenționat StatefulSet-ul indicat și compară UID-ul podului, PV-ul și hash-ul documentului. Testul de restore necesită o copie consistentă și o destinație separată. Procedura este în ghidul Kubernetes.

## Inferență locală reală

**Neexecutată.** A fost pregătit modelul Qwen2.5 7B Instruct Q4_K_M la `%LOCALAPPDATA%/HermesAthena/artifacts/model`. Manifestul și cele cinci bloburi însumează **4.683.088.190 de octeți** și au trecut verificarea de digest și dimensiune. Digestul manifestului este `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`. Pe Linux se copiază conținutul în volumul bundle. Analiza și benchmark-ul se rulează în podul Athena după încărcarea modelului. Nu s-au măsurat acuratețea, latența LLM sau viteza de procesare.

## Accelerare GPU în pod

**Neexecutată.** Windows identifică RX 9070 XT, driver 32.0.32029.2010. Rămân de confirmat accesul Linux la placă, driverul, device plugin-ul, resursa allocatable, backendul activ și memoria utilizată în timpul inferenței. Comanda este `bash scripts/gpu-check.sh "$CTX"`, completată cu măsurarea din [ghidul GPU](GPU.md).

## Izolarea rețelei

**Neexecutată în cluster.** Au fost validate schemele politicilor. `bash scripts/verify-network.sh "$CTX"` exercită accesul permis și cel respins între aplicații, adrese externe, DNS și browserul din pod. Pentru host și stația operatorului sunt necesare probe independente.

## Funcționarea offline

**Neexecutată integral.** Pe nodul izolat se încarcă imaginile în containerd, se verifică podurile cu profilul Never, apoi se oprește Hermes și se urmăresc importul, analiza și graful Athena. Verificările pentru nod, poduri și browser sunt în [procedura offline](OFFLINE_DEPLOYMENT.md). Un benchmark științific necesită și un etalon real cu revizie umană independentă.

