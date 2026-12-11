## PATTERNS
- Les instructions vectorielles larges (AVX2, AVX-512) font baisser la frequence des coeurs Intel serveur, et la baisse persiste environ 2 ms apres le dernier bloc vectoriel. Le code scalaire qui suit en patit.
- Specialiser des coeurs, c'est-a-dire confiner le code SIMD large a un sous-ensemble de coeurs, preserve la frequence des autres coeurs et reduit la perte de debit.
- Des compteurs materiels (licences turbo LVL0/1/2, THROTTLE) et un desassemblage statique permettent d'attribuer le throttling au code responsable.
- La disposition memoire et la localite des donnees (vecteurs alignes, blocs de 8 doubles) pesent autant que le jeu d'instructions sur les noyaux HPC.
- Une approximation materielle de 1/sqrt(x), affinee par des iterations de Newton-Raphson, remplace avantageusement la sequence SQRT+DIV.

## NOKIDO_EXISTING
- [OBSERVED] _ports_desactives classe le port de llamacpp_python (:8090) comme desactive par politique, et distingue DISABLED_BY_POLICY de RESOURCE_UNAVAILABLE (source: app/forge_health_diagnostic.py:824) (code: C1 @f532eab637ee)
- [UNKNOWN] _ports_endormis excuse les services que le superviseur declare sleeping, par exemple un service mis en sommeil sur machine saturee (source: app/forge_health_diagnostic.py:848) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] CommitIntel porte une analyse de risque par commit (symboles touches, danger_patterns_hits, risk_score), sans aucune notion de jeu d'instructions CPU (source: app/forge_commit_intel.py:185) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] Les CPU Intel recents reduisent leur frequence lorsqu'ils executent des operations vectorielles larges AVX2 et AVX-512, a cause de la consommation accrue (preuve: E66)
- [UNKNOWN] Sans specialisation de coeur, l'usage d'AVX2 et d'AVX-512 dans OpenSSL reduit le debit de nginx de 4,2 % et 11,2 % respectivement (preuve: E96, E97 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] Avec la specialisation de coeur, la baisse de debit tombe a 1,1 % pour AVX2 et 3,2 % pour AVX-512 (preuve: E96, E97 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Chaque paire de commutations entre code AVX et code scalaire coute environ 400 a 500 ns (preuve: E100, E101)
- [DECLARED] Les compteurs CORE_POWER.LVL0/LVL1/LVL2_TURBO_LICENSE comptent les cycles passes aux niveaux de frequence scalaire, AVX2 et AVX-512 (preuve: E88, E89, E90, E91)
- [DECLARED] La disposition memoire dite layout 1 surpasse le layout 2 de 10 a 20 % de performance (preuve: E10, E29)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune experience retenue.
- La veille wj_86544205e6 porte sur la microarchitecture Intel serveur (Skylake-SP, KNL, Xeon Gold) et sur des noyaux HPC (QCD sur reseau, Lennard-Jones, N-body).
- Nokido orchestre des services Python locaux. Le seul service d'inference vectorisee cite, llamacpp_python, est desactive par politique.

## NR
- Aucun test de non-regression a ajouter : aucun changement de code n'est propose.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA. Les motifs de la veille wj_86544205e6 (throttling AVX-512, specialisation de coeurs, layout SIMD) relevent du reglage materiel et des noyaux numeriques natifs. Aucun organe Nokido cite n'emet de SIMD large, et aucun ne gere l'affinite des coeurs dans un perimetre ou ces gains s'appliquent.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est l'impact précis de l'utilisation conjointe des instructions AVX-512 FMA sur la saturation des ports d'exécution (port 0, 1, 5) et le débit maximal par cycle sur les architectures Intel cibles ?
- [NON_COUVERTE] Quelles sont les conditions micro-architecturales (alignement des données, fréquences nominales vs downclocking des unités AVX-512) requises pour atteindre le throughput théorique maximal des FMA 512-bit ?
- [NON_COUVERTE] Quelles sont les limites de latence induites par les transitions de fréquence (state transitions, descente en mode AVX frequency offset) lors de l'exécution intensive de charges FMA-heavy ?
- [NON_COUVERTE] Quel est le coût énergétique exact et l'impact thermique mesuré sur la consommation instantanée (Package Power TDP) lors du maintien de charges vectorielles AVX-512 FMA saturées ?
- [NON_COUVERTE] Comment les performances de débit et de latence des FMA AVX-512 se comparent-elles aux implémentations équivalentes en AVX2 (256-bit) et ARM Neon/SVE à charge égale ?
- [NON_COUVERTE] Quelles applications concrètes (calcul scientifique, inférence IA, traitement du signal) bénéficient d'un gain net mesurable en exploitant la vectorisation AVX-512 FMA malgré les pénalités de fréquence ?

> Manifeste : modele claude-opus-5-5 ; code @f532eab637ee ; preuves 4/4 ; code 1/3, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T17:14:21.887828+00:00

> Couverture de la matiere : PARTIAL -- 11/129 fragments cites, 39/129 montres en entier au modele ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42 ; tronques : E40 ; NON montres au modele : E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80
