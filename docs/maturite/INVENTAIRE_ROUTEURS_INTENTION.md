---
contract: inventaire_routeurs_intention
version: 1.0
---

# Inventaire des routeurs d'intention (Nokido)

Recensement en lecture seule des routeurs et classifieurs d'intention du corps Nokido : entrées, vocabulaires d'intentions, sorties, traces émises, appelants et statut de vie. Le contrat d'interface associé (entrées, sorties, pré-conditions, post-conditions, métriques) est défini dans [IntentRouterContract.md](IntentRouterContract.md).

> **Hors-champ notable** : `tools/forge_audit_intention_effet.py:244` (`main`) n'est pas un routeur d'intention de flux mais un outil d'audit comparant les contrats/intentions déclarés des services aux effets mesurés sur les processus. `config/m2m_intents.json` (v1.4.1, validé par `app/forge_m2m_protocol.py`) est le dictionnaire SSoT des intents M2M, pas un routeur.

| nom | fichier:ligne | ENTREE | vocabulaire d'intentions | SORTIE (organe / agent) | trace émise | appelé par | vivant ? |
|---|---|---|---|---|---|---|---|
| `IntentRouter` (`route`, `route_with_confidence`) | `app/forge_agents.py:954` (`L985`, `L1005`) | Texte utilisateur (`text: str`) | `AgentRole` (21 rôles DevOps dans `PRIORITY`, défaut `RAG_KNOWLEDGE`) via `ROLE_KEYWORDS` | `List[AgentRole]` (ou `(AgentRole, float, List[AgentRole])`) | `logger.debug` (`app/forge_agents.py:1010`) ; aucune table persistante observée | `app/Nokido.py:102`, `app/agents/__init__.py:18`, `RoleOrchestrator.assign_from_intent` | INCONNU |
| `PromptClassifier` (`heuristic`, `classify`) | `app/forge_agents.py:2413` (`L2528`, `L2565`) | Prompt texte (`text: str`) | `PromptCategory` (8 catégories : `terminal`, `web`, `infra`, `code`, `security`, `network`, `log`, `chat`) | `(PromptCategory, float)` vers `SmartRouter` | `logger.debug` sur échec LLM (`app/forge_agents.py:2589`) ; aucune table persistante observée | `app/Nokido.py:226`, `app/agents/__init__.py:42`, `SmartRouter` | INCONNU |
| `SmartRouter` (`route`) | `app/forge_agents.py` (squelette) | `user_input` (+ `mode`, `arch`) | Délègue à `PromptClassifier` (`PromptCategory`) | `RouteResult` (fournisseur/modèle/agents via `AgentPlanner`, `web_engine`, `rag_engine`) | INCONNU | `app/Nokido.py:224,2887,2888` | INCONNU |
| `forge_metier_dispatch.route` | `app/forge_metier_dispatch.py:143` | Description de tâche (`task: str`) | Slugs des personas métier chargées par `forge_persona_engine` (`_personas_metier`) | `dict` `{methode: "semantique"\|"lexical"\|"ILLISIBLE", candidats: [...]}` vers persona métier + KB | Aucune trace persistante dans `route` (`app/forge_metier_dispatch.py:143-156`) | `app/forge_tools_dynamic/tool_metier_dispatch.py` (import) ; cité dans `app/forge_persona_engine.py`, `app/forge_transient_executor.py` | INCONNU |
| `forge_knowledge_concierge.classify` / `plan` | `app/forge_knowledge_concierge.py:102` (`L127`) | Requête texte (`query: str`) | `Kind` (`drift`, `mcp`, `history`, `relation`, `code`, `concept`, `swarm`, `keeper`, défaut `fact`) | `RetrievalPlan` (`sources`, `dimensions`, `extra` dont `forge_ssot.point`/`answer_uniform` si `KEEPER`) | Aucune trace persistante dans `classify`/`plan` (`app/forge_knowledge_concierge.py:102-153`) | Cité dans `app/forge_keeper_base.py:259`, `app/forge_organ_agents.py:249`, `tools/forge_memory_keeper.py` | INCONNU |
| `forge_intention_gate.check_scope_drift` / `gate_tool_call` | `app/forge_intention_gate.py:46` (`L114`) | `(agent: str, tool_name: str)` lors d'un appel MCP | Scope d'outils déclaré (`forge_tool_scope.expected_scope_for` / `active_tools_for`) vs `tool_name` | `(allow: bool, reason: str)` pour `forge_mcp_registry` | `logger.warning` (`L100`) + `forge_intention_journal.record(..., intent_type="intention_gate:drift", ...)` (`L106-107`) | 1 appelant (`gate_tool_call`, attribution `RESOLU` via `introspect`) ; conçu pour `forge_mcp_registry` | INCONNU |
| `forge_intent_risk.evaluate_intent` | `app/forge_intent_risk.py:702` | `payload: dict` (`tools` : noms + descriptions) | `RISK_CATEGORIES` (`DESTRUCTIVE`, `CONFIGURATIONAL`, `UNKNOWN`, etc.) + table lexicale destructive | `{status: "safe"\|"requires_negotiation", ...}` (blocage / négociation HITL) | `_STATS` en mémoire (`L740-748`), `logger.warning` (`L827`), alerte dégradée (`L800`) | 2 appelants (`introspect`, attribution `RESOLU`), dont `app/forge_mcp_registry.py` | OUI (câblé dans `forge_mcp_registry.py` ; NR `tests/nr/test_intent_risk_course_cache_nr.py`, `tests/nr/test_garde_intention_hors_boucle_nr.py`) |
| `forge_network_dispatch.dispatch` | `app/forge_network_dispatch.py:215` | `args: dict` (`topo`, `mode`, `message`, `intent`, `payload`, `tool_defs`) | `intent` libre (défaut `"notify_agent"`), topologies `TOPOLOGY_REGISTRY` | Envoi vers agents cibles via `_send_to_agent` | Table/file `agent_messages` (`L250`) | INCONNU (`dispatch` ambigu sur 4 classes dans `introspect`) | INCONNU |

