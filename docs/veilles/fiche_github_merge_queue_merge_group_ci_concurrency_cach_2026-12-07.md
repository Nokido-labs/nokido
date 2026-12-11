## PATTERNS
- Une merge queue ne déclenche la CI que si le workflow écoute un événement dédié (`merge_group`). Les CI tierces doivent surveiller les branches `gh-readonly-queue/{base_branch}`.
- La concurrence se règle par groupe : une clé `group`, éventuellement une expression, avec l'option `cancel-in-progress` et une file d'attente `queue: single|max`.
- Certaines combinaisons de concurrence sont incompatibles : `queue: max` avec `cancel-in-progress: true` produit une erreur de validation, et le run ne démarre pas.
- Ce qui est déclaré dans le dépôt ne garantit pas ce qui s'exécute. Un workflow valide sur le disque peut ne jamais tourner (déclencheur absent, validation refusée).
- L'API GitHub et `GITHUB_TOKEN` sont plafonnés en requêtes. Un capteur qui lance une requête par workflow consomme ce quota.

## NOKIDO_EXISTING
- [OBSERVED] Nokido inventorie les workflows enregistrés côté GitHub avec leur état et leur dernier run, au lieu de lire le dossier `.github/workflows/` (source: tools/forge_ci_check.py:476) (code: C1 @eff4ed995d2b)
- [OBSERVED] Le jeton GitHub du capteur CI vient du coffre via `get_secret("GITHUB_TOKEN")`, jamais de l'environnement (source: tools/forge_ci_check.py:50) (code: C2 @eff4ed995d2b)
- [OBSERVED] Le gate de release vérifie seulement la syntaxe Python (`compile`) des `.py` de `app` et `tools`, sans aucun contrôle des fichiers YAML de workflow (source: tools/forge_release_gate.py:69) (code: C3 @eff4ed995d2b)
- [UNKNOWN] Le gate appelle git sans invite interactive (`GIT_TERMINAL_PROMPT=0`) et avec un timeout de 60 s (source: tools/forge_release_gate.py:57) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] L'événement `merge_group` est requis pour déclencher les workflows GitHub Actions quand une PR est ajoutée à une merge queue (preuve: E4)
- [DECLARED] Les fournisseurs CI tiers d'une merge queue doivent s'exécuter sur les branches poussées avec le préfixe `gh-readonly-queue/{base_branch}` (preuve: E5)
- [DECLARED] La propriété `queue` gère les runs en attente avec `single` (par défaut, un seul run) ou `max` (jusqu'à 100 runs en attente) (preuve: E36, E37)
- [DECLARED] Combiner `queue: max` et `cancel-in-progress: true` est interdit et génère une erreur de validation du workflow (preuve: E37, E41)
- [DECLARED] Les noms de groupes de concurrence sont insensibles à la casse (preuve: E37)
- [UNKNOWN] La limite de débit de `GITHUB_TOKEN` est de 1 000 requêtes par heure et par dépôt (preuve: E246 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] Aucun contrôle statique des blocs `concurrency` des workflows, qui détecterait la combinaison interdite `queue: max` + `cancel-in-progress: true` (recherche: cancel-in-progress; queue: max dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Aucune vérification que les workflows « required » déclarent le déclencheur `merge_group` quand la merge queue est active (recherche: merge_group; gh-readonly-queue dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Aucune prise en compte visible du quota API dans `inventaire_workflows`, qui fait 1+N appels (recherche: X-RateLimit-Remaining; Retry-After dans app/,tools/) -- lacune contredite (PARTIALLY_SUPPORTED : jury unanime : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)

## MINIMAL_EXPERIMENT
- Écrire une fonction pure qui lit le YAML des workflows et signale trois cas : la combinaison `queue: max` + `cancel-in-progress: true` ; des noms de `group` identiques à la casse près ; l'absence de `merge_group` dans un workflow qui écoute `pull_request`.
- Rendre un verdict sur trois niveaux, sur le modèle de `ctrl_syntaxe` : VERT, ROUGE, ou ILLISIBLE pour un YAML impossible à lire (compté comme non mesuré, jamais comme sain).
- Tourner hors réseau, sans jeton : la fonction lit seulement les fichiers locaux.
- Appliquer la fonction aux workflows du dépôt et comparer le résultat avec l'état `etat`/`conclusion` renvoyé par `inventaire_workflows`.
- Critère de succès : la fonction détecte la combinaison interdite sur une fixture construite exprès, avec zéro faux positif sur les workflows actuels.

## NR
- Fixture contenant `queue: max` + `cancel-in-progress: true` → verdict ROUGE.
- Fixture avec deux groupes `prod` et `Prod` → collision signalée.
- YAML illisible ou tronqué → verdict ILLISIBLE, jamais VERT.
- Workflow avec `pull_request` sans `merge_group` → alerte ; workflow `schedule` seul → aucune alerte.
- Le test est déterministe : aucun appel réseau et aucun accès au coffre.

## DECISION
valeur: EXPERIENCE
- Veille wj_a0c002b209 : Nokido mesure déjà le vivant de la CI (`inventaire_workflows`), mais rien ne valide les règles de concurrence et de merge queue avant le push. Le gain se limite à un contrôle statique local et peu coûteux, qu'il faut valider par l'expérience ci-dessus avant de l'intégrer au gate.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/5 couvertes, 0 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact d'interaction entre la file d'attente de fusion GitHub et la concurrence des flux de travail réutilisables (reusable workflows) ?
- [NON_COUVERTE] Quelles sont les conditions requises pour activer le cache inter-branches et inter-PR au sein d'un groupe de fusion (merge_group) ?
- [NON_COUVERTE] Quelles sont les limites techniques et de débit (rate limits) imposées par GitHub sur l'exécution des rulesets lors d'un pic de merge queues ?
- [NON_COUVERTE] Quel est l'impact financier en minutes de calcul (billable minutes) de l'utilisation conjointe des déploiements et des files d'attente par rapport à une CI standard sur PR ?
- [NON_COUVERTE] Comment les performances de la stratégie de pré-fusion (speculative checks) se comparent-elles aux méthodes de fusion séquentielles classiques sous charge élevée ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 3/4, hors sujet 0 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:23:15.954495+00:00

> Couverture de la matiere : PARTIAL -- 6/286 fragments cites, 53/286 montres en entier au modele ; 11 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E6, E7, E8, E9, E10, E11, E12, E13, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E30, E31, E32, E33, E34, E35, E38, E39, E40, E42, E43, E44, E45, E46, E48 ; tronques : E57 ; NON montres au modele : E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86, E87, E88, E89, E90, E91, E92, E93, E94, E95, E96, E97
