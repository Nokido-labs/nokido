# Nod ↔ Nokido — inspection réelle et premier branchement (03/12/2026 soir)

Demande owner (option 1 renforcée) : avancer sur Nod ce soir sans toucher au corps ni fausser T1. Niveaux de preuve :
DOC (documentation), INSTALLÉ (présent dans la version locale), TESTÉ (mesuré), ILLISIBLE (pas pu lire ≠ absent).

## 1. Inventaire réel (lecture seule, OBSERVED)

| Élément | Constat | Preuve |
|---|---|---|
| Application | Nod 0.9.5 (commit 8f679e99), Electron 44.9.3, installation par utilisateur | `AppData/Local/Programs/nod/nod.exe`, `profiles/local/logs/startup.log` |
| Runtime | service de fond dans une distro WSL2 propre à Nod (`nod-e8853712c384`, disque `ext4.vhdx`) ; base, threads, mémoire, apps, puis écoute | `desktop-runtime/state.json`, `startup.log` |
| **Dernier démarrage** | **24/11 09:37** ; aucun depuis 9 jours | `startup.log` (dernière ligne) |
| Ports | aucun port Nod/n8n en écoute (62072, 4310, 5678) ; seuls :7777 (passerelle modèle) et :8766 (hub) | `netstat` ce soir |
| Modèle | passerelle `http://127.0.0.1:7777/v1`, NIM `nvidia/nemotron-3.5-super-vl-120b-a12b` | fiche du 24/11 |
| Outils | connecteur MCP `http://127.0.0.1:8766/mcp`, OAuth, client « Nod », ring 1 | fiche du 24/11, registre OAuth |
| Workflows n8n de Nod | dans la VM de Nod : **ILLISIBLES Nod éteint** | — |
| Serveur n8n distinct | aucun process ni port 5678 ; dossier `~/.n8n` : recherche expirée (ILLISIBLE) | `netstat`, Glob |
| Secrets | `settings.json` (clé de coffre) et `state.json` (mots de passe du runtime) : présents, **jamais recopiés** | — |

Le bac `run shell` du hub (`LaForgeSbxOffline`) ne voit ni le profil owner ni ses process : ces lectures ont été faites
par les outils natifs de la session owner.

**Conclusion** : il n'y a aujourd'hui ni persistance ni intégration vivante. Nod est éteint depuis le 24/11 et n'a
jamais tourné qu'en session interactive. Le « serveur n8n » est, jusqu'à preuve du contraire, le service de fond de Nod
lui-même. Ce point est à confirmer au premier lancement.

## 2. Capacités MCP