---

## Clé de jointure (cartes du corps & carte NTP)

Pour joindre ces routeurs aux cartes du corps (clé = stem `forge_xxx` dans `INVENTAIRE_CARTES_DU_CORPS.md`, ex. `forge_anatomy_state`, `forge_proprioception`, `forge_module_census`) et à la carte NTP :

- **`forge_agents`** (`IntentRouter`, `PromptClassifier`, `SmartRouter`) : stem `forge_agents` (organe `app/forge_agents.py`). Expose les rôles `AgentRole` et catégories `PromptCategory`, sans référence directe aux stems `forge_xxx` ni aux ports NTP.
- **`forge_metier_dispatch`** : stem `forge_metier_dispatch` (organe `Memoire (hippocampe/RAG)` selon `introspect`). Expose des slugs de personas métier (`_personas_metier`), pas de stem `forge_xxx` ni de port NTP.
- **`forge_knowledge_concierge`** : stem `forge_knowledge_concierge` (organe `Graph/Connaissances` selon `introspect`). Expose des noms de sources (`rag_dense`, `rag_fts`, `ssot`, etc.) et un routeur secondaire vers `forge_ssot`.
- **`forge_intention_gate`** : stem `forge_intention_gate` (organe `SNC (cerveau/moelle/SNP)`). Expose un identifiant `agent` + `tool_name` + `intent_type="intention_gate:drift"` dans `forge_intention_journal`.
- **`forge_intent_risk`** : stem `forge_intent_risk` (organe `SNC (cerveau/moelle/SNP)`). Expose des noms d'outils MCP (`requested_tools`) et des catégories de risque (`RISK_CATEGORIES`).
- **`forge_network_dispatch`** : stem `forge_network_dispatch` (organe `Reseau/Distribue/Sync`). Expose des identifiants d'agents cibles (`agt_*`), topologies (`UNI`, etc.) et un `job_id`.

---

## Contradictions et recouvrements

