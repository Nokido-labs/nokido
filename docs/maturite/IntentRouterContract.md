---
contract: intent_router_contract
version: 1.0
---

# Contrat d'interface des routeurs d'intention (`IntentRouterContract`)

Ce document définit le contrat d'interface (entrées, sorties, pré-conditions, post-conditions et métriques) des routeurs et classifieurs d'intention recensés dans [INVENTAIRE_ROUTEURS_INTENTION.md](INVENTAIRE_ROUTEURS_INTENTION.md).

## 1. Contrats par routeur

| Routeur | Entrée | Sortie | Pré-conditions | Post-conditions | Métriques / Traces |
|---|---|---|---|---|---|
| `IntentRouter` (`app/forge_agents.py:954`) | `text: str` | `List[AgentRole]` (`route`) ou `(AgentRole, float, List[AgentRole])` (`route_with_confidence`) | `text` non vide (sinon repli `RAG_KNOWLEDGE`) | Retourne au moins 1 `AgentRole` valide issu de `PRIORITY` | `logger.debug` (`app/forge_agents.py:1010`) |
| `PromptClassifier` (`app/forge_agents.py:2413`) | `text: str` | `(PromptCategory, float)` | `text: str` valide ; LLM optionnel pour `classify` | Catégorie dans les 8 valeurs `PromptCategory`, confiance `[0.0, 1.0]` | `logger.debug` sur échec LLM (`app/forge_agents.py:2589`) |
| `SmartRouter` (`app/forge_agents.py`) | `user_input: str`, `mode`, `arch` | `RouteResult` (fournisseur, modèle, agents) | `PromptClassifier` disponible | `RouteResult` non nul | INCONNU |
| `forge_metier_dispatch.route` (`app/forge_metier_dispatch.py:143`) | `task: str` | `dict` `{methode, candidats}` | Personas métier chargées (`_personas_metier`) | `methode` dans `{"semantique", "lexical", "ILLISIBLE"}` | Aucune trace persistante |
| `forge_knowledge_concierge.plan` (`app/forge_knowledge_concierge.py:127`) | `query: str` | `RetrievalPlan` (`sources`, `dimensions`, `extra`) | `query: str` non vide | `RetrievalPlan` valide avec au moins une source | Aucune trace persistante |
| `forge_intention_gate.gate_tool_call` (`app/forge_intention_gate.py:114`) | `(agent: str, tool_name: str)` | `(allow: bool, reason: str)` | Scope attendu résoluble via `forge_tool_scope` | Décision booléenne explicite + raison | `logger.warning` (`L100`) + `forge_intention_journal.record` (`L106`) |
| `forge_intent_risk.evaluate_intent` (`app/forge_intent_risk.py:757`) | `payload: dict` (`tools`) | `dict` `{status: "safe"\|"requires_negotiation", ...}` | `payload` contient la liste `tools` | Statut explicite ; blocage HITL si risque destructif | `_STATS` en mémoire (`L740`), `logger.warning` (`L827`), alerte dégradée (`L800`) |
| `forge_network_dispatch.dispatch` (`app/forge_network_dispatch.py:215`) | `args: dict` (`topo`, `mode`, `message`, `intent`, `payload`) | Envoi vers agents cibles (`_send_to_agent`) | Topologie présente dans `TOPOLOGY_REGISTRY` | Message délivré dans `agent_messages` | Table/file `agent_messages` (`L250`) |

## 2. Séparation des responsabilités (`IntentRouter` vs `PromptClassifier`)

- **`PromptClassifier`** : spécialisé sur la classification de **texte libre** utilisateur en 8 catégories générales (`PromptCategory` : `terminal`, `web`, `infra`, `code`, `security`, `network`, `log`, `chat`) pour le routage modèle/pipeline dans `SmartRouter`.
- **`IntentRouter`** : spécialisé sur l'attribution de **rôles structurés** (`AgentRole`, 21 rôles DevOps) pour l'orchestration multi-agents (`RoleOrchestrator.assign_from_intent`).

## 3. Frontière et synchronisation avec `config/m2m_intents.json`

1. **Règle de priorité** : `config/m2m_intents.json` (validé par `app/forge_m2m_protocol.py`) fait foi pour tout message inter-agents (M2M) sur les canaux `notify`, `postal`, `task_assign`, `task_result`, `transient` et `roadmap_item`. Les routeurs d'entrée (`IntentRouter`, `PromptClassifier`, `forge_knowledge_concierge`, `forge_metier_dispatch`) ne doivent pas définir d'intents M2M concurrents.
2. **Validation** : `forge_network_dispatch.dispatch` doit aligner son paramètre `intent` (actuellement `"notify_agent"` par défaut) sur le registre `config/m2m_intents.json`.
3. **Vérification en CI** : un contrôle de cohérence (ex. validation via `app/forge_m2m_protocol.py` + vérification d'absence d'intents M2M non déclarés) doit être exécuté en CI avant fusion.

## 4. Exigences normatives du pare-feu d'intention et de sa négociation (2026-12-14)

