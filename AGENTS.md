# Memoria proiectului Hermes–Athena

## Preferințele utilizatorului

- Comunică în română. Salvează fișierele și diagramele proiectului în acest repo. În diagrame, etichetează săgețile cu datele transferate și arată ambele capete ale traseului.
- Privilegiază operarea din browser. Utilizatorul dorește un redesign vizual premium al interfețelor Hermes și Athena într-o etapă viitoare. Direcția vizuală detaliată urmează să fie stabilită.

## Laboratorul local

- Context Kubernetes: `hermes-athena-lab`. Traefik primește trafic pe loopback la portul 8088. Interfețele se deschid la `hermes.localhost:8088` și `athena.localhost:8088`. MetalLB a fost dezinstalat la cerere. Traefik asigură intrarea în ambele aplicații.
- Keycloak rulează în namespace-ul `identity` cu PostgreSQL persistent. Fiecare aplicație are un realm și o temă proprie. Administrarea se face la `auth.localhost:8088/admin/`.
- Hermes și Athena au baze Oracle și volume separate. Transferul de date între aplicații trece prin ZIP-ul semnat selectat de operator. Volumele existente rămân legate de PVC-urile lor la upgrade.
- Grafana rulează pe `127.0.0.1:3000`. Panoul `/d/athena-gpu` monitorizează placa dedicată RX 9070 XT de la adresa PCI `0000:03:00.0`. Graficele acoperă placa întreagă. Prometheus colectează DRM și hwmon la fiecare 5 secunde, prin jobul `lab-gpu`. Configurația se păstrează în `deploy/platform/lab/prometheus.yaml` și `deploy/platform/lab/gpu-dashboard.json`.
- Consultă [arhitectura](docs/ARCHITECTURE.md) pentru starea instalării și componentele propuse. [Scriptul platformei](scripts/install-lab-platform.sh) conține valorile și versiunile Helm ale laboratorului conectat.
- Athena folosește `qwen2.5:14b-instruct-q4_K_M` și promptul `extract-v2`. Verifică modelul activ în [Stare AI](http://athena.localhost:8088/#model). În testul din worker, Ollama a raportat 10,1 GiB VRAM și modelul integral pe GPU la un context de 8192 de tokeni. Pe nouă texte sintetice în română, acest model a trecut șapte cazuri, iar 7B a trecut două cu același prompt. [Evaluarea locală](docs/EVALUATION.md)
- În laborator, Hermes selectează linkuri de articole cu Gemma 3 4B, iar Athena analizează cu Qwen2.5 14B. Serviciul `lab-gpu` folosește RX 9070 XT. Workerii așteaptă înainte să revendice joburile, iar pagina Joburi afișează deținătorul și așteptarea. [Operarea GPU](docs/GPU.md) · [Evaluarea colectării](docs/EVALUATION.md)