| Capacité | Nokido (hub :8766) | Nod (client) | Spécification MCP |
|---|---|---|---|
| Streamable HTTP | TESTÉ (Nod s'y est connecté le 24/11) | TESTÉ 24/11 | DOC |
| OAuth navigateur | TESTÉ 24/11 | TESTÉ 24/11 (jeton fixe refusé par Nod) | DOC |
| `tools/call`, `task claim/result` | TESTÉ (mission job_5289aadc du 24/11) | TESTÉ 24/11 | DOC |
| `resources/*` | **absent** (cartographie du 03/12) | ILLISIBLE | DOC |
| `resources/subscribe` + `notifications/resources/updated` | **absent** | ILLISIBLE | DOC, sur le flux GET SSE de la session |
| `listChanged` | déclaré `False` | ILLISIBLE | DOC |
| `subscriptions/listen` (statut de tâche poussé) | absent | ILLISIBLE | brouillon `ext-tasks` (RAG `github:modelcontextprotocol/ext-tasks`) |
| Flux d'état existants | SSE hormones, `swarm_bus` : INSTALLÉ, non exposés en MCP | — | — |
| Session durable, reconnexion | ILLISIBLE côté hub | ILLISIBLE (Nod éteint) | DOC (`Mcp-Session-Id`, reprise par `Last-Event-ID`) |

Les capacités client de Nod ne se lisent qu'à son `initialize`. Elles n'apparaissent dans aucun journal exploitable : la
connexion du 24/11 est trop ancienne, et l'endroit où la ligne d'`initialize` est écrite reste à trouver (cartographie §5).

## 3. Délégations aux autres surfaces : non lancées ce soir, et pourquoi

`ask` n'est pas neutre pour T1 : `baseline_nuit_snapshot.py:58` compte `token_usage` et `token_events`, et chaque appel
`ask` y écrit. La consigne exigeait de démontrer cette neutralité ; ce n'est pas le cas, donc rien n'a été lancé. La
recherche locale n'a rien rendu non plus :
- sidecar `:8098/search` : `results: []` pour 6 requêtes (job_6cc66fd275ee), service dégradé, ILLISIBLE ;
- outil `rag` du hub : aucun morceau `github:n8n-io/nod` sur le MCP.

**Juste après T1**, deux `ask` vers des surfaces gratuites, lancés en parallèle :
1. capacités MCP réelles de Nod/n8n : client, MCP Server Trigger, Streamable HTTP, ressources, abonnements,
   notifications, versions et limites ;
2. persistance d'un agent Nod : réveil par événement, exécution durable, reconnexion, événements perdus.

Exiger des références (URL, version, fichier source) et des exemples reproductibles.

## 4. De l'existant à la cible

```
AUJOURD'HUI
  Nod (éteint) --OAuth/streamable HTTP--> hub :8766 /mcp --> tools/call, task claim/result
  aucune perception : Nod ne voit le corps que s'il appelle un outil, quand l'owner l'ouvre.

CIBLE (sans nouveau registre)
  producteurs de besoins (soin, soif, demandes sous bail, intentions TTL)
        └─> projection interoceptive P1 (lecture seule, révision monotone, INCONNU si périmé)
              └─> ressource MCP nokido://interoception (hub :8766)
                    └─> notifications/resources/updated sur le flux GET SSE de la session de Nod
                          └─> Nod se réveille, RELIT la ressource à la révision courante, décide :
                              ignorer (motif) | proposer | demander une délégation (task + besoin_ref + fencing)
  Le registre des besoins reste la vérité ; la notification n'est qu'un réveil ; un polling ne prouve rien.
```

## 5. Blocages, par ordre de résolution

1. **Nod éteint depuis 9 jours** : condition de tout le reste. Il faut le lancer (geste owner, après T1) et le garder
   lancé : « lancement à la connexion » est à `false` dans ses réglages.
2. **Capacités client de Nod inconnues** : il faut journaliser l'`initialize` (prochaine opération ci-dessous).
3. **Aucune ressource ni abonnement côté hub** : la projection P1, puis sa ressource et sa notification.
4. **Garde d'observation seule absente** : Nod est en ring 1 et peut agir. Allowlist identité × outil/action avant
   toute connexion durable.
5. **Session durable et reconnexion** : à mesurer côté hub (identifiant de session, reprise).
6. **Workflows n8n de Nod non inventoriés** : lisibles une fois Nod lancé, par son interface ou le partage de la VM.

## 6. Première opération de code après T1

**Rendre lisibles les capacités négociées par chaque client MCP.** Sans elle, la « connexion de test contrôlée » de
demain ne prouve rien.

- Fichier : le gestionnaire `initialize` du hub (point repéré au §5 de la cartographie, à confirmer par `introspect`
  avant l'édition), écriture par `governed_edit`.
- Effet : à chaque `initialize`, une ligne structurée et durable : client OAuth, `clientInfo`, `protocolVersion`,
  capacités client (`roots`, `sampling`, `elicitation`, extensions), identifiant de session. Aucun secret ni jeton.
- Test d'acceptation (NR, d'abord rouge sur le vivant) : un `initialize` simulé portant des capacités connues produit
  une ligne lisible avec ces capacités et le client ; un `initialize` sans capacités donne `capacites: {}`, jamais
  « non supporté ».
- Puis la connexion de test : lancer Nod (geste owner au tray), lire sa ligne d'`initialize`, remplir la colonne Nod du
  §2 en TESTÉ.

**CORRECTION ~22 h 20 — mauvaise cible.** Le paragraphe ci-dessous visait `tools/forge_mcp_http.py`, serveur
SECONDAIRE (port par défaut 8765). Le `/mcp` de :8766, où Nod se connecte, est servi par `tools/nokido_hub.py`
(`mcp_post` / `mcp_get`). Ce vrai hub, lui :
- NÉGOCIE déjà la version (`forge_mcp_protocole.negocier_version`, l. 3720) ;
- journalise les NOMS des capacités client en `logger.info` (l. 3735), mais seulement au journal texte ;
- émet un `Mcp-Session-Id` et appelle `forge_mcp_elicitation.enregistrer_session` (l. 3766), qui ne garde que le
  client, la version et un booléen `elicitation` (ni principal, ni autres capacités) ;
- `observer_requete` (même module) écrit une ligne par signature de client, mais lit les capacités dans `_meta`
  seulement (forme 2026-07-28), pas dans `params.capabilities` d'un `initialize` classique ;
- `mcp_get` (l. 3958) est explicitement sans état : un ping toutes les 20 s, jamais de notification.

**Op. 1 v2 (préparée hors dépôt, banc `C:/tmp/drafts/nod/init/build_v2.py`)** : ÉTENDRE `forge_mcp_elicitation`, aucun
nouveau journal. Quatre niveaux jamais confondus :
- `CLIENT_DECLARED` : `capacites_client` dans le registre de session (noms et sous-options, jamais les valeurs) ;
- `SERVER_ADVERTISED` : `capacites_serveur`, depuis une source unique `_CAPACITES_SERVEUR_MCP` du hub, utilisée aussi
  dans la réponse `initialize` (on n'annonce que ce qui est implémenté) ;
- `NEGOTIATED` : `revision`, la version retenue par la négociation existante ;
- `OBSERVED` : `observer_requete` lit aussi `params.capabilities` et ajoute l'empreinte de la session
  (sha256, 12 caractères, jamais l'id brut) à sa signature, soit une ligne par couple (session, méthode).
Plus le principal authentifié dans la session. La négociation de version reste telle quelle : problème distinct, non
fusionné. Preuve : voir §8.

~~Préparé ce soir hors dépôt (rien d'appliqué)~~ (CADUC, mauvaise cible) — point d'édition localisé : `tools/forge_mcp_http.py`,
`_route_jsonrpc`, branche `initialize` (l. 428). Elle répond toujours `protocolVersion` `2025-03-26`, avec la capacité
`tools` seule, sans rien retenir de ce que le client déclare. Correctif : `_journaliser_initialize`, une ligne JSONL par
handshake dans `logs/mcp_initialize.jsonl` (principal, `clientInfo`, version demandée, NOMS des capacités, jamais leurs
valeurs) ; un journal illisible ne casse pas le handshake. Banc : `C:/tmp/drafts/nod/init/` (`mcp_initialize.diff`,
`nr_mcp_initialize_journalise.py`). Preuve job_ac8967a79277 : vivant 2 rouges / 1 vert (garde), copie 3/3, vivant
intouché. Constat annexe à trancher : la version de protocole n'est pas négociée sur ce chemin alors que
`app/forge_mcp_protocole.negocier_version` existe.

Consignes des deux délégations prêtes : `C:/tmp/drafts/nod/delegations_apres_T1.md`.

## 7. Recherches externes du soir (aucune écriture dans les compteurs de T1)

Voie : recherche web de la session Claude, qui n'écrit rien dans `token_usage`/`token_events`, et RAG du hub (spécification MCP
ingérée). `ask` écrit `token_usage` : les surfaces gratuites prennent le relais juste après T1 (consignes D1/D2).

| Question | Constat | Niveau | Source |
|---|---|---|---|
| Notification MCP actuelle | en 2026-07-28, le flux GET autonome et `resources/subscribe` sont remplacés par `subscriptions/listen` (un flux long, le client nomme les types voulus) | DOC | RAG `mcp_docs:…/2026-07-28/basic/patterns/index.md`, SDK Python `whats-new.md` |
| Versions antérieures | notifications sur le flux GET SSE d'une session Streamable HTTP | DOC | spécification Streamable HTTP |
| n8n MCP Server Trigger | SSE et Streamable HTTP ; plusieurs réplicas cassent les connexions | DOC | docs.n8n.io (mcptrigger) |
| n8n MCP Client | Streamable HTTP ajouté par PR (mai 2025) ; un fil communautaire dit SSE seul | CONTRADICTOIRE → ILLISIBLE | PR n8n-io/n8n #15454, forum n8n |
| Ressources/abonnements côté Nod ou n8n | aucune source | ILLISIBLE | — |
| Persistance d'un n8n de bureau | planifications et webhooks manqués si l'instance dort ; hôte toujours actif recommandé | DOC (guides tiers) | crontap.com, cronhooks.io |

**Trace OBSERVÉE de Nod (job_13323fde4045, lecture seule)** : `sandbox/logs/mcp_clients.jsonl` (4 695 lignes) porte
5 lignes du principal OAuth de Nod (24/11) : en-tête `MCP-Protocol-Version: 2025-11-25`, session présente,
méthodes `tools/list`, `tools/call`, `notifications/cancelled`. Mais `client` est `null` et `capacites` est `[]` : le
trou que l'op. 1 v2 ferme (capacités lues dans `_meta` seulement). `sandbox/mcp_sessions_capacites.json` ne contient
plus Nod (TTL 7 jours). Aucune ligne `[mcp/initialize] client=nod` dans les journaux texte récents.

## 8. Preuve de l'op. 1 v2 (job_758b4baede27)

Diff `C:/tmp/drafts/nod/init/mcp_initialize_v2.diff` (5 566 caractères, 35 ajouts, `app/forge_mcp_elicitation.py` +
`tools/nokido_hub.py`). NR `nr_mcp_niveaux_capacites.py` (5 tests) : **vivant 5 rouges, copie 5/5**, fichiers vivants
intouchés. Limite : le test côté hub lit le source (centralisation de `_CAPACITES_SERVEUR_MCP`, arguments passés) ; le
handshake complet du hub n'est pas exécuté dans le banc.

## 9. Raccord interoceptif — préparé sur les organes réels

**Chaîne existante** : `app/forge_health_diagnostic.py` produit `sandbox/health_diagnostic.json` (49 854 octets, âge
1 010 s à la mesure) → `tools/forge_epistemic_daemon._interoceptive_split` (l. 291 ; appelants l. 984 et 1636) sépare
SOIN et SOIF, compteurs dans `sandbox/self_care_state.json`. Le plan (`docs/INTEROCEPTION_ENDPOINTS_PLAN.md`, « Ordre
de travail ») fixe **P0** corrélation identité/span, **P1** vue interoceptive en lecture seule, états triés et scopes
RBAC ; son incrément 3 dit d'étendre l'interface en lecture existante.

**Trois défauts à corriger AVANT toute exposition** (constitution) :
1. source absente ou illisible ⇒ `{soif: [], soin: []}` : `UNKNOWN` lu comme « aucun besoin » ;
2. âge de `health_diagnostic.json` jamais vérifié : un diagnostic périmé est servi comme actuel ;
3. `ecrire=False` calcule tout de même `n + 1` : la lecture à blanc annonce un cycle de plus qu'il n'y en a.

**Transport** : SDK `mcp` 1.30.0 installé. Il offre `FastMCP.resource`, `Server.subscribe_resource` et
`ServerSession.send_resource_updated`, mais pas `subscriptions/listen` (2026-07-28, `MCPServer` absent). Les deux
serveurs sont aujourd'hui SANS ÉTAT : le hub :8766 (`mcp_get` = ping) et le serveur pair :8793
(`tools/forge_pair_mcp.py`, FastMCP, `stateless_http=True`, `json_response=True`, en écoute). Aucune notification n'est
donc possible tant qu'une session n'est pas tenue.

**Forme de la projection P1** (lecture seule, zéro écriture) : `{revision, produite_a, sources: [{producteur, age_s,
etat: FRAIS|PERIME|ILLISIBLE}], soin, soif}`. `revision` = empreinte des entrées triées ; une source périmée ou
illisible rend ses besoins `INCONNU`, jamais une liste vide.

**Première opération de code P1** (après T1 et l'op. 1) : `projection_interoceptive()` dans
`tools/forge_epistemic_daemon.py`, qui étend `_interoceptive_split` sans le dupliquer. NR :
- deux lectures sans changement ⇒ même révision ;
- source modifiée ⇒ nouvelle révision ;
- source absente ⇒ `INCONNU` ;
- source plus vieille que le seuil ⇒ `PERIME` ;
- aucun fichier écrit.

**Inspection du workflow Nod (livrable 2) : impossible ce soir sans toucher T1.** Les workflows sont dans la VM de Nod,
qui ne se lit qu'avec Nod lancé ; or Nod lancé se reconnecte au hub (connecteur MCP configuré) et entre dans la mesure.
C'est le premier geste après T1.

Interdits respectés ce soir : registre, middleware et hub intouchés ; Nod non reconnecté ; aucun `watch_job`, aucune
mission, aucun appel LLM ; Docker non réveillé ; rien poussé.
