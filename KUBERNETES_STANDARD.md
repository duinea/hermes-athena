# Hermes și Athena — standard de implementare Kubernetes

**Statut:** specificație pentru Codex, actualizată la 4 decembrie 2026. Documentul nu certifică un deployment, compatibilitatea GPU sau performanțe măsurate. Nu s-au instalat ori configurat servicii prin redactarea lui.

## 1. Decizia de platformă

Hermes și Athena vor rula în **Kubernetes upstream, instalat cu kubeadm**, folosind **containerd**, **Calico** și **Helm**. Toate componentele aplicațiilor din laborator, inclusiv bazele Oracle și serverul de inferență Ollama, vor fi workloaduri Kubernetes.

Nu se vor introduce dependențe de Docker Engine, Docker Desktop, Docker Compose, K3s, k3d sau kind. Construirea imaginilor OCI se face cu Buildah; Skopeo realizează copierea și inspectarea imaginilor. Un registru care găzduiește imagini compatibile nu presupune instalarea Docker Engine. Documentația unor furnizori utilizează comenzi Docker: implementarea va transpune cerințele imaginii în resurse Kubernetes și containerd, fără să copieze acea dependență.

| Responsabilitate | Alegere |
|---|---|
| Creare și administrare cluster | Kubernetes upstream, kubeadm, kubelet, kubectl |
| Runtime pentru poduri | containerd cu CRI activ |
| Rețea și politici | Calico, versiune compatibilă cu Kubernetes ales |
| Deployment aplicații | Două chart-uri Helm independente |
| Build și transfer imagini | Buildah + Skopeo, imagini OCI |
| Persistență dezvoltare | Local PersistentVolumes și PVC-uri separate |
| Date aplicații | Oracle, instanțe distincte în laborator |
| Inferență | Ollama în namespace-ul Athena |
| Acces GPU | Plugin AMD verificat pe configurația concretă |

