# Hermes și Athena

Două aplicații web în română pentru colectarea articolelor și examinarea afirmațiilor din text. Hermes păstrează versiunile în Oracle și exportă pachete Ed25519. Operatorul transferă fișierul. Athena îl verifică, îl publică în propria bază Oracle și programează analiza locală cu Ollama. Graful duce de la afirmație la citatul exact și la versiunile referințelor folosite.

**Stadiul verificării.** Există cod, migrații, două interfețe construite, chart-uri Helm și teste executabile. Verificarea integrală pe cluster, persistența Oracle și inferența GPU în pod necesită un nod kubeadm accesibil. Rezultatele măsurate și probele rămase sunt în [raportul de implementare](docs/IMPLEMENTATION_STATUS.md).

## Acces în laboratorul conectat

Deschide [Hermes](http://hermes.localhost:8088/) sau [Athena](http://athena.localhost:8088/). Keycloak afișează formularul aplicației și te întoarce la pagina cerută. Conturile și rolurile se administrează în domeniul aplicației din [consola Keycloak](http://auth.localhost:8088/admin/).

## Pornire în profilul independent

Urmează pașii de [bootstrap, stocare, secrete și pregătire a imaginilor](docs/KUBERNETES.md). Aceștia includ instalarea administrativă a nodului Linux, containerd cu CRI, Calico, pregătirea PV-urilor, build cu Buildah, transfer cu Skopeo, import în containerd și verificarea modelului local. Pe Windows se poate lucra cu sursele și instrumentele client. Identificarea GPU în sistemul Windows nu stabilește accesul din nodul Linux.

După ce există namespace-urile, imaginile încărcate, modelul pregătit, cheile distribuite separat și valorile fiecărui release, setează `CTX` la contextul kubeadm autorizat. Comenzile pornesc și migrațiile Oracle ca Job separat:

```sh
bash scripts/deploy.sh hermes "$CTX" /media/software/apps/hermes/images.json /private/hermes.yaml
bash scripts/deploy.sh athena "$CTX" /media/software/apps/athena/images.json /private/athena.yaml -f deploy/helm/athena/values-offline.yaml
bash scripts/provision-user.sh hermes "$CTX" operator admin
bash scripts/provision-user.sh athena "$CTX" operator admin
```

Pornește port-forward-urile în două terminale separate:

```sh
kubectl --context "$CTX" -n hermes port-forward --address 127.0.0.1 svc/ui 8101:8080
kubectl --context "$CTX" -n athena port-forward --address 127.0.0.1 svc/ui 8102:8080
```

Deschide [Hermes](http://127.0.0.1:8101) și [Athena](http://127.0.0.1:8102). Conturile sunt locale fiecărei aplicații. Configurațiile sunt în [chart-ul Hermes](deploy/helm/hermes) și [chart-ul Athena](deploy/helm/athena). Exemplele variabilelor sunt în [Hermes](apps/hermes/.env.example) și [Athena](apps/athena/.env.example).

## Primul articol

1. În **Hermes → Surse**, adaugă publicația, domeniile exacte permise, tipul și, dacă există, URL-ul RSS publicat de sursă. Activează sursa. **Colectare** permite înscrierea manuală a URL-ului. Pentru RSS, CronJob-ul verifică sursele scadente în fiecare minut.
2. Urmărește jobul și deschide versiunea din **Articole**. Vei găsi textul, hash-ul, originea și timpii disponibili. În **Exporturi** generează lotul, așteaptă starea disponibilă și descarcă ZIP-ul.
3. În **Athena → Importuri**, încarcă fișierul din stația operatorului. Athena verifică trust store-ul, schema, semnătura și conținutul. În **Documente** găsești revizia și rulările de analiză. Un job poate fi relansat după remedierea unei erori.
4. Adaugă în **Referințe** o înregistrare versionată cu proveniență și justificare. Pentru scenariul sintetic folosește exemplul dedicat din secțiunea următoare. În **Graf**, caută o entitate și deschide o muchie pentru a vedea afirmația, fragmentul și acoperirea. Din inspector sau coada de revizie poți confirma ori respinge interpretarea. O revizie manuală și o referință nouă generează evaluări cu istoric.
5. Când modelul lipsește, verifică **Stare AI** și **Joburi**. După pregătirea modelului în pod, relansează analiza. Nicio cerere de colectare și niciun import de știri nu instalează modele.

## Scenariul sintetic reproductibil

Generează chei de dezvoltare în două directoare independente în afara Git și instalează numai cheia publică în trust store-ul Athena de test. Comanda de mai jos semnează un fixture de acceptanță pe stația de pregătire.

```sh
python -m packages.transfer_contract keygen --private-dir /private/hermes-sign --trust-dir /private/athena-trust --key-id demo
python -m scripts.demo_package /private/rol-sintetic.zip --private-key /private/hermes-sign/demo.pem --key-id demo
python -m packages.transfer_contract verify /private/rol-sintetic.zip --trust-dir /private/athena-trust
```

Încarcă [referința sintetică](fixtures/evaluation/reference.json) în Athena, apoi ZIP-ul. Datasetul este `demo:roles`. Pentru extracția adnotată în test, afirmația „Ana Munte ... este director la Institutul Alun” are doi identificatori, o dată și două verificări susținute. Modelul real poate răspunde diferit. Consultă [politica de evaluare](docs/SCORING.md).

## Migrare și oprire

La schimbarea schemei, mărește `migrationRevision` în valorile site-ului și rulează din nou comanda deploy a aplicației respective. Jobul verifică istoricul și serializează migrațiile. Într-un laborator în care poți întrerupe serviciul, pentru oprire păstrând datele suspendă programarea Hermes, oprește API-urile și workerii la finalul lucrărilor și scalează Oracle la zero. De exemplu, pentru **Hermes**:

```sh
kubectl --context "$CTX" -n hermes patch cronjob schedule -p '{"spec":{"suspend":true}}'
kubectl --context "$CTX" -n hermes scale deploy/api deploy/ui deploy/worker --replicas=0
kubectl --context "$CTX" -n hermes scale sts/oracle --replicas=0
```

Pentru Athena se scalează `deploy/api deploy/ui deploy/worker deploy/ollama` și `sts/oracle` în namespace-ul ei. Pentru repornire restaurează replica Oracle, așteaptă readiness, apoi restaurează deploymenturile la o replică și, pentru Hermes, `suspend=false`. Procedura pentru backup rece și restore separat este în [ghidul Kubernetes](docs/KUBERNETES.md).

## Teste și documentație

```sh
python -m venv .venv
# Activează mediul Python 3.12 al proiectului.
python -m pip install -r requirements.lock
python -m pytest -q -rs
```

* [Teste UI și Playwright](tests/ui/README.md)
* [Teste Oracle, transfer și benchmark](docs/EVALUATION.md)
* [Arhitectură și modelul de date](docs/ARCHITECTURE.md)
* [Contractul semnat](docs/TRANSFER_PROTOCOL.md)
* [Profil offline și probe de rețea](docs/OFFLINE_DEPLOYMENT.md)
* [Inferență și verificarea GPU](docs/GPU.md)
* [Licențe și descărcări](docs/LICENSES.md)

