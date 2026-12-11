# ADR-007 : Leviers d'économie et méthodes de dev adoptés par la mesure, pas par le langage

**Date** : 2026-09-02
**Statut** : Acceptée — non câblée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Trois propositions : sous-agents WASM / tiering de modèles (2026-09-02), réécriture en Rust ou C (2026-10-16), méthode de dev unique type TDD/REPL (2026-10-16).

## Décision

- Le levier d'économie est ce qui franchit la frontière du modèle fort (le fort devient l'« intelligence rare », reçoit une preuve structurée courte), pas le langage derrière. Pas de WASM d'abord ; ne pas optimiser un poste de coût que le corps ne mesure pas.
- Pas de réécriture complète. Passe d'efficacité : profiler d'abord ; candidat natif seulement avec gain mesuré (seuil ≥ 5 % du coût et ≥ ×2) ; ordre : outil natif existant > Rust (PyO3, WASM) > C/C++ via bibliothèque.
- Une méthode de dev est adoptée par cible (déterministe / exploration / probabiliste) : métriques et seuil fixés AVANT, témoin conservé, adoption seulement au-delà du bruit.

## Conséquences

- Un natif ou une méthode sans mesure est refusé comme dette.

## Preuve dans le code

INCONNU — aucune recherche dans le dépôt n'a été menée sur un garde-fou qui porterait ces règles ; elles gouvernent des choix humains et agents.

Source : fiches `decision_fable_local_frontiere_pas_wasm_2026-09-02`, `decision_passe_efficacite_natif_2026-10-16`, `decision_methodes_dev_adoptees_par_mesure_2026-10-16`
