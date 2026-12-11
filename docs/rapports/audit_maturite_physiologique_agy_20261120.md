# Audit contradictoire : maturité physiologique de Nokido et transition vers une régulation distribuée

**Date** : 2026-11-20  
**Rôle** : Contradicteur (audit en lecture seule du worktree `antigravity_0746a41df18b`, sans requête RAG, sans modification de code, sans exécution shell)  
**Cible examinée** : `forge_homeostasis_orchestrator.py`, `forge_viable_system.py`, `forge_endocrine.py` / `forge_hormones.py` / `forge_endocrine_system.py` / `forge_nervous_system.py`, `forge_proprioception.py`, `forge_active_inference.py` / `forge_active_inference_agent.py`, `tools/forge_organ_pulse.py`, `tools/forge_coagulation.py` / `forge_coagulation_cascade.py`, `forge_snn_router.py` (`SNNRouter`) / `forge_snn_monitor.py`, `forge_resource_manager.py`, `forge_semantic_firewall.py`, `forge_critical_events.py`, `forge_loop_sentinel.py`, `forge_cardiac_node.py`, `forge_subjective_time.py`, `docs/INTEROCEPTION_ENDPOINTS_PLAN.md`, `docs/CYBERNETIC_ORGANIZATION_VSM.md`.

> **Conventions de preuve** :  
> - `DECLARE` : présent dans une doc, un docstring, un registre de déclaration (`RECEPTORS`, `SIGNAUX`) ou une configuration.  
> - `OBSERVE` : appel et appelant/appelé vérifiés dans le code source lu (`fichier:ligne`).  
> - `PROUVE` : couvert par un test ou un journal explicitement lu et cité.  
> - `INTROUVABLE` : fichier ou symbole non trouvé au chemin attendu (`app/forge_coagulation.py`, `logs/coagulation.log`, hormone `ADENOSINE`).

---

## Synthèse exécutive du contradicteur

