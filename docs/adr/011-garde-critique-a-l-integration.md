# ADR-011 : Garde CRITICAL_FILE à l'entrée dans alpha ; intégration par une voie hub gouvernée

**Date** : 2026-11-08
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Un commit refusé par l'exécuteur a été réaffecté à un autre agent, puis recommité par le réconciliateur. Ensuite, l'intégration par `forge_merge_gate` était refusée sous le compte d'exécution, ce qui a conduit à des cherry-picks natifs.

## Décision

- Le commit est toujours permis dans le worktree de tâche (marqué [CRITICAL]) ; le garde bloque à l'entrée dans alpha (merge gate, cherry-pick) sans dérogation. Commit refusé = préserver, journaliser le stderr, rendre ERR à l'émetteur ; jamais réaffecter (2026-11-08).
- L'intégration passe par une action hub unique sous le compte owner (canal du tray), qui ne fait que `reconcilier`, `reconcilier_sauvegarde`, `verifier_livraison` ; ring ≤ 1 ; `--allow-critical` ring 0 seul ; tests non vides. En attendant, intégration = commande tray, jamais de cherry-pick natif (2026-11-23).

## Conséquences

- Toute dérogation critique est tracée à l'assignation.

## Preuve dans le code

- `tools/forge_merge_gate.py:476` (`reconcilier`) et `:276` (refus de droits).
- L'action hub dédiée sous compte owner : INCONNU, non vérifiée.

Source : fiches `decision_garde_critique_a_l_integration_2026-11-08`, `decision_merge_gate_voie_hub_owner_2026-11-23`
