## PATTERNS
- Les opérations ISA « similaires » (même calcul, mais largeur de vecteur, taille d'élément ou signe différents) sont regroupées en une seule instruction IR paramétrée.
- Les spécifications pseudo-code des fournisseurs sont transformées en sémantique formelle exécutable, d'où sont générés automatiquement l'IR et les passes de sélection d'instructions.
- La traduction d'un programme source vers l'IR cible est posée comme un problème de synthèse guidée par la syntaxe (SyGuS) : l'équivalence est exigée pour toutes les entrées, avec un vocabulaire d'instructions imposé.
- Un modèle de coût interchangeable départage les programmes équivalents. Il est propre à chaque cible et estime la performance par la somme des latences.
- La synthèse travaille sur une petite fenêtre d'opérations, et cette limite explique les ralentissements observés.

## NOKIDO_EXISTING
- [OBSERVED] Nokido choisit déjà un moteur selon les capacités détectées et revient à une heuristique de secours quand le moteur manque (source: tools/ci_local.py:4539) (code: C1 @fee727dfac56)
- [OBSERVED] La détection d'une capacité passe par une tentative d'import (source: tools/ci_local.py:4531) (code: C2 @fee727dfac56)
- [UNKNOWN] Une garde de forme filtre la nomenclature avant son envoi au modèle (source: app/forge_veille_digest.py:150) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] La validation se fait contre la nomenclature envoyée au modèle, pas contre une autre source (source: app/forge_veille_digest.py:182) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] Les boucles autonomes sont déclarées comme des structures paramétrées (intervalle, fenêtre horaire, besoin d'un LLM local) (source: app/forge_autonomous_loops.py:119) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [UNKNOWN] Hydride représente 3 557 instructions x86, Hexagon et ARM avec seulement 397 instructions AutoLLVM IR (preuve: E1, E3 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Deux opérations ISA sont dites similaires quand elles font le même calcul mais diffèrent par la largeur de bits ou la taille de registre vectoriel, et Hydride les généralise en une primitive paramétrée (preuve: E2)
- [DECLARED] La réduction est faible sur HVX, un DSP aux opérations spécialisées qui offre peu de variantes et peu de tailles de registre (preuve: E3)
- [DECLARED] Le Code Synthesizer utilise SyGuS pour trouver un programme AutoLLVM IR équivalent au programme Halide ou MLIR d'entrée, pour toutes les entrées possibles (preuve: E4)
- [DECLARED] Entre plusieurs programmes équivalents, le choix minimise la somme des latences des instructions cibles, et d'autres modèles de coût peuvent être substitués sans modifier le synthétiseur (preuve: E5, E6)
- [DECLARED] Certains ralentissements viennent de la petite fenêtre d'opérations IR utilisée pour la synthèse (preuve: E7)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune expérience : la veille porte sur la compilation multi-ISA (Halide, LLVM, SIMD), un domaine sans organe correspondant dans Nokido.
- Le seul motif transposable (un modèle de coût interchangeable pour départager des candidats équivalents) correspond déjà au choix de moteur par capacité avec heuristique de secours (tools/ci_local.py:4539). Il n'y a donc pas d'écart mesurable.

## NR
- Aucun test de non-régression : aucune modification n'est proposée.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_146d0ddf81 (Hydride, compilateur par synthèse) n'apporte aucune amélioration applicable au code Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de synthèse de code hybride et retargetable proposé par cet article ASPLOS 2024 ? (affirmations: 1, 3)
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour l'exécution de ce compilateur ?
- [PARTIELLE] Quelles sont les limites actuelles de scalabilité et de complexité des programmes cibles traités ? (affirmations: 5)
- [NON_COUVERTE] Quels sont les coûts en temps de compilation, en mémoire et en ressources de calcul induits par l'approche par synthèse ?
- [NON_COUVERTE] Comment cette approche se compare-t-elle aux compilateurs traditionnels basés sur des passes d'optimisation classiques et aux autres méthodes de synthèse de programme ?
- [NON_COUVERTE] Quelles sont les applications pratiques directes pour l'orchestration locale et l'optimisation de code embarqué ou souverain ?

> Manifeste : modele claude-opus-5-5 ; code @fee727dfac56 ; preuves 5/5 ; code 2/5, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-06T05:20:10.056627+00:00

> Couverture de la matiere : COMPLETE -- 7/7 fragments cites, 7/7 montres en entier au modele
