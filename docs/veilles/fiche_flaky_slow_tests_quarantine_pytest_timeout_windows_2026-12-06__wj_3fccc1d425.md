## PATTERNS
- Les tests instables échouent souvent en grappes qui partagent une même cause racine (instabilité systémique). Corriger cette cause répare plusieurs tests d'un coup.
- Le réseau intermittent et les dépendances externes instables sont les premières causes de ces grappes. Viennent ensuite la pollution du système de fichiers, les timeouts codés en dur et l'horloge système.
- Une partie importante des échecs instables vient de timeouts mal calibrés. Les calculer à partir de l'historique des durées réduit les échecs sans augmenter le coût total.
- Les tests dépendants de l'ordre se repèrent en priorité par l'état statique partagé entre tests. On évite ainsi des ré-exécutions aléatoires coûteuses.
- La reproduction d'un test instable passe par des exécutions répétées, des ordres aléatoires et l'injection de délais. Le résultat de chaque essai est consigné dans un journal structuré.

## NOKIDO_EXISTING
- [OBSERVED] La suite pytest locale gère le cache selon testmon : `-p no:cacheprovider` par défaut, `cache_dir` sous sandbox/ci avec `--testmon` (source: tools/ci_local.py:4557) (code: C1 @9d3904346b26)
- [OBSERVED] Le veilleur de `_run` désigne le premier worker xdist arrêté en plein test, en mettant `os._exit` en priorité, et reste muet en cas d'exception (source: tools/ci_local.py:5901) (code: C2 @9d3904346b26)
- [OBSERVED] L'état d'exécution distingue COMPLETED, TIMEOUT et CRASHED (source: app/forge_scorecard.py:45) (code: C3 @9d3904346b26)
- [UNKNOWN] Le worker d'embeddings sépare un provider hors service (HTTP 401/402/403) d'un rate-limit, qui déclenche une pause avant nouvel essai (source: tools/forge_rebuild_embeddings.py:317) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [UNKNOWN] Une étude industrielle chiffre le temps de réparation des tests instables à 1,28 % du temps des développeurs (preuve: E1 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] Sur 10 000 exécutions de 24 projets Java, 75 % des tests instables appartiennent à une grappe de 13,5 tests en moyenne (preuve: E1, E4 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Le réseau intermittent et les dépendances externes instables sont les causes principales de l'instabilité systémique (preuve: E3, E4)
- [DECLARED] Chez SAP HANA, les timeouts causent 70 % des échecs instables. L'optimisation proposée réduit de 80 % les échecs liés aux timeouts et de 25 % la valeur médiane des timeouts (preuve: E13)
- [DECLARED] Multiplier les timeouts par dix réduit le taux d'instabilité de 65 %, mais 10 % des échecs instables restent des timeouts (preuve: E15)
- [UNKNOWN] Prioriser les tests qui partagent des champs statiques réduit de 72,19 % en moyenne les ré-exécutions inutiles pour détecter les tests dépendants de l'ordre (preuve: E23, E27 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] Pas de détection ni de mise en quarantaine des tests instables par ré-exécution (recherche: rerunfailures; quarantaine_flaky; flaky_registry dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Pas de calcul des grappes d'échecs co-occurrents entre exécutions de la CI locale (recherche: jaccard_echecs; cooccurrence_echecs dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Pas de timeout par test calibré sur l'historique des durées (recherche: pytest_timeout; timeout_par_test; historique_durees dans app/,tools/) (8 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @9d3904346b26 : 2729 fichier(s), motifs pytest_timeout; timeout_par_test; historique_durees)
- [UNKNOWN] Pas de détection des tests dépendants de l'ordre par permutation (recherche: pytest_randomly; random_order; p_randomly dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)

## MINIMAL_EXPERIMENT
- Lancer la suite pure de `tools/ci_local.py` N=10 fois sur la même révision, puis consigner pour chaque test son résultat et sa durée dans un JSONL sous sandbox/ci.
- Marquer comme instable tout test qui a au moins un succès et au moins un échec. Calculer la distance de Jaccard entre les ensembles d'exécutions en échec et regrouper les tests à distance inférieure à 0,3.
- Pour chaque grappe, relever la cause dominante (réseau, provider, fichiers, timeout) à partir des traces et de `_diag_worker_mort`.
- Mesures : taux d'instabilité, nombre et taille des grappes, part des échecs dus aux timeouts. Critère : si au moins une grappe de plus de 3 tests ressort, ajouter la quarantaine par grappe.

## NR
- NR à créer : un faux journal de 10 exécutions où 3 tests échouent ensemble doit donner une seule grappe de 3 tests, avec une distance de Jaccard nulle entre eux.
- NR à créer : un test qui passe toujours ne doit jamais être classé instable ni mis en quarantaine.
- NR à créer : avec un historique de durées vide (démarrage à froid), aucun timeout calibré n'est produit et le timeout global est conservé.

## DECISION
valeur: EXPERIENCE
- Veille wj_3fccc1d425. Nokido sait diagnostiquer la mort d'un worker xdist et classer TIMEOUT et CRASHED, mais aucun mécanisme visible ne mesure l'instabilité des tests, ses grappes ou la calibration des timeouts. L'expérience ci-dessus doit d'abord confirmer que le problème existe dans la suite locale avant tout développement.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes exacts du crash des workers xdist sous Windows lors de l'utilisation conjointe de pytest-timeout avec la méthode thread?
- [NON_COUVERTE] Quelles sont les conditions d'interblocage (deadlock) spécifiques au système d'exploitation Windows lors de la terminaison asynchrone des threads sous pytest?
- [NON_COUVERTE] Quelles sont les limites opérationnelles de la mise en quarantaine (quarantine) automatique des tests lents et intermittents (flaky) dans cette configuration?
- [NON_COUVERTE] Quel est le surcoût de performance (latence et consommation mémoire) induit par la surveillance des timeouts par thread dans les environnements d'intégration continue sous Windows?
- [NON_COUVERTE] Comment cette approche par thread se compare-t-elle à une isolation par processus (SIGALRM/multiprocessing) en termes de fiabilité et de faux positifs?
- [NON_COUVERTE] Quelle est la méthodologie d'implémentation pour intégrer ce filtrage de quarantaine dans un pipeline de test local-first sans dégrader le débit global d'exécution?

> Manifeste : modele claude-opus-5-5 ; code @9d3904346b26 ; preuves 3/3 ; code 3/5, hors sujet 1 ; lacunes 1/4 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-07T11:34:54.184042+00:00

> Couverture de la matiere : SAMPLED -- 7/26 fragments cites, 26/26 montres en entier au modele ; 246 ecarte(s) par le tri au budget ; non cites : E2, E7, E8, E9, E10, E11, E12, E14, E16, E17, E18, E19, E20, E21, E22, E24, E25, E26, E28

Complete [[fiche_flaky_slow_tests_quarantine_pytest_timeout_windows_2026-12-06]] (veille wj_512bace29e, meme sujet) : fiche versionnee de la veille wj_3fccc1d425.
