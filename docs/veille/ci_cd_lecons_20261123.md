# Leçons CI/CD pour Nokido — veilles du 23/11/2026

Complète `docs/veille/ci_meilleures_pratiques_agy_20261110.md` (P1-P6 d'AGY) ; à rattacher au chantier roadmap « CI rapide, déterministe et certifiante (paliers T0-T3) ». Demande owner du 23/11 : « il y a beaucoup de matière utile à en apprendre pour le workflow CI/CD de Nokido ».

## Sources (toutes au RAG, source `watch:ci_cd:*` ou `watch_veille`)

- Références données par l'owner : DORA Continuous Integration et Continuous Delivery, Fowler « Continuous Integration », GitHub Actions CI (91 fragments).
- Références complémentaires : Fowler « Branching patterns » et « Deployment Pipeline », trunkbaseddevelopment.com, DORA trunk-based development, test automation, deployment automation et test data management, SLSA v1.0 levels, Google « Flaky tests at Google » (2016), pytest-testmon (170 fragments).
- Huit veilles approfondies (8 thèmes, 34 sources retenues) : sélection de tests (Machalica et al., ICSE-SEIP 2019, *Predictive test selection* ; Gligoric et al., ISSTA 2015), tests instables (arXiv 2609.25528, Shaker contre relance à budget égal), file de fusion (`pushq`, file de push sans serveur par refs git), pipeline à étages, SLSA et provenance, `pytest-xdist` et cache, métriques DORA (Four Keys), CI pour agents de code (arXiv 2607.12428, dette de sécurité des agents autonomes sur les chemins à fort impact).

## Ce que la journée du 23/11 a mesuré

- 12 jours sans CI complète verte (origin/alpha `df36fa3a6` du 11/11, 1 032 commits locaux) → 44 rouges répartis en ~18 familles, aucune due aux commits de la veille : causes mélangées, attribution longue. C'est le cas d'école des intégrations à basse fréquence (Fowler, *Low-Frequency Integration*).
- `ci_local --impacte` avec testmon (P6 d'AGY, livré le 10/11) n'avait JAMAIS tourné : `-p no:cacheprovider` retirait l'option `lf` que testmon lit → `INTERNALERROR KeyError: 'lf'`, suite pure sans preuve. Corrigé `e5fd521c6` (NR `test_impacte_testmon_cacheprovider_nr.py`).
- Intégration des livraisons déléguées faite à la main, 7 fois : worktree jetable, rejeu des tests du lot, relecture du diff, cherry-pick dans un ordre explicite (un cherry-pick à plages trie par date et a produit un conflit).
- Le juge a marqué « échec » 5 livraisons correctes (fichiers temporaires hors contrat ; chemin obligatoire non touché parce que le contrat listait `nokido_hub.py`).

## Optimisations, par ordre de gain

| # | Optimisation | Appui | État |
|---|---|---|---|
| O1 | Étage rapide réel : `--impacte` (testmon) après chaque lot intégré, retour en minutes | DORA « feedback in less than ten minutes » ; Fowler *Keep the Build Fast* | FAIT le 23/11 (correctif testmon) ; à rendre systématique |
| O2 | Cadence : CI de référence au moins quotidienne et push fréquent ; un build cassé passe avant tout le reste | DORA CI et TBD (« merge to trunk at least once a day », « fixing the build takes priority ») ; Fowler *Fix Broken Builds Immediately* | DÉCISION OWNER : aujourd'hui une CI exige un GO à chaque fois |
| O3 | File d'intégration des délégués : chaque livraison rejouée contre l'alpha courant dans un worktree jetable avant intégration, automatiquement | `pushq` (test contre ceux qui précèdent dans la file) ; merge queues | À câbler dans `tools/forge_merge_gate.py reconcilier` (existe) au lieu de scripts sous C:/tmp |
| O4 | Tests instables : relance bornée (1 relance, échec seulement s'il échoue deux fois) et marquage « instable » dans le JUnit, jamais compté vert | arXiv 2609.25528 (relance aussi efficace qu'un outil dédié à budget égal) ; Google 2016 | INCONNU : vérifier ce que `ci_local` fait déjà avant de coder |
| O5 | La CI de référence en `--turbo` par défaut (mesuré le 14/10 : 1 104 s → 288 s pour la suite entière à 4 workers) | Fowler *Deployment Pipeline* (étape commit rapide, étapes lentes ensuite) | `forge_ci_reference.py` le fait ; la CI du 23/11 00 h 02 a duré ~68 min : vérifier qu'elle passait par lui |
| O6 | Mesurer la CI comme DORA : délai commit → push, taux de lots à corriger, temps entre rouge et vert, fréquence de push | DORA *Ways to measure CI* ; Four Keys | À faire : un script sur git + artefacts de preuve, sans nouveau service |
| O7 | Juge des livraisons : contrat `chemins` = chemins AUTORISÉS par défaut (pas obligatoires) ; fichiers temporaires vides = avertissement retiré à l'intégration, pas un échec | Constaté le 23/11 | À corriger dans le juge, avec NR |
| O8 | Agents de code : toute livraison qui touche un CRITICAL_FILE (ex. `forge_mcp_registry.py`) reçoit une relecture explicite avant cherry-pick, qui court-circuite sinon `governed_edit` | arXiv 2607.12428 (dette de sécurité sur les chemins à fort impact) | Fait à la main le 23/11 ; à câbler dans O3 |
| O9 | SLSA : `forge_ci_proof` lie déjà la preuve au sha, à l'arbre, au plan de tests et à l'environnement (≈ Build L1-L2) | SLSA v1.0 | Rien à ajouter maintenant |

## La leçon principale : nos tests sont couplés à la FORME du code (O10)

DORA, *Test automation* : « if every time you change your code you must also change multiple unit tests, you're probably over-relying on mocking ». Les 44 rouges du 23/11, reclassés :

- ~17 testaient le TEXTE du source : patchs ancrés mot pour mot dans `nokido_hub.py` (élicitation, SSE : 10), sous-chaînes cherchées dans le code (`gaps.extend(_lignes_examens(`, « Regles permanentes », `[CARTE]`, `substring not found` des gardes du hub), fenêtre fixe de 12 lignes (hamilton).
- ~11 étaient des doublures à signature FIGÉE : un paramètre ajouté à la fonction réelle (`_env_git(agent=)`, `relancer_veille=`, 5 arguments du juge) → `TypeError` dans la doublure.
- ~6 suivaient des changements de contrat VOULUS (repli « Claude dernier », profils de slot).
- Soit ~28/44 rouges sans bug : du coût de maintenance pur, payé à chaque refonte.

Améliorations :
1. Doublures liées à la signature réelle (`unittest.mock.create_autospec` ou contrôle `inspect.signature` à la pose de la doublure) : la dérive se dit en clair au lieu d'un `TypeError` anonyme.
2. Tester le comportement par le chemin réel ; quand la structure doit être vérifiée, par l'AST (relier un appel à sa commande, comme hamilton `66c08d495`), jamais par sous-chaîne ou fenêtre de lignes.
3. Cliquet descendant : nombre de tests qui lisent un fichier source en texte (`read_text` sur `app/`, `tools/` suivi de `in`/`index`) ; il ne peut que baisser.

## Ce qui n'a pas été fait (à reprendre)

- Lecture en profondeur des 34 sources des veilles : seuls titres, passages et extraits de recherche ont été lus.
- La page Google 2016 a été extraite par ses COMMENTAIRES (trafilatura) et non par l'article.
- La chaîne de veille officielle `wj_fb9d9b41fe` (10 URL connues) a rendu `completed_empty` (0 retenue) ; les mêmes URL ingérées par la voie rapide ont donné 170 fragments : cause non cherchée.

## Défauts du corps relevés le 23/11 (consignes déposées sous `sandbox/consignes/`)

- Une tâche annulée passait `done` et débloquait ses dépendantes → corrigé (`orchestrateur_cancelled_pas_done_20261123`), effet après redémarrage du hub.
- Base de worktree non déclarable → `[BASE_REF]` (`orchestrateur_base_ref_20261123`).
- Admission refusée sur UN tick CPU (92,6 %) contredit par l'owner (30 %) → fenêtre (`admission_cpu_fenetre_pas_tick_20261123`).
- La régulation RAM a endormi `NokidoWatchAgent` malgré 3 veilles demandées ; `ensure` ne réveille pas un service endormi (`regulation_endort_service_avec_demande_20261123`).
- Un chemin « sujet privé » dans le contexte servi bloque TOUS les délégués d'un lot (la chaîne de repli finit sur des gratuits qui refusent) : à décider.
- L'origine d'une tâche créée par le corps (sonde de santé AGY) ne se lit que dans le suffixe de son identifiant.
- L'index FTS5 `rag_fts` rend « database disk image is malformed » sur certaines requêtes : défaut CONNU depuis le 20/10, chantier dédié décidé (mesure sur copie posée sur E:, jamais sur la base vivante).
