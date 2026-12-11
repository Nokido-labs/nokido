# Nokido — Journal des décisions (DECISIONS.md)

> **But** : préserver le *parcours* — ce qui a été fait, **raté**, mis de côté et **pourquoi** —
> indépendamment de l'historique git. La version **distribuable/portable** a une histoire git
> *propre* (squashée, `export-ignore`) : c'est voulu (léger, pas de fuite de secrets/impasses).
> Mais le récit des décisions ne doit pas disparaître avec elle → il vit **ici** + dans le
> repo source `alpha` (full-history, remote privé) + MEMORY/blackboard/anchors/roadmap_keeper.

## Maintenance

Ce fichier est **curé** (pas l'historique git brut). Source d'agrégation automatique possible :
`tools/forge_roadmap_keeper.py` (verify intent→code, verdict DEAD/DONE/ACTIVE) +
`forge_self_correction.anchor_solution` (décisions archi ancrées RAG) + handoffs `*.md`.
Règle : une décision **architecturale** ou un **abandon** → une entrée ici (date, quoi, pourquoi,
statut ADOPTÉ/ABANDONNÉ/EN-VEILLE).

## Format

```
### YYYY-MM-DD — <titre>
- **Décision** : …
- **Pourquoi** : …
- **Statut** : ADOPTÉ | ABANDONNÉ | EN-VEILLE | REMPLACÉ-PAR <x>
- **Réf** : commit / module / memory
```

---

## Décisions récentes

> Rattrapage 2026-12-10 : les entrées ci-dessous (ADR 004 à 029) viennent de fiches de décision owner tenues hors dépôt ; chacune cite son ADR, qui porte la preuve `fichier:ligne` ou `INCONNU`. Revalidation de l'ADR-002 (transport netcfg non vérifiable ici) et de l'ADR-003 (coffre DPAPI devant WCM, Vault non câblé).

### 2026-12-09 — Fiabiliser le mécanisme CI avant tout push
- **Décision** : stop aux correctifs test par test ; reprise sur preuves de vol, shards isolés, NR sans réveil Docker. **Pourquoi** : runs CI aveugles. **Statut** : ADOPTÉ (preuve partielle). **Réf** : [ADR-026](adr/026-ci-fiabiliser-mecanisme-avant-push.md).

### 2026-12-07 — Moltbook : lecture isolée, publication par le hub
- **Décision** : un organe sans outils lit le brut (Ring 3) ; publication après accord owner par élicitation. **Pourquoi** : canal d'injection. **Statut** : ADOPTÉ. **Réf** : [ADR-020](adr/020-moltbook-lecture-isolee-publication-gouvernee.md).

### 2026-12-05 — Ancrage dans le code avant promotion d'une fiche
- **Décision** : jury sur extrait de code versionné. **Pourquoi** : existence d'un symbole ≠ preuve de capacité. **Statut** : ADOPTÉ. **Réf** : [ADR-019](adr/019-ancrage-code-avant-promotion.md).

### 2026-11-30 — L'organe de veille possède le cycle de digestion
- **Décision** : tri déterministe puis LLM, délégués = candidats, jamais promotion. **Statut** : ADOPTÉ. **Réf** : [ADR-018](adr/018-veille-organe-proprietaire-digestion.md).

### 2026-11-29 — Banc d'optimisation privé piloté par mission
- **Décision** : aucun outil ne lance seul une campagne. **Statut** : ADOPTÉ (non câblé). **Réf** : [ADR-023](adr/023-banc-prive-pilote-de-mission.md).

### 2026-11-26 — API Claude : plafond obligatoire, OAuth distinct ; conseiller hub
- **Décision** : plafond de dépense obligatoire, deux provenances distinctes ; outil hub `conseiller` couplé au GOAP. **Statut** : ADOPTÉ ; l'interdit du 2026-11-20 est REMPLACÉ. **Réf** : [ADR-021](adr/021-api-claude-plafond-et-oauth-distinct.md), [ADR-016](adr/016-conseiller-hub-et-goap.md).

### 2026-11-24 — OpenObserve témoin, OTLP en Python
- **Décision** : le témoin ne décide pas ; étendre `forge_otel_export`. **Statut** : ADOPTÉ. **Réf** : [ADR-028](adr/028-observabilite-temoin-otlp-natif.md).

### 2026-11-23 — Intention ou sommeil ; intégration par voie hub
- **Décision** : un service sans intention naît endormi ; intégration via une action hub sous compte owner. **Statut** : ADOPTÉ (partiellement vérifié). **Réf** : [ADR-014](adr/014-intention-ou-sommeil.md), [ADR-011](adr/011-garde-critique-a-l-integration.md).

### 2026-11-20 — Le ring du registre fait foi pour les sujets privés
- **Décision** : ring ≤ 1 sans filtre ; remplace « Codex seul » et l'interdit beam-free. **Statut** : ADOPTÉ. **Réf** : [ADR-012](adr/012-ring-du-registre-et-sujets-prives.md).

### 2026-11-19 — Vectorisation du niveau chaud seulement
- **Décision** : le froid reste lexical ; Modal exclu. **Statut** : ADOPTÉ. **Réf** : [ADR-027](adr/027-vectorisation-niveau-chaud-seulement.md).

### 2026-11-15 — tasks.db, autorité d'exécution unique
- **Décision** : pas de nouvel orchestrateur. **Statut** : ADOPTÉ. **Réf** : [ADR-010](adr/010-noyau-orchestration-tasks-db.md).

### 2026-11-10 — Un seul organe de recherche web
- **Décision** : cascade `forge_web_fallback`. **Statut** : ADOPTÉ. **Réf** : [ADR-017](adr/017-organe-recherche-web-unique.md).

### 2026-11-08 — Garde critique à l'entrée dans alpha ; contexte servi par pointeurs
- **Décision** : commit toujours permis en worktree, garde à l'intégration ; Nokido sert la seule matière utile. **Statut** : ADOPTÉ. **Réf** : [ADR-011](adr/011-garde-critique-a-l-integration.md), [ADR-022](adr/022-contexte-servi-par-nokido.md).

### 2026-11-07 — Un profil et un client OAuth par slot parallèle
- **Décision** : jamais de jeton cloné. **Statut** : ADOPTÉ. **Réf** : [ADR-013](adr/013-un-profil-par-slot-parallele.md).

### 2026-11-02 — Docker : un seul accès gouverné (broker)
- **Décision** : aucun client en direct ; profil propre ; étendre le broker. **Statut** : ADOPTÉ. **Réf** : [ADR-015](adr/015-docker-acces-unique-par-broker.md).

### 2026-11-01 — Gate de conformité du README, puis doc pre-push
- **Décision** : conformité documentaire avant publication. **Statut** : ADOPTÉ (étape pre-push non vue). **Réf** : [ADR-025](adr/025-doc-et-readme-gates-prepush.md).

### 2026-10-29 — Un worktree par tâche et par provenance
- **Décision** : refus motivé plutôt que repli sur arbre partagé. **Statut** : ADOPTÉ (partiellement vérifié). **Réf** : [ADR-009](adr/009-worktree-par-tache-et-provenance.md).

### 2026-10-24 — Jetons au coffre seul ; schéma roadmap_item
- **Décision** : aucun jeton en clair, conformité RFC ; items de roadmap en schéma M2M. **Statut** : ADOPTÉ. **Réf** : [ADR-008](adr/008-jetons-coffre-seul-rfc.md), [ADR-024](adr/024-schema-roadmap-item.md).

### 2026-10-17 — Politiques permanentes d'autonomie
- **Décision** : autonome / délégué / réservé à l'owner. **Statut** : ADOPTÉ (non câblé). **Réf** : [ADR-029](adr/029-politiques-autonomie-et-partage.md).

### 2026-10-16 — Adoption par la mesure (levier, natif, méthode)
- **Décision** : pas de WASM ni de réécriture d'abord ; la mesure décide. **Statut** : ADOPTÉ (non câblé). **Réf** : [ADR-007](adr/007-adoption-par-la-mesure.md).

### 2026-08-21 — Identité des process du hub ; GUI live-only
- **Décision** : signature d'appartenance (run_id, service_id) ; aucune tuile en mode démo. **Statut** : ADOPTÉ (identité) / non câblé (GUI). **Réf** : [ADR-005](adr/005-identite-process-hub.md), [ADR-006](adr/006-gui-live-only-tranche-verticale.md).

### 2026-08-18 — Arène : deux verdicts séparés
- **Décision** : symbolique puis avis LLM, jamais fusionnés. **Statut** : ADOPTÉ (non câblé). **Réf** : [ADR-004](adr/004-arene-deux-verdicts-separes.md).

### 2026-12-10 — Revalidation des ADR 002 et 003
- **Décision** : 002 reste acceptée mais non vérifiable ici (serveur dans un dépôt voisin) ; 003 amendée (coffre DPAPI devant WCM, Vault HashiCorp non câblé). **Réf** : [ADR-002](adr/002-netcfg-streamable-http.md), [ADR-003](adr/003-secrets-wcm-vault.md).

### 2026-07-07 — Souveraineté du Savoir : Nokido SSoT & Clients Éphémères (Claude, Antigravity, Codex)
- **Décision** : Le Savoir de l'écosystème (mémoire long-terme, RAG vectoriel Qdrant/BGE-M3, blackboard SQLite, biblio, skill tree, roadmaps, logs d'audit) **appartient exclusivement à Nokido (Ring 0/1, Hub HTTP :8766)**. Les CLI agentiques (`claude_cli`, `antigravity-cli`, `codex_cli`, Cline, Cursor...) sont rigoureusement définis comme des **clients éphémères (Ring 2/3)**. Ils ne détiennent aucune mémoire propriétaire ni savoir persistant en dehors du périmètre souverain de Nokido.
- **Pourquoi** : Empêcher la fragmentation du savoir, le lock-in propriétaire dans les contextes de clients LLM tiers et la perte d'informations lors du remplacement d'un client (ex: bascule Gemini → Antigravity). Tout client entrant ou sortant se branche sur le Hub MCP et consomme/enrichit la mémoire centrale. Preuve in vivo : le refus ACL `ring<=1` lors de la tentative d'écriture dans la zone `mission` par un client Ring 2 confirme que l'autorité et la mémoire restent côté Hub.
- **Statut** : ADOPTÉ et VERROUILLÉ.

