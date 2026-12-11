## PATTERNS
- Une affirmation de provenance (commit, lockfile, toolchain, digest d'artefact) ne vaut que si elle est liée à l'artefact par une preuve vérifiable. Un lien établi seulement par le processus ne suffit pas.
- Les digests de toutes les entrées d'un build (source, lockfile, dépendances, toolchain) forment un arbre de Merkle construit dans un ordre fixe. Sa racine unique identifie l'ensemble des entrées.
- Les résultats de build vont dans un document de provenance canonique dont le SHA-256 est scellé par une autorité externe, ici l'attestation matérielle d'un TEE.
- Un environnement épinglé n'entraîne pas une sortie reproductible. Un seul composant non déterministe suffit à casser la garantie bit-à-bit.
- La vérification se fait en deux couches : un contrôle global générique, puis un vérificateur propre à chaque tâche. Sans la seconde couche, des environnements qui ne fonctionnent qu'en apparence passent.
- L'invalidation est fine (Bazel) : modifier une cible ne recalcule que cette cible et ce qui en dépend. Le reste vient du cache.

## NOKIDO_EXISTING
- [OBSERVED] `_has` détecte la présence d'un module en tentant de l'importer et renvoie False sur toute exception (source: tools/ci_local.py:4531) (code: C1 @f83c0c80de04)
- [OBSERVED] Avec `--impacte`, testmon devient le moteur de sélection, avec TESTMON_DATAFILE dans sandbox/ci/.testmondata. Sans `--impacte`, testmon n'est jamais utilisé et la CI de référence reste complète (source: tools/ci_local.py:4539) (code: C2 @f83c0c80de04)
- [OBSERVED] Une fonction `hash_lock` existe dans l'outil de verrou CI (source: tools/forge_ci_lock.py:108) (code: C3 @f83c0c80de04)
- [OBSERVED] Une fonction `lire_lock` existe dans l'outil de verrou CI (source: tools/forge_ci_lock.py:132) (code: C4 @f83c0c80de04)

## EVIDENCE
- [DECLARED] La plupart des systèmes de build relient commit source, lockfile, toolchain et digest d'artefact par le processus, pas par une preuve cryptographique vérifiable indépendamment (preuve: E1)
- [DECLARED] La reproductibilité bit-à-bit exige de maîtriser le non-déterminisme sur tout l'arbre de dépendances, et un seul composant non reproductible casse la garantie (preuve: E3, E4)
- [DECLARED] Kettle place les digests d'entrées dans un arbre de Merkle SHA-256 construit dans un ordre fixe (git, lockfile, dépendances par ordre lexicographique, toolchain), dont la racine change au moindre octet modifié (preuve: E7)
- [DECLARED] provenance.json contient le commit, le tree digest, le digest du lockfile, les digests de toolchain et input_merkle_root, et son SHA-256 est engagé dans le champ report-data de l'attestation (preuve: E10)
- [DECLARED] Une dépendance épinglée remplacée au moment du build échoue au checksum du lockfile et est rejetée avant le démarrage du build (preuve: E6)
- [UNKNOWN] Sur 154 exécutions échouées, 53,9 % passent le contrôle global mais échouent au vérificateur spécifique à la tâche (preuve: E17 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] Aucun manifeste d'entrées CI sous forme d'arbre de Merkle, avec une racine couvrant l'arbre git, le lockfile et la toolchain (recherche: input_merkle_root; merkle_root dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun document de provenance ne lie le verdict de la CI de référence au digest canonique de ses entrées (recherche: provenance_json; ci_provenance dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun digest de l'interpréteur ni des plugins pytest n'est enregistré parmi les entrées de la CI (recherche: toolchain_digest; interpreter_sha256 dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Créer un script sandbox `tools/forge_ci_provenance.py` hors CI certifiante. Il calcule les feuilles suivantes : `git rev-parse HEAD^{tree}`, le SHA-256 du lockfile de dépendances, le SHA-256 de `sys.executable` avec sa version, les versions de pytest et testmon.
- Construire l'arbre de Merkle SHA-256 dans un ordre fixe, avec des préfixes de longueur aux nœuds internes. Écrire `sandbox/ci/provenance.json` en JSON canonique contenant la racine, les feuilles, le verdict CI et le moteur de sélection.
- Mesure 1 : deux exécutions sur un arbre inchangé doivent donner une racine identique.
- Mesure 2 : un octet modifié dans le lockfile doit changer la racine.
- Mesure 3 : relever le surcoût en secondes de la CI complète. Il n'est pas chiffré tant qu'il n'est pas mesuré.
- Critère d'arrêt : si le surcoût est jugé non négligeable ou si la racine n'est pas stable, abandonner l'expérience.

## NR
- `tests/nr/test_ci_provenance_merkle_nr.py` : la racine est déterministe pour des entrées identiques.
- Même test : modifier une seule feuille (lockfile ou toolchain) change la racine.
- Même test : l'ordre d'énumération des dépendances ne change pas la racine, grâce au tri lexicographique imposé.
- Même test : `_args_selection_impacte` sans `impacte` renvoie toujours `([], {}, None)`. La provenance ne doit pas activer testmon dans la CI de référence.
- Même test : un provenance.json altéré (verdict ou feuille) échoue à la revérification de son SHA-256.

## DECISION
valeur: EXPERIENCE
- Veille wj_f88dc868d6. Le motif transposable est le manifeste d'entrées en arbre de Merkle et la provenance canonique liée au verdict CI. L'attestation TEE/CVM ne s'applique pas à un poste local-first sans CVM.
- Le vérificateur en deux couches et l'invalidation fine façon Bazel recoupent l'existant (sélection testmon `--impacte`). Ils n'apportent aucun delta immédiat.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 1 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels mécanismes garantissent l'isolation complète de l'environnement d'exécution sous Bazel (sandboxing OS, namespace, cgroups) ?
- [PARTIELLE] Comment le toolchain pinning et le verrouillage des dépendances assurent-ils la reproductibilité stricte bit-à-bit des artefacts générés ? (affirmations: 2, 3, 5)
- [NON_COUVERTE] Quelles sont les conditions requises pour configurer une execution distante (remote execution) sans fuite d'état local ?
- [NON_COUVERTE] Quelles sont les limites actuelles des builds hermétiques face aux contraintes de licences, aux binaires précompilés non-reproductibles et aux dépendances système non-contenues ?
- [NON_COUVERTE] Quel est l'impact de la mise en place d'une toolchain hermétique sur les coûts de stockage, de cache distribué et de calcul (overhead CPU/I.O.) ?
- [NON_COUVERTE] Comment Bazel se compare-t-il aux autres solutions de build (Nix, Pants, Buck2) en matière de stricte reproductibilité et d'isolation ?
- [NON_COUVERTE] Quelle est la méthodologie optimale pour auditer et valider l'hermétisme d'un workspace Bazel en production ?

> Manifeste : modele claude-opus-5-5 ; code @f83c0c80de04 ; preuves 5/5 ; code 4/5, hors sujet 1 ; lacunes 0/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T21:11:40.890711+00:00

> Couverture de la matiere : SAMPLED -- 7/27 fragments cites, 27/27 montres en entier au modele ; 65 ecarte(s) par le tri au budget ; non cites : E2, E5, E8, E9, E11, E12, E13, E14, E15, E16, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27
