## PATTERNS
- Le modulo scheduling sert de cadre commun pour le software pipelining des boucles internes ; l'iterative modulo scheduling en est une variante praticable sur des modeles machine realistes.
- Les branches conditionnelles dans une boucle se gerent par conversion en code lineaire avant ordonnancement (Hierarchical Reduction, If-conversion predicatee, Enhanced Modulo Scheduling).
- Un pipeline logiciel peut minimiser la pression registres sans allonger le temps d'execution minimal (slack scheduling bidirectionnel).
- Une formulation unique d'ordonnancement peut arbitrer parallelisme, localite, contiguite des acces et permutation du layout memoire, ce qui reduit le probleme d'ordre des phases.
- Veille wj_8649fce317 : sujet compilation et ordonnancement d'instructions, sans lien avec les boucles de test ou d'amelioration de Nokido (homonymie « loop »).

## NOKIDO_EXISTING
- [OBSERVED] Boucle fermee tests -> erreurs -> patch -> tests, bornee par max_iterations (source: app/forge_test_fix_loop.py:42) (code: C1 @f532eab637ee)
- [OBSERVED] Point d'entree de la boucle test-fix (source: app/forge_test_fix_loop.py:186) (code: C2 @f532eab637ee)
- [OBSERVED] Commande @loop qui lance la boucle d'amelioration autonome sur un tronc separe (source: app/forge_handlers.py:105) (code: C3 @f532eab637ee)
- [OBSERVED] Boucle daemon des boucles autonomes (source: app/forge_autonomous_loops.py:4064) (code: C4 @f532eab637ee)
- [OBSERVED] Selection de tests impactes avec testmon comme moteur, repli heuristique par fichiers (source: tools/ci_local.py:4539) (code: C5 @f532eab637ee)

## EVIDENCE
- [DECLARED] L'iterative modulo scheduling est un algorithme pratique de software pipelining des boucles internes qui gere des modeles machine realistes (preuve: E3)
- [DECLARED] L'Enhanced Modulo Scheduling (EMS) permet d'obtenir un Initiation Interval minimal plus bas que Hierarchical Reduction et performe environ 18 % mieux pour les architectures supportant une branche par cycle. (preuve: E2 -- REPAREE)
- [DECLARED] Avec une branche par cycle, l'If-conversion avec execution predicatee surpasse EMS (preuve: E2)
- [DECLARED] Le slack scheduling bidirectionnel pipeline une boucle a pression registres minimale sans sacrifier son temps d'execution minimal (preuve: E4)
- [DECLARED] La strategie R-Stream optimise conjointement parallelisme, localite, contiguite des acces et permutations de layout dans une seule formulation (preuve: E1)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune : les fragments portent sur l'ordonnancement d'instructions machine en compilateur ; aucun organe montre dans app/ ou tools/ n'ordonnance des instructions.

## NR
- Aucun test de non-regression a ajouter : aucun changement de code propose.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_8649fce317 traite du software pipelining et du modulo scheduling en compilateur. Les « loops » de Nokido sont des boucles de test, de CI et d'amelioration, pas des boucles d'instructions. Le recouvrement n'est que lexical.
- Je ne sais pas si un ordonnanceur d'instructions existe hors de app/ et tools/, par exemple dans le code du take-home qui n'est pas suivi par git. Il n'est pas dans le contexte fourni. S'il existe, il faudra reevaluer cette veille contre ce code-la.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes exacts du software pipelining combiné au modulo scheduling et au loop unrolling en 2026 ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour appliquer l'analyse des dépendances d'Allen-Kennedy dans ce contexte ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de la vectorisation automatique sur ces boucles déroulées ?
- [PARTIELLE] Quel est le coût en termes de complexité de compilation et d'occupation des registres (register pressure) ? (affirmations: 4)
- [NON_COUVERTE] En quoi cette approche surpasse-t-elle les méthodes traditionnelles de vectorisation par blocs (comparaison de performance) ?
- [NON_COUVERTE] Quels cas d'usage industriels concrets bénéficient actuellement de cette synergie d'optimisation ?

> Manifeste : modele claude-opus-5-5 ; code @f532eab637ee ; preuves 4/4 ; code 5/5, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T17:13:30.770050+00:00

> Couverture de la matiere : COMPLETE -- 4/4 fragments cites, 4/4 montres en entier au modele
