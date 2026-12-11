## PATTERNS
- Ordonnancement d'instructions et allocation de registres traités conjointement plutôt qu'en phases séparées, pour un compilateur VLIW ou généraliste.
- Fonction de coût de pression registres calculée sur tout l'ordonnancement (somme des intervalles de vie) plutôt qu'au seul pic.
- Contrôle dynamique de la pression registres guidé par le pire temps d'exécution (WCET) en temps réel embarqué.
- Regroupement du graphe de dépendances de données pour limiter les transferts et l'énergie sur VLIW à bancs de registres distribués.
- Optimisation combinatoire exacte (programmation par contraintes, branch-and-bound) qui accepte un temps de compilation plus long en échange d'une meilleure qualité de code.

## NOKIDO_EXISTING
- [OBSERVED] `register_pattern` est un décorateur qui enregistre une routine planifiée dans `PATTERNS` (nom, intervalle, fenêtre préférée). Ce n'est pas un registre matériel. (source: app/forge_autonomous_loops.py:134) (code: C1 @8f2d0556699a)
- [OBSERVED] `pat_semantic_pressure` lance `autopoiesis_cycle` sur 7 jours. La « pression » y est sémantique, sans lien avec la pression registres. (source: app/forge_autonomous_loops.py:2377) (code: C2 @8f2d0556699a)
- [OBSERVED] `register` de forge_dsl associe un nom d'opération DSL à un handler dans `_HANDLERS`. (source: app/forge_dsl.py:180) (code: C3 @8f2d0556699a)
- [OBSERVED] `register` de forge_agency enregistre une action et son effet prédit sous un intent_id. (source: app/forge_agency.py:55) (code: C4 @8f2d0556699a)
- [UNKNOWN] `_regles_du_shell` choisit les règles du gate selon la classe d'action et le shell visé. Aucun ordonnancement d'instructions n'y figure. (source: tools/hook_capability_gate.py:513) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] Des register files distribués à power gating, couplés à l'ordonnancement DCCS sous contrainte d'échéance, rendent la consommation d'un VLIW proportionnelle au parallélisme exploité. (preuve: E1 -- PARTIALLY_SUPPORTED)
- [UNKNOWN] Une heuristique unifiée d'ordonnancement et d'allocation, avec contrôle dynamique de la pression registres guidé par le WCET, réduit le WCET de 10,23 % en moyenne et jusqu'à 29,61 % sur 20 benchmarks. (preuve: E2 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] Minimiser la somme des longueurs d'intervalles de vie par branch-and-bound produit nettement moins de spill que la minimisation du pic, avec jusqu'à 49 % de gain sur CPU2006 face au scheduler par défaut de LLVM. (preuve: E3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-flash-lite-latest=CONTRADICTED ; reparation rejetee (JURY_INCOMPLET))
- [DECLARED] Sur le VLIW Lily (clusters connectés par register file), des optimisations de génération de code réduisent la pénalité de performance et d'énergie due au nombre limité de ports d'accès au register file global. (preuve: E4)
- [UNKNOWN] Unison résout conjointement allocation et ordonnancement par programmation par contraintes, jusqu'à 946 instructions de façon optimale, avec un speedup moyen estimé de 1,1 % à 10 %. (preuve: E5 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune expérience. Les fragments portent sur la compilation bas niveau (VLIW, LLVM, register files matériels), un domaine absent du périmètre de Nokido (orchestration, RAG, devops, sécurité).
- La convergence avec le code de Nokido est purement lexicale : « register » y désigne des décorateurs d'enregistrement et « pressure » une pression sémantique.

## NR
- Aucun test de non-régression requis : aucun changement de code n'est proposé.
- Garde-fou de tri : une veille rattachée par homonymie (register, pressure) ne doit pas produire de lacune Nokido.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA pour la veille wj_8aafc244f1. Les techniques d'ordonnancement d'instructions et d'allocation de registres ne s'appliquent pas aux organes de Nokido. Le rattachement provient d'une collision lexicale avec `register_pattern`, `register` et `pat_semantic_pressure`.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact d'interaction entre l'ordonnancement des instructions sensible à la pression des registres et l'allocation de scratchpad dans les architectures VLIW ?
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour appliquer cette co-optimisation sans pénalité de cycle ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de cette approche face à la complexité croissante des graphes de dépendance ?
- [NON_COUVERTE] Quel est le coût en cycles d'exécution et en empreinte mémoire de la résolution conjointe de ces deux problématiques de compilation ?
- [NON_COUVERTE] Comment cette stratégie se compare-t-elle aux méthodes séparées traditionnelles (ordonnancement puis allocation) en termes de performance et de consommation énergétique ?
- [NON_COUVERTE] Quels cas d'usage industriels et embarqués bénéficient concrètement de cette technique à l'horizon 2026 ?

> Manifeste : modele claude-opus-5-5 ; code @8f2d0556699a ; preuves 2/2 ; code 4/5, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T15:07:06.033555+00:00

> Couverture de la matiere : COMPLETE -- 5/5 fragments cites, 5/5 montres en entier au modele

Completee par [[fiche_register_pressure_aware_instruction_scheduling_scr_2026-12-07__wj_9a8dfd93e4]] (veille wj_9a8dfd93e4, meme sujet).
