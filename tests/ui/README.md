# Verificarea interfețelor

Pregătește cu acces la registrul npm un build pentru fiecare frontend. Fiecare comandă folosește lockfile-ul directorului său. Testele pornesc două servere temporare pe loopback pentru buildurile statice.

```sh
npm --prefix apps/hermes/frontend ci
npm --prefix apps/hermes/frontend run build
npm --prefix apps/athena/frontend ci
npm --prefix apps/athena/frontend run build
npm --prefix tests/ui ci
cd tests/ui
npx playwright install chromium
npm test
```

Dacă există deja Google Chrome, setează `PLAYWRIGHT_CHANNEL=chrome` și omite instalarea Chromium. Pe PowerShell folosește `$env:PLAYWRIGHT_CHANNEL='chrome'`. Poți selecta și un executabil preinstalat prin `PLAYWRIGHT_EXECUTABLE`.

Testele din `console.spec.js` deschid buildurile în Chromium și interceptează API-ul cu răspunsuri sintetice. Se verifică formularul Hermes, uploadul Athena, rolul cititor, starea modelului și clickurile pe un nod și o muchie Cytoscape. Inspectorul trebuie să marcheze exact citatul cu offseturi în puncte de cod Unicode, să păstreze textul importat inert și să afișeze referința consultată.

## Verificarea serviciilor Kubernetes

În laborator setează URL-urile la `http://hermes.localhost:8088/` și `http://athena.localhost:8088/`. Testele verifică și tema Keycloak, reîncărcarea sesiunii și deconectarea. În profilul independent pornește port-forward separat pentru fiecare Service UI. În mediul procesului setează `HERMES_UI_URL`, `HERMES_UI_USER`, `HERMES_UI_PASSWORD` și variabilele echivalente cu prefixul `ATHENA_`. Folosește conturile locale proprii și URL-urile loopback ale celor două servicii.

```sh
UI_LIVE_ONLY=1 npm test -- live.spec.js
```

Profilul live autentifică utilizatorul, așteaptă răspunsul dashboard-ului și al colecției reale, apoi verifică originile cererilor din pagină. Pentru izolarea podurilor, nodului și întregului browser se aplică probele de rețea din documentația offline.
