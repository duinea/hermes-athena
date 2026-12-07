# Laborator kubeadm

## Mediul observat pe 4 decembrie 2026

Windows 11 Pro 10.0.26300, Ryzen 7 9800X3D, 8 nuclee / 16 procesoare logice, 31,1 GiB RAM fizici, aproximativ 16,9 GiB liberi la inspecție. Pe C: erau disponibili aproximativ 747 GiB. Windows raportează RX 9070 XT, driver 32.0.32029.2010. Clientul kubectl este v1.36.1. `kubectl config get-contexts` a returnat o listă goală. Nu există nod Linux kubeadm accesibil sau executabile locale utilizabile pentru Buildah, Skopeo, kubeadm și containerd. Helm v3.22.1 a fost găsit în directorul temporar de instrumente. Starea driverului și cantitatea de RAM disponibile într-o VM se măsoară în VM.

## Pregătirea nodului

Administratorul pregătește un nod Linux x86-64 dedicat, nativ sau virtualizat, cu spațiu pentru imagini, două volume Oracle de 32 GiB, fișierele aplicațiilor, model și backup extern. Pentru GPU trebuie prezentat dispozitivul în Linux. Se verifică pe nod:

```sh
uname -a
cat /etc/os-release
lscpu
free -h
df -h
lsblk -o NAME,TYPE,SIZE,FSTYPE,MOUNTPOINTS
swapon --show
stat -fc %T /sys/fs/cgroup
containerd --version
kubeadm version -o short
kubectl version --client
crictl --runtime-endpoint unix:///run/containerd/containerd.sock info
ctr plugins ls
ip route
```

