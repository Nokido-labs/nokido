# Architecture Decision Records

**ADR** = une décision structurée et OPPOSABLE (contexte, décision, conséquences), un fichier par décision, ici.
**`docs/DECISIONS.md`** = le journal narratif daté des décisions et abandons ; il cite l'ADR quand il y en a une.
Nouvelle ADR : copier `000-template.md` en `NNN-sujet-court.md` (numéro suivant), l'ajouter à la table.

| N° | Fichier | Sujet |
|---|---|---|
| 000 | [000-template.md](000-template.md) | gabarit |
| 001 | [001-deno-intent-suppression-deferred.md](001-deno-intent-suppression-deferred.md) | suppression de l'intent Deno différée |
| 002 | [002-netcfg-streamable-http.md](002-netcfg-streamable-http.md) | netcfg-agent MCP : SSE → Streamable HTTP |
| 003 | [003-secrets-wcm-vault.md](003-secrets-wcm-vault.md) | secrets au coffre WCM/DPAPI |
| 004 | [004-arene-deux-verdicts-separes.md](004-arene-deux-verdicts-separes.md) | arène : deux verdicts séparés |
| 005 | [005-identite-process-hub.md](005-identite-process-hub.md) | identité d'appartenance des process du hub |
| 006 | [006-gui-live-only-tranche-verticale.md](006-gui-live-only-tranche-verticale.md) | GUI live-only, tranche verticale |
| 007 | [007-adoption-par-la-mesure.md](007-adoption-par-la-mesure.md) | leviers et méthodes adoptés par la mesure |
| 008 | [008-jetons-coffre-seul-rfc.md](008-jetons-coffre-seul-rfc.md) | jetons au coffre seul, conformité RFC |
| 009 | [009-worktree-par-tache-et-provenance.md](009-worktree-par-tache-et-provenance.md) | un worktree par tâche et provenance |
| 010 | [010-noyau-orchestration-tasks-db.md](010-noyau-orchestration-tasks-db.md) | tasks.db autorité d'exécution |
| 011 | [011-garde-critique-a-l-integration.md](011-garde-critique-a-l-integration.md) | garde critique à l'intégration |
| 012 | [012-ring-du-registre-et-sujets-prives.md](012-ring-du-registre-et-sujets-prives.md) | ring du registre et sujets privés |
| 013 | [013-un-profil-par-slot-parallele.md](013-un-profil-par-slot-parallele.md) | un profil par slot parallèle |
| 014 | [014-intention-ou-sommeil.md](014-intention-ou-sommeil.md) | intention ou sommeil |
| 015 | [015-docker-acces-unique-par-broker.md](015-docker-acces-unique-par-broker.md) | Docker : accès unique par le broker |
| 016 | [016-conseiller-hub-et-goap.md](016-conseiller-hub-et-goap.md) | conseiller hub couplé au GOAP |
| 017 | [017-organe-recherche-web-unique.md](017-organe-recherche-web-unique.md) | recherche web : un organe |
| 018 | [018-veille-organe-proprietaire-digestion.md](018-veille-organe-proprietaire-digestion.md) | veille : l'organe possède le cycle |
| 019 | [019-ancrage-code-avant-promotion.md](019-ancrage-code-avant-promotion.md) | ancrage dans le code avant promotion |
| 020 | [020-moltbook-lecture-isolee-publication-gouvernee.md](020-moltbook-lecture-isolee-publication-gouvernee.md) | Moltbook : lecture isolée, publication gouvernée |
| 021 | [021-api-claude-plafond-et-oauth-distinct.md](021-api-claude-plafond-et-oauth-distinct.md) | API Claude : plafond, OAuth distinct |
| 022 | [022-contexte-servi-par-nokido.md](022-contexte-servi-par-nokido.md) | contexte servi par pointeurs |
| 023 | [023-banc-prive-pilote-de-mission.md](023-banc-prive-pilote-de-mission.md) | banc d'optimisation privé piloté par mission |
| 024 | [024-schema-roadmap-item.md](024-schema-roadmap-item.md) | schéma M2M roadmap_item |
| 025 | [025-doc-et-readme-gates-prepush.md](025-doc-et-readme-gates-prepush.md) | conformité doc avant publication |
| 026 | [026-ci-fiabiliser-mecanisme-avant-push.md](026-ci-fiabiliser-mecanisme-avant-push.md) | fiabiliser la CI avant push |
| 027 | [027-vectorisation-niveau-chaud-seulement.md](027-vectorisation-niveau-chaud-seulement.md) | vectorisation du niveau chaud |
| 028 | [028-observabilite-temoin-otlp-natif.md](028-observabilite-temoin-otlp-natif.md) | OpenObserve témoin, OTLP |
| 029 | [029-politiques-autonomie-et-partage.md](029-politiques-autonomie-et-partage.md) | politiques d'autonomie |

Le statut de chaque ADR est dans son en-tête (il fait foi, pas cette table).
