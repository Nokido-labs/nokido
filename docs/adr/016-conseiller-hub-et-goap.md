# ADR-016 : Le conseiller fort est un outil hub, couplé au GOAP et à la délégation

**Date** : 2026-11-26
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Les exécutants gratuits ratent le plan plus que la mécanique ; le juge corrige après coup. Le patron « advisor » de Claude n'est pas joignable par tous les LLM du corps.

## Décision

- Transposer le patron en souverain (2026-10-24) : conseiller fort consulté aux points de contrôle, escalade Ollama Cloud free → autres free tiers → Claude si saturation.
- Outil hub `conseiller` appelé sans paramètre : Nokido reconstruit la capsule (consigne, journal d'outils, diff du worktree), l'envoie à un conseiller fort joignable (OAuth compris), réponse brève, appels rationnés (2026-11-26).
- Couplage en trois points avec GOAP (2026-11-27) : le conseiller relit le plan ; sur refus GOAP il reformule le sous-objectif ; chaque sous-objectif = une tâche déléguée. Étendre `forge_goap` et le conseiller existants, pas de système parallèle.

## Conséquences

- Tout exécuteur délégué peut appeler `conseiller`.

## Preuve dans le code

- `app/forge_llm_router.py:2512` (`conseiller`) ; `app/forge_mcp_registry.py:2243` et `app/forge_mcp_rbac.py:132` (outil enregistré, ring COLLAB).
- Couplage GOAP à trois points : INCONNU, non vérifié.

Source : fiches `decision_conseiller_hub_multi_llm_2026-11-26`, `decision_conseiller_souverain_escalade_2026-10-24`, `decision_goap_conseiller_orchestrator_2026-11-27`
