# ADR-014 : Intention ou sommeil — un service sans intention naît endormi

**Date** : 2026-11-23
**Statut** : Acceptée — non câblée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Après le boot, la RAM était haute et de nombreux services tournaient sans intention ; la régulation en endormait ensuite. Le défaut était le boot qui réveille tout. Le même schéma a touché les conteneurs n8n/Nod (relance par `unless-stopped`) et l'embedder.

## Décision

- Au boot et au repos ne tournent que les essentiels (DenoProxy, DenoWebHub, MCP, NetcfgMCP, NetcfgProxy, Ollama) et les services portant une intention ; les autres naissent `sleeping` et se réveillent à la demande (patron `*.wanted`). Budget de repos mesuré après mise en place, pas fixé d'avance (2026-11-23).
- Conteneurs n8n/Nod : restart `no` ; « en marche » ≠ « demande » ; l'intention `<nom>.wanted` est posée par le broker (2026-12-04).
- L'embedder dort sans demande ; endormi = ENDORMI_RECHARGEABLE, pas d'alerte (2026-11-26).
- Arbre d'intentions conditionnées (2026-12-01) : champ `requiert` (conditions constatées) dans `services.toml` et les nœuds de workflow ; `ensure_service` remonte l'arbre et rend BLOQUE_PAR_DEPENDANCE, jamais un timeout.

## Conséquences

- Le superviseur et `forge_intention_gate` portent la règle, jamais une action manuelle.

## Preuve dans le code

- `app/forge_autonomous_loops.py:2980` (keeper `docker.wanted`), `app/forge_docker_supervisor.py:354` et `app/forge_cowork.py:1151` : motif BLOQUE_PAR_DEPENDANCE.
- `app/forge_docker_agent.py:472` (`_tracer_intention`).
- Naissance endormie des services et champ `requiert` dans `services.toml` : INCONNU (ce fichier n'est pas dans le dépôt).

Source : fiches `decision_budget_repos_intention_ou_sommeil_2026-11-23`, `decision_tiers_docker_intention_ou_sommeil_2026-12-04`, `decision_embedder_dort_sans_fausse_alerte_2026-11-26`, `decision_arbre_intentions_conditionnees_2026-12-01`
