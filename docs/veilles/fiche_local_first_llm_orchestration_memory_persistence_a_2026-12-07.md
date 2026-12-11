## PATTERNS
- Routage du contexte selon le rôle : chaque agent ne reçoit que les éléments de mémoire partagée utiles à son rôle, dans un budget de tokens choisi parmi quelques paliers fixes.
- La mémoire est découpée en trois niveaux : travail (contexte de l'itération), épisodique (expériences et décisions), sémantique (règles générales injectées par RAG).
- Un registre d'outils déclare pour chaque outil son point d'accès, sa description, son parallélisme maximal et son coût. Le planificateur ReAct répartit les tâches d'une requête vers plusieurs outils en parallèle.
- Le nombre de tours de raisonnement est plafonné pour empêcher les chaînes d'actions sans fin.
- Répartition attentive à la confidentialité : les données brutes sont traitées par des agents locaux et ne partent pas vers des API externes.
- Les quasi-doublons sont supprimés avant le routage, et les sorties des agents sont réinjectées dans la mémoire partagée.

## NOKIDO_EXISTING
- [OBSERVED] app/Nokido.py contient une référence LLM (source: app/Nokido.py:3) (code: C1 @eff4ed995d2b)
- [UNKNOWN] app/Nokido.py contient une seconde référence LLM (source: app/Nokido.py:1366) (code: C2 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED(deterministe) ; gemini-4-hydrogen-low=NOT_SUPPORTED(deterministe))
- [UNKNOWN] Le corps des définitions à ces deux lignes est illisible (LookupError) : leur fonction réelle n'est pas établie. (code: - -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED(deterministe) ; gemini-4-hydrogen-low=NOT_SUPPORTED(deterministe))

## EVIDENCE
- [DECLARED] RCR attribue aux agents les éléments de mémoire partagée pertinents pour leur rôle, sous budget de tokens, au moment de l'exécution (preuve: E126, E127, E130)
- [DECLARED] Face au Full-Context, RCR réduit en moyenne de 35 % les tokens et de 38 % le temps d'exécution (preuve: E126, E127, E130)
- [UNKNOWN] L'allocateur RCR choisit parmi les budgets discrets {512, 1024, 2048, 4096} (preuve: E137 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] RCR supprime les quasi-doublons à l'intérieur d'un même groupe rôle-étape avant le routage (preuve: E138, E149)
- [DECLARED] Le registre d'outils de Gradientsys stocke pour chaque outil un point d'accès, une description, le parallélisme maximal et les métadonnées de coût (preuve: E95, E96)
- [DECLARED] Le plafonnement de capacité et de tokens limite le raisonnement ReAct à 10 tours (preuve: E109)
## GAPS
- [UNKNOWN] Routage du contexte par rôle sous budget de tokens (recherche: route_context_by_role; RoleConditionedRouter dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Mémoire épisodique distincte de la mémoire sémantique (recherche: episodic_memory; EpisodicStore dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Métadonnées de parallélisme et de coût dans un registre d'outils (recherche: max_parallelism; tool_registry dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Plafond explicite des tours ReAct (recherche: max_react_turns dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Déduplication des éléments de mémoire avant injection dans le contexte (recherche: dedup_before_routing; near_duplicate dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Placer un routeur RCR minimal devant l'appel LLM : on filtre la mémoire par rôle, puis on la tronque au palier budgétaire choisi dans {512, 1024, 2048, 4096}.
- Supprimer les quasi-doublons avant la sélection (similarité cosinus sur les embeddings RAG existants).
- Comparer au contexte complet sur 20 tâches multi-agents rejouées : tokens consommés, temps d'exécution, taux de réussite.
- Seuil d'adoption : au moins −25 % de tokens, avec une perte de réussite d'au plus 2 points.

## NR
- Test : en mode RCR, le contexte routé ne dépasse jamais le palier budgétaire attribué.
- Test : la déduplication ne retire aucun élément unique (pas de faux positif sur un jeu de fixtures).
- Test : sans routeur (contexte complet), la sortie reste identique à l'actuelle.
- Test : la boucle d'agent s'arrête au plafond de tours fixé.

## DECISION
valeur: EXPERIENCE
- Veille wj_c4349b70fa : seuls RCR (tokens et temps réduits sous budget) et le plafond ReAct sont exploitables par Nokido. Les comparatifs Kafka, Pulsar et serverless, ainsi que le service d'inférence cloud, sont hors du périmètre local-first.
- Les manques listés dans GAPS ne sont pas confirmés : l'accès à `chercher_code` m'a été refusé et la recherche locale dans C:\tmp n'a rien trouvé (aucun dossier app/ ni tools/ présent). Lancer ces recherches avant l'expérience.
- Le code de app/Nokido.py n'a pas pu être lu.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de persistance de la mémoire contextuelle dans les architectures LLM local-first en 2025-2026 ?
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour maintenir une faible latence lors des accès mémoire ?
- [NON_COUVERTE] Quelles sont les limites actuelles de la taille du contexte persistant sur le matériel grand public et edge ?
- [NON_COUVERTE] Quels sont les coûts induits en termes de cycles CPU, d'utilisation VRAM et d'E/S disque par ces architectures de persistance ?
- [NON_COUVERTE] Comment les solutions de mémoire locale se comparent-elles aux approches RAG distantes en termes de souveraineté et de débit ?
- [NON_COUVERTE] Quels cas d'usage industriels concrets justifient le déploiement d'une orchestration LLM local-first avec mémoire persistante ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 1/3, hors sujet 0 ; lacunes 0/5 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:06:58.654165+00:00

> Couverture de la matiere : PARTIAL -- 9/153 fragments cites, 28/153 montres en entier au modele ; 435 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40 ; tronques : E29 ; NON montres au modele : E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69