### 2026-06-22 — SSoT des droits fichier par-agent
- **Décision** : `config/agent_identities.json` = source unique (ring + `write_paths`) ; `forge_workspace_guard.resolve_agent_ring` et `forge_mcp_security.get_agent_write_paths` en dérivent (json-first, code = fallback).
- **Pourquoi** : 3 maps désynchronisées (json / `AGENT_RINGS` / `AGENT_WRITE_PATHS`) → ajouter un agent demandait 3 éditions, source de clash silencieux.
- **Statut** : ADOPTÉ. **Réf** : commit `f873d29b`. `agent_identities.json` est gitignored (config runtime locale).

### 2026-06-22 — agy (Antigravity) : route d'écriture = governed_edit
- **Décision** : les clients **hook-less** (agy/codex) écrivent le code via `governed_edit` (AST+secret+tree_lock, sans check write_paths) ; native write reste sandbox-only.
- **Pourquoi** : pas de garde-fou local côté client hook-less → seule la route gouvernée hub est sûre. Migration gemini→Antigravity = modèle de permission par-outil (`~/.gemini/antigravity-cli/mcp/<tool>.json`).
- **Statut** : ADOPTÉ (déjà émané RULES_SHARED).

### 2026-06-22 — Provider LlamaEdge OpenAI-compat WASM
- **Décision** : `LlamaEdgeOpenAI` (`/v1` local WASM, cost_tier 0, fast-fail via `/v1/models`, port `:8088`). Backend Spin "Serverless AI" natif = **SKIP** (pool Nokido supérieur).
- **Pourquoi** : endpoint `/v1` souverain sandboxé ; pick #1 de la veille Spin/Fermyon.
- **Statut** : ADOPTÉ (code), serveur wasmedge à monter. **Réf** : commit `11c2d7e3`.

### 2026-06-22 — Registre de ports + veille comm-bricks
- **Décision** : `tools/forge_ports.py` (registre canonique + audit loggé + `ensure_bindable`) ; `tools/forge_comm_watch.py` (veille permanente des briques de comm CLI, daemon supervisor owner) ; checks greffés sur la sentinelle `forge_organ_pulse`.
- **Pourquoi** : clash de port (`:8080` = Docker) = wedge silencieux ; migration CLI = droits cassés sans bruit.
- **Statut** : ADOPTÉ. **Réf** : commit `11c2d7e3` + suivants.

### 2026-06-21 — Distribution hors-alpha = histoire git propre
- **Décision** : repo `laforge-dist` via `git archive` (export-ignore `.github/workflows`, histoire propre).
- **Pourquoi** : GitHub refuse `.github/workflows` sans scope ; éviter de publier secrets/impasses du dev.
- **Statut** : ADOPTÉ. **Conséquence** : le parcours dev reste dans `alpha` + ce fichier (cf en-tête).
