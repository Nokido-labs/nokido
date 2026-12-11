## PATTERNS
- Les tests flaky viennent surtout de la concurrence et de l'asynchronisme : ordre d'événements implicite, courses entre threads, attentes trop courtes.
- Les tests flaky tombent souvent ensemble pour une même cause racine (réseau, dépendance externe). Une seule correction peut alors en stabiliser plusieurs.
- Dépendance à l'ordre d'exécution : un test pollueur laisse un état partagé qui fait échouer un test victime. On détecte ces cas en exécutant la suite dans des ordres aléatoires, puis on rejoue l'ordre qui échoue et l'ordre qui passe.
- On réduit le nombre de réexécutions en ciblant d'abord les tests qui partagent un état statique.
- On qualifie un test comme dépendant du timing en injectant un délai croissant jusqu'à obtenir un échec systématique.
- On isole un test flaky avant la régression pour que ses échecs ne cassent pas le pipeline.

## NOKIDO_EXISTING
- [UNKNOWN] La suite pure lance pytest avec testmon en option. Dans ce cas, le cache pytest est redirigé sous sandbox/ci (source: tools/ci_local.py:4557) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [OBSERVED] Un veilleur nomme le premier worker xdist arrêté en plein test, d'après l'enregistreur de vol (source: tools/ci_local.py:5901) (code: C2 @12ad51f11b97)
- [OBSERVED] La scorecard distingue les états d'exécution COMPLETED, TIMEOUT et CRASHED (source: app/forge_scorecard.py:45) (code: C3 @12ad51f11b97)

## EVIDENCE
- [UNKNOWN] 75 % des tests flaky appartiennent à un cluster d'échecs simultanés, avec une taille moyenne de 13,5 tests par cluster (preuve: E7, E10 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Les causes dominantes de la flakiness systémique sont les problèmes réseau intermittents et l'instabilité des dépendances externes (preuve: E7, E10)
- [DECLARED] Une pollution du système de fichiers non nettoyée fait échouer un groupe de tests exécutés ensuite (preuve: E9)
- [DECLARED] La concurrence est la cause racine la plus fréquente, avec 130 rapports sur 559 analysés (23 %) (preuve: E13, E17)
- [UNKNOWN] Les tests dépendants de l'ordre sont confirmés par 20 ordres aléatoires, puis par 5 exécutions de l'ordre qui échoue et 5 de l'ordre qui passe (preuve: E19 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] Prioriser les tests qui partagent des champs statiques réduit en moyenne les réexécutions de 72,19 % (preuve: E24, E30 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] Pas de détection d'ordre dépendant par exécution en ordre aléatoire (recherche: pytest_randomly; pytest_random_order dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de réexécution automatique ni de quarantaine des tests flaky (recherche: pytest_rerunfailures; flaky_quarantine dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de regroupement des tests dont les échecs surviennent ensemble (recherche: jaccard; AgglomerativeClustering dans app/,tools/) -- recherche tronquee (46 occurrences > 40 dans app/,tools/ @12ad51f11b97 : 2729 fichier(s), motifs jaccard; AgglomerativeClustering)

## MINIMAL_EXPERIMENT
- Lancer 20 fois la suite pure de `tools/ci_local.py` sous xdist, avec un ordre aléatoire à graine journalisée, sans modifier le code de production.
- Pour chaque test, enregistrer le résultat (passé ou échoué) et la graine utilisée, dans un fichier JSONL sous sandbox/ci.
- Signaler comme flaky tout test qui a au moins un succès et au moins un échec.
- Calculer la distance de Jaccard entre les ensembles d'exécutions en échec, puis regrouper les tests dont la distance est inférieure à 0,3.
- Critère de succès : au moins un test flaky reproductible par sa graine, ou zéro sur les 20 exécutions (dans ce cas, abandon).

## NR
- Test NR : une même graine doit produire le même ordre et le même verdict sur 2 exécutions.
- Test NR : un faux test qui échoue une fois sur deux doit être signalé flaky. Un test stable ne doit pas l'être.
- Test NR : l'enregistrement des verdicts ne doit écrire aucun .pytest_cache dans le dépôt hors de sandbox/ci.

## DECISION
valeur: EXPERIENCE
Veille wj_512bace29e. L'outillage CI de Nokido diagnostique les workers morts et classe les états d'exécution (COMPLETED, TIMEOUT, CRASHED). Aucune détection de flakiness par ordre aléatoire ou par échecs simultanés n'est citée dans le code fourni. L'expérience ci-dessus mesure s'il existe un écart réel avant tout développement.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de déclenchement d'un plantage de worker xdist sous Windows lors de l'utilisation de pytest-timeout avec la méthode thread ?
- [NON_COUVERTE] Quelles sont les conditions d'interférence entre le GIL, les threads de timeout et la sérialisation IPC de pytest-xdist sur ce système d'exploitation ?
- [NON_COUVERTE] Quelles sont les limites de la mise en quarantaine automatique des tests lents et instables (flaky) dans cette configuration ?
- [NON_COUVERTE] Quels sont les coûts en termes de surcharge CPU, d'utilisation mémoire et de faux positifs induits par cette méthode de timeout sous Windows ?
- [NON_COUVERTE] En quoi cette approche par thread diffère-t-elle de la méthode par signal ( SIGALRM ) ou par processus sous l'angle de la fiabilité inter-plateforme ?
- [NON_COUVERTE] Quelle est la méthodologie d'application pratique pour stabiliser une suite de tests critique sans corrompre les rapports de couverture sous Windows ?

> Manifeste : modele claude-opus-5-5 ; code @12ad51f11b97 ; preuves 3/3 ; code 2/5, hors sujet 2 ; lacunes 0/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T22:05:38.486262+00:00

> Couverture de la matiere : SAMPLED -- 8/29 fragments cites, 29/29 montres en entier au modele ; 233 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E8, E14, E15, E16, E18, E20, E21, E22, E23, E25, E26, E27, E28, E29, E31

Completee par [[fiche_flaky_slow_tests_quarantine_pytest_timeout_windows_2026-12-06__wj_3fccc1d425]] (veille wj_3fccc1d425, meme sujet).