Origine : 26 négociations en 2 jours (12 venues du post-commit), une fenêtre du tray restée bloquée, une expiration
consignée comme un refus de l'owner, deux Oui en 9,3 s et 2,4 s sans clic voulu. Chaque exigence porte un critère
observable, la menace couverte, le code vivant et son NR. Lignes relevées au commit a06e25829.

| Id | Exigence | Critère d'acceptation observable | Menace couverte | Code vivant | Preuve (NR, mesure) |
|---|---|---|---|---|---|
| EX-FW-01 | Le repli lexical ne scanne pas les DONNÉES qu'un outil transporte (texte indexé par `rag`, blocs d'édition de `governed_edit`), seulement ses arguments de commande ; exemption par outil EXACT. | Un appel `rag` dont `result` cite un motif destructif ne négocie pas ; le même champ sur un autre outil négocie. | Fausse alerte en rafale (post-commit qui réindexe du code citant `rm -r`) ; contournement par une clé exemptée ailleurs. | `app/forge_intent_risk.py:651` (`_DONNEES_NON_SCANNEES`), `:659` (`_arguments_scannes`) | `tests/nr/test_intent_risk_donnees_non_scannees_nr.py` ; post-commit de 4138efcfc et 8cf807af4 : 0 négociation (job_1c1c7fce2d57) |
| EX-FW-02 | Les outils de lecture seule (`forge_deep_explore`, `introspect`, `read_function_body`, `get_file_skeleton`) ne négocient jamais. | `introspect` citant un motif destructif rend `safe`. | Recon bloquée par son propre sujet. | `app/forge_intent_risk.py:656` | même NR ; hub pid 20052, `introspect` sur un motif sans négociation |
| EX-FW-03 | `run action=run_job` est évalué sur le CONTENU du script lancé (≤ 512 Kio), pas seulement sur son chemin ; fichier illisible = journalisé ILLISIBLE, jamais présumé sûr en silence. | Un script dont le texte contient un motif destructif négocie ; un script anodin passe ; un chemin absent ne plante pas. | Commande destructive cachée derrière un nom de fichier anodin. Limite : TOCTOU entre l'évaluation et l'exécution (non couverte). | `app/forge_intent_risk.py:673`, `:676` (`_contenu_run_job`), `:696` | `tests/nr/test_intent_risk_run_job_contenu_nr.py` ; réel : job_39fe0e65bc91 passe, sonde à motif → ordre-68dec972432c |
| EX-FW-04 | La fenêtre de décision du tray expire à l'échéance de l'ordre, bornée à [30 s, 600 s] ; l'expiration vaut NON. | Une fenêtre sans réponse se ferme seule, et l'ordre n'est pas exécuté. | Ordre retenu sans fin par une fenêtre invisible (21:25 et 21:42). | `tools/nokido_tray.py::_delai_validation_s`, `::_boite_oui_non` | `tests/nr/test_tray_validation_delai_nr.py` |
| EX-FW-05 | Une expiration n'est jamais attribuée à l'owner : le tray répond `decision-expiree`, le décideur reçoit NON, le journal porte `expire: true`, le demandeur reçoit `ERR_TIMEOUT` ; un vrai Non reste un refus. | Journal `decide` avec `expire: true` et « EXPIRE sans reponse de l'owner » ; un seul toast « EXPIRÉ ». | Fausse attribution d'une décision (ordre-68dec972432c consigné « refuse par l'owner »). | `app/forge_ordres_bureau.py:894` (`decider`, `expire`), `:906`, `:961`, `:972` ; `tools/nokido_tray.py::_reponse_decision` | `tests/nr/test_ordre_expire_n_est_pas_refus_nr.py`, `tests/nr/test_tray_consentement_oauth_nr.py` ; réel : ordre-c16607e90270, 116,0 s, `expire: true` |
| EX-FW-06 | Toute fenêtre Oui/Non du tray a **Non** pour bouton par défaut. | Les styles de chaque boîte portent `MB_DEFBUTTON2` (0x100). | Une touche Entrée tapée ailleurs au moment où la fenêtre prend le premier plan vaut Oui (ordre-6a4eaac25701 en 9,3 s, ordre-ecaa11af67c0 en 2,4 s). | `tools/nokido_tray.py::_boite_oui_non`, `::_droits_eleves_par_fenetre` | `tests/nr/test_tray_validation_delai_nr.py` (styles simulés + lecture du source à borne exacte) ; réel : ordre-c16607e90270 sans Oui parasite |
| EX-FW-07 | Le NR du tray n'écrit jamais dans le journal réel des ordres. | Taille de `logs/ordres_bureau.jsonl` inchangée par la suite de tests. | Négociations fantômes déposées au tray de l'owner par les tests. | fixture `tray` de `tests/nr/test_negociation_par_elicitation_nr.py` | `test_le_depot_tray_du_nr_reste_dans_tmp_path` ; mesure : 239 862 octets avant/après |

Non couvert, dit : l'origine du blocage de l'ancienne instance du tray (INCONNU) ; la fenêtre TOCTOU d'EX-FW-03.
