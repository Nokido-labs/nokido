## PATTERNS
- Pollution de test : un test échoue à cause des effets de bord d'un autre test. Il passe seul et échoue dans la suite, ce qui donne un « flake ».
- Les effets de bord ne se révèlent que si l'ordre d'exécution change, par exemple par mélange aléatoire ou par parallélisation.
- Un test déjà connu comme échouant sert de cible. On coupe en deux la liste des identifiants de tests jusqu'à isoler le test pollueur, en environ log2(N) étapes.
- Avant la bisection, deux contrôles : la cible passe seule, puis elle échoue avec le groupe complet. Le résultat final est contre-vérifié.
- Mode fuzz : on mélange les identifiants et on relance la suite jusqu'à un échec, ce qui fournit ensuite la cible de la bisection.
- On peut restreindre la recherche avec un fichier d'identifiants issu de `pytest --collect-only -q`.

## NOKIDO_EXISTING
- [OBSERVED] La CI locale construit les options de cache de la commande pytest de la suite pure. Par défaut c'est `-p no:cacheprovider` ; avec `--testmon`, le cache va sous sandbox/ci (source: tools/ci_local.py:4557) (code: C1 @c2801f6670da)
- [UNKNOWN] La CI locale teste la présence d'un module par import protégé (source: tools/ci_local.py:4531) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] Un agent testeur confronte des axes à des commits de correction déjà survenus et refuse le statut « admis » à tout axe non mesuré (source: tools/forge_m2m_debate_antiregression.py:632) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] La pollution de test est l'échec d'un test causé par les effets de bord d'un autre test de la suite. Elle apparaît comme un flake : le test passe quand on le lance seul (preuve: E2)
- [DECLARED] Un ordre d'exécution différent, dû à pytest-randomly ou pytest-xdist, révèle la pollution (preuve: E2)
- [DECLARED] L'outil prend un test en échec et un répertoire ou un fichier d'identifiants, puis coupe la liste des tests en deux pour trouver le test causal (preuve: E3)
- [DECLARED] Sur 3140 tests de pytest, la bisection a isolé le test pollueur en une douzaine d'étapes, après double vérification (preuve: E3, E4 -- PARTIALLY_SUPPORTED)
- [UNKNOWN] Le mode fuzz mélange les identifiants de tests et relance la suite jusqu'à un échec (preuve: E5 -- JURY_INCOMPLET : jury incomplet : claude-sonnet-5-5=NOT_SUPPORTED(secours) ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Seul pytest est pris en charge comme lanceur de tests (preuve: E6 -- JURY_INCOMPLET : jury incomplet : claude-sonnet-5-5=NOT_SUPPORTED(secours) ; gemini-4-hydrogen-low=SUPPORTED)
## GAPS
- [UNKNOWN] Aucun outil de bisection qui retrouve le test pollueur à partir d'un test NR en échec (recherche: detect_test_pollution; bisect_polluting_test dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune exécution de la suite dans un ordre mélangé pour révéler la pollution entre tests (recherche: pytest_randomly; shuffle_testids; fuzz_ordre_tests dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Installer `detect-test-pollution` dans un venv sandbox isolé. Ne pas toucher au venv principal.
- Lancer `detect-test-pollution --fuzz --tests tests/nr` avec un plafond de runs et noter si un échec apparaît.
- Si un échec apparaît, lancer `--failing-test <id> --tests tests/nr` et noter le pollueur, le nombre d'étapes et la durée.
- Garder les options de cache de la CI : `-p no:cacheprovider`, ou `cache_dir` sous sandbox/ci.
- Critère : au moins une paire pollueur/pollué réelle trouvée. Sinon, l'outil reste un outil de diagnostic ponctuel et n'entre pas dans la CI.

## NR
- NR proposée : `tests/nr/test_pollution_ordre_nr.py`. On fabrique une suite jouet avec une globale modifiée, comme l'exemple k=1/k=2, et on vérifie que l'outil de bisection désigne bien le test pollueur.
- Si l'expérience trouve une paire réelle, on corrige l'état partagé et on ajoute une NR qui rejoue cette paire dans l'ordre fautif.

## DECISION
valeur: EXPERIENCE
- Source : wj_1839aec066. Nokido a une CI pytest (testmon, cache isolé), mais rien ne montre un outil pour diagnostiquer la pollution entre tests. Une expérience sandbox de faible coût suffit avant toute intégration.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de propagation de la pollution d'état entre tests unitaires induit par l'ordre d'exécution dans pytest en 2026 ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions matérielles, logicielles et de configuration (fixtures, variables globales, monkeypatch) qui déclenchent cette pollution ?
- [NON_COUVERTE] Quelles sont les limites des outils actuels (plugins pytest-odoo, pytest-random-order, etc.) pour détecter de manière déterministe ces effets de bord ?
- [NON_COUVERTE] Quel est le coût en temps de calcul et en surcharge d'I/O de l'exécution aléatoire et exhaustive des suites de tests pour identifier l'ordre polluant ?
- [PARTIELLE] Comment comparer l'efficacité de la minification par bissection (git bisect pour l'ordre des tests) par rapport à l'analyse statique des flux de données partagés ? (affirmations: 3, 4)
- [NON_COUVERTE] Quelle est l'application concrète d'une politique d'isolation stricte des tests dans un pipeline CI/CD souverain sous contrainte de budget de tokens et de temps ?

> Manifeste : modele claude-opus-5-5 ; code @c2801f6670da ; preuves 3/3 ; code 1/3, hors sujet 0 ; lacunes 0/2 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-06T06:52:31.111557+00:00

> Couverture de la matiere : COMPLETE -- 5/6 fragments cites, 6/6 montres en entier au modele ; non cites : E1
