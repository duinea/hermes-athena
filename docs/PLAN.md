# Plan de implementare

1. Contract Ed25519, migrații Oracle independente și cozi cu lease.
2. Colectare și outbox Hermes, import tranzacțional Athena.
3. Extracție Ollama în pod, evaluări versionate și inspector cu dovezi.
4. Chart-uri independente și verificări efective pe mediul disponibil.

Folosim instrucțiunile funcționale din atașament și standardul Kubernetes din proiect. Baza analitică folosește rânduri relaționale pentru identități și legături, plus CLOB-uri pentru înregistrările imuabile. Transferul este inițiat de operator. Aplicațiile nu primesc credențiale pentru celălalt sistem.

