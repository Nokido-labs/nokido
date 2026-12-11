## PATTERNS
- Une matrice `strategy.matrix` génère un job par combinaison de variables : 3 versions × 2 OS donnent 6 jobs.
- `include` enrichit les combinaisons d'origine sans écraser de valeur, sinon il ajoute une combinaison. `exclude` retire des combinaisons précises.
- La matrice peut être dynamique : un job amont la calcule et la publie en sortie JSON, puis les jobs aval la relisent via `fromJSON(needs.<job>.outputs.<x>)`.
- `fail-fast` et `continue-on-error`, éventuellement conditionnés par la matrice, décident si l'échec d'un job annule les autres. `max-parallel` plafonne le nombre de jobs simultanés.
- Le « sharding » de la source arXiv est du sharding de blockchain (émulateur BlockEmulator). Il n'a rien à voir avec le découpage d'une suite pytest : c'est une homonymie de requête de veille wj_5548501e8c.

## NOKIDO_EXISTING
- [OBSERVED] La suite pure tourne par défaut avec `-p no:cacheprovider`. Avec `--testmon`, le cache est redirigé vers `sandbox/ci/.pytest_cache`, un chemin unique sans partition par shard (source: tools/ci_local.py:4557) (code: C1 @2ecc96e3679a)
- [OBSERVED] La disponibilité d'un module optionnel se teste par import, avec repli à False (source: tools/ci_local.py:4531) (code: C2 @2ecc96e3679a)
- [OBSERVED] Les références `owner/action@tag` des workflows sont remplacées par leur SHA, tag conservé en commentaire, les plus longues d'abord (source: tools/forge_ci_pin_actions.py:67) (code: C3 @2ecc96e3679a)
- [OBSERVED] Après remplacement, les lignes `uses:` restées mobiles sont signalées dans les workflows `*.yml`/`*.yaml`, avec un mode dry-run par défaut (source: tools/forge_ci_pin_actions.py:88) (code: C4 @2ecc96e3679a)

## EVIDENCE
- [DECLARED] Une matrice déclarée sous `jobs.<job_id>.strategy.matrix` lance un job pour chaque combinaison possible des variables (preuve: E3, E4)
- [DECLARED] `include` ajoute des valeurs aux combinaisons d'origine quand c'est possible sans écrasement, et crée sinon une combinaison supplémentaire (preuve: E6)
- [DECLARED] `exclude` retire de la matrice les configurations qui correspondent aux entrées listées (preuve: E8)
- [DECLARED] La sortie d'un job peut définir la matrice de plusieurs jobs aval via `fromJSON` sur `needs.<job>.outputs` (preuve: E9)
- [DECLARED] Avec `fail-fast: true`, l'échec d'un job sans `continue-on-error` annule les jobs en cours ou en file, et `max-parallel` limite les jobs simultanés (preuve: E10, E11)
- [DECLARED] BlockEmulator est une plateforme d'émulation de protocoles de sharding blockchain, sans lien avec le découpage de tests (preuve: E12 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] Aucun partitionnement déterministe des fichiers de test pytest en N shards n'a été trouvé (recherche: shard_index; shard_count; _partition_tests dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Aucune génération de matrice JSON consommable par `fromJSON` dans les workflows n'a été trouvée (recherche: GITHUB_OUTPUT; fromJSON dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Aucun cache pytest ou testmon isolé par shard n'a été trouvé. Le chemin `sandbox/ci/.pytest_cache` est unique et partagé (recherche: testmon_datafile; cache_dir_shard dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter dans `tools/ci_local.py` une fonction pure `_partition_tests(fichiers, n, i)` : tri lexical, puis répartition round-robin ou par taille de fichier.
- Exposer `--shard i/n` et dériver un `cache_dir` par shard (`sandbox/ci/.pytest_cache_<i>`) dans le chemin testmon, pour éviter que des shards concurrents écrivent le même cache.
- Lancer localement N=2 et N=4 shards en sous-processus parallèles et comparer le temps total et l'ensemble des tests exécutés avec la suite pure non partitionnée.
- Option CI : émettre `{"shard":[0..n-1]}` sur `GITHUB_OUTPUT` pour une matrice `fromJSON`, avec `fail-fast: false`, puis faire passer `forge_ci_pin_actions.py` en dry-run sur le workflow produit.
- Critère : l'union des shards égale la suite complète, sans doublon. Gain de temps mesuré, sinon abandon.

## NR
- La partition est complète et disjointe : l'union des N shards égale la liste d'origine et leurs intersections sont vides, pour N ∈ {1, 2, 3, 7}.
- La partition est déterministe : deux appels avec les mêmes entrées donnent les mêmes shards, quel que soit l'ordre d'entrée.
- Avec `--shard` et `--testmon`, chaque shard reçoit un `cache_dir` distinct. Sans `--testmon`, `-p no:cacheprovider` reste inchangé.
- `tests/nr/test_impacte_testmon_cacheprovider_nr.py` reste vert.
- Le workflow généré ne contient aucune référence mobile : la sortie de `forge_ci_pin_actions.py` affiche « aucune reference mobile restante ».

## DECISION
valeur: EXPERIENCE
- La veille wj_5548501e8c apporte un motif actionnable : une matrice dynamique de shards, `fail-fast` et `max-parallel`. Il faut d'abord valider en local le partitionnement et l'isolation du cache testmon, puis l'exposer éventuellement en CI.
- La source BlockEmulator (sharding blockchain) est écartée comme hors sujet.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de répartition dynamique des charges entre les runners via pytest-xdist et worksteal sous GitHub Actions en 2026 ?
- [NON_COUVERTE] Quelles sont les conditions optimales de configuration du cache uv pour maximiser la vitesse d'installation des dépendances dans une matrice de sharding ?
- [NON_COUVERTE] Quelles sont les limites de l'utilisation conjointe de pytest-split (basé sur les durées) et de la matrice de sharding native de GitHub Actions ?
- [NON_COUVERTE] Quel est l'impact quantitatif sur les coûts de CI/CD et la consommation de minutes de runner de l'implémentation d'un sharding par matrice comparé à un xdist pur ?
- [NON_COUVERTE] Comment comparer l'efficacité du sharding statique par fichiers versus le sharding dynamique par durées avec worksteal dans un pipeline lourd ?
- [NON_COUVERTE] Quelle est la méthodologie d'application pratique pour intégrer le cache uv et le sharding pytest dans un workflow DevOps local-first existant ?

> Manifeste : modele claude-opus-5-5 ; code @2ecc96e3679a ; preuves 5/5 ; code 4/4, hors sujet 0 ; lacunes 0/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-07T11:27:47.420295+00:00

> Couverture de la matiere : SAMPLED -- 8/29 fragments cites, 29/29 montres en entier au modele ; 64 ecarte(s) par le tri au budget ; non cites : E1, E2, E5, E7, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29

Complete [[fiche_github_actions_pytest_sharding_matrix_pytest_split_2026-12-06]] (veille wj_14f7b19d25, meme sujet) : fiche versionnee de la veille wj_5548501e8c.
