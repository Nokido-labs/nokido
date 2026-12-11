## PATTERNS
- Le code est représenté comme un multigraphe orienté et attribué, construit à partir de l'IR du compilateur (LLVM, XLA HLO), donc indépendant du langage source.
- Le graphe réunit trois relations, chacune portée par des arêtes typées : flot de contrôle, flot de données et appels.
- Des étiquettes positionnelles sur les arêtes encodent l'ordre des opérandes et distinguent les branches divergentes.
- Le graphe se construit en une seule passe O(|V|+|E|). Il suffit d'un parseur d'IR pour prendre en charge un nouveau compilateur.
- Un GNN de type MPNN/GGNN propage des messages sur ce graphe, ce qui évite la mémoire O(1) des LSTM et le coût quadratique des Transformers.
- Pour les embeddings universels de graphes (DUGnn), un décodeur multi-tâche combine des pertes de noyaux de graphe et la reconstruction d'adjacence.

## NOKIDO_EXISTING
- [OBSERVED] Nokido dispose d'un contrôleur A/B à tirage bêta (Thompson) entre les bras « elargir » et « approfondir ». Il n'analyse pas la structure du code (source: app/forge_autonomous_loops.py:891) (code: C1 @eff4ed995d2b)
- [OBSERVED] Les boucles autonomes s'appuient sur un schéma SQLite initialisé à la demande, sans stockage de graphes de programme (source: app/forge_autonomous_loops.py:105) (code: C2 @eff4ed995d2b)
- [OBSERVED] Le pré-contrôle CI local calcule un basetemp pytest selon que le diff touche ou non l'infra. Il raisonne sur des listes de fichiers, pas sur des graphes de flot (source: tools/ci_local.py:5323) (code: C3 @eff4ed995d2b)
- [UNKNOWN] Le pré-contrôle demande un bail de priorité au hub sous l'identité CI_REFERENCE (source: tools/ci_local.py:5368) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] L'intégrité classe la cause d'un échec de signature TPM. C'est un domaine sans rapport avec l'analyse de programmes (source: app/forge_integrity.py:78) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=SUPPORTED)

## EVIDENCE
- [DECLARED] ProGraML est un multigraphe orienté et attribué qui capture les relations de contrôle, de données et d'appel (preuve: E2, E3)
- [DECLARED] ProGraML prend en charge les IR LLVM et XLA HLO ; un parseur d'IR suffit pour ajouter un nouveau compilateur (preuve: E23)
- [DECLARED] La construction du graphe parcourt l'IR en trois étapes (contrôle, données, appels), combinables en une seule passe O(|V|+|E|) (preuve: E23)
- [DECLARED] Les arêtes portent une étiquette positionnelle qui encode l'ordre des opérandes et distingue les branches divergentes (preuve: E22)
- [DECLARED] Sur les tâches d'analyse de compilateur, ProGraML obtient un F1 moyen de 94.0, contre 27.3 pour DeepTuneIR (preuve: E53, E54)
- [DECLARED] Les Transformers ont un coût en mémoire et en calcul quadratique en nombre de tokens (preuve: E17, E18, E19)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La veille wj_fdaa900959 vise l'apprentissage sur l'IR de compilateurs (LLVM/XLA). Nokido n'a pas de chaîne de compilation LLVM à optimiser, ni de tâche d'analyse de flot apprise à évaluer.

## NR
- Aucun test de non-régression à créer : la décision n'entraîne aucune modification du code.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_fdaa900959 (ProGraML, DUGnn, évaluation d'embeddings de graphes) porte sur l'apprentissage profond appliqué à l'IR de compilateurs et aux benchmarks de classification de graphes. Elle n'apporte aucune amélioration directement transposable aux organes de Nokido cités.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de conversion du code intermédiaire (LLVM IR) en graphes de programmes (dataflow et control flow) par ProGraML ? (affirmations: 1, 3)
- [NON_COUVERTE] Quelles sont les conditions structurelles et syntaxiques requises pour qu'un graphe ProGraML soit exploitable par une GNN (Graph Neural Network) ?
- [NON_COUVERTE] Quelles sont les limites de passage à l'échelle (scalabilité) de ProGraML sur des bases de code industrielles de grande taille ?
- [NON_COUVERTE] Quels sont les coûts de calcul (temps d'inférence, empreinte mémoire GPU/CPU) liés à l'apprentissage par GNN sur ces représentations de graphes ?
- [NON_COUVERTE] Comment ProGraML se compare-t-il aux représentations traditionnelles (AST, CFG purs) en termes de précision pour l'optimisation de compilateur ?
- [NON_COUVERTE] Quels cas d'usage industriels concrets (placement d'appareils, fusion de boucles, allocation de registres) bénéficient directement de cette approche en 2026 ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 3/5, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:17:14.387688+00:00

> Couverture de la matiere : PARTIAL -- 9/118 fragments cites, 30/118 montres en entier au modele ; non cites : E1, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E20, E21, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47 ; tronques : E31 ; NON montres au modele : E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71
