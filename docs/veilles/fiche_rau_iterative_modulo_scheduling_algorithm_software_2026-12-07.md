## PATTERNS
- L'ordonnancement de tâches multiprocesseur est NP-difficile ; on le traite par heuristiques (algorithme génétique, list scheduling), toutes deux parallélisables mais limitées par les dépendances de données.
- L'objectif classique est la minimisation du makespan : la dernière tâche doit finir au plus tôt.
- Les systèmes hétérogènes (CPU+GPU, accélérateurs) avec affinités tâche/ressource compliquent l'ordonnancement.
- La politique optimale se reformule en optimisation entière non linéaire, approchée par un algorithme rapide quasi-optimal.
- Les priorités de tâches font l'objet d'une heuristique dédiée.
- Les deux sources sont des résumés arXiv anciens (2010, 2017), sans algorithme exploitable tel quel. Le sujet annoncé dans wj_bcfaca06ae, l'iterative modulo scheduling de Rau, est absent des fragments.

## NOKIDO_EXISTING
- [OBSERVED] Les boucles autonomes sont des Pattern périodiques : intervalle fixe, flag d'affinité `requires_local_llm`, fenêtre horaire circadienne `preferred_window` (source: app/forge_autonomous_loops.py:119) (code: C1 @8f2d0556699a)
- [UNKNOWN] Le schéma SQLite des boucles autonomes est initialisé par exécution séquentielle des instructions (source: app/forge_autonomous_loops.py:105) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Le budget de contexte est choisi par une heuristique fixe selon le nom du modèle (source: app/forge_code_loops.py:17) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] L'état des boucles de code compte les échecs et les itérations par niveau de boucle (source: app/forge_code_loops.py:122) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] La sélection de tests `--impacte` délègue à testmon, avec un repli heuristique par fichiers (source: tools/ci_local.py:4539) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] La disponibilité d'un module se teste par import protégé (source: tools/ci_local.py:4531) (code: C6 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] Une étude compare l'algorithme génétique et le list scheduling pour l'ordonnancement de tâches multiprocesseur (preuve: E1)
- [DECLARED] L'ordonnancement multiprocesseur est NP-difficile ; il vise à minimiser le temps d'exécution total du programme (preuve: E1)
- [DECLARED] Les deux algorithmes sont naturellement parallélisables mais soumis à de lourdes dépendances de données (preuve: E1)
- [DECLARED] Les processeurs hétérogènes et les affinités de tâches rendent l'ordonnancement plus difficile qu'en multi-cœur homogène (preuve: E2)
- [DECLARED] La politique optimale est transformée en problème d'optimisation entière non linéaire, résolu par un algorithme rapide quasi-optimal (preuve: E2)
- [UNKNOWN] L'algorithme proposé est annoncé à 0,3 % de l'optimum, avec une heuristique supplémentaire pour l'ordonnancement avec priorités (preuve: E2 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (forme ou preuve hors de ses propres preuves))
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucun. Les fragments ne livrent ni algorithme détaillé, ni jeu de données, ni critère transposable aux boucles périodiques de Nokido, qui ne sont pas un DAG de tâches contraint par un makespan.

## NR
- Aucun changement de code, donc aucune régression introduite.
- `Pattern`, `LoopState`, `_args_selection_impacte` et `TraumaVault` restent intacts.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA. La veille wj_bcfaca06ae ne contient que deux résumés génériques sur l'ordonnancement multiprocesseur. Aucun mécanisme précis ne s'applique à l'orchestration périodique et à affinité LLM locale de Nokido.
- Le sujet annoncé (iterative modulo scheduling de Rau) n'est couvert par aucun fragment. Il faut relancer la collecte sur cette cible avant toute réévaluation.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de l'algorithme Rau (Modulo Scheduling) pour le software pipelining des boucles selon la spécification HPL-94-115 ?
- [NON_COUVERTE] Quelles sont les conditions initiales et les contraintes de ressources matérielles requises pour appliquer ce partitionnement d'instructions ?
- [PARTIELLE] Quelles sont les limites théoriques et pratiques de cet algorithme face aux dépendances de données complexes et aux branchements conditionnels ? (affirmations: 3)
- [NON_COUVERTE] Quel est le coût en complexité temporelle et spatiale de la génération de l'ordonnancement modulo pour de grands blocs de code ?
- [PARTIELLE] Comment cette approche se compare-t-elle aux techniques traditionnelles de déroulement de boucles et d'ordonnancement par liste ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les modalités d'application directe de ce modèle dans les compilateurs optimiseurs pour architectures VLIW ou superscalaires ?

> Manifeste : modele claude-opus-5-5 ; code @8f2d0556699a ; preuves 5/5 ; code 1/6, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T15:05:43.321794+00:00

> Couverture de la matiere : COMPLETE -- 2/2 fragments cites, 2/2 montres en entier au modele
