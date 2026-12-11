## PATTERNS
- Allocation de registres et ordonnancement d'instructions traités comme un seul problème d'optimisation combinatoire (programmation par contraintes) plutôt que par heuristiques séparées.
- Ajout de contraintes impliquées, logiquement redondantes, pour réduire l'effort de recherche du solveur.
- Pipeline de compilation modulaire par passes (CFG, analyses, optimisations scalaires, allocation, ordonnancement DDG, émission binaire).
- Allocation linear-scan sensible aux boucles et ordonnanceur de liste post-lowering sur graphe de dépendances.
- Rapport de compilation JSON déterministe exposant métriques statiques et traces d'exécution des passes.
- Allocation par coloration de graphe dans un compilateur pédagogique RTL vers ARMv7.

## NOKIDO_EXISTING
- [OBSERVED] `register_pattern` enregistre des routines autonomes périodiques (intervalle, fenêtre préférée), sans rapport avec l'allocation de registres machine (source: app/forge_autonomous_loops.py:134) (code: C1 @f532eab637ee)
- [UNKNOWN] `DIContainer` est un conteneur d'injection de dépendances ; son `register` enregistre des factories de services (source: app/core/di_container.py:49) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] `register` de forge_agency enregistre une action et son effet prédit (forward model) (source: app/forge_agency.py:55) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] `register` de forge_dsl associe un nom d'opération à un handler DSL (source: app/forge_dsl.py:180) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Aucune des définitions fournies ne porte de back-end de compilation, d'allocation de registres ni d'ordonnancement d'instructions ; l'homonymie « register » est sans lien sémantique (source: app/forge_dsl.py:180) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-flash-lite-latest=HORS_SUJET)

## EVIDENCE
- [DECLARED] Une thèse évalue des contraintes impliquées pour l'allocation de registres et l'ordonnancement d'instructions dans un back-end de compilateur à base de contraintes (preuve: E1)
- [DECLARED] Unison intègre allocation de registres et ordonnancement d'instructions dans un modèle combinatoire unique et produit du code jusqu'à 41 % plus rapide que LLVM sur Hexagon, avec 7 % d'amélioration moyenne (preuve: E2)
- [DECLARED] Unison passe à l'échelle sur des fonctions de taille moyenne jusqu'à 1000 instructions (preuve: E2)
- [DECLARED] La chaîne AEC compile du PTX vers un flux d'instructions AEC 128 bits avec allocation linear-scan sensible aux boucles et ordonnanceur de liste DDG post-lowering (preuve: E4, E9, E10)
- [DECLARED] La chaîne AEC produit un rapport JSON déterministe avec comptes d'instructions, usage des registres, statistiques de spill et traces des passes (preuve: E12 -- PARTIALLY_SUPPORTED)
- [DECLARED] RTL-Compiler alloue les registres par coloration de graphe et compile du RTL GCC vers de l'assembleur ARMv7 (preuve: E20)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune : la veille wj_f0f6d1d389 porte sur des back-ends de compilateurs machine, domaine absent du périmètre d'orchestration de Nokido ; aucune expérience justifiée.

## NR
- Aucun code Nokido modifié ; aucune non-régression à ajouter.
- Ne pas confondre les fonctions `register` / `register_pattern` existantes avec l'allocation de registres lors de futures veilles (homonymie seule).

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_f0f6d1d389 (allocation de registres et ordonnancement d'instructions en compilation) n'apporte aucun motif transposable à Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme mathématique exact de la programmation par contraintes pour coupler l'allocation de registres et l'ordonnancement des instructions ? (affirmations: 1, 2)
- [NON_COUVERTE] Quelles sont les conditions d'optimalité et les hypothèses de graphe de dépendance requises pour garantir la convergence du solveur ?
- [PARTIELLE] Quelles sont les limites théoriques et pratiques de passage à l'échelle (scalabilité) de cette approche sur des architectures superscalaires complexes ? (affirmations: 3)
- [NON_COUVERTE] Quel est le coût calculatoire (temps CPU et empreinte mémoire) par rapport aux heuristiques traditionnelles de type Chaitin-Briggs ou list scheduling ?
- [NON_COUVERTE] Comment cette approche par contraintes se compare-t-elle quantitativement aux méthodes par génération de colonnes ou par apprentissage par renforcement ?
- [NON_COUVERTE] Quelles sont les applications concrètes de cette technique pour les compilateurs JIT (Just-In-Time) sous contrainte de latence stricte ?

> Manifeste : modele claude-opus-5-5 ; code @f532eab637ee ; preuves 5/5 ; code 1/5, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T17:11:47.396045+00:00

> Couverture de la matiere : COMPLETE -- 7/20 fragments cites, 20/20 montres en entier au modele ; non cites : E3, E5, E6, E7, E8, E11, E13, E14, E15, E16, E17, E18, E19

Complete [[fiche_integrated_register_allocation_and_instruction_sch_2026-12-07]] (veille wj_b597de3b06, meme sujet) : fiche versionnee de la veille wj_f0f6d1d389.
