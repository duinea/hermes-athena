# Prompt de actualizare pentru Codex — Kubernetes upstream

**Decizie a utilizatorului: Kubernetes standard (K8s), fără Docker și fără K3s.** Acest mesaj este pentru continuarea unui proiect care a pornit după o versiune anterioară a specificației Hermes/Athena.

Citește integral `HERMES_ATHENA_CODEX_PROMPT.md` revizia 2 și `KUBERNETES_STANDARD.md`, apoi inspectează repository-ul și instrucțiunile lui. Actualizează implementarea și documentația existente pentru standardul de mai jos, păstrând munca utilizatorului și toate cerințele funcționale.

## Standard obligatoriu

- Kubernetes upstream provisionat cu `kubeadm`, runtime `containerd` cu CRI activ și CNI Calico compatibil cu versiunea aleasă.
- Helm pentru deploy; chart-uri independente în `deploy/helm/hermes/` și `deploy/helm/athena/`.
- Buildah pentru imagini OCI din `Containerfile`, Skopeo pentru copiere/verificare și import explicit în containerd. Fără dependență de Docker Engine, Docker Desktop, Docker Compose, socket Docker sau Testcontainers cu backend Docker.
- Nu folosi K3s, k3d, kind sau un cluster ascuns bazat pe Docker ca substitut pentru configurația cerută.
- Toate componentele Hermes și Athena rulează în Kubernetes: UI, API, workers, Oracle și Ollama. Nu muta Ollama pe host și nu adăuga fallback cloud.
- OS-ul, driverele, kubelet și containerd sunt prerechizite ale nodului. Verifică separat accesul GPU real în podul Ollama; prezența RX 9070 XT în calculator nu dovedește accesul ei într-o VM Linux.

## Ce trebuie să modifici

1. Identifică fișierele și instrucțiunile bazate pe Compose sau servicii manuale pe host. Înlocuiește workflow-ul de rulare cu Helm/Kubernetes. Nu șterge date, volume sau un cluster existent pentru această schimbare.
2. Creează chart-uri reale, cu values/schema, Deployments, Services, ConfigMaps, Secrets referite, ServiceAccounts, NetworkPolicies, probes și requests/limits.
3. Configurează Oracle în StatefulSet-uri separate, fiecare cu o replică și PVC propriu. Configurează Ollama numai în Athena, cu model persistent, resursă GPU AMD verificată și rollout fără a solicita două GPU-uri.
4. Definește stocarea locală de laborator: local PV-uri statice, `nodeAffinity`, StorageClass `kubernetes.io/no-provisioner`, `WaitForFirstConsumer`, politică `Retain` și PVC-uri independente. Documentează backup/restaurare și posibilitatea unui CSI în producție.
5. Folosește namespace-urile `hermes` și `athena` în laborator, cu default-deny și reguli explicite. Instalarea în clustere distincte trebuie să fie posibilă fără modificarea codului aplicațiilor. Namespace-urile nu sunt un air gap.
6. Menține transferul exclusiv prin pachete semnate. Nu adăuga API, broker, Oracle, bucket sau PVC comun între aplicații.
7. Păstrează durable outbox, lease/retry, staging, versiunile articolelor și idempotența la restartul podurilor.
8. Creează Job-uri explicite de migrare, cu controlul concurenței. Nu confunda rollback-ul Helm cu restaurarea bazei de date.
9. Pregătește `values-offline.yaml` pentru Athena, imagini/model preîncărcate și `imagePullPolicy: Never`. Include imaginile necesare inițializării și testelor, nu doar cele de runtime. Tratează DNS-ul, traficul nodului și browserul separat în verificarea offline.
10. Actualizează README, documentația Kubernetes/GPU/offline/backup, scripturile de build/deploy și raportul de stare. Comenzile standard nu trebuie să invoce Docker sau K3s.

## Ce trebuie păstrat

Păstrează extragerea cu dovezi, graful interactiv, comparația cu referințe read-only, separarea datelor sintetice de cele reale, prevenirea autoreconfirmării și formula de susținere `M/A` separată de acoperirea `C/A`. Nu transforma scorul de susținere într-o probabilitate de adevăr.

## Verificare și continuare

Rulează verificările disponibile: teste software, build OCI, `helm lint`, `helm template`, validare API server dacă există cluster, apoi deploy real în contextul de dezvoltare autorizat. Verifică Oracle, persistența la restart, independența aplicațiilor, deny rules, inferența GPU în pod și profilul offline.

Verifică explicit contextul și namespace-ul înaintea mutațiilor. Nu instala drivere, nu reseta clusterul și nu modifica firewall-ul global fără autorizarea necesară. Un bootstrap care necesită privilegii trebuie pregătit concret și documentat; dacă mediul îl blochează, continuă lucrările independente.

Lipsa Kubernetes sau GPU în mediul tău se raportează ca verificare neexecutată, nu justifică revenirea la Compose, K3s sau Ollama pe host. Nu pretinde că randarea chart-urilor dovedește un deploy funcțional.

Actualizează `docs/IMPLEMENTATION_STATUS.md` cu modificările, comenzile executate, rezultatele și blocajele. După actualizarea infrastructurii, continuă fluxul MVP conform specificației principale; nu te opri la un plan sau la schimbarea termenilor din README.
