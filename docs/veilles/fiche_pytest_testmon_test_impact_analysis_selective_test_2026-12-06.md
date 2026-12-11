## PATTERNS
- La sélection de tests par impact (testmon, tia) identifie les tests qu'un changement peut atteindre, mais pas ceux qu'il rend faux. Rappel élevé, précision faible.
- Une sélection fiable élargit d'elle-même son périmètre dans les cas risqués : fichiers de configuration ou de dépendances (suite complète), réflexion (niveau fichier), diff illisible (tout sélectionner).
- Les modifications purement cosmétiques (commentaires, docstrings, annotations sans effet à l'exécution) sont filtrées par comparaison d'AST avant la sélection.
- Les fixtures et les conftest forment un graphe de dépendances que les outils fondés sur la couverture ou sur les imports ne voient pas bien. Les sélecteurs se combinent par union.
- Chaque test sélectionné porte sa raison, dans un rapport JSON lisible par la machine.
- Pour invalider une mémoire, il vaut mieux poser la question claim par claim plutôt que de classer le diff entier.

## NOKIDO_EXISTING
- [OBSERVED] `--impacte` utilise testmon comme moteur (`-p testmon.pytest_testmon --testmon`, `TESTMON_DATAFILE` sous `sandbox/ci`), revient à l'heuristique par fichiers si testmon est absent, et la CI de référence n'utilise jamais testmon (source: tools/ci_local.py:4539) (code: C1 @12ad51f11b97)
- [OBSERVED] Le cacheprovider est réactivé sous testmon, sinon `KeyError: 'lf'`. Sans testmon, la commande passe `-p no:cacheprovider` (source: tools/ci_local.py:4557) (code: C2 @12ad51f11b97)

## EVIDENCE
- [DECLARED] Mesuré sur 604 claims tenus à l'écart, pytest-testmon atteint un rappel de 0.868 pour une précision de 0.415 et re-vérifie 52 % des claims (preuve: E7)
- [DECLARED] Savoir quels tests un changement peut atteindre ne dit pas quels claims il falsifie. Impact et invalidation sont deux prédicats distincts (preuve: E13)
- [DECLARED] tia écarte avant la sélection les fichiers `.py` modifiés seulement en commentaires, espaces ou docstrings, en comparant l'AST ancien et l'AST nouveau (preuve: E20)
- [DECLARED] Sous Python 3.12+, le cœur `sysmon` de coverage n'enregistre que le premier test qui touche une ligne. tia force `COVERAGE_CORE=ctrace` pendant l'enregistrement (preuve: E18, E27)
- [DECLARED] Une modification de `pyproject.toml`, `setup.cfg`, `pytest.ini`, `requirements*.txt` ou d'un lockfile déclenche toujours la suite complète, liste extensible via `impact_fallback_files`. Un diff non fiable fait tout sélectionner (preuve: E42, E43)
- [DECLARED] pytest-impact résout la `FixtureDef` effectivement retenue pour chaque test et écrit un rapport JSON des tests sélectionnés et désélectionnés, avec leurs raisons (preuve: E39, E42)
## GAPS
- [UNKNOWN] Pas de bascule vers la suite complète quand un fichier de configuration ou de dépendances change sous `--impacte` (recherche: impact_fallback_files; _fallback_suite_complete dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de filtre AST des changements cosmétiques avant la sélection (recherche: _diff_cosmetique; ast.get_docstring dans app/,tools/) (31 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @12ad51f11b97 : 2729 fichier(s), motifs _diff_cosmetique; ast.get_docstring)
- [UNKNOWN] Pas de garde contre le cœur `sysmon` de coverage pendant la collecte testmon (recherche: COVERAGE_CORE; ctrace dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (PARTIALLY_SUPPORTED : jury unanime : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Pas de rapport explicatif de la sélection `--impacte` (recherche: impact-explain-json; raisons_selection dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de sélection qui tienne compte des fixtures et des conftest (recherche: name2fixturedefs; getfixturevalue dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Rejouer `--impacte` (testmon) sur 10 commits récents. Pour chacun, comparer l'ensemble sélectionné aux échecs de la suite complète, puis compter les faux négatifs et le taux de tests sautés.
- Toucher seulement `pyproject.toml` ou `requirements*.txt`, puis vérifier si `--impacte` sélectionne la suite complète. Le résultat attendu aujourd'hui est probablement non.
- Commit qui ajoute une seule docstring sur un module central : mesurer le nombre de tests sélectionnés.
- Lancer `ci_local.py --impacte` avec `COVERAGE_CORE=sysmon` puis avec `ctrace`, et comparer les sélections.
- Critère : zéro faux négatif. Le fallback n'est adopté que s'il ferme un cas observé.

## NR
- La NR `tests/nr/test_impacte_testmon_cacheprovider_nr.py` doit rester verte. Le cache sous testmon doit rester dans `sandbox/ci`.
- Sans `--impacte`, `_args_selection_impacte` doit renvoyer `[], {}, None` (CI de référence complète).
- Nouvelle NR : modifier un fichier de la liste de fallback entraîne la sélection de la suite complète.
- Nouvelle NR : un diff limité à une docstring ou un commentaire ne fait jamais disparaître un test qui touche une modification de code réelle dans le même commit.

## DECISION
valeur: EXPERIENCE
- Source : veille wj_0a89794141. Nokido utilise déjà testmon comme moteur de `--impacte`. Ce que la veille apporte, ce sont des garde-fous : fallback complet sur la configuration, filtre cosmétique, `COVERAGE_CORE`, rapport explicatif.
- On commence par mesurer les faux négatifs avec MINIMAL_EXPERIMENT, avant tout changement de code.
- L'invalidation de mémoire claim par claim relève du RAG. Elle est hors de ce périmètre CI, à traiter dans une veille séparée.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme interne de construction du graphe de dépendances et de suivi des empreintes de code par pytest-testmon ?
- [PARTIELLE] Quelles sont les conditions d'exactitude et les prérequis pour garantir l'absence de faux négatifs (tests ratés non détectés) lors d'une exécution sélective ? (affirmations: 2, 5)
- [NON_COUVERTE] Quelles sont les limites de pytest-testmon face aux modifications dynamiques, aux effets de bord et aux importations indirectes en Python ?
- [NON_COUVERTE] Quel est le ratio coût-bénéfice en termes de temps de calcul (overhead d'analyse vs accélération des tests) sur une grande suite CI ?
- [NON_COUVERTE] Comment pytest-testmon se compare-t-il aux autres stratégies de test impact analysis (ex: Meta's Sapienz, bazel, coverage-based custom scripts) ?
- [NON_COUVERTE] Quelle est la méthode d'intégration de pytest-testmon dans un pipeline CI/CD existant sous contrainte de stockage local des métadonnées ?

> Manifeste : modele claude-opus-5-5 ; code @12ad51f11b97 ; preuves 6/6 ; code 2/5, hors sujet 3 ; lacunes 1/5 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T22:11:16.963939+00:00

> Couverture de la matiere : SAMPLED -- 8/47 fragments cites, 47/47 montres en entier au modele ; 26 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E8, E9, E10, E11, E12, E14, E15, E16, E17, E19, E21, E22, E23, E24, E25, E26, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E40, E41, E44, E45, E46, E47
