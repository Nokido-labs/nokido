## PATTERNS
- La recherche évolutive par population découvre des algorithmes par étapes successives, là où une génération LLM unique échoue (wj_4854b6bfd5).
- Une évaluation en cascade (validité, puis qualité, puis performance) avec un seuil par étage sert à la fois de filtre et de pression de sélection.
- Le profilage d'exécution choisit les cibles avant la mutation : graphe de composants pondéré, seuils de temps et de fréquence, contexte actif modifiable séparé du contexte gelé.
- Des marqueurs EVOLVE-BLOCK délimitent les zones mutables au niveau de la méthode et laissent le reste du fichier intact.
- Le score fourni par un LLM juge est instable. Le reward hacking contourne l'esprit du problème. Il faut ancrer la fitness sur une mesure empirique.
- MAP-Elites maintient une population diverse pour échapper aux minima locaux. Les retours d'évaluation (diagnostics d'échec, descriptions de changement) sont réinjectés dans le prompt.

## NOKIDO_EXISTING
- [OBSERVED] Pont LiteLLM multi-modèles qui injecte des outils MCP locaux (ast_surgeon pour l'intégrité structurelle, forge_read, forge_run) (source: tools/evolutionary_engine.py:495) (code: C1 @2c5c2364f1db)
- [OBSERVED] Routeur qui choisit l'agent de mutation par fichier selon une fiabilité bayésienne et une EMA du fitness_score lues dans experience_memory.jsonl (source: tools/evolutionary_engine.py:1057) (code: C2 @2c5c2364f1db)
- [UNKNOWN] Découpage du code source pour l'auto-ingestion (source: app/forge_ingest_self.py:156) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] Recherche FTS5 utilisée par l'auto-correction (source: app/forge_self_correction.py:128) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [OBSERVED] Débogueur récursif (source: app/forge_recursive_debugger.py:151) (code: C5 @2c5c2364f1db)
- [UNKNOWN] Fichier de skill avec empreinte sha256 (source: app/forge_clawhub_bridge.py:64) (code: C6 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)

## EVIDENCE
- [DECLARED] CodeEvolve évalue la validité avant les étapes de qualité et de performance (preuve: E14)
- [DECLARED] CodeEvolve fixe un seuil de passage pour chaque étape d'évaluation (preuve: E14)
- [DECLARED] Le pipeline d'évaluation agit comme pression de sélection (preuve: E27)
- [DECLARED] CodeEvolve sélectionne ses cibles par seuils de temps et de fréquence, avec un contexte actif modifiable et un contexte gelé en lecture seule (preuve: E13)
- [DECLARED] Des évaluations répétées du même programme par un LLM ont donné des scores couvrant toute la plage possible (preuve: E66)
- [DECLARED] OpenEvolve utilise MAP-Elites pour maintenir une population diverse et réduire le risque de minima locaux (preuve: E51)
## GAPS
- [UNKNOWN] Évaluation en cascade avec un seuil par étage (validité, qualité, performance) (recherche: cascade_evaluate; CascadeEvaluator; stage_threshold dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] Marqueurs de zones mutables au niveau de la méthode (recherche: EVOLVE-BLOCK; evolve_block dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; nvidia/nemotron-3.5-super-vl-120b-a12b=NOT_SUPPORTED)
- [UNKNOWN] Sélection de cibles guidée par profilage et graphe de composants pondéré (recherche: weighted_component_graph; select_hot_targets; cProfile dans app/,tools/) -- lacune non jugee (JURY_INCOMPLET : jury incomplet : claude-sonnet-5-5=SUPPORTED ; juge2=NOT_SUPPORTED(secours))
- [UNKNOWN] Archive de diversité de population (recherche: map_elites; MAPElitesArchive dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; juge2=PARTIALLY_SUPPORTED(secours))
- [UNKNOWN] Réinjection des diagnostics d'échec dans le prompt de mutation (recherche: evaluation_feedback; failure_diagnostics dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter devant le calcul de `fitness_score` un évaluateur en cascade à 3 étages : validité via ast_surgeon, tests ciblés, puis micro-benchmark. Un candidat qui échoue à un étage est rejeté sans être scoré.
- Périmètre : un seul fichier cible, 20 itérations, A/B contre la boucle actuelle avec le même budget de tokens.
- Mesures : taux de candidats valides, meilleur fitness, coût en tokens par candidat retenu, écart-type du score sur 3 réévaluations du même candidat.
- Garde-fou : la fitness reste empirique. Aucun score LLM n'est pondéré tant que la variance n'est pas mesurée (cf. E66).

## NR
- Test NR : un candidat qui casse la structure (classe vidée) est rejeté dès l'étage 1, et aucune ligne fitness n'est écrite dans experience_memory.jsonl.
- Test NR : `EvolutionaryRouter.get_best_agent` renvoie toujours prob=0.5 sans historique, et le format JSONL reste inchangé.
- Test NR : un candidat qui régresse sur un seul étage n'est jamais promu, même si son score agrégé est supérieur.

## DECISION
valeur: EXPERIENCE
- Delta actionnable : l'évaluation en cascade à seuils comble une lacune directe de la boucle de mutation. EVOLVE-BLOCK et MAP-Elites sont différés jusqu'au résultat de l'A/B.
- Source : wj_4854b6bfd5.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de génération et d'évaluation des mutations de code dans AlphaEvolve, FunSearch et OpenEvolve ?
- [NON_COUVERTE] Quelles sont les conditions de stabilité et les garanties formelles requises pour éviter la dégradation fonctionnelle lors de l'auto-amélioration récursive ?
- [NON_COUVERTE] Quelles sont les limites actuelles de la recherche de code évolutionniste face à l'explosion combinatoire de l'espace de recherche ?
- [NON_COUVERTE] Quel est le coût en tokens et en ressources de calcul (FLOPs) par itération de la boucle d'évolution comparativement aux méthodes de génération directe ?
- [PARTIELLE] Comment ces trois frameworks comparent-ils leurs stratégies de sélection (mécanismes de fitness, gestion de la diversité) ? (affirmations: 3, 6)
- [NON_COUVERTE] Quelles sont les applications pratiques validées en production de l'auto-amélioration récursive des LLM à l'horizon 2026 ?

> Manifeste : modele claude-opus-5-5 ; code @2c5c2364f1db ; preuves 6/6 ; code 3/6, hors sujet 0 ; lacunes 0/5 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T17:20:57.564994+00:00

> Couverture de la matiere : PARTIAL -- 5/112 fragments cites, 40/112 montres en entier au modele ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43 ; tronques : E41 ; NON montres au modele : E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81
