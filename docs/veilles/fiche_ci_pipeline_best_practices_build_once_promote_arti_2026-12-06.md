## PATTERNS
- Build once, promote : l'artefact est construit une seule fois, puis la même copie vérifiée passe d'un environnement à l'autre sans être recompilée. Source : wj_464f0fd6f2.
- Identité d'artefact immuable : chaque version a un identifiant (horodatage, branche, commit) et un manifeste de sommes de contrôle à côté de l'archive.
- Secrets fournis à l'exécution, pas au build : sinon l'identité de l'artefact est cassée.
- Un contrôle à chaque passage d'environnement : refus d'une version dont le tag existe déjà, nom de l'environnement à retaper avant UAT ou PROD.
- Rollback aussi courant qu'un déploiement : bascule atomique par lien symbolique, avec sauvegarde de la version précédente.
- Le contrôleur ne fait que l'orchestration ; les calculs lourds tournent dans des conteneurs éphémères distants.

## NOKIDO_EXISTING
- [UNKNOWN] `capture_depuis_worktree` juge un worktree de preuve dédié et non l'arbre partagé. Il refuse si HEAD diffère du `target_sha` ou si HEAD est attachée à une branche, donc pas immuable (source: tools/ci_local.py:9171) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [OBSERVED] `promote` copie la version canonique en cours dans PREV avant de l'écraser avec la régénération (source: tools/forge_roadmap_keeper.py:128) (code: C2 @971ea38d20d3)

## EVIDENCE
- [DECLARED] Le modèle build-once-and-promote compile le logiciel une seule fois, puis fait passer cette même copie vérifiée par tous les environnements sans recompiler sur chaque serveur (preuve: E27, E33, E35)
- [DECLARED] Injecter les secrets au moment du build casse l'identité de l'artefact ; il faut les résoudre à l'exécution (preuve: E27)
- [DECLARED] L'identité d'artefact repose sur un zip par release, avec un MD5 à côté du zip et un SHA-256 dans l'archive de release (preuve: E69)
- [DECLARED] La commande de release refuse une version dont le tag existe déjà sur origin et exige de retaper le nom de l'environnement pour UAT et PROD (preuve: E69)
- [DECLARED] Le déploiement est atomique : le répertoire courant est renommé en sauvegarde et un lien symbolique est mis à jour, ce qui permet un retour arrière instantané (preuve: E3, E10 -- PARTIALLY_SUPPORTED)
- [DECLARED] La configuration controller-light réduit de plus de 50 % l'utilisation CPU et mémoire du contrôleur et d'environ 30 % le temps d'exécution global du pipeline (preuve: E3, E16, E23 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] Aucun manifeste SHA-256 d'artefact n'est attaché au sha capturé pour figer son identité avant promotion (recherche: artifact_manifest; sha256_manifest; build_once_promote dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun refus de promotion quand un tag existe déjà (recherche: tag_exists_on_origin; refuse_existing_tag dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] `promote` ne fournit pas de restauration symétrique depuis PREV (recherche: rollback_roadmap; restore_prev dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Dans le worktree de preuve validé par `capture_depuis_worktree`, calculer un manifeste SHA-256 des fichiers suivis et le placer dans le contexte de capture.
- Au moment de la promotion, recalculer le manifeste et refuser la promotion si l'empreinte diffère.
- Ajouter à `promote` une fonction de restauration symétrique depuis PREV, puis mesurer qu'un aller-retour promote → restore redonne un canon identique octet pour octet.
- Critère de succès : un fichier modifié après la capture bloque la promotion ; aucun faux refus sur 10 promotions légitimes.

## NR
- Un worktree dont un fichier est modifié après la capture fait diverger le manifeste et refuser la promotion.
- Un worktree inchangé redonne le même manifeste et la promotion est acceptée.
- Les trois refus existants de `capture_depuis_worktree` (arbre absent, HEAD différente du sha cible, HEAD attachée) ne changent pas.
- Un aller-retour promote → restore redonne un `docs/ROADMAP.md` identique à son état d'origine.
- Une restauration sans PREV renvoie `ok: False` et n'écrit rien.

## DECISION
valeur: EXPERIENCE
- Veille wj_464f0fd6f2 : Nokido fige déjà le sha du code jugé (worktree de preuve à HEAD détachée), mais rien ne lie ce sha à une empreinte d'artefact ni ne prévoit de restauration symétrique. Il faut lancer l'expérience minimale avant d'industrialiser.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/5 couvertes, 1 partielles, 4 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel mécanisme de hachage de l'arbre de commit permet d'identifier de manière unique un état du code source pour éviter les builds redondants en CI ?
- [PARTIELLE] Quelles sont les conditions préalables requises pour qu'un artéfact construit une seule fois (« build once ») puisse être promu à travers les environnements sans re-compilation ? (affirmations: 2, 3)
- [NON_COUVERTE] Comment fonctionne l'intégration d'une file d'attente de fusion (« merge queue ») pour valider l'état global de la branche cible avant l'insertion effective ?
- [NON_COUVERTE] Quelles sont les limites techniques et les risques de régression liés au saut d'étapes (« skip duplicate ») dans les pipelines de validation continue ?
- [NON_COUVERTE] Quel est l'impact quantifiable sur les coûts d'infrastructure et la durée du cycle de vie du logiciel (SDLC) de l'architecture 'Build-Once-Promote-Artifact' comparée aux builds par environnement ?

> Manifeste : modele claude-opus-5-5 ; code @971ea38d20d3 ; preuves 4/4 ; code 1/4, hors sujet 2 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T00:16:46.805657+00:00

> Couverture de la matiere : PARTIAL -- 8/100 fragments cites, 41/100 montres en entier au modele ; non cites : E1, E2, E4, E5, E6, E7, E8, E9, E11, E12, E13, E14, E15, E17, E18, E19, E20, E21, E22, E24, E25, E26, E28, E29, E30, E31, E32, E34, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47 ; tronques : E42 ; NON montres au modele : E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82