1. **Recouvrement de classification texte dans `app/forge_agents.py`** : `IntentRouter` (`app/forge_agents.py:954`, vocabulaire `AgentRole` à 21 rôles DevOps) et `PromptClassifier` (`app/forge_agents.py:2413`, vocabulaire `PromptCategory` à 8 catégories) classifient tous deux du texte libre en entrée avec des recouvrements directs (`SECURITY` vs `security`, `NETWORK` vs `network`, `LOG_ANALYSIS` vs `log`, `DEVOPS` vs `infra`).
2. **Séparation entre intents M2M (`config/m2m_intents.json`) et routeurs d'entrée** : les 25+ intents structurés de `config/m2m_intents.json` (`SCOPE_SET`, `HANDOFF_NEXT`, `PLAN_READY`, `ERR_*`, `TRANSIENT_OBSERVED`, etc.) ne sont utilisés par aucun des classifieurs d'entrée (`IntentRouter`, `PromptClassifier`, `forge_knowledge_concierge`, `forge_metier_dispatch`). Inversement, `forge_network_dispatch.dispatch` (`app/forge_network_dispatch.py:223`) accepte un `intent` libre avec défaut `"notify_agent"` (absent de `config/m2m_intents.json`).
3. **Absence de trace organique uniforme** : seuls `forge_intention_gate` (via `forge_intention_journal.record` à `app/forge_intention_gate.py:106`) et `forge_intent_risk` (via `_STATS` en mémoire et alertes dégradées à `app/forge_intent_risk.py:740,800`) émettent une trace exploitable ; `IntentRouter`, `PromptClassifier`, `forge_metier_dispatch` et `forge_knowledge_concierge` n'émettent aucune trace persistante de leurs décisions de routage.

---

## Mapping des intents (`IntentRouter` vs `PromptClassifier`) et scission des responsabilités

| Domaine | `IntentRouter` (`AgentRole`, `app/forge_agents.py:954`) | `PromptClassifier` (`PromptCategory`, `app/forge_agents.py:2413`) | Chevauchement & responsabilité cible |
|---|---|---|---|
| Sécurité | `SECURITY` | `security` | **Chevauchement direct** — `PromptClassifier` classe le texte libre ; `IntentRouter` attribue le rôle d'orchestration |
| Réseau | `NETWORK` | `network` | **Chevauchement direct** — idem |
| Journaux / Logs | `LOG_ANALYSIS` | `log` | **Chevauchement direct** — idem |
| Infrastructure / DevOps | `DEVOPS` | `infra` | **Chevauchement direct** — idem |
| Code / Développement | Rôles DevOps spécialisés | `code` | **Partiel** — `PromptClassifier` détecte l'intention générale ; `IntentRouter` choisit le rôle |
| Terminal / Web / Chat | *(non couvert)* | `terminal`, `web`, `chat` | **Propre à `PromptClassifier`** (routage `SmartRouter`) |
| Rôles DevOps restants | 17 autres rôles `AgentRole` (défaut `RAG_KNOWLEDGE`) | *(non couvert)* | **Propre à `IntentRouter`** (`RoleOrchestrator.assign_from_intent`) |

**Scission recommandée** : spécialiser `PromptClassifier` sur la classification de **texte libre** utilisateur (`PromptCategory`) pour `SmartRouter`, et spécialiser `IntentRouter` sur l'attribution de **rôles structurés** (`AgentRole`) pour l'orchestration multi-agents.

---

## Frontière, règles de priorité et synchronisation avec `config/m2m_intents.json`

1. **Règle de priorité** : `config/m2m_intents.json` (validé par `app/forge_m2m_protocol.py`) est le SSoT exclusif pour les payloads inter-agents (M2M) sur les canaux `notify`, `postal`, `task_assign`, `task_result`, `transient` et `roadmap_item`. Les routeurs d'entrée (`IntentRouter`, `PromptClassifier`, `forge_knowledge_concierge`, `forge_metier_dispatch`) opèrent en amont sur du texte utilisateur/tâche et ne doivent pas définir d'intents M2M concurrents.
2. **Alignement de `forge_network_dispatch`** : `forge_network_dispatch.dispatch` (`app/forge_network_dispatch.py:223`) doit valider ou mapper son paramètre `intent` (actuellement `"notify_agent"` par défaut) contre `config/m2m_intents.json`.
3. **Validation en CI** : exécuter en CI un contrôle de cohérence (via `app/forge_m2m_protocol.py` et vérification de l'absence d'intents M2M non déclarés dans les routeurs) avant toute fusion.
