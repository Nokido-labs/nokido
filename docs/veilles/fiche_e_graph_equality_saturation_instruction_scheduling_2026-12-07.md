## PATTERNS
- Partager un état commun entre plusieurs hypothèses contradictoires, au lieu de dupliquer tout l'état à chaque disjonction de cas.
- Représenter chaque hypothèse comme un raffinement monotone (unions supplémentaires seulement) d'une relation racine, avec une union-find réduite par hypothèse.
- Guider une recherche exhaustive par une suite de jalons intermédiaires, en repartant d'une structure neuve à chaque jalon, pour borner sa croissance.
- Ne jamais muter une variante existante : chaque réécriture ajoute une variante équivalente, puis une fonction de coût choisit la meilleure.
- Relier la terminaison de la saturation à celle du chase en bases de données, avec un critère syntaxique d'acyclicité.

## NOKIDO_EXISTING
- [OBSERVED] `_ensure_schema` ouvre la base SQLite et exécute une à une les instructions du schéma, découpées sur `;` (source: app/forge_autonomous_loops.py:105) (code: C1 @c98b54fef609)
- [OBSERVED] `Pattern` décrit une boucle autonome par nom, fonction, intervalle, besoin de LLM local et fenêtre horaire préférée (source: app/forge_autonomous_loops.py:119) (code: C2 @c98b54fef609)
- [OBSERVED] `_db` cherche `embeddings.db` sur `V:` puis sous `RAG/`, et retourne None si aucun des deux n'existe (source: tools/forge_fts_trigram.py:52) (code: C3 @c98b54fef609)
- [OBSERVED] `_libre_go` retourne -1.0 sur OSError pour qu'un disque illisible ne soit pas lu comme de l'espace libre (source: tools/forge_fts_trigram.py:59) (code: C4 @c98b54fef609)
- [OBSERVED] `_taille` retourne `ILLISIBLE: <type d'erreur>` au lieu d'une taille quand le fichier est inaccessible (source: tools/hook_instructions_loaded.py:37) (code: C5 @c98b54fef609)
- [OBSERVED] `consigner` ajoute une ligne JSON par événement de chargement d'instructions dans un journal (source: tools/hook_instructions_loaded.py:44) (code: C6 @c98b54fef609)

## EVIDENCE
- [DECLARED] Les colored e-graphs supportent des centaines d'hypothèses et des millions de termes avec un espace inférieur d'un ordre de grandeur et un temps similaire (preuve: E1)
- [DECLARED] Une disjonction de cas qui duplique l'e-graph entier oblige à refaire chaque réécriture dans chaque copie, ce qui double temps et mémoire (preuve: E2, E3)
- [DECLARED] Les colored e-graphs gardent une union-find maîtresse et, par couleur, une union-find plus petite limitée aux représentants fusionnés dans cette couleur (preuve: E6)
- [DECLARED] Avec un guidage par sketches, la taille maximale de l'e-graph est inférieure de trois ordres de grandeur à celle de la recherche non guidée (preuve: E18)
- [DECLARED] La saturation non guidée trouve le but blocking en 1 h avec 35 GB, et d'autres buts échouent au-delà de 60 GB (preuve: E17)
- [DECLARED] E-Path est monotone : une réécriture ajoute une nouvelle E-Sequence sans jamais modifier les séquences existantes (preuve: E21)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune : aucun organe Nokido cité ne fait de réécriture de termes, d'optimisation de programmes ni de raisonnement équationnel sur lequel porter un essai.

## NR
- Aucune modification de code, donc aucun test de non-régression à ajouter.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_e7ff6f3275 traite des e-graphs et de la saturation d'égalité pour la preuve et l'optimisation de compilateurs. Le vivant cité (ordonnanceur de boucles, index FTS, journal de hooks) n'expose aucun moteur de réécriture où ces motifs s'appliqueraient.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de saturation d'égalité par e-graphs appliqué à l'ordonnancement d'instructions et à l'extraction conjointe ?
- [NON_COUVERTE] Quelles sont les conditions de terminaison et d'optimalité formelle de l'algorithme d'extraction conjointe selon Aiken et Stanford (2026) ?
- [PARTIELLE] Quelles sont les limites théoriques et pratiques de passage à l'échelle des e-graphs sur des blocs de code de grande taille ? (affirmations: 1, 5)
- [PARTIELLE] Quel est le coût en temps de calcul et en mémoire de l'exploration combinatoire par rapport aux méthodes heuristiques traditionnelles ? (affirmations: 5)
- [NON_COUVERTE] Comment cette approche se compare-t-elle quantitativement aux planificateurs par programmation linéaire (ILP) et par recherche guidée ?
- [NON_COUVERTE] Quels sont les gains mesurés sur l'IPC (Instructions Per Cycle) et la réduction de la pression sur les registres lors de l'application concrète ?

> Manifeste : modele claude-opus-5-5 ; code @c98b54fef609 ; preuves 6/6 ; code 6/6, hors sujet 0 ; lacunes 0/1 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-07T15:45:44.494837+00:00

> Couverture de la matiere : SAMPLED -- 7/28 fragments cites, 28/28 montres en entier au modele ; 268 ecarte(s) par le tri au budget ; non cites : E4, E5, E7, E8, E9, E10, E11, E12, E13, E15, E16, E19, E20, E22, E23, E24, E25, E26, E27, E28, E29
