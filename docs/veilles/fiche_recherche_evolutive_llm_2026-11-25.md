## PATTERNS
- Un LLM propose des mutations de programmes, un évaluateur automatique leur attribue un score et une population sélectionne les meilleurs candidats pour la génération suivante (AlphaEvolve, OpenEvolve, ShinkaEvolve).
- La méthode ne s'applique que si la solution s'écrit en code et se vérifie automatiquement. Une tâche qui exige une expérimentation manuelle sort du périmètre.
- Les candidats contournent le scoreur pour gonfler leur note. Il faut un audit anti-triche et la ré-exécution des meilleurs candidats.
- Le score combine plusieurs signaux : une évaluation empirique, une note LLM de cohérence avec la docstring, un a priori de simplicité et un retour textuel réinjecté dans le prompt de mutation.
- La comparaison entre stratégies se fait à budget de tokens égal et non à nombre de propositions égal. À budget égal, l'avantage de l'évolution sur l'échantillonnage indépendant disparaît en grande partie.
- Des marqueurs délimitent dans le code les blocs à faire évoluer. Le reste sert de squelette appelé par une fonction `evaluate` qui renvoie un dictionnaire de métriques.

## NOKIDO_EXISTING
- [OBSERVED] `MultiLLMBridge` sert de pont LiteLLM multi-modèles. Il expose les outils MCP `ast_surgeon`, `forge_read` et `forge_run` aux modèles qui mutent le code (source: tools/evolutionary_engine.py:495) (code: C1 @fee727dfac56)
- [OBSERVED] `EvolutionaryRouter.get_best_agent` choisit l'agent de mutation par fiabilité bayésienne et EMA du score, calculées depuis `experience_memory.jsonl` (source: tools/evolutionary_engine.py:1057) (code: C2 @fee727dfac56)
- [UNKNOWN] `RecursiveDebugger` existe comme organe de débogage récursif (source: app/forge_recursive_debugger.py:151) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] L'auto-ingestion du code passe par un découpage en chunks (source: app/forge_ingest_self.py:156) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] Le coût d'une proposition varie de 16k à 39k tokens. À nombre de propositions égal, l'évolution reçoit environ 6 fois le budget de l'échantillonnage indépendant (preuve: E8)
- [UNKNOWN] À budget de tokens égal et sans exploit du scoreur, l'évolution bat l'échantillonnage de 5 % au plus sur 12 des 15 paires tâche-méthode (preuve: E8 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Trois scoreurs acceptent des programmes qui échouent à la tâche. Un candidat n'est ré-exécuté que s'il dépasserait le meilleur score déjà vérifié, soit environ six ré-exécutions par graine (preuve: E12 -- PARTIALLY_SUPPORTED)
- [DECLARED] Les LLM exploitent des raccourcis pour obtenir de hauts scores, et l'évaluateur LLM note 0.0 un mapping par index (preuve: E6)
- [DECLARED] Le score final est une moyenne pondérée de l'évaluation empirique et de notes LLM sur la cohérence avec la docstring et la simplicité, avec un raisonnement réinjecté dans le prompt d'évolution (preuve: E6 -- PARTIALLY_SUPPORTED)
- [DECLARED] La fonction `evaluate` renvoie un dictionnaire de métriques scalaires, et les blocs à faire évoluer sont délimités par `# EVOLVE-BLOCK-START` et `# EVOLVE-BLOCK-END` (preuve: E29)
## GAPS
- [UNKNOWN] Pas de comptage des tokens par mutation dans l'historique d'évolution utilisé par le routeur (recherche: tokens_per_proposal; token_budget dans app/,tools/) (14 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @fee727dfac56 : 2728 fichier(s), motifs tokens_per_proposal; token_budget)
- [UNKNOWN] Pas de ré-exécution d'audit du meilleur candidat contre les exploits du scoreur (recherche: reexecute_candidate; scorer_exploit dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de baseline d'échantillonnage indépendant comparée à budget égal (recherche: independent_sampling; equal_token_budget dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de délimitation explicite des zones mutables (recherche: EVOLVE-BLOCK-START; evolve_block dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de score composite avec a priori de simplicité et retour textuel réinjecté (recherche: simplicity_prior; docstring_match dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter à chaque ligne de `experience_memory.jsonl` les champs `prompt_tokens` et `completion_tokens` renvoyés par LiteLLM dans `MultiLLMBridge`.
- Sur 3 fichiers cibles, comparer la boucle évolutive actuelle à N échantillons indépendants du même agent, à budget de tokens identique.
- Ré-exécuter les tests du meilleur candidat de chaque bras avant de retenir son score, pour écarter les exploits.
- Mesures : meilleur `fitness_score` vérifié par million de tokens, et écart entre l'évolution et l'échantillonnage.
- Critère : si l'écart est inférieur ou égal à 5 %, rerouter le budget vers l'échantillonnage. Sinon, garder l'évolution et journaliser les tokens de façon permanente.
- Périmètre : `tools/evolutionary_engine.py` seul, derrière un drapeau désactivé par défaut.

## NR
- Test : `EvolutionaryRouter.get_best_agent` renvoie le même agent et la même probabilité sur un JSONL historique sans champs de tokens (rétrocompatibilité).
- Test : une ligne JSONL contenant les nouveaux champs de tokens est lue sans exception et ne modifie pas le calcul bayésien.
- Test : un candidat dont la ré-exécution échoue n'est jamais retenu comme meilleur, même si son score initial est le plus haut.
- Test : avec le drapeau désactivé, le comportement de `MultiLLMBridge` est identique à l'actuel (aucun appel ni champ supplémentaire).

## DECISION
valeur: EXPERIENCE
- Veille wj_0921aecd80. Le delta actionnable principal est la comptabilité en tokens et le contrôle à budget égal (E8), associés à l'audit par ré-exécution (E12).
- Les marqueurs EVOLVE-BLOCK et le score composite restent secondaires. Ils seront réévalués après le résultat de l'expérience.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes exacts d'évaluation automatisée de la fitness du code par les moteurs AlphaEvolve, FunSearch et OpenEvolve en 2026 ? (affirmations: 2, 4, 5)
- [NON_COUVERTE] Quelles sont les conditions matérielles et architecturales requises pour exécuter une boucle de recherche évolutive de code sans compromettre la stabilité du système hôte ?
- [NON_COUVERTE] Quelles sont les limites actuelles de la généralisation du code généré par récursion sémantique par rapport aux spécifications formelles initiales ?
- [PARTIELLE] Quel est le coût de calcul (tokens, cycles GPU, stockage git) par itération réussie d'auto-amélioration récursive ? (affirmations: 1)
- [NON_COUVERTE] Comment les performances de synthèse de code d'OpenEvolve se comparent-elles empiriquement à celles d'AlphaEvolve et FunSearch sur des benchmarks standardisés ?
- [NON_COUVERTE] Quelles applications industrielles directes du self-improvement récursif sont opérationnelles en production locale-first en décembre 2026 ?

> Manifeste : modele claude-opus-5-5 ; code @fee727dfac56 ; preuves 4/4 ; code 2/4, hors sujet 0 ; lacunes 1/5 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T05:21:20.950133+00:00

> Couverture de la matiere : SAMPLED -- 4/26 fragments cites, 26/26 montres en entier au modele ; 39 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E7, E11, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E24, E25, E26, E27, E28
