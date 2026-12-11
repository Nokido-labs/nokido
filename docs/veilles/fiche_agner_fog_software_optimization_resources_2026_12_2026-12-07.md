## PATTERNS
- Une série de cinq manuels couvre l'optimisation x86/x86-64 : C++, assembleur, microarchitecture, tables d'instructions et conventions d'appel.
- La micro-mesure se fait sur de petits fragments de code (cycles d'horloge, compteurs de performance) et non par profilage du programme entier.
- Une bibliothèque vectorielle C++ permet de compiler une même source pour plusieurs jeux d'instructions SIMD.
- La compatibilité binaire entre compilateurs passe par un convertisseur de fichiers objet, un désassembleur et une documentation des ABI.
- Pour les exceptions flottantes en exécution out-of-order et SIMD, la source recommande la propagation des NaN.

## NOKIDO_EXISTING
- [OBSERVED] Nokido produit une projection versionnée des besoins à partir de sandbox/health_diagnostic.json, avec les états ABSENT, ILLISIBLE, PERIME et FRAIS (source: app/forge_mcp_ressources.py:33) (code: C1 @eff4ed995d2b)
- [OBSERVED] Nokido calcule une empreinte sha256 du contenu de la projection, sans tenir compte de son âge (source: app/forge_mcp_ressources.py:53) (code: C2 @eff4ed995d2b)
- [UNKNOWN] Le jeton du hub est chargé depuis le coffre, puis depuis Nokido.env en dernier recours (source: tools/test_software_creator_e2e.py:36) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=SUPPORTED)
- [OBSERVED] Les appels d'outils au hub sont faits en POST JSON, avec relance sur erreur transitoire (source: tools/test_software_creator_e2e.py:63) (code: C4 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Les manuels traitent de l'optimisation de code pour les microprocesseurs x86 et x86-64, en C++ et en assembleur (preuve: E4)
- [DECLARED] Les programmes de test mesurent les cycles d'horloge et les compteurs de performance sur de petits morceaux de code, mais ne servent pas à profiler un programme entier (preuve: E9, E10)
- [DECLARED] La bibliothèque de classes vectorielles C++ peut compiler pour différents jeux d'instructions à partir du même code source (preuve: E7)
- [DECLARED] Pour les exceptions flottantes en exécution out-of-order et SIMD, une solution fondée sur la propagation des NaN est recommandée (preuve: E12)
- [DECLARED] Le document sur les conventions d'appel est descriptif et non normatif, car il repose sur les recherches de l'auteur (preuve: E6)
- [DECLARED] La bibliothèque de fonctions en assembleur est sous licence publique générale GNU (preuve: E11)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La veille wj_96d830895f porte sur l'optimisation native x86 (C++ et assembleur). Les organes Nokido cités sont en Python et limités par les entrées-sorties : lecture de JSON, appels HTTP au hub. Aucune hypothèse testable ne s'en dégage.

## NR
- Aucun test de non-régression : aucune modification de code n'est proposée.

## DECISION
valeur: A_ECARTER
NO_ACTIONABLE_DELTA : la veille wj_96d830895f (agner.org/optimize) traite de micro-optimisation CPU, de SIMD et d'ABI natives. Rien de cela ne s'applique aux organes Python orchestrés de Nokido. Aucune amélioration n'est proposée.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes architecturaux actuels des microprocesseurs ciblés par les tables d'optimisation d'Agner Fog pour 2026 ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour appliquer les recommandations d'optimisation d'instructions sur les nouvelles microarchitectures ?
- [NON_COUVERTE] Quelles sont les limites de validité des modèles de latence et de débit des instructions publiés par Agner Fog face aux mécanismes d'exécution spéculative avancée ?
- [NON_COUVERTE] Quel est le coût en cycles d'horloge des pénalités de pipeline identifiées par ces ressources comparativement aux métriques empiriques sur le matériel récent ?
- [NON_COUVERTE] Comment les directives d'optimisation d'Agner Fog se comparent-elles aux optimisations automatiques générées par les compilateurs modernes (GCC, LLVM) ?
- [NON_COUVERTE] De quelle manière intégrer ces consignes d'optimisation bas-niveau dans un pipeline de développement logiciel local-first à haute performance ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 3/4, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:13:25.969674+00:00

> Couverture de la matiere : COMPLETE -- 7/17 fragments cites, 17/17 montres en entier au modele ; non cites : E1, E2, E3, E5, E8, E13, E14, E15, E16, E17
