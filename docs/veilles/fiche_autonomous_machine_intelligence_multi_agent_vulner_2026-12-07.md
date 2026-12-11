## PATTERNS
- Un harness multi-agent est décrit comme un programme dans un DSL de graphe typé. Les nœuds sont des agents, les arêtes des liens de données ou de retry. La recherche porte à la fois sur les prompts, la topologie, les outils et le protocole de coordination.
- Un contrôle statique vérifie que le graphe est bien formé avant le dispatch. Un candidat invalide est rejeté avant toute inférence LLM.
- La boucle externe se règle sur un retour détaillé (verdicts de tests, couverture ligne par ligne, rapports sanitizer) plutôt que sur un simple succès/échec.
- L'archive des itérations est bornée : la meilleure et les w plus récentes restent complètes, les plus anciennes sont compressées.
- Chaque proposition passe un pipeline de validation : parsing, contrôle de bonne formation, puis un smoke test unique avec un nombre de retries borné.
- Des opérateurs structurels (`fanout`) clonent un nœud en une famille de copies parallèles indépendantes.

## NOKIDO_EXISTING
- [OBSERVED] OneMCPMultiplexer exécute un DAG par rondes : il prend les nœuds prêts via `graph.ready(done_ids)`, sépare les nœuds locaux des critiques selon `priority`, et s'arrête au plus à `len(graph.nodes) + 2` rondes (source: app/forge_autonomous_orchestrator.py:221) (code: C1 @eff4ed995d2b)
- [OBSERVED] AutonomousOrchestrator est la façade Intent_to_Action_Graph qui combine DAGBuilder et OneMCPMultiplexer (source: app/forge_autonomous_orchestrator.py:334) (code: C2 @eff4ed995d2b)
- [OBSERVED] Pattern déclare une boucle autonome avec un nom, une fonction, un intervalle, un besoin éventuel de LLM local et une fenêtre horaire préférée (source: app/forge_autonomous_loops.py:119) (code: C3 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] AgentFlow représente chaque harness comme un programme dans un DSL de graphe typé où les nœuds sont des agents et les arêtes des liens de dataflow ou de retry (preuve: E8, E29)
- [DECLARED] Le système de types impose que chaque variable de template se résolve vers une sortie d'agent déclarée ou un canal de feedback, et que le graphe soit connexe (preuve: E8, E35)
- [DECLARED] Environ 20 % des sorties du proposeur échouent au contrôle et sont rejetées avant de consommer la moindre inférence LLM (preuve: E37)
- [DECLARED] Les diagnostics runtime d'AgentFlow lisent les verdicts de tests, les cartes de couverture par ligne et les rapports sanitizer du programme cible (preuve: E9, E22)
- [DECLARED] L'archive garde en entier l'itération la mieux notée et les w=3 itérations les plus récentes, et compresse les plus anciennes (preuve: E48, E54)
- [UNKNOWN] Désactiver l'édition des prompts cause la plus forte chute de performance, -32,5 points (preuve: E66 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] Validation statique de bonne formation du DAGGraph (dépendances résolues, absence de cycle, connexité) avant `execute_dag` (recherche: validate_dag; is_well_formed; typecheck_graph dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Archive bornée des graphes d'orchestration candidats, avec meilleur score, w itérations récentes et compression des anciennes (recherche: harness_archive; dag_archive dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Réinjection d'un retour diagnostique détaillé (couverture, sanitizer) dans la proposition d'un nouveau graphe (recherche: coverage_feedback; sanitizer_report dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter une fonction pure `check_dag(graph)` appelée en tête de `OneMCPMultiplexer.execute_dag`. Elle refuse le graphe si une dépendance pointe vers un nœud inexistant, s'il contient un cycle ou un nœud isolé.
- Rejouer N tâches réelles via `AutonomousOrchestrator.run_sync` et mesurer le taux de graphes rejetés, les appels LLM évités et les rondes gaspillées jusqu'à `max_rounds`.
- Rester dans ce périmètre : pas de changement aux boucles `Pattern` ni au routage local/critique.
- Critère de succès : aucun graphe valide n'est rejeté, et chaque rejet survient avant le premier appel provider.

## NR
- Un graphe valide produit par DAGBuilder s'exécute comme avant, avec les mêmes résultats et le même ordre de rondes.
- Une dépendance vers un nœud inexistant est rejetée, et un provider mocké compte 0 appel.
- Un cycle est rejeté immédiatement, sans itérer jusqu'à `max_rounds`.
- Un nœud isolé dans un graphe de plusieurs nœuds est rejeté avec un motif explicite.
- La séparation local/critique selon `priority` ne change pas pour les graphes acceptés.

## DECISION
valeur: EXPERIENCE
- Veille wj_7a136f4ace : le motif à tester est le contrôle de bonne formation avant dispatch. Il est peu coûteux et la source chiffre son effet à environ 20 % de rejets sans inférence (E37).
- Il s'applique à l'orchestrateur DAG existant ; aucun module nouveau n'est nécessaire.
- Sont écartés comme non transposables : la campagne Chrome (192 H100), les chiffres TerminalBench-2 et FuzzAgent (licence AGPL-3.0).

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes algorithmiques sous-jacents utilisés par les systèmes multi-agents autonomes pour identifier les vulnérabilités par fuzzing à l'horizon 2026 ? (affirmations: 1, 4, 5)
- [NON_COUVERTE] Quelles sont les conditions environnementales et computationnelles requises pour exécuter un essaim d'agents autonomes de découverte de failles sans supervision humaine ?
- [NON_COUVERTE] Quelles sont les limites techniques actuelles de la génération autonome de cas de test par IA distribuée (couverture de code, faux positifs, blocages de l'espace d'état) ?
- [NON_COUVERTE] Quel est le coût global en ressources (puissance de calcul, latence, budget tokens) de l'orchestration multi-agent comparativement aux approches de fuzzing traditionnelles ?
- [NON_COUVERTE] Comment les architectures multi-agents autonomes se comparent-elles aux fuzzers traditionnels guidés par couverture (AFL++, LibFuzzer) et aux LLM unitaires en termes de ROI sécuritaire ?
- [NON_COUVERTE] Quels sont les cas d'usage industriels concrets et les protocoles d'intégration de ces agents dans une chaîne CI/CD sécurisée ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 3/4, hors sujet 1 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:11:30.199220+00:00

> Couverture de la matiere : PARTIAL -- 9/122 fragments cites, 41/122 montres en entier au modele ; non cites : E1, E7, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E23, E24, E25, E26, E27, E28, E30, E31, E32, E33, E34, E36, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E49, E50, E51, E52 ; tronques : E47 ; NON montres au modele : E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E71, E72, E75, E76, E77, E78, E79, E80, E81, E82, E84, E85, E88, E89, E90, E91, E92, E93
