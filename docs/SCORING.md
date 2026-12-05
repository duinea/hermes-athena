# Evaluarea afirmațiilor

Politica deterministă `baseline-1` evaluează afirmația în raport cu referințele consultabile la cutoff-ul evaluării. Documentul evaluat, articolele cu același hash și referințele derivate declarate din ele nu pot crește susținerea. Operatorul declară independența și documentează originea unei referințe. Detectarea automată a copiilor se bazează pe egalitate exactă de text. Republicările reformulate necesită revizie de proveniență.

## Precondiții

Regulile ro-1 pot confirma structura unei propoziții românești complete, inclusiv rolul literal, polaritatea, modalitatea și o dată ISO explicită. Pentru alte formulări, analistul validează lectura semantică a citatului. Decizia umană ulterioară are prioritate. Se verifică datasetul, tipul, identitățile, predicatul și compatibilitatea ferestrei temporale, a modalității, contextului și atribuirii. Pentru sume se cer aceeași monedă și aceeași bază TVA. Pentru roluri se cere rolul explicit. Un record din alt an, o identitate incompatibilă sau absența unui identificator nu pot infirma conținutul afirmației. Când selecția depășește 100 de referințe se semnalează limitarea, iar evaluatorul se abține.

## Verificări și formule

Fiecare predicat are o verificare semantică proprie. HAS_ROLE_IN are și verificarea calificării `role`. Obiectul și subiectul trebuie corelate înainte de evaluare. Un obiect diferit poate coexista cu cel afirmat, deci nu produce singur contradicție. Pentru aceeași relație comparabilă se verifică polaritatea. Pentru CONTRACT_AMOUNT se compară valorile zecimale în contextul stabilit.

* A este numărul verificărilor aplicabile din ontologie.
* C este numărul verificărilor care au cel puțin o dovadă comparabilă.
* M este numărul verificărilor susținute fără o dovadă opusă.

În fiecare verificare, ID-urile de referință apar în listele de susținere și opoziție. O verificare se numără o dată. Astfel, 0 ≤ M ≤ C ≤ A. Scorul este 100 × M / A când A și C sunt pozitive. Acoperirea este 100 × C / A când A este pozitiv. Pentru C = 0 scorul rămâne null. Pentru exemplul general cu A = 4, două verificări susținute, una contrazisă și una necunoscută, rezultatul este 50/100 și acoperirea 75%. Testul formulei folosește patru verificări ilustrative.

| Situație | Statut |
|---|---|
| Toate verificările esențiale au susținere și niciuna nu are opoziție | SUPPORTED |
| Există opoziție comparabilă și nicio susținere | REFUTED |
| Există atât susținere, cât și opoziție comparabilă | CONFLICTING |
| Lipsesc dovezi independente sau susținerea rămâne incompletă | INSUFFICIENT_EVIDENCE |
| Există candidați, dar condițiile de comparabilitate sau revizie lipsesc | INDETERMINATE |

Un contract raportat în RON cu TVA inclus și o referință în EUR au scor null și acoperire zero. O afirmație cu o singură verificare, susținută și contrazisă de două referințe comparabile, are scor 0/100, acoperire 100% și statut CONFLICTING. Deciziile de revizie, identitatea, calitatea extracției și susținerea au câmpuri distincte. `truth_probability` rămâne null. Rezumatul articolului numără statutele.