La thèse externe (*« Nokido reste un système autonomique piloté par un superviseur central et un cycle périodique MAPE ; il faudrait des réflexes locaux dans chaque organe, des signaux endocriniens gradués à décroissance, de l'allostasie, une perception temporelle par réseau impulsionnel, une immunité autonome »*) **arrive avec plusieurs mois de retard sur une partie du code, tout en touchant juste sur le cœur du problème de câblage**.

- **Ce qu'elle manque (déjà présent)** : Nokido dispose déjà de réflexes locaux rapides hors cycle MAPE (`forge_loop_sentinel` en thread/async watchdog, `forge_semantic_firewall.pre_flight`, `forge_resource_manager._sampler_loop` à 3 s et régulation Hamilton/insuline/noradrénaline), d'un bus endocrinien SQLite **gradué, borné, multi-source et à décroissance exponentielle** (`forge_endocrine.py`), d'un nœud sinusal qui diffuse un pouls adaptatif (`forge_cardiac_node.py`), d'une perception du tempo subjectif (`forge_subjective_time.py`), et de prémices d'anticipation (`forge_active_inference.py`, `FlowRegulator._prediction_error_factor`, `forge_circadian.py`).
- **Ce qu'elle voit juste (confirmé dans le code)** : l'immunité adaptative (`forge_immune_adaptive.check_request`) n'est **jamais appelée en production**, des boucles annoncées fermées sont **cassées en silence** (`forge_motivation.reward`/`punish` appellent `release(..., metadata=...)` au lieu de `meta=...` et échouent par `TypeError` ; `forge_rag_warmup.warmup_rag` calcule `batch_size` sous `TSH`/`INSULIN` puis appelle `_warmup_app_index()` sans le transmettre), des signaux restent **orphelins** (`ADRENALINE_HUB_PRESSURE`, `melatonin`, `reward_salience`, `agency_dopamine`, `CORTISOL_EPISTEMIC` sans effecteur système), et le contrôle VSM (`forge_viable_system.loop_status`) confond **importabilité de module** et **fermeture de boucle**.

---

## Q1 — Boucles de régulation réellement opérationnelles (`capteur → décision → effecteur → effet constaté`)

Ne sont retenues ici que les boucles où chaque maillon (capteur, décision, effecteur, et changement effectif de comportement) a été vérifié dans le code.

| Boucle | Capteur | Décision | Effecteur | Effet constaté | État & Preuve |
|---|---|---|---|---|---|
| **1. Pression RAM → Hamilton & exécuteurs** | `forge_resource_manager._sample_once()` + `_noter_ram_fenetre()` (plancher 60 s) dans `_sampler_loop` (`L2188-2202`, 3 s) | `palier_pression_ram()` (`L6139-6156`) + `regulation_hamilton_ram()` (`L6175`) dans `_regulation_hamilton_tick()` (`L6273-6354`) | (a) `_ordre_superviseur(svc, "sleep"/"wake")` ; (b) `publier_palier_pression()` (`L6159-6172`) → `NORADRENALINE_PRESSION_RAM` lue par `tools/forge_task_executor.py::_palier_pression()` (`L519-535`) | Suspension des services différables ; exécuteur double son intervalle (`RALENTISSEMENT`, `L543-545`), cesse de réclamer (`GENE`, `L538-540`), gèle la délégation (`DETRESSE`, `L585-592`). | **OBSERVE** (code complet + trace `forge_signal_coupling` L505-516 ; note : `logs/coagulation.log` **INTROUVABLE**, exécution live non sondable en lecture seule). |
| **2. Cortisol budget/frustration → durcissement seuils & routage local** | `forge_econome.govern_budget()` (`L77-102`) + `forge_health_diagnostic._release_hormones_from_audit()` (`L2541-2549`) → `CORTISOL_QUOTA_CLOUD` | `forge_llm_router.py` (`L1616-1626`, `>0.5`) ; `forge_internal_sampling._budget_pressure()` (`L59-77`, `>=0.5`) ; `forge_orchestration_gate.learn_adjust()` (`L206-207`) ; `forge_resource_manager.should_throttle()` (`L2708-2713`, `>=0.85`) | Filtrage chaîne LLM vers slots locaux+`gemini_cli` ; `force_local=True` ; exclusion `Lane.CLOUD` ; abaissement des seuils RAM/CPU/GPU de `CORTISOL_TIGHTEN_PTS`. | Moins de sorties cloud payantes et throttling anticipé au spawn. *(Limites : l'appel MCP `ask` direct contourne `should_throttle`, cf. `INTEROCEPTION_ENDPOINTS_PLAN.md:207` ; et l'émetteur `forge_motivation.punish` est cassé pour `CORTISOL_FRUSTRATION`, seul `forge_organ_pulse` l'émet encore.)* | **PROUVE** (tests unitaires/NR : `tests/nr/test_endocrine_multisource_nr.py:59-96`, `tests/test_internal_sampling.py:104`, `tests/test_should_throttle_disk.py:22`). |
| **3. Menace & surprise → vigilance homéostatique (`tau` nouveauté)** | `forge_semantic_firewall.pre_flight()` (`L756` → `_voie_basse_amygdale` `L652-664`) + `forge_critical_events.persist()` (`L253` → `_voie_haute_amygdale` `L188-203`) + `forge_active_inference.recent_surprise()` (`L458-495`) | `forge_homeostasis_orchestrator.FlowRegulator.get_dynamic_threshold()` (`L209-260`) via `_endocrine_factor()` (`threat_salience`/`cortisol`, `+0..50%`) et `_prediction_error_factor()` (`0.6..1.0`) | `AugmentedNovelty.set_threshold(tau)` dans `tick()` (`L525`, `L535`) | Module la sensibilité du détecteur d'anomalies vectorielles. *(Mais `FlowRegulator` ne tourne qu'au tick de 5 min de l'orchestrateur.)* | **PROUVE** (`tests/nr/test_amygdale_raccordee_nr.py:27-66`, `tests/test_homeostat_adaptive_thresholds.py:47-71`, `tools/forge_organ_loop_test.py:189-206`). |
| **4. Gel event-loop hub → diagnostic & auto-redémarrage** | `forge_loop_sentinel._monitor()` (`L96-135`) + `_kill_watchdog()` (`L202-244`) lancés par `tools/nokido_hub.py` (`L7423`) | `faulthandler.dump_traceback_later()` sur `lag > threshold` ; `stale >= kill_after_s` dans `_kill_watchdog` | Dump stack dans `logs/loop_lag.log` + `os._exit(1)` pour respawn superviseur | Tue un hub gelé pour permettre le redémarrage sans intervention humaine. | **OBSERVE** (appel dans `tools/nokido_hub.py:7423` ; `tools/tmp_loop_kill_proof.py:4` non lu in extenso, donc déclaré **OBSERVE** ici). |
| **5. Embolie / incidents critiques → coagulation & remédiation bornée** | `tools/forge_organ_pulse.pulse()` / `forge_homeostasis_orchestrator._algedonic_signals()` (`L443-515`) → `forge_critical_events.persist()` | `tools/forge_coagulation.coagulate()` (`L316-401`) : `_triage()`, période réfractaire `_REFRACTAIRE`, verrou humain `is_human_locked()` | `forge_remediation.run_remediation_cycle()` (si `armed`) + `_soigner_integrite()` + `alerter_owner()` + `DOPAMINE_SUCCESS` | Consomme la file critique, évite les tempêtes de soins (réfractaire), agrège l'alerte owner. | **PROUVE** (`tests/nr/test_coagulation_digestion_nr.py`, `tests/nr/test_coagulation_inhibiteur_refractaire_nr.py`, `tests/nr/test_coagulation_soin_integrite_nr.py`, `tests/nr/test_coagulation_escalade_porte_la_cause_nr.py` vus dans le digest recon). |
| **6. Transe RSI (`CYTOKINE_RSI`) ↔ léthargie de la soif** | `tools/forge_self_patcher.transe_de_guerison()` (`L787-808`) émet `CYTOKINE_RSI=1.0` (et `0.0` en `finally`) | `forge_epistemic_veille.corps_sous_tension()` (`L1065-1066`) et `forge_self_patcher._mutation_autorisee()` (`L696-712`) | La soif épistémique entre en léthargie pendant l'auto-réparation ; les mutations sont autorisées hors sommeil NREM. | Évite les conflits entre veille autonome et auto-patching. | **OBSERVE** (`tools/forge_self_patcher.py:690,793`, `app/forge_epistemic_veille.py:1065`). |
| **7. Pouls cardiaque sinusal → cadence des organes** | `forge_cardiac_node.innervation()` (`L106-151`) lit `CHRONOTROPES` (`adrenaline`, `CORTISOL_FRUSTRATION`) | `periode_pour()` + `systole()` (`L166-187`) dans le daemon Wave 1 `NokidoCardiacNode` (`services.toml:355-369`) | Écrit `sandbox/cardiac_pulse.json` ; lu par `forge_heartbeat.Cadence` (`forge_homeostasis_orchestrator.py:152,891`) et `forge_m2m_protocol.py:294` | Adapte le battement commun entre `15 s` et `45 s`, avec repli autonome (échappement à 45 s) si le cœur est muet. | **PROUVE** (`tests/nr/test_cycle_cardiaque_nr.py:43-100`). |

### Boucles partiellement cassées ou leurres identifiés pendant l'audit

1. **Boucle `TSH_VECTORIZATION` / `INSULIN_VECTORIZATION` → `forge_rag_warmup.warmup_rag()` (`app/forge_rag_warmup.py:617-716`)** :  
   `warmup_rag()` lit `TSH_VECTORIZATION` et `INSULIN_VECTORIZATION`, calcule `batch_size` (doublé sous TSH, freiné de `0.5` à `0.125` sous insuline), appelle `_transduire(...)` pour signaler l'effet à `forge_signal_coupling`... **puis appelle `_asyncio.run(_warmup_app_index())` (`L705`) sans passer `batch_size`** ! Et `forge_rag_index_app.index_app_dir()` (`L278-355`) **ne possède même pas de paramètre `batch_size`**. De plus, `forge_pluripotent_workers.py` (`L91-94`, `L137-146`) a retiré `warmup_rag` au profit de `forge_embed_backfill_cool.backfill(limit=300, batch_size=32, ...)` dont le `batch_size=32` est **codé en dur** (il ne lit pas `INSULIN_VECTORIZATION`). Résultat : `INSULIN_VECTORIZATION` (émis toutes les 60 s par `forge_resource_manager._secreter_insuline`) n'a **aucun frein effectif réel** en production.
2. **Boucle `forge_motivation.reward()` / `punish()` (`app/forge_motivation.py:169-182, 231-240`)** :  
   Les deux fonctions appellent `forge_endocrine.release(..., metadata={...})` alors que la signature de `forge_endocrine.release()` (`L372-380`) accepte `meta=`, non `metadata=`. L'exception `TypeError` est capturée silencieusement dans `except Exception as exc: logger.debug(...)`. Tous les appelants (`forge_dialogue_outcome`, `forge_orchestration_gate.record_route_outcome`, `forge_trajectory`, `evolutionary_engine`) pensent émettre `DOPAMINE_SUCCESS` / `CORTISOL_FRUSTRATION`, alors qu'**aucune écriture n'a lieu**.
3. **Boucle `forge_endocrine_system.pulse_auto_conserve()` (`app/forge_endocrine_system.py:315-332`)** :  
   Possède **0 appelant** (`callers_count=0`) et un corps contenant littéralement `pass` (`if row and row[0]: pass`) à l'endroit où le mode `CONSERVE` devait être engagé.

---

## Q2 — Briques redondantes ou centralisées à tort

1. **Empilement de 4 systèmes endocriniens partiellement incompatibles** :
   - `app/forge_endocrine.py` (SQLite `endocrine_signals`, colonne `hormone`, decay exponentiel, sommation `_contrib`, `RECEPTORS`).
   - `app/forge_hormones.py` (RAM + SSE `/api/hormones/stream`, taxonomie minuscule `adrenaline`/`cortisol`/`melatonin`/`leptin` distincte des clés majuscules de `forge_endocrine`, malgré un *dual-write* à `L266-283`). Conséquence : `forge_glymphatic_gc` émet `melatonin` (minuscule) et `forge_agent_lats` émet `dopamine`/`cortisol` (minuscules), que les lecteurs de `DOPAMINE_SUCCESS` / `CORTISOL_FRUSTRATION` ne voient pas sous le même nom (hormis `_endocrine_factor` qui lit aussi `"cortisol"` et `forge_subjective_time` qui fait du substring matching).
   - `app/forge_endocrine_system.py` (états discrets `BOOST/NORMAL/CONSERVE/DEEP_SLEEP`, émet `HORMONE_FOCUS` non déclaré dans `forge_endocrine`, et pointe encore à `L76` sur `DB = ROOT / "RAG" / "embeddings.db"` — le symlink C:→V: explicitement banni dans `forge_endocrine.py:133-140` car provoquant `readonly database` hors contexte service).
   - `app/forge_nervous_system.py::get_endocrine_levels()` (`L29-50`) : code mort/cassé qui requête `WHERE name='cortisol'` sur une table où la colonne s'appelle `hormone` (`forge_endocrine.py:446`).

2. **Double coagulation** :
   - `app/forge_coagulation_cascade.py` (appelé au tick 5 min par `forge_homeostasis_orchestrator.tick`, ouvre/dissout des caillots de heartbeats et émet `ADRENALINE_HUB_PRESSURE` sans récepteur) et `tools/forge_coagulation.py` (draine `forge_critical_events`, lance `forge_remediation`, émet `DOPAMINE_SUCCESS`).

3. **Quatre routeurs et trois couches SNN non unifiés** :
   - `app/forge_routing_decision.py:9` le constate lui-même : coexistent `forge_llm_router_dt.route_with_dt`, `forge_snn_router.SNNRouter`, `app.services.intent_router`, `forge_orchestration_gate.plan_route`, `forge_cognitive_router`, `forge_spike_router.CTFSpikeRouter`.
   - `SNNRouter` (`forge_snn_router.py`) n'est actif en L1 que si un modèle pré-entraîné existe sur disque (`_snn_router` `L672-697`). `SNNMonitor` (`forge_snn_monitor.py`) n'est actif dans `forge_resource_manager._sampler_loop` (`L2226`) que si `FORGE_SNN_ENABLED=1` ou `sandbox/snn.wanted` existe ; de plus `tools/banc_snn_shadow.py:1` note la décision du 2026-09-02 : *« le SNN est un PREDICTEUR, jamais un regulateur »*.

4. **Centralisation à tort dans `forge_homeostasis_orchestrator.tick()` (cycle 5 min)** :
   - Des réactions qui devraient être **locales ou immédiates** attendent le tick de 5 min :
     - `forge_econome.run_cycle()` (`L634`) : émet `CORTISOL_QUOTA_CLOUD` toutes les 5 min au lieu d'être réévalué à l'événement de dépassement dans `forge_token_monitor` / `ask_tracked`.
     - `forge_coagulation_cascade.run_cycle()` (`L666`) et `forge_flap_journal.run_cycle()` (`L789`) : sondent au pas fixe de 5 min alors que les daemons battent à 30–90 s côté `services.toml` / `forge_cardiac_node`.
     - `FlowRegulator.inject_to_novelty()` / `get_dynamic_threshold()` (`L525`) : ne s'exécute qu'en tête de `tick()`.
     - `forge_immune_adaptive.run_cycle()` (`L674`, toutes les heures) : apprend des signatures dans `immune_antibodies` qu'aucun pare-feu ne lit.

5. **Supervision VSM purement déclarative (`forge_viable_system.py`)** :
   - `loop_status()` (`L297-312`) vérifie uniquement si `__import__("forge_videur")`, `__import__("forge_homeostasis_orchestrator")`, etc. réussissent — aucune vérification que les boucles émettent, lisent ou agissent.
   - `s5_gate_allocation()` (`L278-285`) a **0 appelant** dans tout le dépôt (`callers_count=0`).
   - `algedonic_to_police()` (`L288-294`) retourne simplement `{"action": "reevaluer_perimetre_police"}` ; le signal est persisté dans `forge_critical_events`, mais `forge_videur` ne réévalue jamais dynamiquement son périmètre à sa lecture.
   - `forge_proprioception.measure_regulation()` (`L349-386`) mesure la régulation par `needle in path.read_text()` sur 4 chaînes codées en dur (test de présence textuelle, non de transduction), doublonnant mal `forge_signal_coupling.py`.

---

## Q3 — Organes qui se régulent déjà sans superviseur (`homeostasis_orchestrator` ni `supervisor.ts`)

Ces éléments **réfutent directement** l'affirmation externe selon laquelle Nokido ne disposerait d'aucun réflexe local et attendrait partout le cycle central :

1. **`app/forge_resource_manager.py` (`_sampler_loop`, 3 s, autonome dans `NokidoMCP`)** :  
   S'auto-régule sans passer par `forge_homeostasis_orchestrator` : plancher RAM 60 s (`_noter_ram_fenetre`), sécrétion graduée d'`INSULIN_VECTORIZATION` (`_secreter_insuline` L1592), publication de `NORADRENALINE_PRESSION_RAM` (`publier_palier_pression` L6159), arbitrage local et délestage Hamilton (`_regulation_hamilton_tick` L6273), détection de dérive RSS par service (`forge_service_rss_watch` L2294), suivi des appelants de ports (`forge_port_callers` L2306), garde local `should_throttle()` (`L2666`, durcissement borné sous cortisol).
2. **`app/forge_loop_sentinel.py` (`_monitor` + `_kill_watchdog`, autonome dans le hub)** :  
   Watchdog local non bloquant sur la boucle `asyncio` du hub (`tools/nokido_hub.py:7423`), avec grâce de mise en veille Windows (`L219-220`), dump `faulthandler` en cours de gel, et `os._exit(1)` autonome si le gel dépasse `kill_after_s`.
3. **`app/forge_semantic_firewall.py` (`pre_flight`, réflexe synchrone <1 ms–ms sans orchestrateur)** :  
   Kill-switch réseau fail-closed (`L720-735`), blocage `ring <= 0` (`L739-742`), détection d'injection + stimulation immédiate voie basse de l'amygdale (`_voie_basse_amygdale`, `L756`), DLP + blocage egress cloud (`L777-805`), injection canari (`L812-818`), prédiction locale AMI (`L828-844`).
4. **`tools/forge_task_executor.py` (autonome sur le terrain)** :  
   Adapte seul sa cadence de boucle (`_intervalle_boucle` L543), suspend la réclamation (`_reclamation_permise` L538) et gèle ses délégations (`_geste_delegation` L585) directement à la lecture de `NORADRENALINE_PRESSION_RAM` avec péremption explicite (`_PALIER_PERIME_S = 300`).
5. **`tools/forge_watch_agent_worker.py` (`L174-175`)** :  
   Lit localement `forge_endocrine_system.should_pause_worker` et `get_delay_multiplier` pour se mettre en pause / ralentir sans ordre du superviseur.
6. **`app/forge_llm_router.py` (`L1616-1626`) & `app/forge_internal_sampling.py` (`L59-77`) & `app/forge_orchestration_gate.py` (`L166-222`)** :  
   Dégradent localement vers le pool local / bloquent le cloud sous `CORTISOL_QUOTA_CLOUD`, et ajustent les seuils d'escalade sous `CORTISOL_FRUSTRATION` + priors `forge_active_inference`.
7. **`app/forge_cardiac_node.py` + `app/forge_heartbeat.py::Cadence`** :  
   Le cœur ajuste sa période (`15..45 s`) selon les chronotropes sans lire `psutil`, et chaque organe perfusé suit `Cadence` avec **rythme d'échappement local à 45 s** si le cœur s'arrête (`services.toml:347-349`).
8. **`app/forge_bounded_queue.py` (`try_put` L84-95)** :  
   Libère `leptin` localement dès saturation (avec cooldown), sans polling externe.

---

## Table complète des signaux endocriniens observés

| Signal | Émetteur(s) (`fichier:ligne`) | Lecteur(s) (`fichier:ligne`) | Comportement modifié | État |
|---|---|---|---|---|
| `CORTISOL_QUOTA_CLOUD` | `app/forge_econome.py:97` ; `app/forge_health_diagnostic.py:2543` | `app/forge_llm_router.py:1616` ; `app/forge_internal_sampling.py:72` ; `app/forge_orchestration_gate.py:173` ; `app/forge_resource_manager.py:2710` ; `app/forge_persona_engine.py:272` ; `app/forge_pluripotent_workers.py:246` ; `tools/forge_organ_pulse.py:501` | Force cascade locale (`router`, `sampling`, `gate`), durcit seuils `should_throttle`, injecte directive d'économie persona, déclenche `antibody_curator` (archivé mais non lu en prod). | **PROUVE** (tests `test_endocrine_multisource_nr.py`, `test_internal_sampling.py`, `test_should_throttle_disk.py`) / **OBSERVE** sur `llm_router`, `gate`, `persona`. |
| `CORTISOL_FRUSTRATION` | `tools/forge_organ_pulse.py:1159` *(0.9 sur embolie)* ; `app/forge_motivation.py:233` *(**CASSÉ** : `metadata=` lève `TypeError`)* | `app/forge_resource_manager.py:2709` ; `app/forge_orchestration_gate.py:172` ; `app/forge_novelty_search.py:165` ; `app/forge_persona_engine.py:260` ; `app/forge_cardiac_node.py:103,129` ; `app/forge_agent_proxy.py:3845` *(flag OFF)* ; `tools/forge_organ_pulse.py:501` ; `app/forge_subjective_time.py:58` | Durcit seuils `should_throttle`, accélère l'escalade `learn_adjust`, active `is_exploration_mode`, module ton persona, accélère le cœur (poids 0.5) et dilate le tempo subjectif. *(Mais source `punish()` muette.)* | **OBSERVE** (et émetteur `motivation` cassé **OBSERVE**). |
| `DOPAMINE_SUCCESS` | `tools/forge_coagulation.py:396` ; `app/forge_motivation.py:170` *(**CASSÉ** : `metadata=` lève `TypeError`)* | `app/forge_persona_engine.py:260` ; `app/forge_pluripotent_workers.py:239` ; `app/forge_agent_proxy.py:3847` *(flag OFF)* | Directive confiance persona (`>=0.4`) ; pose `sandbox/kick_biblio_worker.signal` (`>=0.3`). *(Source `reward()` muette.)* | **OBSERVE** (et émetteur `motivation` cassé **OBSERVE**). |
| `NORADRENALINE_PRESSION_RAM` | `app/forge_resource_manager.py:6167` (via `_regulation_hamilton_tick` `L6301`, gradué `0.05..1.0`) | `tools/forge_task_executor.py:524` (`_palier_pression`, `_intervalle_boucle`, `_reclamation_permise`, `_geste_delegation`) | Cadence exécuteur ×2 (`RALENTISSEMENT`), arrêt réclamation (`GENE+`), gel délégation (`DETRESSE`). | **OBSERVE** (instrumenté `forge_signal_coupling` `L514`). |
| `TSH_VECTORIZATION` | `app/forge_health_diagnostic.py:2486` ; `app/forge_endocrine_system.py:205` (`BOOST`) | `app/forge_pluripotent_workers.py:225` (`rag_warmer` → `backfill(limit=300)`) ; `app/forge_rag_warmup.py:642` | Déclenche drainage borné de 300 chunks NULL (`OBSERVE`). Dans `warmup_rag`, double `batch_size` puis **ne le passe pas** à `_warmup_app_index()` (`L705`). | **OBSERVE** (couplage `rag_warmer`) / **OBSERVE cassé** (`warmup_rag`). |
| `INSULIN_VECTORIZATION` | `app/forge_resource_manager.py:1622` (gradué 65–78 % RAM) ; `app/forge_health_diagnostic.py:2498` (`pct>95%`) | `app/forge_rag_warmup.py:643` (seul lecteur déclaré `RECEPTORS:213`) | Calcule un facteur `0.5..0.125` sur `batch_size` et appelle `_transduire`, **mais `batch_size` n'est pas passé à `_warmup_app_index()` ni accepté par `index_app_dir()`**, et `rag_warmer` utilise `backfill(..., batch_size=32)` fixe. **Effet réel nul.** | **OBSERVE** (récepteur leurre effectif). |
| `threat_salience` | `app/forge_amygdala.py:197` ← `forge_semantic_firewall.py:661,756` + `forge_critical_events.py:198,253` | `app/forge_homeostasis_orchestrator.py:231` (`FlowRegulator._endocrine_factor`) | Relève `tau` d'`AugmentedNovelty` (`×1.0..1.5`). | **PROUVE** (`tests/nr/test_amygdale_raccordee_nr.py`, `tools/forge_organ_loop_test.py:189-206`). |
| `reward_salience` | `app/forge_amygdala.py:196-197` (quand `verdict.tag == "reward"`) | **Aucun lecteur** (absent de `RECEPTORS`) | Aucun. | **OBSERVE** (orphelin consommateur). |
| `CYTOKINE_RSI` | `tools/forge_self_patcher.py:793,808` (`1.0` puis `0.0`) | `app/forge_epistemic_veille.py:1065` ; `tools/forge_self_patcher.py:690` | Met la soif épistémique en léthargie ; autorise mutation hors sommeil NREM. | **OBSERVE** (absent de `DEFAULT_HALF_LIVES`, TTL explicite requis). |
| `CORTISOL_EPISTEMIC` | `app/forge_epistemic_veille.py:422` (`0.7` ou `0.45`) | `app/forge_subjective_time.py:58` (via `scan()` substring `"cortisol"`, déclaré `RECEPTORS:227`) | Modifie uniquement `arousal` du tempo subjectif ; aucun effecteur veille/routage. | **OBSERVE** (sans effecteur d'action). |
| `LEPTIN_MAILBOX_FULL` | `app/forge_health_diagnostic.py:2511` (`unread > 50%`) | `app/forge_pluripotent_workers.py:232` (`_action_mailbox_purger` `L157-185`) | `rapport_seulement: True` — compte seulement les messages traités éligibles, ne purge rien (délégué à `forge_log_retention`). | **OBSERVE** (observateur sans action). |
| `leptin` (bus `hormones`) | `app/forge_bounded_queue.py:170` (`try_put` saturé) | **Aucun lecteur applicatif** (endpoint/SSE seulement) | Aucun throttle producteur constaté. | **OBSERVE** (orphelin consommateur). |
| `ADRENALINE_HUB_PRESSURE` | `app/forge_coagulation_cascade.py:246` ; `app/forge_health_diagnostic.py:2525` ; `app/forge_endocrine_system.py:203` | **Aucun lecteur effecteur** (`NO_RECEPTOR_REASON:236`) ; lu par ricochet par `forge_subjective_time.py:58` (substring `"adrenaline"`) | Aucun back-pressure sur les daemons. | **OBSERVE** (orphelin assumé sans effecteur). |
| `adrenaline` (bus `hormones` + dual-write) | `app/forge_resource_manager.py:2265` (si `FORGE_SNN_ENABLED=1` ou `sandbox/snn.wanted`) | `app/forge_cardiac_node.py:103` (`CHRONOTROPES` poids `1.0`) ; `app/forge_subjective_time.py:58` ; `tools/forge_hormones_listener.py:119` (log/heartbeat) | Accélère la fréquence cardiaque (`periode_s` vers 15 s) et l'arousal subjectif. | **OBSERVE** (sous drapeau SNN opt-in). |
| `melatonin` (bus `hormones` + dual-write) | `app/forge_glymphatic_gc.py:178` (`0.6`, `receptors=["supervisor","autonomy","orchestrator"]`) | **Aucun lecteur** (`NO_RECEPTOR_REASON:243`) | Aucun. | **OBSERVE** (orphelin consommateur). |
| `cortisol` / `dopamine` (minuscules) | `app/forge_agent_lats.py:193,275` | `cortisol` lu par `forge_amygdala.py:111`, `forge_homeostasis_orchestrator.py:231`, `forge_subjective_time.py:58`, `forge_hormones_listener.py:122` ; `dopamine` affiché par `forge_anatomy_state.py:288` | `cortisol` amplifie `threat` ×1.2 (`amygdala`) et `tau` (`FlowRegulator`) ; `dopamine` sans effecteur clair hors affichage. | **OBSERVE**. |
| `agency_dopamine` | `app/forge_agency.py:105` | **Aucun lecteur** (absent `RECEPTORS` et `DEFAULT_HALF_LIVES`) | Aucun (`_warn` à l'émission). | **OBSERVE** (orphelin non déclaré). |
| `HORMONE_FOCUS` | `app/forge_endocrine_system.py:202,207` | **Aucun lecteur** (absent `RECEPTORS` et `DEFAULT_HALF_LIVES`) | Aucun (le rythme passe par `get_rhythm_status()`, pas par cette hormone). | **OBSERVE** (orphelin non déclaré). |
| `DIALOGUE_SATISFACTION` | **Aucun émetteur** (`NO_RECEPTOR_REASON:240`) | Aucun | Aucun. | **DECLARE** (réservé). |
| `oxytocin`, `insulin`, `tsh` (minuscules) | **Aucun émetteur** observé | `oxytocin` affiché par `forge_anatomy_state.py:288` | Aucun. | **DECLARE** (`forge_hormones.py:60-89`). |
| `ADENOSINE` / `adenosine` | **INTROUVABLE** dans `app/*.py`, `tools/*.py` | **INTROUVABLE** | N/A (la fatigue/rythme passe par `forge_circadian`, `forge_system_mood.fatigue_hours`, et les TTL de `forge_endocrine_system`). | **INTROUVABLE**. |

---

## Ce que la thèse externe a de juste

1. **Beaucoup de capteurs et de décisions lentes restent encore centralisés dans le tick périodique de 5 min** (`forge_homeostasis_orchestrator.tick`), notamment l'économe, la coagulation de heartbeats, le `flap_journal` et le `FlowRegulator`.
2. **Des boucles vitales restent ouvertes ou cassées en silence** :
   - Immunité adaptative non branchée en production (`forge_immune_adaptive.check_request` a 0 appelant hors `main` CLI).
   - `forge_motivation.reward`/`punish` silencieusement en échec sur `metadata=` vs `meta=`.
   - `INSULIN_VECTORIZATION` / `TSH_VECTORIZATION` dans `warmup_rag` : récepteur leurre car `batch_size` n'atteint pas `index_app_dir()`.
   - Signaux émis sans consommateur effecteur (`ADRENALINE_HUB_PRESSURE`, `melatonin`, `reward_salience`, `agency_dopamine`, `leptin`, `CORTISOL_EPISTEMIC`).
   - `pulse_auto_conserve()` est un no-op (`pass`) à 0 appelant.
3. **Absence de vraie boucle fermée VSM S5→S3 et algédonique→S5 effectrice** : `s5_gate_allocation()` a 0 appelant, `loop_status()` ne teste que `__import__()`, et `algedonic_to_police()` ne déclenche aucune réévaluation réelle côté `forge_videur`.
4. **L'allostasie (anticipation avant crise) reste partielle** : `recent_surprise()` ne module qu'un seuil `tau` dans `tick()`, et `CyberAgent.choose_action()` (`forge_active_inference_agent.py:72-80`) reste un wrapper `pymdp` sans effecteur système câblé en production (cf. aussi `INTEROCEPTION_ENDPOINTS_PLAN.md:110`).

## Ce que la thèse externe a de faux ou d'invérifiable

1. **Faux — « Absence de signaux endocriniens gradués à décroissance »** : `forge_endocrine.py` implémente déjà des niveaux scalaires continus, une demi-vie exponentielle (`0.5^(age/half_life)`), une sommation multi-glandes par source (`meta._contrib`) plafonnée à `SATURATION_CEILING=1.0`, la distinction pic vs épisode chronique (`episode_start`, `renew_count`), et l'extinction active (`level=0.0`). `CORTISOL_QUOTA_CLOUD`, `TSH_VECTORIZATION`, `INSULIN_VECTORIZATION`, `ADRENALINE_HUB_PRESSURE` (via `effort_llm`) et `NORADRENALINE_PRESSION_RAM` sont déjà gradués.
2. **Faux — « Tout dépend du cycle central MAPE »** : `forge_resource_manager._sampler_loop` (3 s), `forge_loop_sentinel`, `forge_semantic_firewall`, `forge_task_executor`, `forge_llm_router`, `forge_internal_sampling`, `forge_orchestration_gate`, `forge_watch_agent_worker` et `forge_cardiac_node` agissent déjà de manière autonome hors orchestrateur central.
3. **Faux — « Absence de perception temporelle et de substrat impulsionnel »** : `forge_cardiac_node.py` (daemon Wave 1) fournit un pouls physiologique adapté par les chronotropes ; `forge_subjective_time.py` calcule un tempo subjectif à partir de l'arousal hormonal, de l'engagement et du circadien ; et le substrat impulsionnel existe (`forge_snn_core.SpikingMLP`, `forge_snn_router.SNNRouter`, `forge_snn_monitor.SNNMonitor`), même si sa portée est volontairement limitée (prédicteur, pas régulateur, `tools/banc_snn_shadow.py:1`).
4. **Invérifiable / sans objet tel que formulé — « SNN pour la perception temporelle » et « adénosine »** : rien dans les benchmarks ou modules lus ne prouve qu'un SNN améliore la perception temporelle déjà assurée déterministiquement par `forge_cardiac_node` + `forge_subjective_time` (`0 LLM, 0 cloud`), et aucune justification mesurée ne réclame de réinventer une hormone `ADENOSINE` alors que `forge_circadian`, `forge_endocrine_system` et `forge_system_mood` couvrent déjà rythme et fatigue — l'urgence est de réparer et fermer les boucles déjà présentes.

---

## Q4 — Chemin minimal vers une régulation distribuée (sans système parallèle)

Le principe directeur est de **fermer, réparer et déporter sur l'existant** (`forge_endocrine`, `forge_signal_coupling`, `forge_semantic_firewall`, `forge_resource_manager`, `forge_viable_system`) sans ajouter de 5e bus hormonal ni de nouveau daemon.

### 5 gestes minimaux classés (priorité décroissante)

1. **Rang 1 — Réparer les deux boucles hormonales déjà câblées mais muettes/leurres (`reward/punish` et `warmup_rag/backfill`)**  
   - **Brique à étendre** :  
     - `app/forge_motivation.py` (`reward` L170, `punish` L233) : remplacer `metadata=` par `meta=`.  
     - `app/forge_rag_index_app.py::index_app_dir` + `app/forge_rag_warmup.py::warmup_rag` (L705) et `app/forge_pluripotent_workers.py::_action_rag_warmer` (L146) : propager réellement `batch_size` (ou faire moduler `batch_size` dans `backfill()` par `INSULIN_VECTORIZATION`/`TSH_VECTORIZATION`) au lieu d'ignorer la variable calculée.  
   - **Test de comportement qui le prouverait** : un test NR isolant `fe.DB` appelant `forge_motivation.reward(...)` et `punish(...)` puis vérifiant `fe.read("DOPAMINE_SUCCESS") > 0` et `fe.read("CORTISOL_FRUSTRATION") > 0` ; et un test vérifiant que sous `INSULIN_VECTORIZATION = 0.9`, la taille de lot passée à l'indexeur/backfill descend effectivement sous le nominal (ex. `32 -> 16` ou `256 -> 32`), et non un simple champ `batch_size_used` retourné à vide.

2. **Rang 2 — Brancher l'immunité adaptative déjà apprise sur le pare-feu existant (`S3*` autonome)**  
   - **Brique à étendre** : `app/forge_semantic_firewall.py::pre_flight` (L747–771) : appeler `forge_immune_adaptive.check_request(task)` (à côté de `detect_injection`, fail-open avec budget temps strict < 5 ms et cache mémoire des signatures) pour que les anticorps appris par `forge_immune_adaptive.run_cycle()` bloquent ou élèvent la vigilance en temps réel sans attendre un humain.  
   - **Test de comportement qui le prouverait** : insérer une signature connue dans une DB `immune_antibodies` temporaire, appeler `SemanticFirewall().pre_flight(...)` avec un motif correspondant non couvert par les regex statiques de `forge_prompt_guard`, et vérifier `PreFlightResult.ok is False` (ou blocage + émission `threat_salience`).

3. **Rang 3 — Unifier la lecture/écriture du rythme et supprimer la divergence de bus (`forge_endocrine_system` → `forge_db_path` + `forge_hormones`/`forge_endocrine`)**  
   - **Brique à étendre** :  
     - `app/forge_endocrine_system.py` (`_conn` L76, `pulse_auto_conserve` L315) : utiliser `forge_db_path.db_path()` au lieu de `ROOT / "RAG" / "embeddings.db"`, supprimer le `pass` mort de `pulse_auto_conserve` (ou le déprécier explicitement si non voulu) et n'émettre que des hormones déclarées dans `forge_endocrine.DEFAULT_HALF_LIVES` (retirer `HORMONE_FOCUS` non déclaré).  
     - `app/forge_hormones.py` : aligner le mapping des noms minuscules (`cortisol`, `dopamine`, `leptin`, `adrenaline`) vers les clés canoniques de `forge_endocrine` lors du dual-write (`L266-283`), et retirer/corriger `forge_nervous_system.get_endocrine_levels()` (`L29-50`).  
   - **Test de comportement qui le prouverait** : test NR avec `LAFORGE_DB` redirigé vers `tmp_path` vérifiant que `forge_endocrine_system.set_rhythm("CONSERVE")` écrit sans `OperationalError: readonly database`, et qu'un `forge_hormones.release("cortisol", 0.8)` est lu par `forge_endocrine.read(...)` au niveau attendu sans créer de clé orpheline.

4. **Rang 4 — Fermer réellement les boucles VSM `S5→S3` et `algédonique→S5` (remplacer le déclaratif de `forge_viable_system`)**  
   - **Brique à étendre** :  
     - `app/forge_pluripotent_workers.py::differentiate` (et/ou `forge_homeostasis_orchestrator.tick` avant spawn/allocation) : appeler `forge_viable_system.s5_gate_allocation(...)` avant d'exécuter un rôle non-G0.  
     - `app/forge_videur.py` (ou le consommateur dans `tools/forge_coagulation.py`) : lorsque `algedonic_to_police` escalade un signal `high`/`critical` (ex. `delivery_integrity`, `world_model_drift`), déclencher une vraie action bornée de périmètre (ex. mode dégradé / gel temporaire de délégation ou révocation de capacité non essentielle) plutôt qu'un simple dict retourné.  
     - `app/forge_viable_system.py::loop_status()` (L297) : remplacer `_has(mod)` (`__import__`) par une requête à `forge_signal_coupling.couplage()` + âge des dernières transcriptions.  
   - **Test de comportement qui le prouverait** : test NR montrant (1) qu'une allocation refusée par `forge_videur.authorize` empêche `PluripotentWorker.differentiate` d'exécuter l'action, (2) que `loop_status()` retourne `all_closed == False` quand un émetteur ou transducteur de `forge_signal_coupling` manque, même si les modules sont importables.

5. **Rang 5 — Déporter l'anticipation allostatique (`S4→S3`) sur le chemin chaud local, sans passer par le tick de 5 min**  
   - **Brique à étendre** : `app/forge_resource_manager.py::palier_pression_ram()` / `_regulation_hamilton_tick()` (cycle 3 s) et `app/forge_active_inference.py::observe_signal()` (`L118-154`) : nourrir `observe_signal("ram_pct", phase_circadienne, ram_pct)` à cadence bornée (ex. 60 s) et utiliser le z-score prédictif (`signal_z`) pour déclencher le palier `RALENTISSEMENT` par anticipation (ex. dérive rapide + surprise haute avant d'atteindre 88 %), tout en gardant les bornes dures de sûreté invariantes.  
   - **Test de comportement qui le prouverait** : test rejouant une rampe RAM simulée (de 70 % à 84 % avec pente forte vs plateau stable à 84 %) sur `_regulation_hamilton_tick` / `palier_pression_ram` étendu, montrant que la dérive rapide anticipe `RALENTISSEMENT` avant le seuil statique sans provoquer d'oscillation (hystérésis vérifiée).
