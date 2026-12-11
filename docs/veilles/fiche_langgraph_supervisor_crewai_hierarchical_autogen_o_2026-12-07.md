## PATTERNS
- Un superviseur central découpe la tâche et la délègue à des agents spécialisés ; on peut empiler plusieurs niveaux de superviseurs.
- La mémoire est hybride : un état de travail sauvegardé par checkpoint, un journal SQL des épisodes passés et une base sémantique vectorielle interrogée en RAG.
- La file de signaux et de jobs est idempotente grâce à des contraintes UNIQUE. Chaque relance crée une nouvelle tentative numérotée.
- Les appels d'outils d'un même tour sont séparés en deux groupes : les outils marqués `parallel_safe` s'exécutent en parallèle, les autres à la suite.
- Une panne d'un outil MCP est isolée : elle est journalisée sans faire tomber l'agent. Le cache des capacités MCP est pré-chauffé et peut être invalidé.
- Un juge LLM d'une autre famille de modèles que l'agent évalue le système, ce qui limite le biais d'auto-évaluation.

## NOKIDO_EXISTING
- [OBSERVED] Quand un résultat de tâche arrive et qu'il en existe déjà un, une règle d'arbitrage s'applique : un accusé M2M pur n'écrase jamais un résultat non vide, sinon le plus long l'emporte (source: app/forge_mcp_registry.py:524) (code: C1 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Le superviseur Synapse découpe la tâche et délègue les sous-tâches à des agents spécialisés (preuve: E1, E2, E23)
- [DECLARED] Les files de jobs Bloom sont rendues idempotentes par UNIQUE (source, dedupe_key) sur les signaux et UNIQUE (trigger_id, signal_id, attempt_number) sur les job_runs (preuve: E79 -- PARTIALLY_SUPPORTED)
- [DECLARED] Une relance crée une nouvelle ligne JobRun avec attempt_number + 1, et la contrainte UNIQUE garantit qu'un rejeu est sans risque (preuve: E132)
- [DECLARED] Le dispatch parallèle exécute par asyncio.gather les outils parallel_safe d'un tour et le reste à la suite (preuve: E172)
- [DECLARED] Les erreurs MCP (HTTP, réseau, protocole) sont capturées et journalisées en avertissement sans faire planter l'agent (preuve: E121)
- [DECLARED] Le juge LLM est choisi dans la famille Llama, distincte du modèle Qwen de l'agent, pour atténuer le biais (preuve: E19, E20)
## GAPS
- [UNKNOWN] Pas de contrainte d'unicité par tentative sur les résultats de tâches : un rejeu est arbitré par la longueur du texte, pas par un numéro de tentative (recherche: dedupe_key; attempt_number dans app/,tools/) -- lacune non jugee (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Pas de partition des appels d'outils d'un tour selon un marquage parallel_safe (recherche: parallel_safe; tool_call_strategy dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas d'invalidation explicite d'un cache de capacités MCP (recherche: invalidate_cache; list_tools dans app/,tools/) -- recherche tronquee (50 occurrences > 40 dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs invalidate_cache; list_tools)

## MINIMAL_EXPERIMENT
- Dans une copie de tasks.db sous sandbox/, ajouter une table `task_attempts(tid, attempt_number)` avec la contrainte UNIQUE (tid, attempt_number).
- Rejouer deux fois le même `task result` (livrable, puis accusé M2M) et comparer ce qui est écrit en base avec le résultat de `_resultat_a_garder`.
- Mesure : nombre d'écrasements de livrable évités et nombre de doublons rejetés par la contrainte. Critère d'arrêt : aucun gain par rapport à la règle actuelle.
- Le code de production reste intact tant que la mesure n'est pas concluante.

## NR
- `test_rejeu_task_result_meme_tentative_rejete_nr` : un second `task result` portant le même (tid, attempt_number) est rejeté et ne modifie pas le livrable.
- `test_accuse_m2m_jamais_ecrase_livrable_nr` (déjà cité au docstring de `_resultat_a_garder`) doit rester vert.

## DECISION
valeur: EXPERIENCE
- Veille wj_d522fe53e8. Le delta actionnable est la clé d'idempotence par tentative (E79, E132), qui pourrait compléter la règle de `_resultat_a_garder`. Le reste (superviseur hiérarchique, RAG, garde-fous) relève du patron générique, sans gain mesuré pour Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de routage et de transfert de contrôle (handoffs) entre agents dans LangGraph, CrewAI hiérarchique, AutoGen et OpenAI Agents SDK en 2026 ?
- [PARTIELLE] Quelles sont les conditions architecturales requises pour garantir la fiabilité de l'assignation des tâches dans un superviseur multi-agents ? (affirmations: 2)
- [NON_COUVERTE] Quelles sont les limites de scalabilité et de latence des structures hiérarchiques sous charge critique ?
- [NON_COUVERTE] Quel est le coût comparatif en tokens et en appels LLM par cycle de décision entre ces quatre frameworks ?
- [NON_COUVERTE] Comment les résultats structurés sont-ils vérifiés et validés à l'échelle pour éviter les boucles de récursion infinie ?
- [NON_COUVERTE] Quels critères objectifs déterminent le choix entre un pattern superviseur centralisé et un orchestrateur local-first ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 1/6, hors sujet 5 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:10:11.154739+00:00

> Couverture de la matiere : PARTIAL -- 9/215 fragments cites, 40/215 montres en entier au modele ; non cites : E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E21, E22, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45 ; tronques : E41 ; NON montres au modele : E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81
