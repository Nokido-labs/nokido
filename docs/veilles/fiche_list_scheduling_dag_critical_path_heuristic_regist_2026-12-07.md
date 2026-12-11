## PATTERNS
- Une heuristique de list scheduling (SJF, chemin critique) s'améliore si l'on ajoute au DAG des arêtes d'ordre qui imposent des priorités, au lieu de remplacer l'heuristique.
- L'ordonnancement de DAG sous contraintes de ressources, sans préemption, combine deux problèmes : minimiser le makespan et faire du bin packing.
- L'ajout d'arêtes se formule comme une décision séquentielle : choisir d'abord le nœud de départ, puis le nœud d'arrivée. La récompense est le gain de makespan.
- Le choix séquentiel des deux extrémités fait passer le coût de sélection d'une arête de O(n²) à O(n).
- À l'inférence, un beam search de largeur K retient les arêtes candidates selon leur probabilité jointe.
- Côté compilation, l'ordonnancement d'instructions arbitre entre parallélisme et pression de registres (veille wj_08afd9a8b0).

## NOKIDO_EXISTING
- [OBSERVED] Les routines autonomes s'enregistrent par décorateur avec `interval_sec`, `requires_local_llm` et `preferred_window`. Aucun champ ne déclare de dépendance entre routines. (source: app/forge_autonomous_loops.py:134) (code: C1 @f532eab637ee)
- [OBSERVED] La routine `pat_semantic_pressure` est planifiée de façon autonome et appelle `autopoiesis_cycle(window_days=7, dry_run=False)`. (source: app/forge_autonomous_loops.py:2377) (code: C2 @f532eab637ee)
- [OBSERVED] La sélection `--impacte` de la CI locale utilise testmon comme moteur, avec repli heuristique par fichiers. Sans `--impacte`, la CI reste complète. (source: tools/ci_local.py:4539) (code: C3 @f532eab637ee)
- [UNKNOWN] La détection de disponibilité d'un module repose sur un import protégé. (source: tools/ci_local.py:4531) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Les opérations du DSL s'enregistrent dans une table de handlers indexée par nom en majuscules. (source: app/forge_dsl.py:180) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] Un apprentissage par renforcement ajoute itérativement des arêtes dirigées au DAG pour imposer ordre et priorités, ce qui améliore des heuristiques comme SJF et CP. (preuve: E40, E41)
- [DECLARED] L'ordonnancement de DAG combine makespan minimal et bin packing sous contraintes de ressources, sans préemption. (preuve: E43, E44)
- [DECLARED] L'ajout d'arêtes est modélisé en MDP : états = graphes DAG, actions = choix séquentiel des nœuds de départ et d'arrivée, récompense = réduction du makespan. (preuve: E47, E49)
- [DECLARED] Le choix séquentiel des nœuds de départ et d'arrivée réduit le coût d'ajout d'une arête de O(n²) à O(n). (preuve: E47)
- [DECLARED] Les réseaux GNN et de politique sont entraînés par policy gradient avec rollout et soustraction de baseline, pour minimiser le makespan. (preuve: E49, E50)
- [DECLARED] L'inférence sélectionne les arêtes candidates par beam search de largeur K, selon les probabilités jointes du réseau de politique. (preuve: E51)
## GAPS
- [UNKNOWN] Aucun ordonnancement des routines autonomes par dépendances ni par chemin critique (recherche: critical_path; topological_sort; depends_on dans app/,tools/) -- lacune non jugee (DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; nvidia/nemotron-3.5-super-vl-120b-a12b=CONTRADICTED)
- [UNKNOWN] Aucune mesure ni minimisation du makespan d'un lot de tâches ou de shards CI (recherche: makespan; list_schedule dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Construire un DAG de tâches à partir de durées déjà journalisées : routines `register_pattern` ou lots de tests de `tools/ci_local.py`.
- Comparer en simulation trois ordonnancements sur N workers : FIFO, SJF et priorité au plus long chemin restant (chemin critique). Aucun apprentissage par renforcement, aucun GNN.
- Mesure : makespan simulé sur au moins 20 DAG rejoués, pour chacune des trois heuristiques.
- Critère de succès : le chemin critique réduit le makespan médian d'au moins 10 % par rapport à FIFO, sinon abandon.
- Étape exploratoire suivante, seulement si le critère est atteint : ajout glouton d'arêtes d'ordre, sans RL.

## NR
- Sans `--impacte`, la CI reste complète et certifiante : aucune réordonnance ne doit en retirer de test.
- `register_pattern` reste rétrocompatible : sans dépendance déclarée, le comportement par intervalle et `preferred_window` est inchangé.
- Test NR : un DAG sans arêtes donne le même ordre qu'aujourd'hui.
- Test NR : le makespan simulé n'est jamais pire que FIFO sur le jeu rejoué.

## DECISION
valeur: EXPERIENCE
- Delta actionnable : la priorité au chemin critique est transposable aux routines et à la CI locale à coût faible.
- La partie RL, GNN et beam search est écartée : coût d'entraînement disproportionné pour un exécuteur local-first.
- Veille : wj_08afd9a8b0.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de l'heuristique du chemin critique (critical path) combinée au list scheduling pour l'ordonnancement des tâches dans un DAG ?
- [NON_COUVERTE] Quelles sont les conditions d'interdépendance entre la minimisation de la pression sur les registres et la réduction de la longueur du schedule selon Cooper et Torczon ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de l'approche par list scheduling face à l'explosion combinatoire des dépendances de données ?
- [NON_COUVERTE] Quel est le coût algorithmique en termes de complexité temporelle et spatiale de cette heuristique dans un compilateur de production ?
- [NON_COUVERTE] Comment cette approche se compare-t-elle aux méthodes par programmation linéaire (ILP) ou par coloration de graphes en termes de performance et d'optimalité ?
- [NON_COUVERTE] Quelles sont les applications directes de cet algorithme dans l'optimisation des boucles et l'allocation des registres pour les architectures superscalaires modernes ?

> Manifeste : modele claude-opus-5-5 ; code @f532eab637ee ; preuves 6/6 ; code 3/5, hors sujet 0 ; lacunes 0/2 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T17:12:13.003998+00:00

> Couverture de la matiere : PARTIAL -- 8/80 fragments cites, 29/80 montres en entier au modele ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E42 ; tronques : E30 ; NON montres au modele : E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E69, E70, E73