Ținta de laborator este Kubernetes v1.36.1, kubelet și kubeadm la aceeași versiune, containerd 2.x cu CRI activ, cgroup v2/systemd și Calico v3.33.1. Matricea Calico include Kubernetes 1.36. Pentru un nod nou instalați pachetele semnate pentru distribuția Linux și fixați reviziile exacte ale pachetelor în inventarul nodului. Includeți runc, pluginurile CNI și cri-tools. Configurați `SystemdCgroup = true` în secțiunea runc corespunzătoare versiunii containerd, endpointul CRI explicit în `/etc/crictl.yaml` și driverul kubelet din fișierul furnizat. Verificați modulele overlay și br_netfilter, IPv4 forwarding, memoria swap conform politicii kubelet, porturile de control plane și rutele. CIDR-urile pentru poduri și servicii trebuie să fie libere pe nod și în rețeaua locală. Ghidul platformei explică prerechizitele administrative. [kubeadm](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/install-kubeadm/) · [containerd și kubelet](https://kubernetes.io/docs/setup/production-environment/container-runtimes/) · [Calico](https://docs.tigera.io/calico/latest/getting-started/kubernetes/requirements)

Pe o stație Linux conectată, cu kubeadm v1.36.1, Buildah, Skopeo și Python 3, pregătiți artefactele. Aceste comenzi descarcă imagini, dependențe și, explicit, modelul. Profilul CPU se generează schimbând `gpu` în `cpu` în ambele comenzi relevante. Verificați termenii înainte de descărcarea Oracle și Qwen.

```sh
bash scripts/prepare-platform.sh /media/software/platform gpu
bash scripts/build-images.sh hermes /media/software/apps
bash scripts/build-images.sh athena /media/software/apps gpu
python3 scripts/fetch-model.py /media/software/model
```

Folosiți directoare externe curate pentru fiecare versiune. Copiați inventarele, comenzile, licențele, chart-urile și software-ul pe mediul autorizat. Confirmați integritatea inventarelor printr-un canal controlat separat. Tagurile de registru `docker://` sunt transportul OCI al Skopeo. Imaginile sunt construite cu Buildah. Se păstrează digestul intrării și cel al manifestului rezultat după conversia OCI.

Pe nodul alocat, cu permisiunile administratorului, încărcați imagini în containerd. Configurați sandbox image din containerd pentru exact imaginea `pause` înregistrată în `platform.tsv`. Verificați cu `crictl info` și lista de imagini. Într-un cluster deja instalat se omite inițializarea și se verifică compatibilitatea cu nodul și contextul autorizat.

```sh
bash scripts/load-platform.sh /media/software/platform
bash scripts/load-images.sh /media/software/apps/hermes
bash scripts/load-images.sh /media/software/apps/athena
crictl images --digests
kubeadm init --config /media/software/platform/kubeadm.yaml
```

Instalați kubeconfig-ul nou în contul administratorului cu mod 0600. Notați numele contextului și valoarea etichetei `kubernetes.io/hostname`. Comenzile următoare sunt pentru un **cluster nou de laborator**. Revizuiți manifestul Calico, inclusiv CIDR pentru pool, în raport cu rutele mediului. În exemplu `CTX` este contextul upstream pe care administratorul l-a confirmat. `NODE` este numele nodului unic.

```sh
kubectl config get-contexts
test "$(kubectl config current-context)" = "$CTX"
kubectl --context "$CTX" get nodes --show-labels
kubectl --context "$CTX" apply -f /media/software/platform/calico.yaml
kubectl --context "$CTX" taint node "$NODE" node-role.kubernetes.io/control-plane:NoSchedule-
kubectl --context "$CTX" wait --for=condition=Ready node/"$NODE" --timeout=10m
kubectl --context "$CTX" -n kube-system get pods -o wide
kubectl --context "$CTX" create namespace hermes
kubectl --context "$CTX" create namespace athena
```

În profilul GPU aplicați în `kube-system` manifestul AMD pregătit, după verificarea Linux/driver/devices descrisă în GPU.md. În producție se folosesc clustere distincte. Fiecare chart poate fi instalat singur.

## Stocare și credențiale

Pe nodul de laborator, administratorul alocă directoare **noi** sau discuri montate în aceste căi. Nu schimbați proprietarul unui director Oracle existent fără a-i verifica proveniența.

```sh
install -d -m 0750 -o 54321 -g 54321 /srv/hermes-athena/{hermes,athena}/oracle
install -d -m 0750 -o 10001 -g 10001 /srv/hermes-athena/{hermes,athena}/data
install -d -m 0750 -o 10001 -g 10001 /srv/hermes-athena/athena/models
install -d -m 0755 /srv/hermes-athena/athena/bundle
cp -R /media/software/model/. /srv/hermes-athena/athena/bundle/
chmod -R a+rX /srv/hermes-athena/athena/bundle
```

Structura bundle conține exclusiv bloburi și manifeste publice ale modelului. Chart-ul montează directorul de pregătire read-only în Job-ul de încărcare. Luați în calcul cotele și spațiul real pe disc, inclusiv loguri și arhive. Capacitatea declarată a unui local PV nu implementează singură o cotă de filesystem.

Operatorul folosește un mediu de administrare cu pachetul de transfer instalat. Cheia Ed25519 se generează o singură dată. Cheia publică se verifică și se transportă separat în mediul Athena.

```sh
python -m packages.transfer_contract keygen --private-dir /private/hermes --trust-dir /private/athena-trust --key-id dev-1
bash scripts/create-db-secrets.sh hermes "$CTX" /private/hermes/dev-1.pem dev-1
bash scripts/create-db-secrets.sh athena "$CTX" /private/athena-trust/dev-1.pem dev-1
```

Scriptul creează trei parole aleatoare per namespace direct din stdin. Secretele sunt denumite `oracle-admin`, `oracle-owner`, `oracle-runtime` și `transfer-keys`. Backupul secretelor și restricționarea accesului la API/etcd intră în administrarea clusterului. Bootstrap folosește SYSTEM exclusiv în init containerul Jobului de migrare. Proprietarul schemei creează obiectele și acordă privilegiile de tabel. API-ul, workerul și schedulerul folosesc contul RUN. Provisionarea conturilor aplicației folosește un pod administrativ interactiv temporar. Exemplul presupune câte un namespace dedicat per aplicație.

## Instalare și acces

Scrieți fișiere separate `/private/hermes.yaml` și `/private/athena.yaml`. Ambele conțin `node: NUMELE_NODULUI`. Hermes are și `producerId: UUID` stabil, generat o dată cu `python3 -c 'import uuid; print(uuid.uuid4())'`, `keyId: dev-1` și `dataset: real` sau, pentru o instalare separată de test, `dataset: "demo:laborator"`. Păstrați setările producătorului alături de backup. În valori, `serviceIPs` rezervă adrese distincte libere din Service CIDR. Verificați-le înainte de instalare prin `kubectl get services -A -o wide`. Pentru CPU pregătiți imaginile CPU și adăugați `-f deploy/helm/athena/values-cpu.yaml` la comanda Athena.

```sh
bash scripts/deploy.sh hermes "$CTX" /media/software/apps/hermes/images.json /private/hermes.yaml
bash scripts/deploy.sh athena "$CTX" /media/software/apps/athena/images.json /private/athena.yaml -f deploy/helm/athena/values-offline.yaml
kubectl --context "$CTX" -n hermes logs job/migrate-v1 -c migrate
kubectl --context "$CTX" -n athena logs job/load-qwen25-14b-7cdf5a01
kubectl --context "$CTX" get pvc -A
kubectl --context "$CTX" get pv
bash scripts/provision-user.sh hermes "$CTX" operator admin
bash scripts/provision-user.sh athena "$CTX" operator admin
```

În laboratorul cu Keycloak folosiți [Hermes](http://hermes.localhost:8088/) și [Athena](http://athena.localhost:8088/). Administrarea conturilor este descrisă în [arhitectură](ARCHITECTURE.md#autentificare-prin-keycloak). Pașii cu `provision-user.sh` și port-forward separat se aplică profilului independent. Executați fiecare port-forward într-un terminal dedicat.

```sh
kubectl --context "$CTX" -n hermes port-forward --address 127.0.0.1 svc/ui 8101:8080
kubectl --context "$CTX" -n athena port-forward --address 127.0.0.1 svc/ui 8102:8080
```

Deschideți http://127.0.0.1:8101 și http://127.0.0.1:8102. Port-forward necesită drept de administrare explicit în Kubernetes. Autentificarea locală a consolei este verificată de API. Transferați ZIP-ul semnat prin descărcare și upload, între medii prin suportul aprobat.

La upgrade de imagine ori de schemă creșteți `migrationRevision`, de exemplu în `v2`. Un Job nou serializează DDL prin blocarea din Oracle. La eroare inspectați `kubectl describe job` și logurile fiecărui container. Comanda deploy execută validare server-side înainte de Helm. Pentru pornire fără model selectați explicit profilul CPU și `--set loadModel=false`; workerul afișează starea din Oracle. Pentru oprire temporară în laborator suspendați CronJob-ul Hermes și scalați deploymenturile și StatefulSet-ul doar din namespace-ul țintă la zero. Pentru repornire restaurați replicile la unu și reactivați CronJob-ul. Joburile încheiate rămân în istoric.

## Persistență, backup și restore

Pentru testul de independență folosiți `bash scripts/scale-lab.sh hermes "$CTX" stop` după descărcarea ZIP-ului, importați și analizați lotul în Athena, apoi `bash scripts/scale-lab.sh hermes "$CTX" start`. Scriptul operează numai resursele aplicației alese în namespace-ul confirmat, păstrează PV-urile și așteaptă readiness la repornire.

Fiecare chart creează propriul StorageClass local, PV cu node affinity, PVC prelegat și politica Retain. PV/PVC au și adnotarea Helm keep. Verificați starea Bound și UID-urile înainte de teste. Un singur nod reprezintă un singur domeniu de avarie. Pentru un cluster cu CSI, înlocuiți resursele locale cu aprovizionarea per aplicație și validați consistența snapshoturilor la nivel Oracle.

Într-un laborator cu date de test, notați din API ID-urile versiunilor, hash-ul textului și numărul afirmațiilor. Reporniți cu `kubectl --context "$CTX" -n athena rollout restart sts/oracle`, apoi `rollout status sts/oracle`; comparați aceleași valori după readiness. Aceasta verifică reatașarea locală.

Pentru un backup rece reproductibil: suspendați colectarea, opriți API și worker, așteptați încheierea scrierilor și opriți ordonat instanța cu SQL*Plus local ca SYSDBA (`shutdown immediate`). Scalați StatefulSet la zero și așteptați dispariția podului înaintea copierii cu proprietari și permisiuni păstrate. Salvați separat oradata, directoarele de import/export, cheile, secretele, valorile Helm, imaginile și versiunea exactă Oracle, pe suport diferit. Alternativa în funcționare este RMAN cu backup complet, loguri de arhivă și controlfile conform politicii DBA. [Oracle Backup and Recovery](https://docs.oracle.com/en/database/oracle/oracle-database/26/bradv/)

Restaurați exclusiv într-un laborator separat cu discuri noi. Reconstituiți versiunea originală, proprietarii, fișierele și secretele, apoi porniți Oracle și aplicația. Verificați integritatea obiectelor și hash-urilor, conturile, idempotența reimportului și descărcarea exporturilor vechi. Reluarea migrării se face după validarea restore. Păstrați timpul și rezultatul testului. Helm rollback schimbă manifestele de workload; restaurarea datelor urmează procedura Oracle.
