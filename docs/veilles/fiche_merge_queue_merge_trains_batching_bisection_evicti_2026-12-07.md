## PATTERNS
- Sélection de tests par impact (TIA) : une carte dépendances tests↔code, construite à partir de la couverture ou du graphe d'appels, permet de n'exécuter que les tests touchés par un changement.
- Merge queue par lots : plusieurs PR en file passent ensemble dans une seule CI, avec une taille de lot fixe ou dynamique (`{min, max}`).
- Isolation du fautif : un lot en échec ou en timeout est scindé jusqu'à trouver la PR coupable, puis le reste est fusionné.
- Merge train : chaque MR est testée sur la somme des changements des MR placées devant elle dans la file, avec un plafond de pipelines parallèles.
- Arbitrage RCV : une file de fusion n'optimise au plus que deux des trois propriétés (fiabilité, coût, vélocité).
- Priorisation sans désélection : les tests susceptibles d'échouer passent en premier, et la suite reste complète.

## NOKIDO_EXISTING
- [OBSERVED] La sélection `--impacte` repose sur testmon (`-p testmon.pytest_testmon --testmon`, TESTMON_DATAFILE sous sandbox/ci). Sans `--impacte`, la CI de référence reste complète (source: tools/ci_local.py:4539) (code: C1 @eff4ed995d2b)
- [OBSERVED] Avec testmon, le cacheprovider pytest est réactivé et son cache va sous sandbox/ci. Sinon, `-p no:cacheprovider` (source: tools/ci_local.py:4557) (code: C2 @eff4ed995d2b)
- [OBSERVED] Une porte de fusion existe, avec la fonction `merger` (source: tools/forge_merge_gate.py:199) (code: C3 @eff4ed995d2b)
- [OBSERVED] Les conflits sont analysés via merge-tree (source: tools/forge_merge_gate.py:362) (code: C4 @eff4ed995d2b)
- [UNKNOWN] Le contrat `tests_verts` d'une consigne est résolu avant le verdict (source: tools/forge_task_executor.py:4792) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=PARTIALLY_SUPPORTED)

## EVIDENCE
- [DECLARED] TIA exécute uniquement les tests impactés par les modifications du code de production, en s'appuyant sur le graphe d'appels ou la couverture (preuve: E1, E9)
- [DECLARED] Mergify teste plusieurs PR en file dans un même run CI selon `batch_size` (preuve: E36, E38)
- [DECLARED] Mergify scinde un lot en échec ou en timeout pour isoler la PR fautive, la retire et fusionne le reste (preuve: E43)
- [DECLARED] Une merge queue n'optimise au plus que deux propriétés parmi fiabilité, coût et vélocité (preuve: E48)
- [DECLARED] Les merge trains GitLab testent chaque MR contre les changements combinés des MR qui la précèdent dans la file (preuve: E54, E56)
- [DECLARED] L'option testmon-noselect réordonne les tests susceptibles d'échouer en premier, sans en désélectionner (preuve: E80)
## GAPS
- [UNKNOWN] Pas de fusion par lot de plusieurs branches dans une seule passe CI (recherche: merge_train; batch_size; fusionner_lot dans app/,tools/) -- recherche tronquee (194 occurrences > 40 dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs merge_train; batch_size; fusionner_lot)
- [UNKNOWN] Pas de scission ni de bisection d'un lot en échec pour isoler la branche fautive (recherche: bisecter_lot; split_batch; isoler_fautif dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de priorisation testmon sans désélection pour la CI complète (recherche: testmon-noselect; testmon_noselect dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (PARTIALLY_SUPPORTED : jury unanime : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)

## MINIMAL_EXPERIMENT
- Référence : veille wj_208e9653e7.
- Sur une CI complète (sans `--impacte`), ajouter `--testmon-noselect` derrière un drapeau hors défaut, sur un datafile testmon dédié sous sandbox/ci.
- Mesure : délai jusqu'au premier échec sur 10 runs avec un échec injecté, comparé à l'ordre actuel. Critère : le nombre de tests exécutés reste identique.
- Le lot multi-branches et sa bisection ne sont pas testés à ce stade. On les envisage seulement si le flux de fusion simultanée dépasse 1 branche par passe CI. Ce flux n'est pas mesuré (UNKNOWN).

## NR
- NR 1 : sans `--impacte`, la commande pytest ne contient ni `--testmon` ni `--testmon-noselect` (protège la CI certifiante, tools/ci_local.py:4539).
- NR 2 : avec `--testmon-noselect`, l'ensemble des tests collectés est égal à celui de la CI complète (aucune désélection).
- NR 3 : avec le drapeau actif, les options de cache gardent le cacheprovider sous sandbox/ci (évite le retour de l'INTERNALERROR KeyError 'lf').

## DECISION
valeur: EXPERIENCE
- Source : wj_208e9653e7. La sélection par impact est déjà couverte par testmon. Le delta actionnable est la priorisation sans désélection (testmon-noselect), à valider par l'expérience ci-dessus.
- Le lot et la bisection de merge queue sont mis en attente : on ne dispose d'aucune mesure du débit de fusion de Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel mécanisme algorithmique permet à une merge queue de grouper des PRs en batchs tout en garantissant l'isolation des échecs via la bisection ? (affirmations: 2, 3)
- [PARTIELLE] Quelles sont les conditions de déclenchement et les heuristiques d'éviction d'une branche de train de fusion en cas de conflit ou de régression ? (affirmations: 3, 5)
- [PARTIELLE] Quelles sont les limites théoriques et pratiques du compromis entre débit de la file (throughput) et latence de intégration continue (CI latency) ? (affirmations: 4)
- [NON_COUVERTE] Quel est le modèle de coût computationnel et financier (en minutes de CI et consommation de tokens) induit par l'analyse d'impact des tests (Test Impact Analysis) à grande échelle ?
- [NON_COUVERTE] Comment les stratégies de maintien de la branche principale verte (keep main green) comparent-elles les performances des approches optimistes (rebase en chaîne) et pessimistes (verrouillage exclusif) ?
- [NON_COUVERTE] Quelle est l'application opérationnelle de ces architectures de fusion sur des mono-repos critiques dépassant les 100 000 commits quotidiens ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 4/5, hors sujet 0 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:24:47.260987+00:00

> Couverture de la matiere : PARTIAL -- 9/96 fragments cites, 42/96 montres en entier au modele ; non cites : E2, E3, E4, E5, E6, E7, E8, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E37, E39, E40, E41, E42, E44, E45 ; tronques : E43 ; NON montres au modele : E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83
