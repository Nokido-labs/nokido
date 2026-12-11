# Glande morphogène — Phase 1 MESURE seule (0 code)

**Date :** 2026-11-25 (horodatage système Nokido)  
**Livrable contractuel :** `docs/morphogenese/glande_morphogene_phase1_20261125.md` (nom de fichier exact imposé par `[LIVRABLE_CONTRAT]` et la consigne `consigne:glande_morphogene_phase1.md`).  
**Décision owner :** 25/11 — évaluation factuelle de la proposition Gemini web (« tissu inter-organes » : gradients activateurs/inhibiteurs → `forge_orchestrator`) avant toute écriture de code.  
**Périmètre :** lecture seule et mesures vérifiées sur le worktree git (`antigravity_c43e9634f185`) et le dépôt principal (`Nokido`, lecture seule hors git). Aucune modification de code, aucun balayage de `%NOKIDO_DATA%\embeddings.db`.

---

## 1. Les 3 points FAUX de la carte Gemini (preuves mesurées)

La carte Gemini web suppose l'existence et l'activité de trois briques comme supports déjà présents dans le dépôt (`shadow_mutation/*evolutionary_engine*`, `bridge_state.json`, `mutation_classifier.pkl`). Toutes trois sont **fausses** dans leur localisation, leur suivi git ou leur statut opérationnel.

### Point faux 1 — `shadow_mutation/*evolutionary_engine*` introuvable dans `shadow_mutation/` et non suivi par git

- **Affirmation de la carte :** place le moteur évolutif dans `shadow_mutation/` (probablement par confusion avec la documentation archivée citant `shadow_mutation/` et `evolutionary_engine`).
- **Preuve d'absence git (commande + sortie mesurée) :**
  ```text
  $ git -c safe.directory=* -C <worktree> ls-files "*shadow_mutation*" "*evolutionary_engine*"
  tools/evolutionary_engine.py
  ```
  Aucun fichier sous `shadow_mutation/` n'est suivi par git (répertoire absent du worktree).
