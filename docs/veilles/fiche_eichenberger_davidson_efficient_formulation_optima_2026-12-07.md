## PATTERNS
- Des solveurs optimaux servent de référence pour évaluer et régler des heuristiques de modulo scheduling.
- Le coût d'exécution des approches optimales croît avec leur champ d'application.
- Reformuler l'espace de recherche d'un programme linéaire en nombres entiers réduit fortement le temps de résolution sans changer l'objectif.
- La validation se fait sur un corpus de boucles réelles (benchmarks Fortran) avec un objectif de minimisation des registres.
- Une formulation plus compacte rend traitables des instances plus grandes sous contraintes machine réalistes.

## NOKIDO_EXISTING
- [OBSERVED] La sélection de tests impactés délègue à testmon si présent, sinon à une heuristique par fichiers ; aucun solveur d'ordonnancement n'est en jeu (source: tools/ci_local.py:4539) (code: C1 @8f2d0556699a)
- [OBSERVED] La détection de dépendance optionnelle se fait par import tenté, sans modèle de contraintes (source: tools/ci_local.py:4531) (code: C2 @8f2d0556699a)
- [OBSERVED] L'état d'exécution d'une tâche distingue COMPLETED, TIMEOUT et CRASHED (source: app/forge_scorecard.py:45) (code: C3 @8f2d0556699a)
- [OBSERVED] La qualité d'un livrable est notée par paliers OPTIMAL/PARTIAL/REJECTED/UNRATED (source: app/forge_scorecard.py:51) (code: C4 @8f2d0556699a)
- [OBSERVED] Les modules GitHub App et OAuth sont résolus par un point unique monkey-patchable (source: app/forge_mcp_registry.py:58) (code: C5 @8f2d0556699a)

## EVIDENCE
- [DECLARED] Les algorithmes de modulo scheduling fondés sur des solveurs optimaux servent à étudier et régler les heuristiques de modulo scheduling (preuve: E1)
- [DECLARED] L'approche optimale souffre de temps d'exécution de plus en plus longs (preuve: E1)
- [DECLARED] Une formulation plus efficace de l'espace de modulo scheduling diminue nettement le temps d'exécution des solveurs à programmes linéaires en nombres entiers (preuve: E1)
- [UNKNOWN] Le temps total est divisé par 8,6 sur 782 boucles Perfect Club, SPEC et Livermore ordonnancées pour un besoin minimal en registres (preuve: E1 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (forme ou preuve hors de ses propres preuves))
- [DECLARED] Des boucles nettement plus grandes peuvent être ordonnancées sous contraintes machine réalistes (preuve: E1)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune : le sujet (ordonnancement d'instructions de boucles en compilation, ILP) ne correspond à aucun organe Nokido ; pas d'expérience justifiée.

## NR
- Aucun test de non-régression à ajouter : aucune modification de code proposée.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_11fdb3b90b (Eichenberger & Davidson, formulation ILP efficace du modulo scheduling) relève de la compilation pour architectures VLIW/pipelinées et n'apporte pas de changement applicable à l'orchestration, à la CI locale ou au scoring de Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/8 couvertes, 3 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Comment fonctionne le mécanisme d'Efficient Formulation Optimal Modulo Schedulers ? (affirmations: 3)
- [NON_COUVERTE] Quelles sont les conditions nécessaires pour appliquer cette méthode ?
- [PARTIELLE] Quelles sont les limites et les contraintes de cette approche ? (affirmations: 2)
- [NON_COUVERTE] Quels sont les coûts associés à la mise en œuvre de cette technique ?
- [NON_COUVERTE] Comment comparer les résultats obtenus avec d'autres méthodes de planification ?
- [PARTIELLE] Quelles sont les applications concrètes de cette formulation efficace ? (affirmations: 1, 4)
- [NON_COUVERTE] Existe-t-il des études de cas ou des exemples d'utilisation réussie ?
- [NON_COUVERTE] Quelles sont les améliorations ou les extensions possibles de cette approche ?

> Manifeste : modele claude-opus-5-5 ; code @8f2d0556699a ; preuves 4/4 ; code 5/5, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T15:03:30.615838+00:00

> Couverture de la matiere : COMPLETE -- 1/1 fragments cites, 1/1 montres en entier au modele
