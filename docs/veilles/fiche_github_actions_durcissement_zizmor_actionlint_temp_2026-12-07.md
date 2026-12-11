## PATTERNS
- Gate statique des workflows par typage strict : expressions `${{ }}`, contextes `steps`, `matrix`, `needs`, comparaisons, entrées d'actions (wj_f70fa562cd).
- Détection d'injection de script quand une entrée non fiable (`github.head_ref`, champs d'événement) est interpolée directement dans `run:` ou `actions/github-script`.
- Linters délégués pour les blocs `run:` : shellcheck pour bash/sh, pyflakes pour `shell: python`.
- Mises à jour de dépendances différées par une période de refroidissement (cooldown) appliquée aux mises à jour de versions, jamais aux mises à jour de sécurité.
- Surveillance de l'écosystème `github-actions` par Dependabot depuis la racine (`/.github/workflows` et `action.yml`), avec un plafond de PR ouvertes et un regroupement par règle.
- Permissions et secrets explicites : portées `permissions` bornées, mots de passe de conteneurs passés par des secrets, héritage implicite des secrets dans les workflows réutilisables.

## NOKIDO_EXISTING
- [OBSERVED] Gate workflows : actionlint puis zizmor --offline sur `.github/workflows`, avec rc ILLISIBLE si un binaire manque (source: tools/ci_local.py:7418) (code: C1 @eff4ed995d2b)
- [UNKNOWN] Point de passage unique des étapes de CI, qui distingue « non mesuré » de « constat » par code retour et par motif de sortie (source: tools/ci_local.py:6209) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [OBSERVED] Épinglage des actions GitHub par remplacement des références (source: tools/forge_ci_pin_actions.py:67) (code: C3 @eff4ed995d2b)
- [OBSERVED] Point d'entrée de l'épinglage des actions (source: tools/forge_ci_pin_actions.py:88) (code: C4 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] actionlint intègre shellcheck pour analyser les blocs `run:` sous bash/sh (preuve: E174, E175)
- [DECLARED] actionlint intègre pyflakes pour les blocs `run:` configurés avec `shell: python` (preuve: E179)
- [DECLARED] actionlint détecte l'injection de script via des entrées non fiables utilisées directement dans les scripts inline ou `actions/github-script` (preuve: E181, E183, E184)
- [DECLARED] Dependabot applique par défaut un cooldown de 3 jours aux mises à jour de versions, et ce cooldown ne s'applique pas aux mises à jour de sécurité (preuve: E108)
- [DECLARED] Pour GitHub Actions, le répertoire `/` fait chercher Dependabot dans `/.github/workflows` et dans `action.yml`/`action.yaml` à la racine (preuve: E119)
- [DECLARED] La limite par défaut des PR ouvertes pour les mises à jour de version est de 5 (preuve: E20)
## GAPS
- [UNKNOWN] Pas de vérification que shellcheck est présent pour le gate workflows : seuls actionlint et zizmor sont résolus (recherche: _trouver_binaire; shellcheck; SHELLCHECK_OPTS dans app/,tools/) (10 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs _trouver_binaire; shellcheck; SHELLCHECK_OPTS)
- [UNKNOWN] Pas de vérification que pyflakes est présent pour les blocs `shell: python` analysés par actionlint (recherche: pyflakes; _trouver_binaire dans app/,tools/) (19 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs pyflakes; _trouver_binaire)
- [UNKNOWN] Pas de configuration Dependabot avec cooldown pour l'écosystème `github-actions` en complément de l'épinglage (recherche: dependabot.yml; cooldown; package-ecosystem dans app/,tools/) -- recherche tronquee (215 occurrences > 40 dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs dependabot.yml; cooldown; package-ecosystem)

## MINIMAL_EXPERIMENT
- Lancer `run_workflows_gate` avec un PATH sans shellcheck, sur un workflow fixture qui contient un `run:` bash fautif (SC2086). Mesurer si le gate rend 0 au lieu de signaler un constat.
- Même fixture avec shellcheck présent : le constat doit apparaître dans la sortie actionlint.
- Si l'écart est confirmé, ajouter `shellcheck` (et `pyflakes`) à la résolution `_trouver_binaire`, avec rc ILLISIBLE en cas d'absence.
- Ajouter un `dependabot.yml` (`package-ecosystem: github-actions`, `directory: /`, `cooldown`) et vérifier que `forge_ci_pin_actions` reste compatible avec les PR produites.

## NR
- Test : shellcheck absent ⇒ `run_workflows_gate` rend `RC_ILLISIBLE`, jamais 0.
- Test : fixture `run:` avec SC2086 et shellcheck présent ⇒ rc non nul et constat affiché.
- Test : fixture avec `${{ github.head_ref }}` dans `run:` ⇒ constat d'injection remonté par actionlint.
- Test existant conservé : actionlint ou zizmor absent ⇒ `RC_ILLISIBLE`.

## DECISION
valeur: EXPERIENCE
- Source : wj_f70fa562cd. Le gate actionlint+zizmor existe déjà, mais sa couverture shellcheck/pyflakes dépend de binaires qu'il ne vérifie pas. L'expérience minimale ci-dessus doit mesurer cet écart. Le cooldown Dependabot reste à évaluer en complément de l'épinglage.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les vecteurs d'injection de template spécifiques exploités via les déclencheurs 'workflow_run' et 'pull_request_target' dans les configurations GitHub Actions ?
- [NON_COUVERTE] Comment l'outil 'zizmor' détecte-t-il statiquement les configurations dangereuses et les élévations de privilèges non intentionnelles par rapport à 'actionlint' ?
- [NON_COUVERTE] Quel est le mécanisme technique de l'attaque 'artipacked' et comment l'exposition de 'persist-credentials: true' accélère-t-elle la compromission du dépôt ?
- [PARTIELLE] Quelles sont les limites opérationnelles des politiques de 'cooldown' et de restriction appliquées à Dependabot pour contrer la persistance d'artefacts malveillants à l'horizon 2026 ? (affirmations: 4)
- [NON_COUVERTE] Quel est l'impact en termes de surcharge CPU, de temps d'analyse et de faux positifs du couplage de zizmor et actionlint dans un pipeline CI/CD souverain ?
- [NON_COUVERTE] Comment comparer l'efficacité de la signature cryptographique des artefacts natifs GitHub par rapport aux contrôles de durcissement syntaxique pour bloquer l'exfiltration de secrets ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 3/6, hors sujet 2 ; lacunes 2/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:22:02.170556+00:00

> Couverture de la matiere : PARTIAL -- 9/225 fragments cites, 41/225 montres en entier au modele ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41 ; tronques : E42 ; NON montres au modele : E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82
