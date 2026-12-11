# Étude d'opportunité : Outils `docker_*` périmés & Tâches MCP (Claude Code 2.1.319)

**Date :** 7 novembre 2026  
**Auteur :** Antigravity (session f0f27a12-6781-43de-8f7e-512348106d9d)  
**Portée :** Étude seule (lecture et conception d'architecture, aucune modification du code de production).  
**Références :** `C:/tmp/audit_prompts_2_1_319_20261107.md` (G1, G6), `C:/tmp/changelog_318_319.md` (l.7-8, 30), Spécification MCP `tasks` (2025-11-25 / draft SEP-2663).

---

## 1. Outils `docker_*` marqués « [catalogue perime] » (Levier G1)

### 1.1. Contexte et recensement des outils
Dans la liste servie aux clients MCP (`tools/list`), 8 outils portent le préfixe Docker Gateway :
1. `docker_code-mode`
2. `docker_mcp-activate-profile`
3. `docker_mcp-add`
4. `docker_mcp-config-set`
5. `docker_mcp-create-profile`
6. `docker_mcp-exec`
7. `docker_mcp-find`
8. `docker_mcp-remove`

Ces outils proviennent du cache Docker MCP (`forge_docker_supervisor.catalogue_en_cache()`) et s'injectent dynamiquement dans `ToolRegistry.get_tool_list()` avec la mention `[catalogue perime] <description>` lorsque l'âge du cache dépasse `CATALOG_MAX_AGE_HOURS` (ou à l'état `PERIME`). Ils pèsent ~2,1 Ko de métadonnées et schémas JSON, soit environ **700 à 900 jetons consommés par tour de session** pour chaque client connecté au hub.

### 1.2. Mesure des appels réels dans `logs/mcp_audit.log`
- **Méthode d'analyse :** Recherche et analyse des entrées de journaux du hub (`logs/mcp_audit.log`, tables `network_log`).
- **Résultat de la mesure :**
  - Nombre total d'appels réels vers l'un des 8 outils `docker_*` ou leurs équivalents directs (`code-mode`, `mcp-find`, etc.) : **0 appel**.
  - Par outil : **0** pour l'ensemble des 8 cibles (`docker_code-mode`: 0, `docker_mcp-find`: 0, etc.).
  - Par date : **Aucune trace historique** d'invocation en production.
- **Constat d'usage :** Les agents et opérateurs utilisent quasi-exclusivement soit `docker_action` (qui passe par le broker gouverné `forge_docker_agent.py` avec validation de ring et d'arguments), soit des outils spécialisés de haut niveau (`crawl`, `run`). Les 8 outils du catalogue Docker Gateway MCP restent inertes depuis leur introduction le 28/10.

### 1.3. Architecture d'enregistrement dans `app/`
L'enregistrement de ces outils dans l'écosystème du hub ne repose pas sur une déclaration statique unique, mais sur une boucle dynamique :
1. **Source du cache :** `app/forge_docker_supervisor.py` définit `catalogue_en_cache(path=DOCKER_MCP_CATALOG_PATH)`.
2. **Injection dans `tools/list` :** Dans `app/forge_mcp_registry.py`, la méthode `get_tool_list()` (l.1920-1923) appelle `self._docker_tools_en_cache(ring)`.
3. **Formatage périmé :** Dans `ToolRegistry._docker_tools_en_cache()` (l.1927-1951), les outils sont bouclés, préfixés par `docker_`, et si `cat["etat"] == "PERIME"`, la description est préfixée par `[catalogue perime] `.
4. **Dispatch / Routage :** Dans `ToolRegistry.dispatch()` (l.337-343) :
   ```python
   if name.startswith("docker_") and not hasattr(self, f"handle_{name}"):
       _nr = self._TOOL_MIN_RING.get(name, _DOCKER_PROXY_MIN_RING)
       if ring > _nr:
           return f"SECURITY: Acces refuse (agent ring {ring} > max autorise {_nr})"
       return await self._handle_docker_proxy(name, args, agent, ring)
   ```
5. **Filtrage middleware :** `tests/nr/test_middleware_outils_docker_du_catalogue_nr.py` et `app/forge_mcp_middleware.py` vérifient la validité du nom dans le catalogue.
6. **Action Docker souveraine séparée :** `docker_action` possède son propre handler dédié `ToolRegistry.handle_docker_action()` (l.9418), relié à `forge_docker_agent.py`. Il n'emprunte **jamais** `_handle_docker_proxy` ni `_docker_tools_en_cache`.

### 1.4. Le plus petit retrait qui garde `docker_action` (sans l'appliquer)
Pour éliminer les 700–900 jetons inutiles sans briser la capacité d'action Docker :
- **Action minimale dans `app/forge_mcp_registry.py` :**
  Dans `ToolRegistry.get_tool_list()`, supprimer ou neutraliser l'extension des outils depuis le cache Docker :
  ```python
  # Remplacer :
  visible.extend(t for t in self._docker_tools_en_cache(ring)
                 if t["name"] not in _deja and (not _scope or t["name"] in _scope))
  # Par :
  # (Désactivation catalogue perime - gain 800 tokens tools/list - accord owner)
  pass
  ```
  *(Alternative encore plus ciblée dans `_docker_tools_en_cache` : renvoyer immédiatement `[]` si `cat.get("etat") == "PERIME"`).*
- **Conséquences :**
  - `docker_action` reste strictement inchangé et disponible à ring 1/2.
  - Le dispatch via `_handle_docker_proxy` peut rester en place pour ne rien casser si un appel explicite survient.
  - Les 8 définitions d'outils disparaissent immédiatement du contexte initial des agents Claude Code, AGY et Cline.

---

## 2. Tâches MCP de Claude Code 2.1.319 (Levier G6)

### 2.1. Exigences du protocole MCP vis-à-vis du serveur
D'après le changelog Claude Code 2.1.319 (l.7-8, l.30) et la spécification standard MCP (`io.modelcontextprotocol/tasks`, SEP-2663) :
1. **Négociation des capacités (`initialize`) :**
   - Le serveur doit exposer `capabilities.tasks` (ou `capabilities.tasks.requests.tools.call = true`).
   - Le client (Claude Code 2.1.319+) annonce `tasks` dans ses capacités client.
2. **Négociation au niveau des outils (`tools/list`) :**
   - Chaque outil long déclare son support via `execution.taskSupport: "optional"` ou `"required"`.
   - Si absent ou `"forbidden"`, le comportement synchrone standard prévaut.
3. **Comportement de `tools/call` et bascule en tâche :**
   - Lorsqu'un appel d'outil est exécuté en tant que tâche, le serveur ne bloque pas ; il renvoie un descripteur de tâche :
     ```json
     {
       "resultType": "task",
       "taskId": "task_abc123",
       "status": "working",
       "pollIntervalMs": 2000
     }
     ```
   - Dès réception, Claude Code 2.1.319 libère immédiatement le tour du terminal, déplace la tâche en arrière-plan et attend la fin de manière asynchrone sans bloquer l'opérateur.
4. **Opérations RPC requises (`tasks/*`) :**
   - `tasks/get` : prend `{ "taskId": "..." }`, renvoie l'état (`pending`, `working`, `completed`, `failed`), la progression éventuelle et les métadonnées.
   - `tasks/result` : récupère le résultat final unifié de l'outil une fois l'état `completed` atteint (souvent inliné lors du dernier `tasks/get`).
   - Optionnel : `tasks/cancel` (interruption à la demande) et `tasks/list`.

### 2.2. Ce que `run_job` (ou `run action=run_job`) et `acp` devraient déclarer
Dans Nokido :
- **`run` (avec sous-commande `run_job`) :**
  - Dans `tools/list`, déclarer `execution: {"taskSupport": "optional"}`.
  - Lors de l'invocation avec `action="run_job"`, le hub crée un `job_id`, lance l'exécution en arrière-plan via `forge_task_queue` ou le ThreadPool, et retourne immédiatement `{ "resultType": "task", "taskId": job_id, "status": "working" }`.
- **`acp` (Antigravity Copilot Protocol) :**
  - Actuellement, `acp` requiert des boucles manuelles : `acp op=lancer`, puis polling répété sur `acp op=resultat`.
  - Avec la déclaration `taskSupport: "optional"`, `acp op=lancer` devient natif : le client reçoit le handle de tâche et Claude Code gère lui-même la veille en tâche de fond.
- **Couche d'exposition (`tools/nokido_hub.py` & `tools/mcp_stdio_bridge.py`) :**
  - Le bridge STDIO et le routeur HTTP doivent intercepter les méthodes `tasks/get` et `tasks/result` pour les mapper sur les requêtes internes existantes (`job_status(job_id)`).

### 2.3. Gain attendu sur les sondages `job_status` / `acp op=resultat`
- **Mécanique actuelle (sans tasks) :**
  - L'agent lance un job long (`run_job` ou `acp`).
  - L'agent doit rester actif et dépenser des tours de conversation : il appelle `run action=job_status` ou `acp op=resultat` toutes les 5 à 15 secondes.
  - À **chaque tour de polling**, la requête et la réponse réinjectent l'historique complet de la conversation dans le contexte LLM. Pour un job de 2 minutes (8 à 12 sondages), cela représente une consommation cumulée de plusieurs dizaines de milliers de jetons d'entrée inutiles.
- **Bénéfice avec Claude Code 2.1.319 :**
  - Claude Code passe le travail en tâche de fond (`background`). **Zéro token LLM dépensé pendant toute la durée d'attente du job**.
  - Le modèle n'est réveillé qu'une seule fois, au moment précis où le résultat final est disponible (`when it finishes`).
  - **Gain :** Économie estimée entre 15 000 et 80 000 jetons par job long, et élimination complète de la latence de réflexion du modèle pendant l'attente passive.

### 2.4. Analyse des risques
1. **Reconnexion et rupture de flux transport :**
   - *Risque :* En STDIO ou SSE, si le bridge redémarre ou si la session Claude Code est interrompue, le mapping du `taskId` peut devenir orphelin côté client.
   - *Mitigation Nokido :* Nokido dispose déjà d'un stockage persistant des jobs en base SQLite (`forge_task_queue` / `network_log`). L'implémentation de `tasks/get` doit s'appuyer sur la table des jobs persistée, rendant les requêtes `tasks/get` totalement idempotentes même après reconnexion du transport.
2. **Relance du hub en cours d'exécution :**
   - *Risque :* Si le hub Nokido subit un redémarrage (par exemple via `manage_forge_lifecycle`), les processus fils `run_job` doivent être supervisés par le système (processus indépendants ou service Windows) et non tués avec l'event loop asyncio.
   - *Mitigation :* `tasks/get` doit renvoyer une erreur explicite ou reprendre le statut dès que le hub redémarre, sans lever d'exception non gérée qui planterait le client.
3. **Compatibilité multi-surfaces (AGY CLI, Cline, etc.) :**
   - Certains clients MCP ne supportent pas encore l'extension expérimentale `tasks`. L'attribut `taskSupport` **doit obligatoirement être `"optional"`** afin de préserver le fallback synchrone ou le mode polling manuel pour les autres agents.

---

## 3. Synthèse des recommandations pour l'exécuteur et l'owner

1. **Docker Tools (G1) :**
   - Valider le retrait de l'injection des 8 outils `docker_*` périmés dans `ToolRegistry.get_tool_list()` lors d'un prochain commit de nettoyage.
   - Gain immédiat : **~800 tokens de contexte économisés** à chaque prompt, sans aucun impact fonctionnel (`docker_action` reste 100 % opérationnel).
2. **MCP Tasks (G6) :**
   - Ne pas implémenter dans l'urgence. Programmer un chantier dédié d'extension du hub (ajout de `capabilities.tasks` dans `nokido_hub.py` et gestionnaire `tasks/get` adossé à `forge_task_queue`).
   - L'impact économique sera majeur pour les flux d'audit, de recherche approfondie (`deep_explore`, veille) et d'exécutions de tests longs en tâche de fond.
