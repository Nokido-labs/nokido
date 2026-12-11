## PATTERNS
- La recherche multi-objectif d'hyperparamètres combine TPE et un modèle de régression par processus gaussien qui tient compte d'un bruit hétérogène.
- Plusieurs objectifs sont ramenés à un seul par une scalarisation de Tchebycheff augmentée, avec des poids tirés au hasard.
- NSGA-II classe les individus par tri non dominé, puis par distance de crowding.
- Le dimensionnement de la population est critique : avec une population égale à la taille du front de Pareto, NSGA-II perd une partie de ce front. Une population au moins quatre fois plus grande restaure les garanties.
- Retirer les individus un par un et recalculer la distance de crowding après chaque retrait améliore la couverture du front.
- À partir de trois objectifs, NSGA-II ne suffit plus et NSGA-III prend le relais.

## NOKIDO_EXISTING
- [OBSERVED] Pool de workers Python préchauffés, avec redémarrage après un nombre fixé d'exécutions et un timeout par défaut (source: app/forge_python_runner.py:126) (code: C1 @eff4ed995d2b)
- [OBSERVED] Exécution isolée d'un code Python (source: app/forge_python_runner.py:46) (code: C2 @eff4ed995d2b)
- [OBSERVED] Diagnostic du runtime : version, implémentation, build free-threaded, exécutable (source: app/forge_python_runtime.py:33) (code: C3 @eff4ed995d2b)
- [OBSERVED] Recommandation du nombre de workers (source: app/forge_python_runtime.py:45) (code: C4 @eff4ed995d2b)
- [OBSERVED] Charge de benchmark CPU en pur Python, soumise au GIL, basée sur fib(25) (source: tools/bench_multithread.py:50) (code: C5 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] La méthode multi-objectif combine TPE et une régression par processus gaussien avec bruit hétérogène (preuve: E1, E2, E4, E5, E10)
- [DECLARED] La scalarisation de Tchebycheff augmentée, avec des poids aléatoires, ramène plusieurs objectifs à un seul (preuve: E6)
- [DECLARED] NSGA-II, avec une population quatre fois plus grande que le front de Pareto, obtient les mêmes garanties asymptotiques que SEMO et GSEMO sur OneMinMax et LeadingOnesTrailingZeroes (preuve: E16, E17)
- [DECLARED] Avec une population égale à la taille du front, environ 20 % du front reste non couvert sur OneMinMax et environ 40 % sur LeadingOnesTrailingZeroes (preuve: E29, E38)
- [DECLARED] Retirer les individus un par un en recalculant la distance de crowding donne une garantie d'approximation en O(n/N) (preuve: E29, E38)
- [DECLARED] La partition du tri non dominé rapide se calcule en temps quadratique (preuve: E47)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune expérience. Le contexte du vivant ne montre aucune boucle d'optimisation d'hyperparamètres ni aucune sélection multi-objectif à laquelle appliquer les motifs de la veille wj_b24785de85.

## NR
- Aucune modification du code, donc aucun test de non-régression à ajouter.
- Les tests existants autour de `PythonRunner` (app/forge_python_runner.py:126) et `_python_ui` (tools/ci_local.py:4947) restent inchangés.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_b24785de85 porte sur la théorie de l'optimisation multi-objectif (TPE avec processus gaussien, temps d'exécution de NSGA-II). Les organes du contexte du vivant concernent l'exécution Python, le diagnostic du runtime, les benchmarks et le pont MCP. Aucun d'eux n'est un composant d'optimisation sur lequel appliquer ces résultats.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme mathématique exact du TPE multi-objectifs combiné à NSGA-II dans Optuna pour l'échantillonnage des hyperparamètres ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour exécuter efficacement cette optimisation sous Python en 2026 ?
- [NON_COUVERTE] Quelles sont les limites de scalabilité de l'algorithme face à un nombre élevé de dimensions et d'objectifs (>3) ?
- [PARTIELLE] Quel est le coût en temps de calcul et en mémoire par rapport à un échantillonnage aléatoire ou à des approches par processus gaussiens purs ? (affirmations: 6)
- [NON_COUVERTE] Comment Optuna NSGA-II se compare-t-il empiriquement aux autres samplers multi-objectifs (NSGA-III, MOTPE, BoTorch) sur des benchmarks standards ?
- [NON_COUVERTE] Quels sont les cas d'application industrielle concrets où cette configuration surpasse les méthodes d'optimisation mono-objectif agrégées ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 5/6, hors sujet 1 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:16:25.156050+00:00

> Couverture de la matiere : PARTIAL -- 11/50 fragments cites, 31/50 montres en entier au modele ; non cites : E3, E7, E8, E9, E11, E12, E13, E14, E15, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E30, E31, E32, E33, E34, E35, E36, E37, E39, E40, E41, E42, E43, E44, E45, E46, E48, E49, E50 ; NON montres au modele : E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50
