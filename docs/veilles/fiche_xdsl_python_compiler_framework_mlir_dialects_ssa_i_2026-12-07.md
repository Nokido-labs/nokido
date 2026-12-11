## PATTERNS
- Pipeline de compilation hybride (veille wj_058c0ef653) : xDSL, une boîte à outils Python, génère l'IR MLIR. Des passes d'abaissement custom (memref, scf, rvv → emitc) la transforment ensuite, puis `mlir-translate` produit du C portable qui appelle les intrinsèques RVV.
- Prototypage d'un dialecte en Python plutôt qu'en C++ pour combler une passe upstream incomplète, ici memref → emitc sur les tableaux dynamiques.
- Micro-kernels GEMM générés automatiquement, avec un tiling propre à chaque plateforme, qui battent OpenBLAS sur K230 et BananaPi F3.
- Dialecte `eqsat` : les e-graphes sont représentés nativement dans l'IR MLIR grâce aux régions de graphe, qui autorisent des cycles.
- Les règles de réécriture déclaratives `pdl` sont abaissées vers `pdl_interp`. Un interpréteur alternatif les exécute avec backtracking et hashconsing.

## NOKIDO_EXISTING
- [OBSERVED] La validation syntaxique Python des écritures gouvernées passe par `compile` et non par `ast.parse` (source: tools/forge_governed_edit.py:70) (code: C1 @eff4ed995d2b)
- [OBSERVED] Les écritures gouvernées sont analysées par motifs regex à la recherche de secrets (source: tools/forge_governed_edit.py:61) (code: C2 @eff4ed995d2b)
- [OBSERVED] Un ordonnanceur exécute les patterns autonomes selon leur intervalle et une fenêtre circadienne (source: app/forge_autonomous_loops.py:3803) (code: C3 @eff4ed995d2b)
- [OBSERVED] La résolution de l'interpréteur du gate UI ne dépend plus de HOME et nomme chaque candidat écarté (source: tools/ci_local.py:4947) (code: C4 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] xDSL est un outil Python natif qui sert à prototyper des compilateurs et des dialectes MLIR sans recourir au C++ (preuve: E3, E10 -- PARTIALLY_SUPPORTED)
- [DECLARED] Dans MLIR upstream (LLVM 22.0), la passe memref → emitc reste incomplète pour les tableaux dynamiques (preuve: E13)
- [DECLARED] Le pipeline hybride génère l'IR MLIR avec xDSL, abaisse memref, scf et rvv vers emitc, puis applique `mlir-translate` (preuve: E14, E18, E20, E22)
- [UNKNOWN] Sur les matrices carrées, le gain par rapport à OpenBLAS atteint 35 %, et 2,4× sur les charges dérivées de BERT-Large (preuve: E30, E31 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Le dialecte eqsat compte trois opérations : eqsat.eclass, eqsat.egraph et eqsat.yield (preuve: E54)
- [DECLARED] Le dialecte pdl ne sait pas encore faire correspondre des régions d'opérations ni réécrire les opérations de flux de contrôle (preuve: E69, E70)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La veille traite de génération de code RISC-V Vector et de saturation d'égalité dans MLIR. Nokido ne compile pas de noyaux numériques et n'opère pas sur une IR MLIR, donc aucune expérience ne reste dans son périmètre.

## NR
- Aucun test de non-régression à ajouter, puisqu'aucune modification n'est proposée.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_058c0ef653 (xDSL/MLIR, RVV, eqsat) concerne l'infrastructure de compilation et le HPC embarqué. Aucun de ses motifs ne correspond à un manque de l'orchestration, des gardes d'édition ou de la CI locale de Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme d'abaissement (lowering) des dialectes MLIR vers le SSA IR dans xDSL pour un compilateur Python ? (affirmations: 3)
- [NON_COUVERTE] Quelles sont les conditions de validité des schémas de réécriture (rewrite patterns) dans xDSL par rapport à l'infrastructure LLVM/MLIR native ?
- [NON_COUVERTE] Quelles sont les limites actuelles du framework xDSL en termes de couverture des types de données Python dynamiques ?
- [NON_COUVERTE] Quel est le coût en cycles CPU et en empreinte mémoire de la génération d'IR via xDSL par rapport à une approche C++ directe ?
- [NON_COUVERTE] Comment xDSL se compare-t-il à Numba et PyTorch Inductor pour la compilation JIT de graphes de calcul Python ?
- [NON_COUVERTE] Quelle est l'application pratique de xDSL pour l'accélération de noyaux de Machine Learning sur matériel hétérogène ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 4/4 ; code 4/4, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:18:00.209845+00:00

> Couverture de la matiere : PARTIAL -- 12/78 fragments cites, 36/78 montres en entier au modele ; non cites : E1, E2, E4, E5, E6, E7, E8, E9, E11, E12, E15, E16, E17, E19, E21, E23, E24, E25, E26, E27, E28, E29, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E44, E45, E46, E47, E48, E50, E51 ; tronques : E37 ; NON montres au modele : E38, E39, E40, E41, E42, E44, E45, E46, E47, E48, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E79, E80
