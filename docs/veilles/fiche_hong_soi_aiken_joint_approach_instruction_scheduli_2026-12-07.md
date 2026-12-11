## PATTERNS
- Exploration exhaustive non destructive (saturation d'égalité sur e-graphe) contre exploration stochastique à mémoire constante (MCMC sur un seul terme) pour la réécriture de programmes.
- Formalisation catégorique des e-graphes : e-hypergraphes et réécriture DPO, avec un résultat de réécriture unique pour chaque correspondance.
- Recherche stochastique : acceptation pondérée par l'écart de coût, redémarrages doux et durs, parallélisme par threads.
- Aucun gagnant global : chaque méthode domine sur certains bancs, et la recherche stochastique exige un réglage d'hyperparamètres.
- Une partie de la matière ingérée est hors sujet (algèbres de Cartier, modules test) : l'ingestion n'a pas filtré la pertinence pour wj_0a80560ece.

## NOKIDO_EXISTING
- [OBSERVED] Les boucles autonomes sont déclarées par un `Pattern` portant nom, fonction, intervalle et fenêtre horaire préférée, sans moteur de réécriture ni de recherche (source: app/forge_autonomous_loops.py:119) (code: C1 @8f2d0556699a)
- [UNKNOWN] Le schéma SQLite des boucles autonomes est appliqué instruction par instruction (source: app/forge_autonomous_loops.py:105) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Un juge illisible produit un résultat normalisé `ok=False` avec motif, durée et indicateurs timeout/oom (source: app/forge_soif_juges.py:64) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Les noms de juges sont normalisés par une table d'alias (source: app/forge_soif_juges.py:56) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Le gate de capacités sélectionne ses règles d'abord par classe d'action, puis par shell visé (source: tools/hook_capability_gate.py:513) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] La saturation d'égalité fait croître de façon non destructive un ensemble de programmes équivalents jusqu'à un point fixe, ce qui permet d'extraire un programme globalement optimal (preuve: E2, E3)
- [DECLARED] La recherche stochastique explore les termes équivalents par échantillonnage MCMC régi par une fonction de proposition et une fonction de coût (preuve: E78)
- [DECLARED] La recherche stochastique prend en charge des redémarrages doux (beta=0 périodiquement) et durs (réinitialisation après stagnation) (preuve: E78)
- [DECLARED] La recherche stochastique utilise une mémoire constante par thread, car elle ne maintient qu'un seul terme à la fois (preuve: E79, E80)
- [DECLARED] Ni la saturation d'égalité ni la recherche stochastique n'est Pareto-optimale par rapport à l'autre sur les 5 bancs (preuve: E94)
- [UNKNOWN] Une partie des fragments porte sur l'algèbre commutative et les opérateurs de Cartier, sans lien avec l'ordonnancement d'instructions ni les e-graphes (preuve: E177, E178, E179, E180, E181 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (forme ou preuve hors de ses propres preuves))
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Néant. La matière ne contient aucune donnée sur l'ordonnancement d'instructions, et le vivant fourni n'expose aucun moteur de réécriture auquel confronter les deux méthodes.

## NR
- Néant : aucune modification de code, donc aucun comportement à verrouiller.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA pour wj_0a80560ece. La veille compare deux stratégies de réécriture sur des bancs mathématiques et de compilation (E72, E94), sans application directe aux organes cités. Le reste de la matière est hors sujet (E177–E181).

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de la méthode conjointe Hong-Soi-Aiken pour l'ordonnancement des instructions et la réécriture algébrique via les graphes d'égalité (e-graphs) ?
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour appliquer cette approche e-graphs PLDI 2026 de manière optimale ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de passage à l'échelle (explosion combinatoire des e-graphs) identifiées par les auteurs ?
- [NON_COUVERTE] Quel est le coût en temps de calcul (overhead) et en mémoire de cette approche combinée par rapport aux passes traditionnelles de type LLVM ?
- [NON_COUVERTE] En quoi cette approche surpasse-t-elle les méthodes séquentielles séparant l'ordonnancement d'instructions et la réécriture algébrique ?
- [NON_COUVERTE] Comment appliquer concrètement cette stratégie d'optimisation conjointe dans un compilateur cible orienté local-first ?

> Manifeste : modele claude-opus-5-5 ; code @8f2d0556699a ; preuves 5/5 ; code 1/5, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T15:05:58.269164+00:00

> Couverture de la matiere : PARTIAL -- 11/178 fragments cites, 29/178 montres en entier au modele ; 148 ecarte(s) par le tri au budget ; non cites : E1, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42 ; tronques : E30 ; NON montres au modele : E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70
