## PATTERNS
- Le problème d'ordonnancement des phases de compilation est contourné par la saturation d'égalité : un e-graph accumule les variantes équivalentes et l'extraction choisit la moins coûteuse.
- Des sketches, esquisses partielles du programme cible, découpent la recherche en étapes logiques. La croissance de l'e-graph reste bornée, sans écrire de stratégie complète à la main.
- Pour le lambda-calcul dans un e-graph, l'encodage efficace combine les indices de De Bruijn et une substitution par extraction.
- Un LLM synthétise hors ligne des stratégies de saturation réutilisables (phases, répétitions, partition des règles, élagage guidé), puis les exécute en ligne à coût réduit.
- Des motifs de réécriture sont mis en cache depuis les preuves, avec un score qui combine le gain relatif de coût et la fréquence sur les cas réussis.
- La recherche stochastique (MCMC) est comparée à la saturation d'égalité : la première est parallèle à mémoire constante par thread, la seconde subit une explosion mémoire et un temps de saturation intractable.

## NOKIDO_EXISTING
- [UNKNOWN] Une boucle autonome est déclarée par un nom, une fonction, un intervalle, un drapeau LLM local, un drapeau d'activation et une fenêtre horaire préférée, sans notion de phase ni de budget d'itérations (source: app/forge_autonomous_loops.py:119) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] Le schéma SQLite des boucles est appliqué instruction par instruction après découpage sur `;` (source: app/forge_autonomous_loops.py:105) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] La base d'embeddings est cherchée d'abord sur V:, puis sous RAG (source: tools/forge_fts_trigram.py:52) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] L'espace disque libre illisible renvoie -1.0, une valeur qui ne doit pas être lue comme de la place disponible (source: tools/forge_fts_trigram.py:59) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] Chaque chargement d'instructions est consigné en une ligne JSONL qui contient la taille du fichier ou un marqueur ILLISIBLE (source: tools/hook_instructions_loaded.py:44) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [OBSERVED] Aucun organe cité n'implémente de moteur de réécriture de termes, d'e-graph ou d'extraction par coût (source: app/forge_autonomous_loops.py:119) (code: C1 @2c5c2364f1db)

## EVIDENCE
- [DECLARED] Les e-graphes représentent en espace polynomial un nombre exponentiel de termes, et même une infinité de termes en présence de cycles (preuve: E55, E56, E57)
- [DECLARED] L'associativité et la commutativité génèrent un nombre exponentiel de permutations qui limite le passage à l'échelle de la saturation d'égalité (preuve: E58)
- [DECLARED] Combiner la substitution par extraction et les indices de De Bruijn donne un encodage efficace du lambda-calcul (preuve: E87)
- [UNKNOWN] Selon les auteurs, retirer le cache de motifs dégrade le coût de 78,3 % en moyenne géométrique, et retirer la construction repeat le dégrade de 118,7 % (preuve: E150, E151 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] Sur les benchmarks de vectorisation, EggMind réduit le pic de RAM de 69,1 % en moyenne géométrique par rapport à la saturation complète (preuve: E147, E148 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] La recherche stochastique est embarrassingly parallel avec une mémoire constante par thread, alors que la mémoire de la saturation d'égalité peut exploser (preuve: E176)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune : Nokido ne contient ni compilateur ni système de réécriture auquel appliquer ces techniques.

## NR
- Aucun test de non-régression à ajouter : la fiche n'entraîne aucune modification du code.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_f0d51dfd9e porte sur l'optimisation de compilateurs par saturation d'égalité (e-graphs, sketches, synthèse de stratégies EqSat par LLM, comparaison avec la recherche stochastique). Aucun organe de Nokido ne manipule d'e-graph ni de règles de réécriture, donc aucune amélioration n'est retenue.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/8 couvertes, 3 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Comment fonctionne le mécanisme d'égalité de saturation dans le contexte de l'ordonnancement conjoint d'instructions ?
- [NON_COUVERTE] Quelles sont les conditions nécessaires pour une application réussie de l'égalité de saturation dans les EGRAPHS ?
- [PARTIELLE] Quelles sont les limites et les défis associés à l'utilisation de l'égalité de saturation pour l'ordonnancement des instructions ? (affirmations: 2, 4)
- [PARTIELLE] Quel est le coût computationnel de l'implémentation de l'égalité de saturation dans un système d'ordonnancement ? (affirmations: 2, 4)
- [PARTIELLE] Comment l'égalité de saturation se compare-t-elle à d'autres approches d'ordonnancement conjoint d'instructions ? (affirmations: 4)
- [NON_COUVERTE] Quelles sont les applications pratiques de l'égalité de saturation dans le domaine de l'informatique ?
- [NON_COUVERTE] Comment l'égalité de saturation peut-elle être intégrée dans un système d'écriture algébrique incrémentale ?
- [NON_COUVERTE] Quelles sont les conditions requises pour une implémentation efficace de l'égalité de saturation dans un système incrémental ?

> Manifeste : modele claude-opus-5-5 ; code @2c5c2364f1db ; preuves 4/4 ; code 1/6, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T17:23:52.908052+00:00

> Couverture de la matiere : PARTIAL -- 10/179 fragments cites, 45/179 montres en entier au modele ; 13 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E30, E31, E32, E33, E34, E35, E37, E43, E44, E45, E46, E47, E48, E49 ; tronques : E55 ; NON montres au modele : E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86, E87, E88, E89, E90, E91, E92, E93, E94, E95
