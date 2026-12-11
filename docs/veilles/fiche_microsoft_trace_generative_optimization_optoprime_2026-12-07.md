## PATTERNS
- Sélection par score agrégé sur des simulations répétées, et diagnostic sur une seule trace d'événements rejouée et exclue du score moyen.
- Rôles séparés : un manager formule les hypothèses de goulet, plusieurs éditeurs produisent en parallèle des révisions candidates, avec un budget borné d'itérations, de patience et de réparations.
- Plusieurs traces indépendantes sont concaténées (« batchify ») dans un seul contexte d'apprentissage ; la taille de ce lot fonctionne comme un hyperparamètre, à la manière de la taille de batch en SGD.
- Trois réglages pèsent sur le résultat : l'artefact de départ (structure, documentation, code initial), l'horizon de crédit des traces, et la mise en lot des essais.
- Une validation interne retenue sert de garde contre le méta-surapprentissage, c'est-à-dire des révisions ajustées au jeu d'entraînement.
- Un adaptateur de stratégie lent ne peut toucher ni l'objectif, ni les tests requis, ni les permissions, ni la comptabilité des ressources (veille wj_cc0429ad38).

## NOKIDO_EXISTING
- [OBSERVED] Un juge LLM local est composé en jury, avec un cloud optionnel et caviardé de façon fail-closed (source: app/forge_watch_agent.py:2862) (code: C1 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Le framework sélectionne par simulation répétée et diagnostique à partir de traces au niveau des événements (preuve: E1, E2)
- [DECLARED] Chaque candidat est évalué sur 10 réplications notées plus un replay diagnostique exclu du score moyen (preuve: E43)
- [DECLARED] Sans la base de traces, Gemini-3.1-Pro passe de 77.51 à 76.16 et GPT-5.4-mini de 72.84 à 69.28 (preuve: E52, E53)
- [DECLARED] L'opérateur batchify concatène les traces de plusieurs exemples indépendants dans un seul contexte d'apprentissage (preuve: E78)
- [DECLARED] Le méta-surapprentissage désigne des révisions de pipeline ajustées au jeu d'entraînement au détriment de la généralisation (preuve: E129)
- [DECLARED] L'adaptateur de stratégie ne peut modifier silencieusement ni l'objectif final, ni les tests requis, ni les permissions, ni la comptabilité des ressources (preuve: E163)
## GAPS
- [UNKNOWN] Pas d'agrégation de plusieurs traces d'exécution en un seul contexte pour le juge de mutation (recherche: batchify; BatchTrace dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de replay diagnostique séparé du score de sélection d'une mutation (recherche: diagnostic_replay; trace_db dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de garde contre le méta-surapprentissage par une validation retenue dans la boucle d'évolution (recherche: meta_overfitting; holdout_split dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de journal des ressources par phase (contrôle, génération, évaluation, mémoire) (recherche: resource_ledger; cout_par_phase dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Corpus figé : N mutations déjà jugées, avec un verdict de référence connu (gain ou régression de tests).
- Bras A : `_juge_llm_defaut` reçoit une trace par mutation (k=1). Bras B : il reçoit 3 traces concaténées (k=3).
- Dans les deux bras, le score de sélection ne vient que des runs de tests ; la trace sert au diagnostic seulement et n'entre pas dans le score.
- Mesures : accord du verdict avec la référence, latence par jugement (NOKIDO_JUGE_TIMEOUT inchangé), tokens consommés.
- Sous-ensemble retenu (20 %) jamais montré au juge, pour comparer le gain apparent au gain retenu.
- Critère d'arrêt : B est adopté seulement s'il gagne au moins 5 points d'accord sur le sous-ensemble retenu sans dépasser le délai.

## NR
- Le juge reste local par défaut : aucun appel cloud sans NOKIDO_JUGE_CLOUD=1.
- La CI sans `--impacte` n'active jamais testmon : la référence reste complète.
- Le replay diagnostique n'alimente jamais le score moyen de sélection (test d'exclusion explicite).
- L'expérience ne modifie ni les tests requis, ni l'objectif, ni les permissions.
- La route graph_proprio continue de nommer sa source (`ast_index` ou `graph_search`).

## DECISION
valeur: EXPERIENCE

Ce qui est repris de wj_cc0429ad38 : le diagnostic par traces séparé du score, la mise en lot des traces dans le juge et une validation retenue contre le méta-surapprentissage, à mesurer d'abord sur un corpus figé avant tout câblage.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme mathématique exact par lequel OptoPrime applique l'AutoDiff aux graphes de calcul des LLMs dans Microsoft Trace ?
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour exécuter l'optimisation générative par traçage sans perte de stabilité ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de la différenciation automatique sur des flux d'exécution dynamiques et stochastiques ?
- [NON_COUVERTE] Quels sont les coûts en mémoire, en temps de compilation et en surcharge d'inférence induits par l'approche OptoPrime par rapport aux méthodes de fine-tuning standard ?
- [NON_COUVERTE] Comment OptoPrime se compare-t-il aux techniques d'optimisation par gradient direct et par recherche sans gradient (RL/evolutionary) en termes d'efficacité ?
- [NON_COUVERTE] Quels cas d'usage industriels spécifiques bénéficient concrètement de cette optimisation de graphe dans les environnements de production à grande échelle ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 1/4, hors sujet 3 ; lacunes 0/4 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:36:22.844582+00:00

> Couverture de la matiere : PARTIAL -- 8/180 fragments cites, 36/180 montres en entier au modele ; 156 ecarte(s) par le tri au budget ; non cites : E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E44, E45, E46, E47, E48, E49, E50, E51 ; tronques : E45 ; NON montres au modele : E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86
