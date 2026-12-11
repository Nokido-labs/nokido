## PATTERNS
- Allocation de registres et ordonnancement d'instructions traités conjointement plutôt qu'en phases séparées, avec contrôle dynamique de la pression registres.
- Heuristiques (list scheduling) ajustées par algorithme génétique quand l'optimum est hors de portée.
- Hiérarchisation du banc de registres (deux niveaux) pour absorber la pression sans pénaliser le temps de cycle.
- Sur processeurs out-of-order, priorité à la réduction du spill plutôt qu'à l'exposition du parallélisme à la compilation.
- Génération de code VLIW en clusters orientée vers la gestion des ports d'accès au banc de registres global.

## NOKIDO_EXISTING
- [OBSERVED] `register_pattern` enregistre une routine périodique de l'ordonnanceur souverain (intervalle, fenêtre préférée, besoin de LLM local), sans rapport avec des registres matériels (source: app/forge_autonomous_loops.py:134) (code: C1 @f532eab637ee)
- [OBSERVED] `pat_semantic_pressure` lance le cycle d'autopoïèse sémantique sur 7 jours ; la « pression » y est sémantique, pas une pression registres (source: app/forge_autonomous_loops.py:2377) (code: C2 @f532eab637ee)
- [OBSERVED] `register` de forge_agency enregistre une action et son effet prédit par le world model (source: app/forge_agency.py:55) (code: C3 @f532eab637ee)
- [OBSERVED] `register` de forge_dsl associe un nom d'opération à un handler (source: app/forge_dsl.py:180) (code: C4 @f532eab637ee)
- [UNKNOWN] `_regles_du_shell` sélectionne les règles du gate par classe d'action puis par shell visé (source: tools/hook_capability_gate.py:513) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] Une organisation hiérarchique à deux niveaux du banc de registres VLIW obtient 10 à 14 % d'accélération face à un banc monolithique de 64 registres, avec 43 % de surface en moins (preuve: E1)
- [DECLARED] Pour les processeurs out-of-order, l'effort de compilation doit porter sur la réduction de la pression registres et du spill plutôt que sur l'exposition du parallélisme (preuve: E2)
- [DECLARED] Un algorithme génétique qui ajuste les heuristiques du list scheduling surpasse souvent l'heuristique statique et gère des cas de pression du banc de registres impossibles à ordonnancer autrement (preuve: E3)
- [UNKNOWN] Une approche unifiée d'ordonnancement et d'allocation de registres sensible au WCET sur VLIW en clusters améliore le WCET de 10,23 % en moyenne et jusqu'à 29,61 % sur 20 benchmarks (preuve: E4 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Des optimisations de génération de code pour l'architecture RFCC Lily réduisent les pénalités de performance et d'énergie dues au nombre limité de ports du banc de registres global (preuve: E5)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune : la veille wj_9a8dfd93e4 traite de compilation pour architectures VLIW/out-of-order ; Nokido ne compile pas vers du matériel et ne gère aucun banc de registres.

## NR
- Aucun test de non-régression requis : aucune modification de code proposée.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_9a8dfd93e4 ne recoupe Nokido que par homonymie lexicale (« register », « pressure », « scheduling ») ; les organes cités sont un ordonnanceur de routines, un registre d'intentions et un registre d'opérations DSL, étrangers à l'allocation de registres matériels.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/8 couvertes, 0 partielles, 8 non couvertes, 0 illisibles.

- [NON_COUVERTE] Comment fonctionne l'allocation de mémoire scratchpad dans un environnement VLIW avec prise en compte de la pression sur les registres ?
- [NON_COUVERTE] Quelles sont les conditions optimales pour une allocation efficace des registres et des scratchpads dans un tel contexte ?
- [NON_COUVERTE] Quelles sont les limites et les contraintes de ce mécanisme d'allocation ?
- [NON_COUVERTE] Quels sont les coûts associés à la mise en œuvre de cette approche ?
- [NON_COUVERTE] Comment comparer les performances de ce mécanisme avec d'autres méthodes d'allocation de registres ?
- [NON_COUVERTE] Quelles sont les applications pratiques de cette technique d'instruction scheduling ?
- [NON_COUVERTE] Existe-t-il des études de cas ou des exemples concrets d'utilisation réussie de ce mécanisme ?
- [NON_COUVERTE] Quelles sont les meilleures pratiques à suivre pour une implémentation efficace ?

> Manifeste : modele claude-opus-5-5 ; code @f532eab637ee ; preuves 4/4 ; code 4/5, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T17:11:28.284185+00:00

> Couverture de la matiere : COMPLETE -- 5/5 fragments cites, 5/5 montres en entier au modele

Complete [[fiche_register_pressure_aware_instruction_scheduling_scr_2026-12-07]] (veille wj_8aafc244f1, meme sujet) : fiche versionnee de la veille wj_9a8dfd93e4.
