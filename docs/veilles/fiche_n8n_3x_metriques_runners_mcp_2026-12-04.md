# Fiche Pipeline B — n8n 3.x : métriques, task runners, serveur MCP (2026-12-04)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Veille adoptée `wj_57478256e5` (préfixes `watch:n8n_docs:` et `github:n8n-io/n8n/`). Instance locale : n8n 3.4.3.

## 1. PATTERNS

- **Métriques Prometheus à l'adhésion** : `N8N_METRICS` (défaut `false`) ouvre `/metrics`, préfixe `n8n_` ; familles optionnelles `N8N_METRICS_INCLUDE_*` (planificateur durable, label d'identifiant de workflow) ; histogramme `n8n_webhook_request_duration_seconds` depuis 2.28.
- **Insights** : tableau de bord et API (`insights:read`), compaction horaire puis journalière (`N8N_INSIGHTS_COMPACTION_*`).
- **Task runners** : serveur de santé optionnel (`N8N_RUNNERS_HEALTH_CHECK_SERVER_ENABLED`), identifiant de runner (`N8N_RUNNERS_ID`), délai de tâche ramené à 60 s en 3.0 (`N8N_RUNNERS_TASK_TIMEOUT`, posé à 300 dans notre Compose).
- **Serveur MCP d'instance** : module `cli/src/modules/mcp` (209 fichiers ingérés), la voie par laquelle Nod pilote n8n.

## 2. NOKIDO_EXISTING

- `tools/forge_llama_keeper.py:678` — `_compteur_metrics` lit déjà un `/metrics` Prometheus et rend `None` quand la page est illisible (abstention, jamais 0) : parseur à réutiliser, pas à recréer.
- `tools/forge_otel_export.py:547` — `_enregistrer_jauges_windows` exporte des jauges tierces vers OpenObserve à cardinalité bornée : point d'extension naturel pour des jauges n8n.
- `app/forge_curiosity_driver.py:62` — `echantillon_borne`, correctif du balayage RAG du 04/12 : la lecture disque de ce service est la métrique que l'essai Nod devait surveiller.
- Statut : n8n VIVANT (3.4.3, Compose dans `docker/n8n`), métriques DORMANTES (jamais activées) ; aucun organe Nokido ne lit n8n.

## 3. EVIDENCE

- [OBSERVED] `N8N_METRICS` vaut `false` par défaut, préfixe `n8n_` — source: github:n8n-io/n8n/packages/@n8n/config/src/configs/endpoints.config.ts (fragment da03be021416f593)
- [DECLARED] métriques du planificateur durable par `N8N_METRICS_INCLUDE_SCHEDULER_METRICS`, instances principales seulement — source: watch:n8n_docs:deploy/host-n8n/configure-n8n/durable-scheduler (fragment 227e34fb9b8b2330)
- [DECLARED] histogramme `n8n_webhook_request_duration_seconds` pour chaque appel de webhook — source: watch:n8n_docs:deploy/host-n8n/keep-n8n-running/visualize-metrics-with-grafana (fragment 1a047b504cef688e)
- [DECLARED] API Insights sous le scope `insights:read` — source: watch:n8n_docs:connect/n8n-api/instance-operations/insights (fragment 06a0559af6af2083)
- [OBSERVED] serveur de santé des runners désactivé par défaut — source: github:n8n-io/n8n/packages/@n8n/task-runner/src/config/base-runner-config.ts (fragment 8ca08f507ff74439)
- [OBSERVED] instance locale en 3.4.3 sans `N8N_METRICS`, runner interne déprécié — source: démarrage cmd-3fdf201ecd87 et Compose committé du 04/12
- [UNKNOWN] familles réellement exposées par notre instance — source: aucune mesure, `/metrics` jamais activé

## 4. GAPS

- Nokido ne lit aucune métrique n8n (exécutions, files, webhooks) : l'essai Nod `NOKIDO_VERIF_CURIOSITY` a codé ses cas en dur faute de source.
- Le hub n'expose pas de lecture disque par service (Mo/s) : la métrique visée par l'essai n'existe pas encore.
- Code d'Insights non ingéré : le chemin `packages/cli/src/modules/insights` était faux (0 fichier) ; seule la doc est en base.

## 5. MINIMAL_EXPERIMENT

1. Ajouter `N8N_METRICS=true` et `N8N_METRICS_INCLUDE_WORKFLOW_ID_LABEL=true` au Compose n8n ; redémarrage de n8n = geste owner au tray.
2. Lire `http://127.0.0.1:5678/metrics` une fois et compter les familles `n8n_` (mesure, pas déduction).
3. Étendre `forge_otel_export` d'une jauge observable par famille retenue, alimentée par le parseur de `forge_llama_keeper` ; page illisible = aucune émission (UNKNOWN), jamais 0.

## 6. NR

- Parseur sur fixture texte Prometheus (0 réseau) : famille présente → valeur ; page vide ou illisible → `None`.
- Jauge OO : n8n éteint → aucune observation émise (UNKNOWN ≠ 0).

## 7. DECISION

valeur: LACUNE_COMBLEE

Brancher `/metrics` de n8n sur le témoin OpenObserve en étendant `forge_otel_export` et le parseur existant ; ensuite le workflow de Nod lit la métrique réelle au lieu de cas codés en dur (choix owner du 04/12, option 1). Veille `wj_57478256e5`.
