## PATTERNS
- Synthèse hors ligne, guidée par LLM, de stratégies d'equality saturation (EqSat) réutilisables, exprimées dans un DSL inspectable (EqSatL), puis rejouées en ligne.
- Contrôle de la recherche par trois leviers : partition des règles par tags sémantiques, ordonnancement en phases et répétitions (flow tree), simplification promue au rang de nœud de contrôle.
- Workflow agentique spécialisé (Strategist, Generator, Evaluator, Partitioner, Simplifier) avec cache de motifs de réécriture tirés des arbres de preuve.
- Garde-fous de tractabilité : modèle de risque fondé sur le graphe de dépendances des règles, et indices de simplification fournis par le LLM.
- Extraction de DAG dans un e-graphe encodée en Answer Set Programming : acyclicité portée par la sémantique de modèle stable, propagateurs dédiés, compétitive avec l'ILP exact.

## NOKIDO_EXISTING
- [OBSERVED] Nokido sait ingérer une source PDF en markdown via une fonction dédiée (source: tools/ingest_pdf.py:53) (code: C1 @f532eab637ee)
- [UNKNOWN] La sélection de veille d'un dépôt place les README et les fichiers .md/.txt avant le code, et applique un budget de chunks (source: tools/forge_veille_backfill.py:215) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [OBSERVED] La veille GitHub classe le HEAD distant en NO_CHANGE, UPDATED ou UNKNOWN sans cloner le dépôt (source: app/forge_autonomous_loops.py:3224) (code: C3 @f532eab637ee)
- [UNKNOWN] Un filtre restreint les URL de veille GitHub aux dépôts `github.com/owner/repo` (source: tools/forge_veille_backfill.py:200) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] EggMind est un framework guidé par LLM qui synthétise des stratégies EqSat réutilisables (preuve: E1, E2, E9)
- [DECLARED] EqSatL ordonne les applications de rulesets en phases, séquences et régions de répétition au moyen d'un flow tree (preuve: E29, E30)
- [UNKNOWN] Sur la famille de benchmarks de vectorisation, EggMind réduit le coût final de 45,1 % en moyenne géométrique et la RAM de pointe de 69,1 % (preuve: E46 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] Une synthèse hors ligne dure 31,8 minutes, nécessite 53 requêtes au modèle et coûte environ 3,16 $ (preuve: E48 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Quatre agents opérant sur egglog brut n'atteignent que la parité avec la baseline EqSat complète (preuve: E54)
- [DECLARED] L'encodage ASP de Philip est compétitif avec l'extraction exacte fondée sur l'ILP (preuve: E77 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune : le domaine source (optimisation de compilateur par e-graphes, extraction ASP/ILP) n'a aucun point d'insertion dans les organes de Nokido présents dans le contexte.

## NR
- La fiche wj_8c53ebacdb ne doit produire aucune tâche dans la file d'évolution (valeur A_ECARTER).
- Les affirmations répétées issues de E79 (« plus lent que l'ILP optimisé sur les instances avec un grand nombre de variables … ») sont une dégénérescence de l'extracteur : elles ne doivent être ni citées ni réingérées.
- Le brouillon sha abb945c0b73a reste conservé tel quel, aucune réécriture.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : wj_8c53ebacdb (EggMind/EqSatL et extraction d'e-graphe par ASP) relève de l'optimisation de compilateurs et n'apporte aucun mécanisme transposable à un organe Nokido identifié.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme mathématique exact de SmoothE pour la relaxation différentiable de l'extraction sur e-graphs par rapport à l'approche gloutonne (greedy-DAG) ?
- [NON_COUVERTE] Quelles sont les conditions de convergence et de stabilité de l'optimisation de gradient conjointe sur l'espace des e-classes et des e-nœuds ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de SmoothE face à l'explosion combinatoire des e-graphs de grande taille ?
- [NON_COUVERTE] Quel est le coût en termes de complexité temporelle, spatiale et d'empreinte mémoire par rapport aux extracteurs basés sur ILP (Integer Linear Programming) ou réécriture probabiliste ?
- [NON_COUVERTE] Comment les performances de SmoothE (qualité de l'expression extraite et temps de compilation) se comparent-elles aux heuristiques actuelles d'ASPLOS 2025 sur des benchmarks de graphes de calcul (ex: MLIR, TVM) ?
- [NON_COUVERTE] Quelles sont les conditions d'intégration de SmoothE dans un pipeline de compilation existant orienté local-first ou edge-AI ?

> Manifeste : modele claude-opus-5-5 ; code @f532eab637ee ; preuves 3/3 ; code 2/4, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T17:10:21.695836+00:00

> Couverture de la matiere : PARTIAL -- 9/79 fragments cites, 31/79 montres en entier au modele ; non cites : E8, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E22, E23, E24, E25, E26, E27, E28, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E47, E49, E50, E51, E52, E53 ; tronques : E38 ; NON montres au modele : E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80

Complete [[fiche_smoothe_differentiable_e_graph_extraction_yaohui_c_2026-12-07]] (veille wj_7e9f79491d, meme sujet) : fiche versionnee de la veille wj_8c53ebacdb.
