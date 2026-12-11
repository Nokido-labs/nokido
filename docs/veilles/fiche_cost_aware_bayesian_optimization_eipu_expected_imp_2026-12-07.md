## PATTERNS
- Acquisition sensible au coût (EIpu = EI / c(x)) : elle favorise les points peu chers et devient perdante quand l'optimum global est cher.
- Refroidissement du coût (CArBO) : le modèle de coût appris pèse beaucoup au début, puis de moins en moins. On explore à bas prix d'abord, on accepte des points chers ensuite.
- Plan initial économe : une fraction fixe du budget (1/8 par défaut) sert d'amorçage, avec un processus gaussien pour l'objectif et un autre pour le coût.
- Injection d'un a priori d'expert sur la position de l'optimum (πBO) : la fonction d'acquisition est multipliée par une loi a priori qui s'efface au fil des itérations.
- Stabilité numérique de l'acquisition (LogEI) : on passe au logarithme pour éviter qu'EI et EHVI s'annulent numériquement.
- Lot parallèle avec valeurs fantômes : CArBO garde ses performances jusqu'à des lots de 16.

## NOKIDO_EXISTING
- [OBSERVED] Le coût intrinsèque actuel est un garde-fou de sécurité fondé sur le score de confiance, avec un repli sur la variance de l'embedding. Ce n'est pas un coût d'évaluation (source: app/forge_cost_module.py:21) (code: C1 @eff4ed995d2b)
- [OBSERVED] La variante câblée combine le niveau de ring, le rejet du pare-feu et la fuite de canari, et rend une valeur dans [0,1] indépendante de l'objectif de la tâche (source: app/forge_cost_module.py:40) (code: C2 @eff4ed995d2b)
- [OBSERVED] La CI locale découpe la suite en blocs dont la taille est réglable et conserve l'ordre et l'intégralité des fichiers (source: tools/ci_local.py:5532) (code: C3 @eff4ed995d2b)
- [UNKNOWN] Les rapports JUnit des blocs sont fusionnés en un seul. Un rapport illisible est écarté et signalé (source: tools/ci_local.py:5545) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] EIpu se définit comme EI(x) divisé par le coût c(x) (preuve: E69)
- [DECLARED] Sur vingt problèmes d'optimisation des hyperparamètres, EIpu a été moins performant que EI sur neuf d'entre eux. (preuve: E69, E70, E71 -- REPAREE)
- [DECLARED] CArBO réserve par défaut 1/8 du budget au plan initial (preuve: E81, E82, E83)
- [DECLARED] CArBO économise environ 40 % du coût en médiane, en moyenne sur tous les bancs d'essai et toutes les tailles de lot (preuve: E80)
- [DECLARED] L'ablation attribue le gain principal au plan initial, et la meilleure variante utilise le refroidissement d'EI (preuve: E82, E83)
- [UNKNOWN] πBO obtient une accélération de 12,5x du temps pour atteindre une précision donnée, par rapport aux approches BO de référence, sur une tâche d'apprentissage profond (preuve: E3 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] Aucune fonction d'acquisition bayésienne pondérée par le coût d'évaluation (recherche: expected_improvement; eipu; acquisition_function dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun modèle de coût appris avec refroidissement au fil des itérations (recherche: cost_cooling; carbo; cost_model dans app/,tools/) -- lacune contredite (PARTIALLY_SUPPORTED : jury unanime : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=PARTIALLY_SUPPORTED)
- [UNKNOWN] Aucun réglage automatique de la taille de bloc de la CI locale à partir de la durée mesurée (recherche: _taille_bloc; bayesian_optimization; gaussian_process dans app/,tools/) (3 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs _taille_bloc; bayesian_optimization; gaussian_process)

## MINIMAL_EXPERIMENT
- Cible : la taille de bloc de `_decouper_blocs`. Objectif : la durée totale de la CI locale. Coût : la durée de chaque évaluation.
- Bac à sable hors production, avec un budget fixe de N évaluations, dont N/8 pour le plan initial (aléatoire, à bas coût).
- On compare trois bras : EI simple, EIpu, et EIpu refroidi selon c(x)^α avec α qui décroît linéairement de 1 à 0.
- Mesure : le coût cumulé pour atteindre 95 % du meilleur temps observé, sur au moins 5 répétitions.
- Critère de succès : le bras refroidi économise au moins 20 % du coût cumulé par rapport à EI, sans dégrader le meilleur temps.

## NR
- `_decouper_blocs` : la concaténation des blocs redonne exactement la liste d'origine, quelle que soit la taille proposée par l'optimiseur.
- `_fusionner_junits` : le nombre de rapports fusionnés reste égal au nombre de blocs lisibles.
- `intrinsic_cost` et `intrinsic_cost_wired` gardent les mêmes sorties sur un jeu d'entrées figé, car le coût d'évaluation reste séparé du coût de sécurité.
- L'expérience ne modifie pas la taille de bloc par défaut sans décision explicite.

## DECISION
valeur: EXPERIENCE
- Veille wj_ac3ddeed0b : le refroidissement du coût (CArBO) est transposable au réglage de paramètres de la CI locale, qui ont un coût mesurable. Nokido n'a pas de fonction d'acquisition consciente du coût d'évaluation.
- `forge_cost_module` mesure un risque de sécurité et ne doit pas servir de c(x).
- La généralisation est conditionnée au résultat de MINIMAL_EXPERIMENT.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact du calcul de l'Expected Improvement per Unit Cost (EIpu) appliqué à l'optimisation bayésienne multi-objective dans BoTorch et SMAC ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions d'optimalité et les hypothèses requises sur la fonction de coût pour garantir la convergence des algorithmes de type EIpu ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de l'EIpu face à des fronts de Pareto fortement non-linéaires ou de haute dimension ?
- [NON_COUVERTE] Quel est le coût additionnel en termes de complexité algorithmique et de temps de calcul (overhead) induit par l'évaluation conjointe des objectifs et des coûts ?
- [NON_COUVERTE] Comment l'EIpu se compare-t-il aux autres stratégies d'acquisition orientées budget (ex: Entropy Search, Knowledge Gradient) en termes d'efficacité d'échantillonnage ?
- [NON_COUVERTE] Quelles sont les modalités d'implémentation pratique de l'EIpu dans un contexte de déploiement industriel local-first sous contrainte de ressources ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 4/4 ; code 3/4, hors sujet 0 ; lacunes 1/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:12:57.498283+00:00

> Couverture de la matiere : PARTIAL -- 8/71 fragments cites, 37/71 montres en entier au modele ; non cites : E1, E2, E6, E7, E10, E11, E12, E13, E14, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E58, E59, E60 ; tronques : E55 ; NON montres au modele : E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E88, E90, E91, E92, E93, E94, E95
