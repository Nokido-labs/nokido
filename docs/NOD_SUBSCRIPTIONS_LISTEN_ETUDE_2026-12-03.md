# Étude d'évolution — `subscriptions/listen` (MCP 2026-07-28) natif sur le hub :8766 (03/12/2026)

Décision owner : cible MCP 2026-07-28, `subscriptions/listen` natif sur le hub, aucun mécanisme transitoire. Le
registre des besoins reste la vérité ; une notification dit « telle ressource a changé », jamais une file durable ;
Nod relit l'état versionné. Rien n'est appliqué ; nuit de référence intouchée.

## 1. Capacités vérifiées

| Élément | Constat | Preuve |
|---|---|---|
| Spécification | 2026-07-28 : `subscriptions/listen` remplace le flux GET autonome et `resources/subscribe` ; le client nomme les types voulus et les URI dans le filtre | RAG `mcp_docs:…/2026-07-28/basic/patterns/` ; doc SDK TS « support-2026-07-28 » |
| **Nod 0.9.5** | dépend de `@modelcontextprotocol/sdk` **`^1.32.1`** (ligne v1) ; client construit dans `src/providers/discovered/remote.ts` pour des **outils seulement** (`DiscoveredTool`) | `github n8n-io/nod@c3771194` : `package.json`, `remote.ts` |
| SDK TS v1 | « implémente la spec jusqu'à 2025-11-25 ; 2026-07-28 non prévu en v1 » (correctifs ≥ 6 mois) | README npm `@modelcontextprotocol/sdk` 1.32.x, blog MCP « sdk-betas-2026-07-28 » |
| Nod observé | 24/11 : en-tête `2025-11-25`, session, `tools/list`, `tools/call` | `sandbox/logs/mcp_clients.jsonl` (job_13323fde4045) |
| Ressources dans Nod | aucune occurrence de `subscribeResource`, `listResources`, `readResource`, `subscriptions/listen` | recherche de code GitHub = 0 (signal, pas preuve exhaustive) |
| SDK TS v2 | paquets `@modelcontextprotocol/client` / `server` ; `Client.listen(filter)` attend l'accusé ; URI via `resourceSubscriptions` ; **pas de ré-écoute automatique** ; 2.2.0 du 28/09 | ts.sdk.modelcontextprotocol.io (v2), releases typescript-sdk |
| SDK Python v2 | v2.0.0 stable (v2.0.1) ; `MCPServer` sert `subscriptions/listen` par défaut (`subscriptions=False`, #3626) ; ruptures : `FastMCP`→`MCPServer`, `mcp.types`→`mcp_types`, snake_case, `McpError`→`MCPError`, plus de lecture `MCP_*`/.env, corps > 4 Mio refusés | py.sdk.modelcontextprotocol.io/migration, releases python-sdk |
| **Hub :8766** | JSON-RPC écrit à la main (`tools/nokido_hub.py` + `app/forge_mcp_protocole.py`), **sans le SDK** ; `VERSIONS_SUPPORTEES` inclut déjà `2026-07-28` ; `server/discover` (l. 3796) ; `valider_requete` contrôle `MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name` (`resources/read`→`uri` déjà prévu) ; **absents** : `subscriptions/listen`, `resources/list`, `resources/read` ; capacités annoncées = `tools` seul | job_3b13a438f540 |
| Dépôt Nokido | `mcp==1.30.0` épinglé (GHSA-84m7-p3x7-pcfv) ; 12 modules importent l'API v1 (`forge_pair_mcp`, `forge_github_bridge_mcp`, `forge_bridge_oauth`, `forge_mcp_federation`, `mcp_bridge`, `nokido_mcp_server`, `netcfg_silo_bridge`, `mcp_server_tools`…) | job_3b13a438f540 |

**Verdict de compatibilité.** Le hub peut implémenter la cible seul, sans SDK. **Nod 0.9.5 ne peut pas la consommer** :
son SDK v1 s'arrête à 2025-11-25 et il n'utilise MCP que pour des outils. Le blocage est en amont (`n8n-io/nod`) :
passage à `@modelcontextprotocol/client` v2, et un gestionnaire qui réveille l'agent sur `notifications/resources/updated`.

## 2. Versions retenues

- Protocole : **2026-07-28** pour l'abonnement ; les clients 2025 gardent `tools` et pourront lire `resources/read`,
  sans qu'on leur annonce ni leur serve `resources/subscribe` (aucun mécanisme transitoire).
- Hub : **aucune dépendance nouvelle** ; implémentation dans le JSON-RPC existant, négociation de
  `forge_mcp_protocole` réutilisée.
- Organisme : **`mcp==1.30.0` inchangé**. La migration des 12 modules vers le SDK Python v2 est un chantier distinct,
  hors chemin critique.
- Tests d'intégration : **SDK Python `mcp` 2.0.1** et **`@modelcontextprotocol/client` 2.2.0** dans des environnements
  de test ISOLÉS (venv et dossier node dédiés), jamais dans l'environnement du corps.

## 3. Fonctionnement du flux (hub)

Les noms exacts des messages (accusé, champs du filtre, codes d'erreur) seront relus dans la spec ingérée
(`…/2026-07-28/basic/patterns/subscriptions`, `schema`) avant le diff. Aucun nom n'est inventé ici.

1. **Abonnement** : POST `subscriptions/listen`, `MCP-Protocol-Version: 2026-07-28`, en-têtes contrôlés par
   `valider_requete` (y ajouter la méthode). Le filtre porte des types de notifications et des URI.
2. **Autorisation, avant l'ouverture du flux** :
   - principal OAuth résolu comme pour `tools/call` ;
   - autorisation **par URI** (ex. `nokido://interoception/projection` pour l'identité Nod), refus par défaut ;
   - une URI refusée est retirée du filtre et nommée dans l'accusé, jamais servie en silence ;
   - même règle pour `resources/read` ;
   - plafond de flux par principal.
3. **Accusé** : liste ce qui est HONORÉ (sous-ensemble du demandé). Rien d'honoré ⇒ fin du flux juste après l'accusé
   (comportement du SDK TS 2.2.0).
4. **Notification** : quand la RÉVISION de la projection change, `notifications/resources/updated {uri}` sur chaque
   flux abonné à cette URI. Le changement est détecté au tick du cœur (`forge_heartbeat.Cadence`), jamais par un
   minuteur propre. Coalescence : une notification par révision ; intervalle minimal anti-Zeno.
5. **Relecture** : Nod appelle `resources/read` et obtient la projection, sa `revision`, ses sources (âge, état
   FRAIS / PÉRIMÉ / ILLISIBLE). La notification ne porte aucun état métier.
6. **Perte du flux** (réseau, redémarrage du hub, plafond) : rien n'est rejoué. Le hub ne garde aucune file ; ses flux
   vivent en mémoire et disparaissent au redémarrage.
7. **Reconnexion et ré-abonnement** : le client relance `subscriptions/listen` (le SDK TS v2 ne le fait pas seul : à la
   charge de Nod), puis **relit immédiatement** la ressource et compare la révision. Un changement manqué pendant la
   coupure est rattrapé par cette relecture.

## 3 bis. Exigences établies par l'intégration côté Nod (04/12, fork n8n-io/nod, branche feat/mcp-2026-resource-listen)

Test d'intégration réel : transport de Nod (client `@modelcontextprotocol/client` 2.2.0) contre le serveur de
référence `@modelcontextprotocol/server` 2.2.0 (`createMcpHandler`), 6/6 verts (commit fork `891053d6`).
Niveau de preuve : TEST contre un serveur de référence, pas contre le hub Nokido.

1. Le client v2 négocie en mode `legacy` par défaut : `listen` lève `MethodNotSupportedByProtocolVersion`.
   Nod passe en `versionNegotiation: { mode: 'auto' }`, qui sonde par **`server/discover`** et ne retombe sur
   `initialize` qu'en cas de réponse « legacy ». Le hub doit donc répondre à `server/discover` en annonçant
   2026-07-28 (`resultat_discover`, déjà présent) ; sur HTTP, un serveur muet sur `server/discover` fait
   échouer la connexion au lieu du repli.
2. Un serveur n'**honore** `resourceSubscriptions` que s'il annonce `resources: { subscribe: true }` : sans cette
   capacité, l'accusé rend 0 URI honorée. Le hub annonce donc `resources: { subscribe: true, listChanged: true }`
   dans `server/discover` et `initialize` (ère 2026 seulement).
3. Le flux `listen` est servi en SSE (le serveur de référence le fait quel que soit son mode de réponse).
4. Côté Nod, la notification passe par `triage.triageEvent` puis `proactivity.signal` : l'observateur relit
   (`resources/read`, version = empreinte du contenu) et décide ; aucune file, aucun ordre.

Revue du pair ChatGPT (04/12, sur le rapport `apr_f5c8089bbfd4b205`), retenue :

5. `listChanged: true` est une capacité DISTINCTE de `subscribe` : le hub ne l'annonce que s'il émet réellement
   `notifications/resources/list_changed` quand son catalogue change. Sinon `subscribe: true` seul.
6. Réponses 2026 de `resources/list` et `resources/read` : porter `resultType: "complete"`, `ttlMs` et
   `cacheScope`. Pour la projection interoceptive : `cacheScope: "private"` (jamais partagée entre contextes
   d'autorisation), `ttlMs: 0` (immédiatement périmée) ou court, calibré. Exemple conforme dans les tests du SDK
   Python (`AnyReadResourceResult` : `resultType complete, ttlMs 0, cacheScope private`) ; caractère OBLIGATOIRE
   à confirmer dans `specification/2026-07-28/server/utilities/caching.mdx` (le client TS traite un `ttlMs` absent
   comme « immédiatement périmé »).
7. La projection porte une RÉVISION MONOTONE explicite dans son JSON (P1) : une empreinte ne compte pas les
   changements (A → B → A pendant une coupure). L'empreinte complète la révision, ne la remplace pas. Les
   événements discrets restent dans leur source historique, jamais dans la projection d'état.
8. Côté Nod, toute relecture interroge le serveur (`cacheMode: 'bypass'`), jamais le cache du SDK.

## 4. Fichiers concernés

| Fichier | Changement |
|---|---|
| `app/forge_mcp_protocole.py` | capacités annoncées selon la version négociée (2026 : `resources` + abonnement par `subscriptions/listen` ; 2025 : `tools` [+ `resources` en lecture]) ; validation du filtre ; `subscriptions/listen` dans `valider_requete` |
| `tools/nokido_hub.py` | méthodes `resources/list`, `resources/read`, `subscriptions/listen` (réponse en flux, comme `mcp_get`) ; `_CAPACITES_SERVEUR_MCP` de l'op. 1 devient une fonction de la version négociée |
| `app/forge_mcp_elicitation.py` | registre de session (op. 1) : flux d'écoute ouverts par session, nettoyés à la déconnexion |
| `tools/forge_epistemic_daemon.py` | `projection_interoceptive()` (P1) : révision monotone, INCONNU si source absente ou périmée, zéro écriture |
| autorisation | allowlist identité × URI : étendre l'existant (`app/forge_oauth_clients.py`, ring, `forge_authz_shadow`), pas de registre parallèle ; c'est aussi la garde « observation seule » (5A) |
| tests | NR unitaires dans `tests/nr/` ; intégration dans un dossier isolé (SDK v2 Python et TS) |

## 5. Plan de migration (portes)

1. **Après T1** : op. 1 (journal des capacités) appliquée ; Nod lancé ; sa ligne d'`initialize` lue (confirme
   2025-11-25 et ses capacités).
2. P1 projection en lecture seule + `resources/read` / `resources/list` + autorisation par URI (servables aux clients
   2025 et 2026).
3. `subscriptions/listen` + notification à révision + accusé + nettoyage, prouvé avec les clients de test v2.
4. **Nod** : contribution amont `n8n-io/nod` (client v2 + réveil sur notification) ou attente d'une version qui le
   fait ; d'ici là, Nod reste un client d'outils. Décision owner.
5. Test d'intégration avec le vrai Nod dès qu'une version cliente v2 existe.

## 6. Tests d'acceptation

**NR (hub, sans réseau)** :
- `subscriptions/listen` sans jeton ⇒ 401, aucun flux ouvert ;
- URI non autorisée ⇒ absente de l'accusé et nommée, jamais notifiée ;
- aucune URI honorée ⇒ flux fermé après l'accusé ;
- changement de révision ⇒ exactement une notification par flux abonné ; sans changement ⇒ aucune ;
- source illisible ⇒ la révision change (état INCONNU) ⇒ notification, puis lecture avec `ILLISIBLE` ;
- déconnexion ⇒ flux retiré du registre ; plafond par principal respecté ;
- client 2025 ⇒ `subscriptions/listen` non annoncé ; `resources/subscribe` ⇒ méthode inconnue (-32601) ;
- les en-têtes 2026 (`Mcp-Method`, `Mcp-Name` = URI) sont contrôlés comme pour `tools/call`.

**Intégration (environnements isolés, hub de test sur un port dédié)** :
- client Python v2 puis client TS v2 : `listen` ⇒ accusé ⇒ modification de la source ⇒ notification ⇒ `read` ⇒
  révision nouvelle ;
- coupure du flux ⇒ ré-écoute ⇒ relecture ⇒ révision courante ;
- redémarrage du hub de test ⇒ même chose.

**Vrai Nod** : même scénario, dès qu'une version de Nod embarque le client v2. D'ici là, le test « Nod lit
`resources/read` » n'est pas possible non plus (aucun appel de ressource dans son code).