- **Preuve disque (dépôt principal `Nokido`) :** `shadow_mutation/` existe uniquement **hors git** (14 entrées : `checkpoints`, `forks`, `genomic_vault`, `improvement_proposals.jsonl`, `introspection_reports`, `metrics`, `ml_models`, `mutation_classifier.pkl`, `rag_index`, `sandbox`, `source_discovery_cache.jsonl`, `standards`, `thoughts`, `vault`) et contient **0 fichier `*evolutionary_engine*`** (scan profondeur ≤ 2 : seuls `.pkl` présents = `ml_models/cerberus_predictor.pkl` et `mutation_classifier.pkl`).
- **Réalité code (`fichier:ligne`) :**
  - Le module vit à `tools/evolutionary_engine.py:1-38` (113 988 octets, suivi par git). Il **écrit** ses artefacts dans `shadow_mutation/` (`CHECKPOINT_DIR = ROOT / "shadow_mutation" / "checkpoints"` L36, `EVAL_DIR` L37, `HISTORY_FILE = ROOT / "shadow_mutation" / "performance_history.json"` L38 — ce dernier étant d'ailleurs absent sur disque).
  - Il n'est importé que par **1 seul module** de production (`tools/precautionary_pr_controller.py:55`), jamais par `app/forge_orchestrator.py`.

### Point faux 2 — `bridge_state.json` absent de git et non représentatif d'un bus inter-organes

- **Affirmation de la carte :** traite `bridge_state.json` comme une couche d'état partagé active du dépôt pouvant porter ou relayer la coordination inter-organes.
- **Preuve d'absence git (commande + sortie mesurée) :**
  ```text
  $ git -c safe.directory=* -C <worktree> ls-files "*bridge_state*"
  <VIDE>
  ```
  Absent à la racine du dépôt (`Nokido/bridge_state.json` = absent) et absent du worktree (`sandbox/bridge_state.json` = absent).
- **Preuve disque (dépôt principal `Nokido`) :** existe uniquement **hors git** à `sandbox/bridge_state.json` (646 octets, `mtime = 2026-11-25 18:26:23`), mais son contenu interne est **figé depuis mai 2026** :
  - `"active_mode": "AUTO"`, `"permissions": "STANDARD"` (`sandbox/bridge_state.json:2-3`) ;
  - 4 agents legacy (`CLAUDE`, `CLINE_PLAN`, `CLINE_ACT`, `test_agent`) tous `"status": "idle"`, `"tasks": []`, `"pending_notifications": []` (`sandbox/bridge_state.json:4-30`) ;
  - `"last_switch": "2026-05-01T19:03:38.484526"`, `"last_cleanup": "2026-04-17T11:30:00"` (`sandbox/bridge_state.json:26-29`).
- **Réalité code (`fichier:ligne`) :** c'est un état de mode collab legacy Claude↔Cline, sans aucun champ de gradient, de TTL ni de santé système (`app/forge_context.py:40-44`, `app/forge_commands.py:585-591`, `app/forge_state_manager.py:3-5,42,279-330`, `app/forge_web_service.py:461,672-685`, `app/forge_heartbeat.py:37`, `app/mcp_bridge.py:26`).

### Point faux 3 — `mutation_classifier.pkl` absent de git, figé hors git et totalement orphelin dans le code

- **Affirmation de la carte :** suppose un classifieur ML `mutation_classifier.pkl` présent et opérationnel dans le dépôt pour filtrer/moduler les mutations.
- **Preuve d'absence git (commande + sortie mesurée) :**
  ```text
  $ git -c safe.directory=* -C <worktree> ls-files "*mutation_classifier*"
  tools/forge_mutation_classifier.py
  ```
  Aucun fichier `.pkl` suivi par git ; absent à la racine (`Nokido/mutation_classifier.pkl` = absent) et absent du worktree (`<worktree>/shadow_mutation/mutation_classifier.pkl` = absent).
- **Preuve disque (dépôt principal `Nokido`) :** existe uniquement **hors git** à `shadow_mutation/mutation_classifier.pkl` (1 434 octets, `mtime = 2026-05-02 06:04:12` — non réentraîné depuis près de 7 mois ; son corpus source `shadow_mutation/rag_index/experience_memory.jsonl` date du `2026-04-26 15:39:43`, 60 117 octets).
- **Réalité code (`fichier:ligne`) :**
  - Référencé sur une seule ligne de tout le dépôt : `tools/forge_mutation_classifier.py:53` (`MODEL_FILE = ROOT / "shadow_mutation" / "mutation_classifier.pkl"`).
  - `tools/forge_mutation_classifier.py` compte **0 importateur externe** dans `app/`, `tools/` et `proxy_deno/core/` (la seule occurrence d'`import` est son propre exemple en docstring, `tools/forge_mutation_classifier.py:14`).

> **Note factuelle connexe sur la cible `forge_orchestrator.py` :** `tools/research/forge_inhibition_bus.py` a **0 importateur** en production (`recon_silo/recon_data/inhibition_bus.db` absent sur disque), et `app/forge_orchestrator.py:48-83,281-297,477-730` n'importe ni `forge_inhibition_bus`, ni `forge_endocrine`, ni `forge_lane_admission`, ni `forge_trauma_vault` — son seul « veto » est un filtre regex inline dans `Reconciler.reconcile()` (`app/forge_orchestrator.py:281-297`) sur le silo `PAYLOAD`.

---

## 2. Réutiliser ce qui existe : couverture actuelle du câblage

Avant de proposer une brique supplémentaire, voici la part exacte du problème déjà couverte par les trois composants cités par l'owner.

### 2.1 `app/forge_signal_atlas.py` (et son socle `app/forge_signal_coupling.py`)

- **Part du câblage déjà couverte (`fichier:ligne`) :**
  - **Graphe complet `module → signal → module` sur 4 sources agrégées** dans `atlas()` (`app/forge_signal_atlas.py:281-445`) :
    1. Hormones déclarées, récepteurs et absences motivées (`forge_endocrine.DEFAULT_HALF_LIVES`, `RECEPTORS`, `orphans()`, L288-303) ;
    2. Couplage **constaté à l'exécution** via `forge_signal_coupling` (`sandbox/signal_emissions.db`, 9,67 Mo vivant au `2026-11-25 18:27:44`), couvrant émissions, lectures et **transductions** (L305-327, L361-379), avec `policy ∈ {fail_closed, fail_open}` (`app/forge_signal_coupling.py:85-86`) ;
    3. Drapeaux `.wanted`, pouls `.heartbeat` et endpoints ZMQ résolus par AST (`tools/forge_signal_graph.build_graph`, L329-347) ;
    4. Sites AST d'émission et de lecture d'hormones (`_scan_hormones()`, L238-280, L349-358).
  - **Hiérarchie de preuve en 3 niveaux** jamais fusionnés (`DECLARE < STATIQUE < CONSTATE`, L89-93) et exclusion des modules méta (`META`, L97-105) pour éviter l'auto-comptage.
  - **Distinction observable / non-observable** (`EMISSION_OBSERVABLE`, L125-133) et **verdicts actionnables** (`findings()`, L470-494 : `CONSOMMATEUR_SANS_PRODUCTEUR`, `PRODUCTEUR_SANS_CONSOMMATEUR`, `INERTE`, `SANS_MESURE_EMETTEUR`, `SOURCE_ILLISIBLE`, `FRONTIERE_DEGRADEE`).
  - **Flux dynamique et anti-leurre** (`flux()`, L559-647) : distingue `etat_signal ∈ {FRAIS, PERIME, INCONNU, BLOQUE}` (L608-615), `consommation ∈ {OUI, NON, PERIME, INCONNU}` (L618-625) et `effet ∈ {OUI, NON, INCONNU}` avec détection des récepteurs leurres `DECOY_LECTEUR_PASSIF` (L628-634).
- **Ce qu'il ne couvre PAS :**
  - Purement **lecture seule** (`app/forge_signal_atlas.py:57-61`) : n'émet rien, n'arbitre aucun gradient en temps réel, n'impose aucune dominance inhibiteur > activateur.
  - **0 importateur** en production (seule référence : `tools/forge_wiring_view.py:14`) — son utilité pour la glande est de **vérifier et auditer** le câblage et la transduction (`observe_signal` / `transduce_signal` dans `app/forge_signal_coupling.py:219-242`), pas de servir de bus d'exécution.

### 2.2 `app/forge_health_diagnostic.py`

- **Part du câblage déjà couverte (`fichier:ligne`) :**
  - **Agrégateur périodique (« hypothalamus »)** : `run_cycle()` (`app/forge_health_diagnostic.py:2664-2723`) exécute 18 audits, produit `sandbox/health_diagnostic.json` (52 393 octets, dernier cycle mesuré `2026-11-25 17:41:36`, `score = 75`, `confiance = 0.958`, `sonde = VERT`), publie `organes_morts` (L2716, lu par `forge_homeostasis_orchestrator`) et attache la **confiance de mesure** au score (`audit_meta_sante()`, L1854-1900).
  - **Sécrétion hormonale déjà câblée** : `_release_hormones_from_audit()` (`app/forge_health_diagnostic.py:2546-2661`) traduit déjà l'état du corps en **5 hormones** via `forge_endocrine.release()` :
    - `TSH_VECTORIZATION` (gradient continu 80–95 %, L2579-2593) et son antagoniste `INSULIN_VECTORIZATION` (>95 %, L2594-2603) ;
    - `LEPTIN_MAILBOX_FULL` (>50 % non lus, L2606-2615) ;
    - `ADRENALINE_HUB_PRESSURE` (graduée `1 - 1/ratio`, `ttl_s=180`, L2620-2631) ;
    - `CORTISOL_QUOTA_CLOUD` (délégué à `forge_token_monitor.daily_report()`, L2634-2650).
  - **Patron de péremption strict déjà prouvé** : `audit_sonde_interface()` (L1768-1801) et `sonde_saine()` (L1804-1805) appliquent explicitement « seul `VERT` frais est sain ; un silence ou un `STALE` n'est jamais lu comme sain ».
  - **Cache horodaté anti-surcharge** (`_RAG_TTL_S = 1800`, L85-86) et câblages déclarés manquants (`_cablages_declares_manquants()`, L1679-1682).
  - **Actif en production** : 9 importateurs (`app/forge_circadian_loop.py:562`, `app/forge_homeostasis_orchestrator.py:311`, `app/forge_nervous_map.py:449`, `app/forge_organ_afferent.py:357`, `app/forge_guarded_change.py:81`, `app/forge_proposal_applier.py:410`, `tools/nokido_hub.py:4228`, `tools/forge_stack_presence_audit.py:244`, `tools/forge_vec_coverage.py:33`).
- **Ce qu'il ne couvre PAS :**
  - **Cadence lente** (`DEFAULT_INTERVAL_S = 21600` L57, appelé par les cycles d'homéostasie/circadien à l'échelle de plusieurs minutes) : trop lent pour refléter une embolie RAM/CPU ou un veto en quelques secondes.
  - Ne synthétise aucun profil de décision pour `forge_orchestrator` (pas de plafonds silos/mitose, pas d'arbitrage inhibiteur > activateur).

### 2.3 `sandbox/bridge_state.json` (hors git) et `app/forge_state_manager.py`

- **Part du câblage déjà couverte (`fichier:ligne`) :**
  - Le fichier `sandbox/bridge_state.json` **lui-même** ne couvre **rien** du besoin morphogène : schéma figé sur le mode collab Claude↔Cline (`active_mode`, `permissions`, `agents`, `tasks`, `pending_notifications`, `app/forge_state_manager.py:287-301`), contenu gelé depuis le `2026-05-01`. **Ne pas réutiliser ce fichier** comme support de la glande (couplage avec des consommateurs legacy et verrou `FileLock` partagé, L285).
  - En revanche, le module porteur `app/forge_state_manager.py` (10 importateurs prod dont `app/forge_silo_engine.py:515`, `app/forge_mcp_registry.py:84`, `app/forge_agentic_engine.py:38`, `app/forge_byte_router.py:86`) fournit **deux motifs déjà éprouvés** :
    1. Écriture atomique `.tmp` → `replace()` (`StateManager.write_state()`, L318-329) — motif exact à reprendre pour publier l'état de la glande sans lecteur bloqué ni JSON tronqué ;
    2. `EventBus` (L47-100) avec clé HMAC partagée `cle_integrite_hmac` (L56-58) et rate-limit par agent (L73-87).
  - Pour la lecture non bloquante à chaud, le vrai précédent de production à réutiliser est le couple **snapshot publié en mémoire/disque + vérification d'âge** déjà utilisé par `forge_lane_admission._get_system_health()` (`app/forge_lane_admission.py:127-137`, lisant `forge_resource_manager.get_snapshot()` avec `CPU_SAMPLER_MAX_AGE_S = 10 s`) et `forge_endocrine.releve_lecture_seule()` (`app/forge_endocrine.py:594-622`, SQLite `mode=ro`).

---

## 3. Table factuelle des émetteurs et capteurs existants

*Périmètre de comptage : scan des 1 865 fichiers suivis dans `app/`, `tools/`, `tools/research/` et `proxy_deno/core/` (hors `tests/`), complété par contrôle disque dans le dépôt principal au `2026-11-25 18:39`.*

| Émetteur | Signal | Fréquence / Coût | Lecteurs actuels | Statut |
|---|---|---|---|---|
| `forge_inhibition_bus` (`tools/research/forge_inhibition_bus.py`) | `VetoSignal` (TTL 300 s, L60) et `CoopSignal` oscillants RKKY (`coupling = A·cos(2·k_F·n + φ)`, L104-280) ; persistance `recon_silo/recon_data/inhibition_bus.db` | À la demande (`emit_veto`/`emit_coop`) ; coût faible (lock mémoire + `INSERT` SQLite), mais DB absente sur disque | **0 importateur**, 0 lecteur dans `app/`, `tools/`, `proxy_deno/core/` | **dort dans research** |
| `forge_inspector` (`app/forge_inspector.py`) | Vitaux CPU/RAM/disque/réseau + ports (`8765/8766/8767/11434`) → `sandbox/inspector_snapshot.json` (L558-579), `inspector_log` SQLite (L697-723), `fleet_heartbeats` + `compute_nodes` (L590-650), `net_log` | Thread daemon toutes les **30 s** (`_loop`, L653-730, démarré au boot `tools/nokido_hub.py:7932-7955`). Coût élevé : `psutil.cpu_percent(interval=1)` (L141) + PowerShell WMI `_scan_procs` (L163-177) | 3 importateurs prod : `app/forge_lane_admission.py:177` (repli seulement), `app/mcp_server_tools.py:791`, `tools/nokido_hub.py:7932` ; snapshot frais au 25/11 18:39:39 | **actif** |
| `forge_token_monitor` (`app/forge_token_monitor.py`) | Usage/coût par appel LLM (`token_usage` SQLite, coûts 3 états `KNOWN`/`FREE`/`UNKNOWN_PRICING`, L484-575) + alertes canal `TOKENS` dans `network_log` si seuil dépassé (L587-619) + `Budget`/`BudgetExceeded` | À chaque appel LLM (`log_call`) + agrégat `daily_report()` ; coût : 1 transaction SQLite WAL par appel (journal détachable via `forge_db_path.journal_path`, L65-82) | 12 importateurs prod : `app/forge_health_diagnostic.py:2636` (→ `CORTISOL_QUOTA_CLOUD`), `app/forge_econome.py:41`, `app/forge_agent_proxy.py:534`, `app/forge_llm_transport.py:96`, `app/forge_quota_tracker.py:755`, `app/forge_roles.py:262`, `app/forge_self_awareness.py:160`, `tools/forge_openai_proxy.py:779`, `tools/forge_broker_base.py:130`, `tools/nokido_statusline.py:122`, etc. | **actif** |
| `forge_context_steadiness` (`app/forge_context_steadiness.py`) | En-tête compact `[STATUS_CHECK: tache=… \| etape=… \| dernier_resultat=…]` + historique borné à `MAX_HISTORY_TOKENS = 4000` (L23-105) | À chaque appel `inject_header()` ; coût négligeable (dict en RAM sous `threading.Lock`, L26-34, aucune I/O disque) | 1 seul importateur prod : `app/forge_ghost_router.py:376` ; 0 autre lecteur (non lu par `forge_orchestrator`, non persisté) | **actif (marginal, 1 seul appelant)** |
| `forge_metacognition_gate` (`app/forge_metacognition_gate.py`) | `ConfidenceScorer` (score `[0..1]`, hedging, refus), détection adversariale (`ADVERSARIAL_PATTERNS`, L61-71), budget énergie LIF (`ENERGY_BUDGET_TOK=8000`, `τ=3600 s`, L49-50,333-371), `GateDecision` (`gate_log.db` L254) | Dry-run regex + LIF : O(1) (< 1 ms, `forge_orchestrator.py:501-502`). `process()` complet : jusqu'à `max_spins=2` appels Ollama synchrones (timeout 60 s, L389) | 4 importateurs prod : `app/forge_orchestrator.py:401`, `app/forge_engrid_engine.py:401`, `app/forge_arbitrator.py:143` (`ConfidenceScorer`), `app/forge_dialogue_outcome.py:70` (`ConfidenceScorer`). `recon_silo/recon_data/gate_log.db` **absent** sur disque | **actif (partiel : `ConfidenceScorer` vivant, `Gate` complet non observé sur disque)** |
| `forge_trauma_vault` (`app/forge_trauma_vault.py`) | Poids de patterns traumatiques avec plasticité STDP (`BLOCK_THRESHOLD=-0.50`, L72) et protection topologique (`winding_count >= 3`, L75-76) ; persistance `recon_silo/recon_data/trauma_vault.db` (L144) | À chaque mutation/issue (`record_mutation`/`record_outcome`) ; coût SQLite faible, mais DB absente sur disque | 1 seul import de présence : `app/bootstrap.py:201` (log de disponibilité uniquement). **0 appelant** de ses méthodes dans `app/` et `tools/` | **orphelin** |
| Hormones (`app/forge_endocrine.py`) | 14 hormones déclarées dans `DEFAULT_HALF_LIVES` (L153-172 : `INSULIN/TSH_VECTORIZATION`, `CORTISOL_QUOTA_CLOUD`, `ADRENALINE_HUB_PRESSURE`, `LEPTIN_MAILBOX_FULL`, `DOPAMINE_SUCCESS`, `CORTISOL_FRUSTRATION`, `DIALOGUE_SATISFACTION`, `NORADRENALINE_PRESSION_RAM`, `CORTISOL_EPISTEMIC`, `adrenaline`, `melatonin`, `threat_salience`, `reward_salience`) + `CYTOKINE_RSI` (L229) ; décroissance exponentielle, sommation multi-glandes plafonnée à `1.0` (L211,445-474), chronicité (`> 4` demi-vies, L321) | Émission événementielle ou par cycle (60 s pour RAM, 180 s–6 h ailleurs) ; écriture SQLite WAL avec `write_retry` + trace `forge_signal_coupling.emit_signal` (L526-567) ; lecture `mode=ro` légère (L594-622) | **40 importateurs prod** ; récepteurs déclarés dans `RECEPTORS` (L213-238) : `forge_rag_warmup`, `forge_pluripotent_workers`, `forge_internal_sampling`, `forge_persona_engine`, `forge_orchestration_gate`, `forge_novelty_search`, `tools/forge_task_executor`, `forge_epistemic_veille`, `tools/forge_self_patcher`, `forge_subjective_time`, `forge_cardiac_node`, `forge_homeostasis_orchestrator`, `forge_amygdala` (`3` sans récepteur assumées L242-253 : `ADRENALINE_HUB_PRESSURE`, `DIALOGUE_SATISFACTION`, `melatonin`) | **actif** |
| Porte d'intention (`app/forge_intention_gate.py`) | Verdict de dérive de scope déclaré (`{aligned, drift, blocked, tool, mode, reason}`, L55,92-100) + trace append-only `forge_intention_journal.record(intent_type="intention_gate:drift")` (L103-108) | À chaque dispatch d'outil MCP ; coût < 1 ms (lookup set `forge_tool_scope` ; écriture journal uniquement sur dérive). **Mode `warn` fail-open par défaut** (L33) et `ROLESCOPE=False` (L43) | 1 consommateur de production sur le waist : `app/forge_mcp_registry.py:1404-1412` (`gate_tool_call`) (+ 2 scripts de patch `tools/patch_corrigibility_wire.py:15`, `tools/patch_intention_gate_wiring_20260708.py:28`) | **actif (observabilité `warn` par défaut, bloque seulement si `mode=error`)** |
| Admission par lourdeur (`app/forge_lane_admission.py`) | Verdict d'admission par bail de lane (`admit`/`acquire`, SQLite `C:/tmp/laforge_lanes.db` L53) et par lourdeur de tâche (`estimer_lourdeur` → `legere\|moderee\|lourde`, `admettre_tache_lourde` fail-closed si `en_vol >= plafond` ou RAM > 85 % / dispo < 4 Go / CPU > 90 % / mesure dégradée, L59-63,1003-1143) + journal `logs/lane_admission.log` | Au claim de tâche / lancement de job ; coût ~µs en fast-path via `forge_resource_manager.get_snapshot()` (âge CPU ≤ 10 s, L128-137) ; 0,5 s de contre-mesure si CPU ≥ 85 % (L142-148) ; 0,6–1 s en repli | 11 importateurs prod : `tools/forge_task_executor.py:471`, `app/forge_mcp_registry.py:5293`, `app/forge_job_runner.py:106`, `app/forge_autonomous_loops.py:1483`, `app/forge_mcts_engine.py:24`, `tools/nokido_hub.py:6227`, `tools/forge_banc_amelioration.py:1462`, `tools/forge_docset_ingest.py:211`, etc. | **actif** |

---

## 4. Contrat de signaux CIBLE (glande morphogène)

Le contrat ci-dessous s'appuie **strictement sur l'existant** (`forge_endocrine`, `forge_lane_admission`, `forge_health_diagnostic`, `forge_signal_coupling`, `forge_integrity`, écriture atomique à la `forge_state_manager`) sans créer de bus parallèle ni toucher à `sandbox/bridge_state.json`. Il formalise explicitement le **diagramme de flux**, les **tableaux de schéma** (enveloppe, champs de signal, priorité, TTL, provenance, politique d'échec), le **catalogue des signaux cibles** et les **règles d'arbitrage**.

### 4.1 Schéma explicite du contrat de signaux (architecture, champs, priorité, TTL, provenance)

#### A. Diagramme d'architecture et pipeline de décision (non bloquant)

```mermaid
flowchart LR
    subgraph P["Producteurs asynchrones (hors chemin chaud)"]
        RM["forge_resource_manager\n(RAM/CPU, Ring 0)"]
        LA["forge_lane_admission\n(en_vol lourdes, Ring 0)"]
        EN["forge_endocrine\n(hormones mode=ro, Ring 0)"]
        IG["forge_intention_gate\n(derive scope, Ring 0)"]
        HD["forge_health_diagnostic\n(audits/sonde, Ring 0)"]
        WF["Workflows TUI / Ordonnanceur\n(activateurs, Ring <= 2)"]
    end

    subgraph G["Glande morphogene (cadence 15-30 s)"]
        RG{"Porte Ring + TTL\nis_at_least(ring, min)\njamais UNTRUSTED/COLLAB"}
        AR["Arbitrage lexicographique\nP0 Inhibiteurs durs / UNKNOWN\n> P1 Inhibiteurs gradues\n> P2 Activateurs"]
        SN["Signature HMAC\ncle_integrite_hmac\n+ ecriture atomique .tmp -> os.replace"]
    end

    ST[("sandbox/morphogen_state.json\nsnapshot_ttl_s = 60 s")]

    subgraph C["ForgeOrchestrator.run() (lecture passive < 1 ms)"]
        RD["Cache (mtime_ns, size)\n0 SQLite, 0 HTTP, 0 FileLock"]
        CHK{"Fichier present,\nHMAC valide et\nage <= 60 s ?"}
        DEG["DEGRADED_SILENT_GLAND\nmax_silos=1, depth=0\nparallel=False, cloud=False, cascade=False"]
        CAP["Application plafonds durs\nmin(HARD_CAPS, policy_envelope)"]
        EX["Execution silos\n(INFRA / LOGIC / PAYLOAD)"]
    end

    OBS["Observabilite hors verrou\nforge_signal_coupling\nemit / observe / transduce -> forge_signal_atlas.flux()"]

    RM & LA & EN & IG & HD & WF --> RG
    RG -- "Rejet fail-closed\n(Ring 3/4 ou horodate invalide)" --> OBS
    RG -- "Accepte" --> AR --> SN --> ST
    SN -. "emit_signal()" .-> OBS
    ST --> RD --> CHK
    CHK -- "NON (muette / perimee / invalide)" --> DEG --> EX
    CHK -- "OUI (FRAIS)" --> CAP --> EX
    EX -. "observe_signal / transduce_signal" .-> OBS
```

#### B. Schéma normatif — Enveloppe racine (`sandbox/morphogen_state.json`)

| Champ | Type & Domaine | Requis | Rôle (TTL, intégrité, provenance) | Validation & repli si invalide |
|---|---|---|---|---|
| `schema_version` | `str` (`"1.0"`) | Oui | Version majeure/mineure du contrat | Version majeure inconnue → `DEGRADED_SILENT_GLAND` |
| `seq` | `int >= 1` (monotone) | Oui | Détection de rejeu ou de gel de publication | Non monotone / absent → journalisé, `UNKNOWN` |
| `published_at` | `float` (epoch UTC s) | Oui | Base du calcul d'âge de l'instantané | Absent, `NaN`/`Inf`, `> now + 5 s` → `DEGRADED_SILENT_GLAND` |
| `snapshot_ttl_s` | `int` (`15..60`, défaut `60`) | Oui | Péremption globale de la glande | Si `now - published_at > min(snapshot_ttl_s, 60)` → `DEGRADED_SILENT_GLAND` |
| `publisher` | `str` (non vide) | Oui | Provenance du producteur d'enveloppe (`forge_morphogen_gland`) | Absent ou vide → `DEGRADED_SILENT_GLAND` |
| `publisher_ring` | `int` (`0` en prod, `1` tests isolés) | Oui | Ring d'intégrité (`IntegrityRing`, `app/forge_integrity.py:102-125`) | `> 0` en prod (`> 1` hors prod) → rejet fail-closed |
| `hmac` | `str` (SHA-256 hex sur JSON canonique) | Oui | Intégrité inter-processus (`cle_integrite_hmac`, `app/forge_state_manager.py:56-58`) | Absent ou signature non concordante → `DEGRADED_SILENT_GLAND` |
| `signals` | `dict[str, SignalEntry]` | Oui | Instantané des signaux sources horodatés | Absent ou non-dict → `DEGRADED_SILENT_GLAND` |
| `policy_envelope` | `PolicyEnvelope` | Oui | Enveloppe pré-arbitrée lue par `ForgeOrchestrator.run()` | Re-vérifiée contre `HARD_CAPS` et les signaux critiques ; si incohérente → `DEGRADED_SILENT_GLAND` |

#### C. Schéma normatif — Entrée de signal (`signals.<signal_id>`)

| Champ | Type & Domaine | Requis | Rôle (priorité, TTL, provenance, politique) | Validation & repli fail-closed |
|---|---|---|---|---|
| `polarity` | `"inhibitor" \| "activator"` | Oui | Sens de régulation ; les deux polarités ne s'additionnent jamais | Valeur hors enum → entrée traitée `UNKNOWN` |
| `priority` | `int ∈ {0, 1, 2}` | Oui | Rang lexicographique strict : **`0`** = inhibiteur dur/critique, **`1`** = inhibiteur gradué, **`2`** = activateur | Incohérence `(polarity, priority)` → rejet de l'entrée |
| `severity` | `"hard" \| "soft"` | Oui | `hard` impose un court-circuit (`priority=0`), `soft` borne l'enveloppe (`priority=1` ou `2`) | Si `polarity="inhibitor"` et `severity` absent → `hard` |
| `critical` | `bool` | Oui | Marque un capteur vital dont la péremption verrouille le système | Absent sur inhibiteur `P0` → considéré `true` |
| `level` | `float ∈ [0.0, 1.0] \| null` | Oui | Intensité normalisée (ou `null` si capteur muet/illisible) | Hors `[0, 1]` ou `NaN` → `state="UNKNOWN"` |
| `emitted_at` | `float` (epoch UTC s) | Oui | Horodatage d'émission réelle par la source | Absent, `NaN` ou `> now + 5 s` → `state="UNKNOWN"` |
| `ttl_s` | `int` (`10..600`) | Oui | Durée de validité maximale par famille | Si `now - emitted_at > ttl_s` → `STALE`, évalué comme `UNKNOWN` |
| `state` | `"FRESH" \| "STALE" \| "UNKNOWN"` | Oui | État publié, **toujours recalculé côté lecteur** avec `now` | Jamais cru aveuglément : si âge > `ttl_s`, forcé à `UNKNOWN` |
| `fail_policy` | `"fail_closed" \| "fail_open"` | Oui | Aligné sur `app/forge_signal_coupling.py:85-86` | `fail_closed` obligatoire pour tous les inhibiteurs critiques (`P0`) |
| `provenance.module` | `str` (nom de module) | Oui | Module producteur (`forge_resource_manager`, `forge_endocrine`, …) | Absent → rejet à l'ingestion |
| `provenance.signal_ref` | `str` | Oui | Identifiant de la source amont (hormone, sonde, métrique) | Absent → `"UNSPECIFIED"` rejeté pour `P0` |
| `provenance.ring` | `int ∈ {0, 1, 2}` | Oui | `IntegrityRing` vérifié par `is_at_least()` à l'écriture | `3` (`COLLAB`) ou `4` (`UNTRUSTED`) → **rejet absolu** |

#### D. Schéma normatif — Enveloppe de décision (`policy_envelope`)

| Champ | Type & Domaine | Plafond dur nominal | Valeur `DEGRADED_SILENT_GLAND` | Effet direct dans `ForgeOrchestrator.run()` |
|---|---|---|---|---|
| `regime` | `"NORMAL" \| "CONSTRAINED" \| "LOCKED" \| "DEGRADED_SILENT_GLAND"` | `"NORMAL"` | `"DEGRADED_SILENT_GLAND"` | Inscrit dans `OrchestratorResult.gate_summary` (L717), jamais maquillé |
| `effective_priority` | `int ∈ {0, 1, 2}` | `2` | `0` | Indique la classe la plus prioritaire ayant fixé l'enveloppe |
| `max_silos_allowed` | `int ∈ [1, 3]` | `3` | `1` | Tronque `silo_views` selon `INFRA → LOGIC → PAYLOAD` (L686) |
| `max_mitosis_depth` | `int ∈ [0, 2]` | `2` (standard `1`) | `0` | Bloque toute ré-entrée / sous-décomposition si `depth >= max` |
| `allow_parallel` | `bool` | `true` | `false` | Si `false`, court-circuite Go-dispatcher `:8779` et `ThreadPoolExecutor` (L540-591) |
| `allow_cloud` | `bool` | `true` (si quota sain) | `false` | Force l'inférence locale `laforge-qwen:latest` |
| `allow_cascade` | `bool` | `false` par défaut | `false` | Interdit toute escalade multi-niveaux ou basculement en chaîne |
| `dominant_inhibitors` | `list[str]` | `[]` | `["silent_gland"]` | Traçabilité des inhibiteurs actifs ayant abaissé les plafonds |
| `unknown_critical` | `list[str]` | `[]` | `["snapshot"]` | Liste les capteurs critiques absents/périmés ayant verrouillé le régime |

#### E. Catalogue normatif des signaux cibles (priorité, TTL, provenance, ring, effet fail-closed)

| `signal_id` | Priorité | Polarité / Sévérité | `ttl_s` | Provenance (`module : signal_ref`) | Ring min écriture | Si périmé / absent (`UNKNOWN`) | Effet sur `policy_envelope` si actif |
|---|---|---|---|---|---|---|---|
| `ram_pressure` | **`P0`** | `inhibitor` / `hard` (`critical=true`) | `30 s` | `forge_resource_manager : get_snapshot().ram_pct` | `SYSTEM (0)` | **Verrou (`LOCKED`)** | Si RAM > 85 % ou dispo < 4 Go : `silos=1, depth=0, parallel=False, cloud=False, cascade=False` |
| `cpu_pressure` | **`P0`** | `inhibitor` / `hard` (`critical=true`) | `30 s` | `forge_resource_manager : get_snapshot().cpu_pct` | `SYSTEM (0)` | **Verrou (`LOCKED`)** | Si CPU > 90 % : `silos=1, depth=0, parallel=False, cascade=False` |
| `lane_capacity` | **`P0`** | `inhibitor` / `hard` (`critical=true`) | `30 s` | `forge_lane_admission : admettre_tache_lourde` | `SYSTEM (0)` | **Verrou (`LOCKED`)** | Si `en_vol >= 3` : `silos=1, depth=0, parallel=False, cascade=False` |
| `intention_drift` | **`P0`** | `inhibitor` / `hard` (`critical=true`) | `120 s` | `forge_intention_gate : intention_gate:drift` | `SYSTEM (0)` | **Verrou (`LOCKED`)** | Si dérive bloquante (`mode=error`) : `silos=1, depth=0, parallel=False, cascade=False` |
| `quota_cortisol` | **`P1`** | `inhibitor` / `soft` | `600 s` | `forge_endocrine : CORTISOL_QUOTA_CLOUD` | `SYSTEM (0)` / `DEV (1)` | Traité `CONSTRAINED` (`allow_cloud=False`) | Si `level > 0.6` : `allow_cloud=False`, `allow_cascade=False` |
| `ram_noradrenaline` | **`P1`** | `inhibitor` / `soft` | `120 s` | `forge_endocrine : NORADRENALINE_PRESSION_RAM` | `SYSTEM (0)` / `DEV (1)` | Traité prudent (`parallel=False`) | Si `level > 0.5` : `max_silos_allowed <= 2`, `allow_parallel=False` |
| `hub_pressure` | **`P1`** | `inhibitor` / `soft` | `180 s` | `forge_endocrine : ADRENALINE_HUB_PRESSURE` | `SYSTEM (0)` / `DEV (1)` | Ignoré sur hausse, pas de levée de frein | Si `level > 0.5` : `max_silos_allowed <= 2`, `max_mitosis_depth <= 1` |
| `frustration_cortisol` | **`P1`** | `inhibitor` / `soft` | `600 s` | `forge_endocrine : CORTISOL_FRUSTRATION` | `SYSTEM (0)` / `DEV (1)` | Pas de levée de frein | Si `level > 0.5` : `max_mitosis_depth = 0`, `allow_cascade=False` |
| `threat_salience` | **`P1`** | `inhibitor` / `soft` | `120 s` | `forge_endocrine : threat_salience` | `SYSTEM (0)` / `DEV (1)` | Pas de levée de frein | Si `level > 0.5` : `max_silos_allowed <= 2`, `allow_cloud=False` |
| `task_salience` | **`P2`** | `activator` / `soft` | `120 s` | `forge_endocrine : reward_salience` | `TRUSTED (2)` | **`0.0` (aucune ouverture)** | Demande jusqu'à 3 silos / `depth <= 1` **uniquement dans l'enveloppe résiduelle `P0`/`P1`** |
| `dopamine_success` | **`P2`** | `activator` / `soft` | `180 s` | `forge_endocrine : DOPAMINE_SUCCESS` | `TRUSTED (2)` | **`0.0` (aucune ouverture)** | Autorise le parallélisme si aucun `P0`/`P1` ne le restreint |

#### F. Exemple d'instantané JSON conforme au schéma v1.0

```json
{
  "schema_version": "1.0",
  "seq": 4821,
  "published_at": 1795628400.12,
  "snapshot_ttl_s": 60,
  "publisher": "forge_morphogen_gland",
  "publisher_ring": 0,
  "hmac": "<sha256_hex>",
  "signals": {
    "ram_pressure": {
      "polarity": "inhibitor",
      "priority": 0,
      "severity": "hard",
      "critical": true,
      "level": 0.62,
      "emitted_at": 1795628395.0,
      "ttl_s": 30,
      "state": "FRESH",
      "fail_policy": "fail_closed",
      "provenance": {
        "module": "forge_resource_manager",
        "signal_ref": "get_snapshot:ram_pct",
        "ring": 0
      }
    },
    "quota_cortisol": {
      "polarity": "inhibitor",
      "priority": 1,
      "severity": "soft",
      "critical": false,
      "level": 0.68,
      "emitted_at": 1795628200.0,
      "ttl_s": 600,
      "state": "FRESH",
      "fail_policy": "fail_closed",
      "provenance": {
        "module": "forge_endocrine",
        "signal_ref": "CORTISOL_QUOTA_CLOUD",
        "ring": 0
      }
    },
    "intention_drift": {
      "polarity": "inhibitor",
      "priority": 0,
      "severity": "hard",
      "critical": true,
      "level": 0.0,
      "emitted_at": 1795628390.0,
      "ttl_s": 120,
      "state": "FRESH",
      "fail_policy": "fail_closed",
      "provenance": {
        "module": "forge_intention_gate",
        "signal_ref": "intention_gate:drift",
        "ring": 0
      }
    },
    "task_salience": {
      "polarity": "activator",
      "priority": 2,
      "severity": "soft",
      "critical": false,
      "level": 0.65,
      "emitted_at": 1795628380.0,
      "ttl_s": 120,
      "state": "FRESH",
      "fail_policy": "fail_open",
      "provenance": {
        "module": "forge_endocrine",
        "signal_ref": "reward_salience",
        "ring": 2
      }
    }
  },
  "policy_envelope": {
    "regime": "CONSTRAINED",
    "effective_priority": 1,
    "max_silos_allowed": 3,
    "max_mitosis_depth": 1,
    "allow_parallel": true,
    "allow_cloud": false,
    "allow_cascade": false,
    "dominant_inhibitors": ["quota_cortisol"],
    "unknown_critical": []
  }
}
```

### 4.2 TTL et péremption — invariant : `périmé = INCONNU, jamais sain`

- **Horodatage obligatoire :** chaque signal porte `emitted_at` (epoch UTC secondes) et `ttl_s` borné par famille (cf. tableau §4.1.E) :
  - Vitaux hôte (`ram_pressure`, `cpu_pressure`, `lane_capacity`) : `ttl_s = 30 s` (aligné sur le cycle de `forge_inspector` et 3× le `CPU_SAMPLER_MAX_AGE_S = 10 s` de `app/forge_lane_admission.py:74`) ;
  - Pression hub / dérive / saliences (`ADRENALINE_HUB_PRESSURE`, `intention_drift`, `threat_salience`, `reward_salience`) : `ttl_s = 120–180 s` (`app/forge_endocrine.py:170-171`, `app/forge_health_diagnostic.py:2626`) ;
  - Budget/quota (`CORTISOL_QUOTA_CLOUD`, `CORTISOL_FRUSTRATION`) : `ttl_s = 600 s` ;
  - Enveloppe globale de la glande : `snapshot_ttl_s = 60 s`.
- **Évaluation côté lecteur (alignée sur `app/forge_health_diagnostic.py:1768-1805` et `app/forge_signal_atlas.py:608-615`) :**
  - Si `now - emitted_at > ttl_s`, ou `emitted_at` absent/non fini/`> now + 5 s`, ou source illisible → `state = "UNKNOWN"` (les signaux expirés sont étiquetés `STALE` pour le diagnostic mais **évalués comme `UNKNOWN` par la décision**).
  - **Asymétrie fail-closed :**
    - Un **inhibiteur critique `P0`** (`ram_pressure`, `cpu_pressure`, `lane_capacity`, `intention_drift`) en état `UNKNOWN` **ne vaut jamais `0.0`** : il verrouille la politique (`regime = "LOCKED"`, interdit la mitose et le parallélisme).
    - Un **activateur `P2`** en état `UNKNOWN` vaut **`0.0` d'activation** : il ne peut jamais ouvrir de silo ni lever de frein.

### 4.3 Dominance `inhibiteur > activateur`

Les deux polarités ne sont **jamais additionnées algébriquement** (aucune somme d'activateurs ne peut annuler ou voter contre un inhibiteur). La résolution suit un ordre lexicographique strict sur `priority` (`P0 < P1 < P2`) :

1. **`P0` — Inhibiteur dur (`polarity="inhibitor", severity="hard"`) ou capteur critique `UNKNOWN`** (`RAM > 85 %` ou dispo `< 4 Go`, `CPU > 90 %`, `en_vol_lourdes >= plafond`, `intention_drift` en mode `error`, glande périmée) :
   - Court-circuit immédiat → `regime = "LOCKED"` (ou `"DEGRADED_SILENT_GLAND"`), `effective_priority = 0`, `max_silos_allowed = 1`, `max_mitosis_depth = 0`, `allow_parallel = False`, `allow_cloud = False`, `allow_cascade = False`.
2. **`P1` — Inhibiteur gradué (`polarity="inhibitor", severity="soft"`)** (`quota_cortisol > 0.6`, `ram_noradrenaline > 0.5`, `hub_pressure > 0.5`, `frustration_cortisol > 0.5`, `threat_salience > 0.5`) :
   - Abaisse les plafonds de l'enveloppe (`regime = "CONSTRAINED"`, `effective_priority = 1`, `allow_cloud = False` dès cortisol quota actif ; `max_silos_allowed` réduit de 3 → 2 ou 1 selon palier ; `allow_parallel = False` sous pression RAM/CPU).
   - **Invariant de dominance :** aucun activateur `P2` ne peut relever un plafond abaissé par un inhibiteur `P0` ou `P1` actif.
3. **`P2` — Activateur (`polarity="activator"`)** (`task_salience` / `reward_salience`, `dopamine_success`) :
   - Opère **uniquement à l'intérieur** de l'enveloppe résiduelle laissée par `P0` et `P1`, sans jamais dépasser les plafonds durs (§4.6).

### 4.4 Ring minimal d'écriture (jamais `UNTRUSTED`)

Aligné sur `IntegrityRing` (`app/forge_integrity.py:102-125`, convention Nokido : ring inférieur = plus de droits, vérifié uniquement via `is_at_least(ring, required)`, L161-170) :

| Opération sur la glande | Ring minimal requis (`is_at_least`) | Acteurs autorisés | Acteurs interdits |
|---|---|---|---|
| Publication de l'état agrégé (`morphogen_state.json`) | **`SYSTEM (0)`** | Organes internes du cœur (glande / homéostasie / diagnostic) | `DEV`, `TRUSTED`, `COLLAB`, `UNTRUSTED` (sauf tests isolés en `DEV (1)` sur chemin redirigé) |
| Écriture d'un **`INHIBITOR` (`P0`/`P1`)** ou extinction active (`level = 0.0`) | **`SYSTEM (0)`** (tolérance **`DEV (1)`** pour `P1` en maintenance tracée) | Capteurs du corps (`forge_lane_admission`, `forge_health_diagnostic`, `forge_endocrine`, `forge_intention_gate`, `forge_resource_manager`) | `TRUSTED (2)`, `COLLAB (3)`, **`UNTRUSTED (4)`** |
| Écriture d'un **`ACTIVATOR` (`P2`)** | **`TRUSTED (2)`** | Workflows TUI / orchestrateurs authentifiés (`SYSTEM`, `DEV`, `TRUSTED`) | `COLLAB (3)`, **`UNTRUSTED (4)`** |
| Lecture de `policy_envelope` (résumé non sensible) | **`UNTRUSTED (4)`** (lecture seule) | Tout consommateur, dont `forge_orchestrator` | — |

- **Règle absolue :** tout appel d'écriture provenant de `UNTRUSTED (4)` ou `COLLAB (3)` (ou sans jeton/provenance vérifiable) est **rejeté fail-closed** et journalisé (protection contre l'injection de faux activateurs déclenchant une mitose DoS ou l'extinction frauduleuse d'un inhibiteur).
- **Intégrité inter-processus :** la publication de `morphogen_state.json` porte un HMAC calculé avec `cle_integrite_hmac` (`app/forge_state_manager.py:56-58`) ; un HMAC invalide ou absent en production classe l'instantané en `UNKNOWN` → mode dégradé.

### 4.5 Mode dégradé déterministe si la glande se tait

- **Déclencheurs (tous équivalents, zéro ambiguïté) :**
  - fichier d'état absent, illisible ou JSON invalide ;
  - `schema_version` incompatible ou champs requis manquants ;
  - HMAC invalide ;
  - `now - published_at > snapshot_ttl_s` (glande muette / figée) ;
  - exception quelconque lors de la lecture.
- **Profil déterministe unique imposé à `ForgeOrchestrator` :**
  - **`regime = "DEGRADED_SILENT_GLAND"`** (inscrit dans `OrchestratorResult.gate_summary`, jamais maquillé en `"NORMAL"`) ;
  - **`effective_priority = 0`** ;
  - **`max_silos_allowed = 1`** (1 seul silo local, sans segmentation multi-silos) ;
  - **`max_mitosis_depth = 0`** (aucune sous-décomposition récursive) ;
  - **`allow_parallel = False`** (aucun appel au Go-dispatcher `:8779`, aucun `ThreadPoolExecutor` multi-silos) ;
  - **`allow_cloud = False`**, **`allow_cascade = False`** (aucun basculement ni escalade vers le cloud ; modèle local unique `laforge-qwen:latest`).
- **Garantie :** zéro retry bloquant, zéro appel réseau supplémentaire, comportement reproductible et testable par NR.

### 4.6 Plafonds durs (invariants non contournables)

Ces plafonds sont des constantes de garde dans le code consommateur (`forge_orchestrator`) ; même si la glande publie des valeurs supérieures ou tous les activateurs à `1.0`, le consommateur applique `min(hard_cap, gland_value)` :

| Invariant | Plafond dur cible | Ancrage existant dans Nokido |
|---|---|---|
| Profondeur de mitose (`HARD_MAX_MITOSIS_DEPTH`) | **`2`** (0 en dégradé, 1 en régime standard 1-couche, 2 max absolu si sous-silo autorisé) | Empêche toute récursion infinie de décomposition |
| Silos par requête (`HARD_MAX_SILOS_PER_RUN`) | **`3`** | Aligné sur `SILO_CONFIGS` (`INFRA`, `LOGIC`, `PAYLOAD`, `app/forge_orchestrator.py:48-83`) |
| Silos / tâches lourdes simultanés hôte (`HARD_MAX_HEAVY_IN_FLIGHT`) | **`3`** | Aligné sur le plafond par défaut `lim = 3` de `app/forge_lane_admission.py:1065,1075` |
| Spawns cumulés par mission (`HARD_MAX_SPAWNS_PER_MISSION`) | **`6`** | Borne l'arbre total en cas de profondeur 2 (`1 + 2 + 3` ou `3 × 2`) |
| Timeout par silo (`HARD_SILO_TIMEOUT_S`) | **`55 s`** | Existant (`app/forge_orchestrator.py:86`) |
| Timeout réconciliateur (`HARD_RECONCILER_TIMEOUT_S`) | **`90 s`** | Existant (`app/forge_orchestrator.py:333`) |

### 4.7 Branchement sur `forge_orchestrator` SANS appel bloquant

Le découplage **Producteur (hors chemin chaud) / Consommateur (lecture passive)** garantit que `ForgeOrchestrator.run()` (`app/forge_orchestrator.py:477-730`) ne subit **jamais** de latence d'audit, de verrou SQLite ni d'appel réseau :

1. **Côté Producteur (asynchrone, hors chemin chaud) :**
   - Une boucle périodique existante (sampler `forge_resource_manager` ou cycle `forge_homeostasis_orchestrator` / `forge_health_diagnostic`, cadence 15–30 s) collecte les signaux déjà produits :
     - vitaux instantanés via `forge_resource_manager.get_snapshot()` ;
     - capacité lourde via `forge_lane_admission` ;
     - hormones vivantes via `forge_endocrine.releve_lecture_seule()` (`mode=ro`, `app/forge_endocrine.py:594-622`) ;
     - dérives d'intention récentes via `forge_intention_journal`.
   - Elle calcule `policy_envelope` selon le schéma §4.1 et la hiérarchie §4.2–§4.6, puis publie `sandbox/morphogen_state.json` par **écriture atomique** (`.tmp` → `os.replace()`, motif `app/forge_state_manager.py:323-325`, **sans `FileLock` côté lecteur**).
2. **Côté Consommateur (`ForgeOrchestrator.run()`, `app/forge_orchestrator.py:493-540`) :**
   - **Point d'insertion unique :** juste après `_lazy_init()` et le dry-run de `MetaCognitionGate` (L494-520), **avant** `PromptSegmenter.segment()` (L535) et le dispatch des silos (L540).
   - **Lecture strictement passive et bornée (< 1 ms) :**
     - lit le fichier `sandbox/morphogen_state.json` (avec cache intra-processus indexé sur `(mtime_ns, size)` pour éviter même le parsing JSON quand l'état n'a pas changé) ;
     - vérifie `schema_version` + HMAC + `now - published_at <= snapshot_ttl_s` + présence et fraîcheur des capteurs critiques `P0` ;
     - applique `min(hard_cap, policy_envelope)` et bascule immédiatement sur `DEGRADED_SILENT_GLAND` si absent/périmé/invalide ;
     - **interdits stricts dans `run()` :** aucun appel HTTP/MCP vers le hub, aucune connexion `sqlite3.connect()`, aucun `psutil.cpu_percent(interval=...)`, aucun `subprocess`, aucun `FileLock` bloquant.
   - **Effet direct dans `run()` :**
     - `allow_parallel = False` ou `max_silos_allowed == 1` → saute le Go-dispatcher `:8779` (L540-591) et l'exécution parallèle, ne lance qu'un seul silo local (`laforge-qwen:latest`) ;
     - `max_silos_allowed < len(silo_views)` → tronque déterministiquement selon l'ordre canonique (`INFRA`, `LOGIC`, `PAYLOAD`, L686) ;
     - `mitosis_depth >= effective_max_depth` → interdit toute ré-entrée / sous-délégation ;
     - inscrit `{"regime", "effective_priority", "snapshot_age_s", "dominant_inhibitors", "unknown_critical", "effective_max_silos", "effective_max_depth"}` dans `OrchestratorResult.gate_summary` (L717).
3. **Observabilité dans l'atlas existant (sans inventer un 5e capteur) :**
   - Déclarer les signaux morphogènes dans `app/forge_signal_coupling.SIGNAUX` (avec leur `policy` `fail_closed`/`fail_open`) ;
   - Le producteur appelle `emit_signal()` (`app/forge_signal_coupling.py:310-367`) à la publication ; le consommateur enregistre `observe_signal()` / `transduce_signal()` de façon non bloquante (ou en fin de `run()`, hors verrou critique) lorsque l'enveloppe modifie effectivement `max_silos_allowed` ou `allow_parallel`, afin que `app/forge_signal_atlas.flux()` puisse constater `effet = OUI` et détecter tout récepteur leurre (`DECOY_LECTEUR_PASSIF`).
