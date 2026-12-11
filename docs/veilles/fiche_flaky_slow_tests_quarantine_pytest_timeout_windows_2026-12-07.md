## PATTERNS
- Les causes de flakiness se concentrent : concurrence, attente asynchrone, dépendance à l'OS et réseau couvrent la majorité des cas. La concurrence domine aussi bien en JavaScript que sur SAP HANA (veille wj_96b4bb69e6).
- La cause dominante dépend du type de test : les tests unitaires natifs souffrent davantage de concurrence, d'isolation et de plateforme, les tests système de timeouts et d'oracles fragiles (ordre non garanti, comparaison exacte de chaînes).
- Les tests dépendants de l'ordre (OD) se décrivent par rôles : victime, pollueur, nettoyeur, fragile et state setter. La cause principale est un état mutable partagé via des champs statiques.
- Une analyse statique de l'état partagé permet de cibler les candidats OD avant de les réexécuter. Les permutations de type carré de Tuscan couvrent toutes les paires de tests en N ou N+1 ordres.
- La réponse la plus fréquente est la correction. Mise en quarantaine, désactivation et suppression restent marginales.
- Un étiquetage des causes par plusieurs LLM (température 0, vote majoritaire, code book) atteint un accord utilisable.

## NOKIDO_EXISTING
- [UNKNOWN] Le mode impacté s'appuie sur testmon, avec un cacheprovider redirigé vers sandbox/ci (source: tools/ci_local.py:4557) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [OBSERVED] Un diagnostic nomme le premier worker xdist arrêté en plein test, d'après l'enregistreur de vol (source: tools/ci_local.py:5901) (code: C2 @7afd49c0ab06)

## EVIDENCE
- [UNKNOWN] La concurrence est la première cause de flakiness dans les projets JavaScript, avec 20,7 % des cas (preuve: E21 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Concurrence, attente asynchrone, OS et réseau expliquent 70 % des commits de tests flaky en JavaScript (preuve: E44)
- [DECLARED] Les réponses observées se répartissent en 82 % de corrections, 7 % d'améliorations, 7 % de désactivations, 2 % de quarantaines et 2 % de suppressions (preuve: E40)
- [DECLARED] Les tests système de SAP HANA souffrent davantage de timeouts (18 %) que les tests unitaires natifs (7 %) (preuve: E75, E76)
- [DECLARED] L'état mutable partagé via des champs statiques est la cause principale de la flakiness dépendante de l'ordre (preuve: E96)
- [UNKNOWN] La priorisation par champs statiques partagés réduit de 65,92 % en moyenne les exécutions de tests et de 72,19 % les réexécutions inutiles (preuve: E92, E96 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] Aucun mélange de l'ordre d'exécution pour détecter les tests dépendants de l'ordre (recherche: pytest_randomly; random_order; Tuscan dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun registre de quarantaine des tests flaky avec réexécution contrôlée (recherche: quarantaine_flaky; pytest_rerunfailures; flaky_registry dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune détection statique de l'état mutable partagé entre tests, de type globals de module ou attributs de classe (recherche: etat_partage_tests; polluter; detect_shared_state dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun timeout par test distinct de la mort d'un worker (recherche: pytest_timeout; timeout_method dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)

## MINIMAL_EXPERIMENT
- Lancer la suite pure de `tools/ci_local.py` 3 fois avec `-p randomly` (graines fixes), puis 1 fois en ordre inversé. Le parallélisme xdist reste désactivé pour isoler l'effet de l'ordre.
- Comparer l'ensemble des échecs avec celui de l'ordre nominal. Tout test qui échoue seulement dans un ordre permuté est un candidat OD (victime ou fragile).
- Pour chaque candidat, rejouer la paire (pollueur suspect, victime) par bissection sur les tests qui la précèdent.
- Mesure : nombre de tests OD confirmés et surcoût en temps. Seuil d'adoption : au moins 1 OD réel, ou un surcoût inférieur à 2x en mode nightly.

## NR
- `tests/nr/test_ordre_aleatoire_nr.py` : avec une graine fixe, la suite pure doit passer en ordre nominal et en ordre inversé. Tout écart désigne le test concerné.
- Le registre de quarantaine, s'il est adopté, ne doit jamais masquer un test non listé. Un test quarantainé qui passe N fois de suite doit être signalé pour réintégration.

## DECISION
valeur: EXPERIENCE
Source : veille wj_96b4bb69e6. Nokido diagnostique la mort des workers et les crashs, mais ne détecte pas les tests dépendants de l'ordre et n'a pas de quarantaine. Il faut d'abord mesurer par permutation de l'ordre avant d'ajouter quoi que ce soit au pipeline CI.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de déclenchement d'un plantage de worker xdist sous Windows lors de l'utilisation de pytest-timeout avec la méthode thread?
- [NON_COUVERTE] Quelles sont les conditions d'environnement et de configuration (OS, version de pytest, plugins) qui favorisent la corruption de l'état du worker xdist lors d'un timeout?
- [NON_COUVERTE] Quelles sont les limites techniques de la méthode thread de pytest-timeout pour tuer proprement un test bloqué dans un worker xdist sous Windows?
- [NON_COUVERTE] Quel est le coût en surcharge CPU, mémoire et en faux positifs de la mise en quarantaine automatisée de tests lents sous xdist?
- [NON_COUVERTE] Comment la méthode de timeout par thread se compare-t-elle à la méthode par signal (SIGALRM) ou par processus (multiprocessing) en termes de fiabilité sous Windows?
- [NON_COUVERTE] Quelle est la procédure d'application concrète pour isoler et rejouer un test flaky-lent identifié par xdist sans impacter le pipeline CI principal?

> Manifeste : modele claude-opus-5-5 ; code @7afd49c0ab06 ; preuves 4/4 ; code 1/5, hors sujet 3 ; lacunes 0/4 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T00:50:15.813179+00:00

> Couverture de la matiere : PARTIAL -- 7/118 fragments cites, 37/118 montres en entier au modele ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E12, E14, E15, E16, E17, E18, E19, E20, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E41, E42, E43, E45 ; tronques : E40 ; NON montres au modele : E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E57, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86, E87, E88
