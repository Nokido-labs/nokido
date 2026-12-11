# ADR-028 : OpenObserve est un témoin ; l'export OTLP étend l'existant en Python

**Date** : 2026-11-24
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Le corps ne pouvait plus diagnostiquer sa propre saturation mémoire. L'owner veut un témoin intelligent pour l'auto-régulation ; une proposition externe suggérait un collecteur Rust.

## Décision

- OpenObserve TÉMOIGNE (pente, diagnostic jamais aveugle, mémoire des gestes, dérive lente) ; les organes existants DÉCIDENT (`forge_resource_manager`, etc.).
- Backend natif (hors Docker) ; collecteur = étendre `tools/forge_otel_export.py` avec les métriques lues dans la photo existante, jamais un second échantillonneur.
- Garde-fous : pas de sous-process récurrent pour iGPU/NPU (compteurs PDH en mémoire) ; bascule vers Rust seulement sur critères mesurés (latence p99 de l'échantillonneur sous charge, CPU moyen) ; échantillonneur côté hôte Windows.

## Conséquences

- Rust n'est envisagé que sur bascule mesurée (voir ADR-007).

## Preuve dans le code

- `tools/forge_otel_export.py:172` (`export_span`), `:250` (`lire_serie`), `:304` (`metriques_armees`).
- Compteurs PDH en mémoire : INCONNU, non recherchés.

Source : fiches `decision_openobserve_temoin_autoregulation_2026-11-24`, `decision_otlp_openobserve_python_trois_gardes_2026-11-24`
