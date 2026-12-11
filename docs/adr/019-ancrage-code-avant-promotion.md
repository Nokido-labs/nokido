# ADR-019 : Ancrage dans le code versionné avant promotion d'une fiche de veille

**Date** : 2026-12-05
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis la fiche owner)

## Contexte

Séparation à préserver : l'existence d'un symbole ≠ la preuve de la capacité ; une preuve dans le code ≠ un gain mesuré en fonctionnement.

## Décision

Une affirmation `NOKIDO_EXISTING` ou `GAPS` n'est promue qu'après un jury sur extrait de code versionné : garde `chemin.py:symbole` (existence seulement), puis `verifier_affirmations_code` et `verifier_lacunes` branchés dans `promouvoir_candidat`. Réserve : une lacune gardée sur un identifiant hypothétique ne prouve que l'absence du nom.

## Conséquences

- Pas de backfill ni d'A/B/C RAG hybride en préalable (écartés à cette date).

## Preuve dans le code

- `app/forge_watch_agent.py:2771` (`verifier_affirmations_code`) et `:2872` (`verifier_lacunes`).
- Leur branchement dans `promouvoir_candidat` : INCONNU, non lu.

Source : fiche `decision_ancrage_code_avant_promotion_2026-12-05`