Kubernetes utilizează un runtime compatibil CRI. Pe Linux, kubelet și containerd trebuie să aibă configurații compatibile pentru cgroups; pentru un host cu systemd se va verifica folosirea consecventă a acestui driver. Vezi [runtime-uri Kubernetes](https://kubernetes.io/docs/setup/production-environment/container-runtimes/) și [instalarea kubeadm](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/install-kubeadm/).

## 2. Topologie de laborator și preflight

Calculatorul disponibil are Ryzen 7 9800X3D, Radeon RX 9070 XT cu 16 GB VRAM și 32 GB RAM. Sistemul de operare nu este confirmat. Codex trebuie să inventarieze OS-ul, kernelul, spațiul SSD, driverele, memoria efectiv disponibilă și eventualele instalări existente înainte să propună pași de bootstrap.

Topologia inițială este un singur node Linux, care îndeplinește rolurile control plane și worker. Programarea workloadurilor pe control plane trebuie configurată explicit pentru acest laborator. Aceasta nu oferă disponibilitate ridicată; defectarea node-ului întrerupe ambele aplicații. Procedura kubeadm și limitările topologiei sunt descrise în [ghidul oficial](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/create-cluster-kubeadm/).

Dacă utilizatorul are Windows, Codex va documenta necesitatea unui mediu Linux potrivit pentru node. O VM Linux poate găzdui Kubernetes, dar accesul RX 9070 XT din VM nu se presupune. Inferența GPU în pod rămâne un criteriu de acceptare separat. Dacă passthrough-ul nu este disponibil, se poate verifica funcționalitatea cu un profil CPU în cluster, marcat explicit ca atare; nu se declară GPU funcțional și nu se mută implicit Ollama pe host. Instalarea altui OS sau schimbarea driverelor nu este o operațiune automată a aplicației.

În laborator vor exista namespace-uri `hermes` și `athena`, plus namespace-urile infrastructurii. În producție, aplicațiile se instalează în clustere distincte. Un cluster comun, chiar cu politici restrictive, nu este un air gap.

## 3. Încadrarea componentelor în Kubernetes

| Componentă | Resursă propusă | Observație |
|---|---|---|
| Frontend Hermes | Deployment + Service | Asseturi incluse în imagine |
| API Hermes | Deployment + Service | Acces doar la Oracle Hermes |
| Colector Hermes | Deployment worker | Lucrări durabile și retry limitat |
| Programarea colectării | CronJob sau scheduler unic | Evită executarea simultană accidentală |
| Oracle Hermes | StatefulSet, o replică + PVC | Bootstrap și migrații separate |
| Frontend Athena | Deployment + Service | Fără resurse web externe |
| API Athena | Deployment + Service | Import, căutare, graf și dovezi |
| Analiză Athena | Deployment worker | Un apel AI concurent; GPU-ul este alocat Ollama |
| Oracle Athena | StatefulSet, o replică + PVC | Date importate și rezultate analitice |
| Ollama Athena | Deployment, o replică + PVC | GPU exclusiv și model local fixat |
| Migrații și verificări | Job | Idempotente și observabile |
| Încărcare modele | Job controlat | Din artefacte verificate, înainte de analiza offline |

Nu se adaugă Kafka, Flink, service mesh sau o platformă completă de observabilitate ca prerechizite MVP. Coada durabilă poate rămâne în Oracle, cu identificatori unici, lease și procesare repetabilă. Baza guvernamentală viitoare se accesează printr-un adaptor read-only în mediul Athena; existența acelui serviciu extern autorizat nu presupune mutarea sau recrearea bazei guvernamentale.

## 4. Inferența AMD în cluster

Serverul Ollama este accesibil numai printr-un Service intern Athena. Nu se expune ca NodePort, LoadBalancer sau endpoint public și nu se folosește un serviciu de inferență de pe host drept arhitectură implicită.

Validarea urmărește lanțul complet: driver Linux compatibil, vizibilitatea device-urilor, pluginul AMD, resursa GPU publicată către scheduler, accesul din pod, încărcarea modelului și inferența reală. [Kubernetes documentează programarea GPU prin device plugins](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/); [pluginul AMD](https://github.com/ROCm/k8s-device-plugin) trebuie verificat pentru combinația concretă utilizată.

Documentația Ollama enumeră RX 9070 XT pentru Linux ROCm. Imaginile sale au variante ROCm și suport Vulkan, cu cerințe de acces la device-uri. Codex trebuie să fixeze o versiune și un digest testate și să documenteze backendul efectiv; tag-ul generic `rocm` nu demonstrează compatibilitatea unei versiuni. Surse: [hardware Ollama](https://docs.ollama.com/gpu), [cerințele imaginilor Ollama](https://docs.ollama.com/docker).

Matricea oficială [AMD GPU Operator](https://instinct.docs.amd.com/projects/gpu-operator/en/latest/index.html) nu enumeră RX 9070 XT la data verificării. Suportul pentru alte modele Radeon nu certifică placa utilizatorului. Operatorul complet nu devine obligatoriu; se preferă minimul necesar, demonstrat prin test.

Pentru o singură placă, podul de inferență solicită resursa GPU potrivită, de exemplu `amd.com/gpu: 1` când aceasta este resursa raportată de plugin. Nu se inventează fracții de GPU. Actualizarea Ollama trebuie să elibereze GPU-ul vechiului pod înainte de pornirea înlocuitorului, prin strategie Recreate sau rollout fără surge. Nu se pornesc două modele concurente în poduri care cer fiecare aceeași placă.

Excepțiile de acces la device-uri sau privilegiile pluginului se documentează punctual. Nu se acordă `privileged` tuturor aplicațiilor și nu se montează socketul containerd în podurile Hermes sau Athena. Dacă ROCm nu funcționează, se poate evalua o imagine Vulkan în cluster, cu aceleași probe de acceptare; nu se raportează accelerare doar pentru că endpointul HTTP răspunde.

## 5. Oracle, stocare și recuperare

Fiecare instanță Oracle din laborator are StatefulSet de o replică, serviciu intern, secrete proprii și PVC. Startup probe trebuie să permită inițializarea; readiness verifică disponibilitatea bazei, nu numai deschiderea portului. Migrațiile nu pornesc simultan din toate replicile API.

Oracle Free permite o instalare per mediu logic și limitează resursele bazei la două nuclee, 2 GB memorie și 12 GB date utilizator. Aceste limite nu sunt recomandări pentru mărimea PVC sau limita totală a podului; imaginea și fișierele sistemului consumă resurse suplimentare. Versiunea, imaginea, condițiile de utilizare și profilul de resurse trebuie verificate. Sursa: [restricții Oracle Free](https://docs.oracle.com/en/database/oracle/oracle-database/26/xeinl/licensing-restrictions.html).

Pentru node-ul unic se vor defini Local PersistentVolumes statice cu node affinity, PVC-uri distincte și politică de recuperare `Retain`. StorageClass-ul local folosește `kubernetes.io/no-provisioner` și `WaitForFirstConsumer`; directoarele/dispozitivele sunt pregătite explicit. Se verifică binding-ul și politica de ștergere, nu se presupun. [Documentația Kubernetes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) explică relația PV/PVC și recuperarea volumelor. Stocarea locală supraviețuiește recreării podului, dar nu defectării discului.

Importurile, exporturile și modelele au volume diferite de fișierele Oracle. Niciun PVC nu este montat cu scriere în ambele aplicații. Transferul rămâne descărcare de pachet Hermes și încărcare în Athena. Backupurile trebuie să fie consistente la nivelul bazei; simpla copiere a fișierelor Oracle active nu este o procedură suficientă. Restore-ul se testează înainte de orice afirmație privind recuperabilitatea.

## 6. Rețea, DNS și acces

Calico aplică politici explicite de intrare și ieșire. Se verifică funcționarea lor în cluster; manifestele existente pe disc nu dovedesc filtrarea. [Ghidul Calico](https://docs.tigera.io/calico/latest/network-policy/get-started/kubernetes-default-deny) descrie default deny și excepțiile necesare.

Hermes are acces la propriile servicii și la sursele publice autorizate. Athena are acces numai la serviciile sale, DNS-ul intern necesar și, ulterior, referințele guvernamentale autorizate din mediul izolat. Hermes nu poate accesa Oracle Athena, Ollama sau API-ul Athena; Athena nu contactează Hermes după import.

Pentru profilul offline, resolverul utilizat de Athena nu trebuie să redirecționeze întrebări externe către internet. O excepție generică către CoreDNS nu este echivalentă cu controlul domeniilor rezolvate. Politicile podurilor nu controlează automat toate conexiunile node-ului: accesul registry-ului, actualizările platformei și traficul hostului se tratează separat. Vezi [limitele NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/).

Accesul UI local se oferă printr-o rută documentată și restrânsă, de exemplu port-forward legat de loopback în laborator. Nu se creează implicit expunere publică. Conturile, ServiceAccounts și secretele sunt separate; aplicațiile nu primesc credențiale de administrator de cluster. Secretele reale nu intră în Git, imagini, exemple sau loguri Helm.

## 7. Build, livrare Helm și funcționare offline

Se livrează `deploy/helm/hermes` și `deploy/helm/athena`, fiecare cu propriile valori de laborator; Athena include și `values-offline.yaml`. Chart-urile nu descarcă dependențe la instalarea într-un mediu izolat. `Containerfile` descrie build-ul, Buildah construiește, iar Skopeo copiază imaginile și înregistrează digesturile. Surse: [Buildah](https://github.com/containers/buildah/blob/main/docs/buildah-build.1.md), [Skopeo](https://github.com/containers/skopeo/blob/main/docs/skopeo-copy.1.md).

Imaginile construite local nu apar automat în containerd. Procedura documentează transferul prin registry intern sau importul arhivelor în depozitul containerd folosit de Kubernetes. Toate imaginile au referințe complete și digest fixat; pachetul de offline include imaginile aplicațiilor, Oracle, inferenței, pluginurilor și platformei necesare.

Pentru un profil cu toate imaginile preîncărcate, `imagePullPolicy: Never` împiedică descărcarea lipsurilor; absența imaginii produce eroare explicită. Pentru registry intern, accesul și autentificarea se configurează fără fallback public implicit. [Regulile Kubernetes pentru imagini](https://kubernetes.io/docs/concepts/containers/images/) trebuie verificate pentru versiunea aleasă.

Modelele, tokenizer-ele, schemele, fonturile și bibliotecile UI sunt disponibile local. Ollama are cloud dezactivat, iar analiza nu execută downloaduri sau căutări web. Versiunile runtime-ului, modelului, cuantizării, promptului și schemei sunt păstrate în metadatele analizei. Pachetul de instalare software este distinct de pachetul Hermes cu articole; importul de știri nu instalează cod.

## 8. Buget de resurse

Un exemplu de buget inițial de planificare, **fără valoare de benchmark**, este:

| Grup | Rezervă orientativă RAM |
|---|---:|
| OS, control plane, containerd, Calico și DNS | 4 GiB |
| Cele două poduri Oracle și procesele auxiliare | 8 GiB |
| API-uri, UI-uri și workers | 3 GiB |
| Inferență: RAM, staging și cache CPU | 4 GiB |
| Rezervă pentru vârfuri și utilizarea workstationului | 5 GiB |

Aceste valori sunt ipoteze pentru măsurare, nu requests/limits obligatorii. Codex verifică memoria allocatable, pornirea simultană, cache-urile și lipsa OOM/eviction. Limitele se ajustează după consumul real. VRAM este un buget separat; contextul și memoria de lucru se adaugă ponderilor modelului.

Se începe cu un model Instruct cuantizat de 4B–8B, un singur request AI în lucru și dimensiuni limitate ale documentelor. Embeddings sau modele suplimentare rulează ulterior, serializat ori pe CPU. Dacă bugetul nu încape, se reduce concurența și modelul, fără schimbarea arbitrară a cerinței «totul în Kubernetes».

## 9. Criterii de acceptare și raportare

Codex livrează un raport separat pentru fiecare verificare:

1. Chart-uri randate și validate; `helm lint` nu înlocuiește testul pe API server.
2. Imagini construite cu Buildah și disponibile în containerd, fără Docker.
3. Ambele aplicații pornesc independent și persistă date în Oracle.
4. Datele rămân disponibile după recrearea podului Oracle; restore verificat separat.
5. Același pachet importat repetat nu dublează articolele sau relațiile.
6. Athena poate analiza un import cu Hermes oprit.
7. Testele negative de rețea blochează legăturile dintre aplicații și internetul Athena.
8. Profilul offline pornește cu artefactele pregătite, fără descărcări.
9. Un articol românesc este analizat de modelul real din pod, cu dovezi textuale.
10. Utilizarea RX 9070 XT, backendul și consumul de memorie sunt măsurate distinct de testele simulate.

Dacă mediul de lucru nu are cluster, hardware sau permisiuni, se execută numai verificările disponibile. Restul apar ca «neexecutat», cu prerechizite și pași reproductibili. Nu se declară producție, air gap fizic, suport GPU sau calitate științifică demonstrate prin simpla generare a manifestelor.
