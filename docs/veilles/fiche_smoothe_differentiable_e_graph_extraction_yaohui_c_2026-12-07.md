## PATTERNS
- La représentation structurelle de départ biaise fortement le résultat d'une optimisation heuristique en aval, et la compacité exacte initiale ne prédit pas le meilleur point de départ.
- La saturation d'e-graph alterne avec une consolidation fonctionnelle périodique pour fusionner les régions équivalentes et limiter la fragmentation sémantique.
- Un substitut peu coûteux (simulation incrémentale bornée par un budget d'erreur) remplace la vérification exacte (SAT) pour classer les candidats.
- Une stratégie EqSat devient un artefact explicite (DSL EqSatL) qui porte la partition des règles, l'ordonnancement en phases et la simplification.
- La synthèse de stratégie par LLM passe par une boucle décision-exécution-feedback, avec un pool de candidats (best / promising / pending) et un cache de motifs de réécriture compacts plutôt que de preuves brutes.

## NOKIDO_EXISTING
- [OBSERVED] La veille GitHub lit le HEAD distant sans cloner et rend NO_CHANGE / UPDATED / UNKNOWN, sans jamais convertir UNKNOWN en NO_CHANGE (source: app/forge_autonomous_loops.py:3224) (code: C1 @8f2d0556699a)
- [UNKNOWN] La sélection veille d'un dépôt place README et .md/.txt en premier, écarte les gros fichiers de données et plafonne à un budget de chunks (source: tools/forge_veille_backfill.py:215) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [OBSERVED] Le filtre de dépôt n'accepte que les URL `github.com/owner/repo`, ce qui exclut les sources arXiv de cette veille (source: tools/forge_veille_backfill.py:200) (code: C3 @8f2d0556699a)

## EVIDENCE
- [UNKNOWN] Le biais structurel peut produire jusqu'à 42,77 % d'écart d'aire finale sous un même flot ALS (preuve: E1, E2, E12 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] La taille AIG exacte avant ALS n'identifie pas de façon fiable la meilleure structure de départ (preuve: E12, E13)
- [DECLARED] FRS alterne une saturation limitée en nœuds avec une consolidation fonctionnelle périodique pour réduire la fragmentation sémantique (preuve: E19, E20)
- [DECLARED] L'évaluation légère remplace la vérification de légalité SAT par une simulation incrémentale de la région affectée (preuve: E25)
- [DECLARED] EqSatL représente les stratégies EqSat comme des artefacts explicites, en couche d'orchestration au-dessus de moteurs comme egglog (preuve: E74)
- [DECLARED] EggMind met en cache des motifs de réécriture compacts plutôt que des preuves brutes, et les réutilise pour guider les propositions suivantes (preuve: E84, E85)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Néant : la veille ne propose aucun delta actionnable pour Nokido (wj_7e9f79491d).

## NR
- Aucune modification du code : `pat_veille_github_head`, `_selection_github` et `_est_depot_github` restent inchangés.
- Le brouillon `docs/veilles/brouillons/brouillon_wj_7e9f79491d_smoothe_differentiable_e_graph_extractio_2026-12-07.md` (sha ea714f4a53b5) est conservé tel quel.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA. Les domaines traités (synthèse logique approximative, e-graphs, vectorisation via EqSat) n'ont pas de point d'application dans les organes Nokido présentés.
- Le schéma EggMind (pool best / promising / pending, cache de motifs compacts) reste générique. Le contexte du vivant ne fournit aucun organe qui permettrait d'établir un manque correspondant, donc aucune amélioration n'est retenue.
- Référence : wj_7e9f79491d.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme mathématique exact de la relaxation différentiable (SmoothE) appliquée à l'extraction dans les e-graphs ?
- [NON_COUVERTE] Quelles sont les conditions d'optimalité et de convergence de cette méthode par rapport à l'extraction gloutonne ou par ILP classique ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de SmoothE face à la combinatoire des grands e-graphs ?
- [NON_COUVERTE] Quel est le coût en termes de temps de calcul et d'empreinte mémoire pour l'optimisation différentiable comparativement aux approches existantes ?
- [NON_COUVERTE] Comment SmoothE se compare-t-il empiriquement (précision, overhead) aux extracteurs de référence d'ASPLOS 2025 sur des charges de travail de compilation ou de synthèse de circuits ?
- [NON_COUVERTE] Comment intégrer ce mécanisme d'extraction différentiable dans un pipeline de réécriture de graphes local-first existant ?

> Manifeste : modele claude-opus-5-5 ; code @8f2d0556699a ; preuves 5/5 ; code 2/3, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T15:05:20.632166+00:00

> Couverture de la matiere : PARTIAL -- 10/103 fragments cites, 34/103 montres en entier au modele ; non cites : E4, E5, E6, E7, E8, E9, E14, E15, E16, E17, E18, E21, E22, E23, E24, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50 ; tronques : E38 ; NON montres au modele : E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84

Completee par [[fiche_smoothe_differentiable_e_graph_extraction_yaohui_c_2026-12-07__wj_8c53ebacdb]] (veille wj_8c53ebacdb, meme sujet).
