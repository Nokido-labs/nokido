# ADR-025 : La conformité de la documentation est une porte avant publication

**Date** : 2026-11-01
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Une version publiée annonçait une version d'installation périmée dans le README et ses traductions. Plus tard, des clients branchés étaient absents du README et du wiki.

## Décision

- Un gate déterministe vérifie le README « en tous points » : version unique, bloc d'installation dans sa langue, structure de titres identique à l'anglais, liens relatifs résolus, fuites, titre non traduit ; branché en CI, avant le build de release et dans le gate de release (2026-11-01).
- La vérification de la documentation (README, wiki, docs techniques, CHANGELOG alimenté) est une étape PRE-PUSH ; composer l'existant (`forge_changelog`, `forge_release_gate`), pas de système parallèle (2026-12-08).

## Conséquences

- La source de vérité du gate doit connaître les clients branchés.

## Preuve dans le code

- `tools/forge_readme_conformite.py:84` (`verifier`) ; `.github/workflows/release.yml:156` ; `tools/forge_release_gate.py:399`.
- L'étape pre-push de vérification doc avec CHANGELOG : INCONNU, non vérifiée.

Source : fiches `decision_gate_conformite_readme_2026-11-01`, `decision_doc_prepush_et_dettes_push_bac_2026-12-08`
