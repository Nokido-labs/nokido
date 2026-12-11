# ADR-029 : Politiques permanentes d'autonomie, de délégation et de réserve owner

**Date** : 2026-10-17
**Statut** : Acceptée — non câblée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Chaque geste demandait un accord, y compris les gestes sûrs ; les quotas des agents sont inégaux.

## Décision

- AUTONOME sans demander : NR ciblés, pré-contrôle d'impact, intégration locale d'une branche déléguée après diff relu et NR verts, archivage en place (jamais de suppression), délégation par `task assign`.
- DÉLÉGUÉ : relance des exécuteurs après un correctif qui les concerne, annoncée au tableau noir, jamais pendant une tâche en cours.
- RESTE OWNER : CI de référence, push, publication externe, secrets, redémarrage du hub.
- Partage adaptatif (2026-10-16) : avant chaque délégation, vérifier le quota ; refus de quota → réaffecter aussitôt à l'agent suivant et le dire. Juge fort pour les tâches, local pour le code.
- Petits GREEN (≤ 15 lignes, RED committé) codés par l'agent principal (2026-10-18) ; révocable quand la réaffectation automatique est en place.

## Conséquences

- Ces politiques gouvernent les agents ; leur respect repose sur les consignes et les hooks.

## Preuve dans le code

INCONNU — aucune recherche dans le dépôt n'a été menée sur un garde-fou portant ces politiques.

Source : fiches `decision_politiques_autonomie_2026-10-17`, `decision_partage_travail_adaptatif_quota_2026-10-16`, `decision_petits_green_par_claude_2026-10-18`
