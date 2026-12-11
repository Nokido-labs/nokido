# Matrice de maturité physiologique

**Date** : 2026-11-20 · **SHA d'`alpha`** : `4b3de952d6ffc6e8a2b03e7d8a0c1f06ae4de7cc` (`4b3de952d`, « fix(couplage): hormones de saillance declarees… »).
**Décision** : `memory/decision_readme_matrice_maturite_2026-11-20.md` (owner, 20/11). **Statut** : DOC de relecture owner ; le `README.md` n'est pas modifié.

## Légende L0–L4 (reprise des audits contradictoires du 20/11)

Source : `docs/rapports/audit_physiologie_confrontation_agy_20261120.md` (échelle appliquée) et `..._claude_...` (règles de notation).

| Niveau | Nom | Définition |
|---|---|---|
| **L0** | DÉCLARÉ | Signal et émetteur présents dans le code ou un registre (`RECEPTORS`, `DEFAULT_HALF_LIVES`, `HORMONES`). |
| **L1** | ÉMIS | Produit en fonctionnement (journal ou test cité). |
| **L2** | CONSOMMÉ | Un autre organe le reçoit et le traite par un chemin d'exécution réel. Une occurrence textuelle ne compte jamais. |
| **L3** | RÉGULATEUR | Sa consommation change une décision (condition citée `fichier:ligne`). |
| **L4** | PHYSIOLOGIQUE | Effet mesuré sur l'état du corps, avant/après, attribuable au signal (test ou journal). |

Règles de notation (Claude, confrontation §0) : le niveau est le plus haut niveau atteint par une **chaîne de preuves continue** ; « L1 (câblé jusqu'à L3) » = câblé plus loin que prouvé ; L4 exige une mesure avant/après.

**Règles de cette matrice.** Chaque case = un niveau + sa preuve. Pas de preuve → `INCONNU` (jamais un niveau supposé). Quand les deux audits divergent, les deux niveaux sont donnés (**C** = Claude, **A** = AGY) avec la divergence. Les audits n'ont noté que des signaux et des boucles, pas des « familles » : les cases d'une famille que **aucun audit n'a examinée** sont `INCONNU`, y compris quand le README déclare ✅. Pour la colonne *anatomie*, `L0` = l'organe existe (fichier ou entrée `services.toml` vérifié), au sens de la définition L0.

Les 5 dimensions : **anatomie** (existe, classé) · **innervation** (reçoit ses signaux) · **régulation** (modifie son comportement) · **physiologie** (effet mesuré) · **autonomie** (tient sa fonction sans intervention centrale inutile).

Abréviations : `ORM` = `app/forge_resource_manager.py` ; `OP` = `tools/forge_organ_pulse.py` ; `HUB` = `tools/nokido_hub.py` ; `TOML` = `proxy_deno/core/services.toml` ; `CONF-C` / `CONF-A` = les deux audits de confrontation ; `AUD-C` / `AUD-A` = les deux audits du premier tour ; `NR` = test de non-régression.

---

## 1. Matrice (une ligne par ligne du tableau de statut du README)

### ANATOMY / ORGANISM

| Ligne README (déclaré) | Anatomie | Innervation | Régulation | Physiologie | Autonomie |
|---|---|---|---|---|---|
| **Strict anatomical census** ✅ | **L0** — `forge_module_census --check` déclaré par le README. Limite : le census classe `forge_homeostasis_orchestrator` en « Locomoteur/Orchestration » par mot-clé alors que la doc VSM le place en S3 (AUD-C, `organ_map_full.json:124`). | INCONNU | INCONNU | INCONNU | INCONNU |
| **CI architectural gate** ✅ | INCONNU (déclaré README, non audité) | INCONNU | INCONNU | INCONNU | INCONNU |
| **M2M memory separation** ✅ | INCONNU. Contre-indice non tranché : `forge_endocrine_system.py:76` pointe `ROOT/"RAG"/"embeddings.db"` au lieu de `forge_db_path` (CONF-A §6.2-6 ; CONF-C D12 : conséquence NON TRANCHÉE). | INCONNU | INCONNU | INCONNU | INCONNU |
| **Emergency homeostasis** ✅ (`NokidoHomeostasis` + orchestrateur) | **L0** — `forge_homeostasis_orchestrator.py` lu (`tick` l.518-867, `main` l.870-929, AUD-C) ; `forge_viable_system.py:288-294`. | **L3** — `threat_salience`/`cortisol` → `FlowRegulator._endocrine_factor` (`orchestrator:222-238`) ; **C** L3 (CONF-C §1a, intermittent : `ttl_s=120` `forge_endocrine.py:170` contre `tick` 300 s, vu ≈ 2 fois sur 5) ; **A** L3 (CONF-A §2). Accord. | **L3** — `tau_novelty` ×1,0–1,5 (`orchestrator:206-262`) ; `test_amygdale_raccordee_nr`, `test_homeostat_adaptive_thresholds` (10/10 à la passe de correction, CONF-C §0). **Algédonique S3→S5** : **C** L2 (dict rendu, `forge_viable_system.py:288-294`, `s5_gate_allocation` 0 appelant) ; **A** L1/L2 côté relais, L0 côté Police. Divergence mineure, même constat : effecteur absent. Mesure 20/11 : appelé par `orchestrator:839`, escalade persistée (`_crit_persist`), action « réévaluer le périmètre » appliquée par personne (`forge_epistemic_daemon:383`) → effecteur absent. | **Orchestrateur : L3, pas de L4** (C et A : effecteur `AugmentedNovelty` observateur, `novelty_anomaly` medium non escaladé). **Hamilton RAM** (`ORM:6273-6354`, rattachement à cette ligne = choix de lecture) : **C L4** (`lifecycle_actions.jsonl` 20/11 09:24:59Z 78,3 % → 09:33Z 69,7 % ; attribution partielle, éviction LRU ollama simultanée ; **réserve** : lignes non relues, le fichier a tourné — sans elles, C compte 2 L4) ; **A L4 en prod / L3 en NR** (`organ_pulse.log` : 3 services endormis ; `test_hamilton_detresse_non_soi_nr`). Oscillation sommeil/réveil mesurée, figée en NR le 7/11 (`test_oscillation_sommeil_reveil_nr`). | Hamilton : le sampler et Hamilton sont des **threads du hub** (`ORM:2188`, CONF-C §4-8) → pas d'arrêt par gel de la boucle asyncio, mais le régulateur vit dans le processus qui gèle. Niveau d'autonomie non noté par les audits → **INCONNU**. Orchestrateur : `tick` central 300 s (AUD-C ligne 8 « cycle central »). Actionneur manuel `hub liberer_ram` : mesures brutes dans `docs/rapports/preuve_actionneurs_ram_20261120.md` §1 (noop à 6,7 Go ; +0,76 Go ; +1,13 Go avec 5 `ws_trim`), levier en Go alors que le frein de spawn raisonne en % et CPU ; niveau non attribué → INCONNU. |
| **Sleep / circadian regulation** 🟡 | INCONNU (`forge_circadian_runner --auto` déclaré README, non audité) | INCONNU | INCONNU | INCONNU | INCONNU. Note : le sommeil Hamilton est indexé sur la RAM, pas sur le circadien. |

### COMMUNICATION

| Ligne README | Anatomie | Innervation | Régulation | Physiologie | Autonomie |
|---|---|---|---|---|---|
| **MCP** ✅ (`NokidoMCP` hub) | **L0** — `HUB` ; sentinelle armée `HUB:7422-7425` (CONF-C E7). | **Lag de boucle du hub** : **C L3 en exécution** (`forge_loop_sentinel.py:121-134` → `OP:_check_event_loop:115-152`, **autre processus, 600 s**, EMBOLIE `organ_pulse.log` 08:02Z 4157 ms … 08:42Z 10186 ms) ; **A L1** émis / **L2 lent** (600 s via pouls). Divergence de niveau : C compte le lecteur du pouls comme L3 (il décide cortisol/alerte), A le compte L2 « lent ». Les deux : **aucun lecteur décisionnel dans le processus du hub** (`stats()` `:275-277` lu seulement par `forge_stats`). | **C L3** (pouls → cortisol, **hors cible** : freine des spawns, pas les requêtes ; neutralisé `forge_sandbox_exec.py:427` ; ≈ 5 min par émission, demi-vie 3600 s `forge_endocrine.py:160`) ; **A L0** pour le réflexe local rapide. Aucun effecteur entre 300 ms et 60 s (`forge_loop_sentinel.py:88-93`, `:227`). **Mesure 20/11 de la fiche décision : NON mesuré, chantier roadmap** (le réflexe de délestage du hub, avec consigne). | **Aucun effet sur le lag** : 10186 ms à 08:42Z, 1440 ms à 10:29:48 locales (CONF-C §1b) ; résiduel `forge_authz_shadow.observer:704` (C) / `forge_sovereign_membrane.py:128` (A, lag 560 ms 10:34:13) — même classe de défaut, briques différentes. Niveau physiologie : **INCONNU** (mécanisme **ABSENT**, aucun niveau L attribué par C ; A : L0 pour le réflexe rapide). | Kill watchdog gel ≥ 60 s (`forge_loop_sentinel.py:202-244`) : **C L0 câblé jusqu'à L3** (jamais déclenché le 20/11, max 10,2 s ; 22 kills passés **décrits en commentaire** `HUB:7431-7438`, journal non relu) ; **A L3**. Divergence : A n'exige pas d'exercice, C oui. |
| **ACP** 🟡 | **L0** — `tools/forge_acp_worker.py` existe ; `NokidoAcpWorker` `TOML:2500` ; mesure 20/11 : EXISTE (contre-expertise externe fausse). `NokidoAcpWs` désactivé (README). | INCONNU | INCONNU | INCONNU | INCONNU |
| **A2A Tier-1** ⏸️ | INCONNU (`NokidoA2A`, « code present » : déclaré README, non vérifié ici) | INCONNU | INCONNU | INCONNU | INCONNU |
| **M2M** ✅ | INCONNU (`forge_m2m_protocol` : non audité) | INCONNU | INCONNU | INCONNU | INCONNU |
| **Swarm** 🟡 | INCONNU | INCONNU | INCONNU | INCONNU | INCONNU |

### COGNITION

| Ligne README | Anatomie | Innervation | Régulation | Physiologie | Autonomie |
|---|---|---|---|---|---|
| **AMI** 🟡 | INCONNU | INCONNU | INCONNU | INCONNU | INCONNU |
| **Active Inference** 🟡 | **L0** — `app/forge_active_inference.py` ; 8 appelants de `observe_signal` dont le pouls (AUD-C). | **L2** télémétrie — `observe_signal` écrit `active_inference_signals`, que `FlowRegulator` ne lit pas (CONF-A §1.2-7 ; CONF-C §3ter : même constat). | **L3** (une seule voie) — `OP:372,382-384` : phase `boot*` et `z ≤ BOOT_Z_TOLERANCE` → CLEAR/WARN (CONF-C §1b, « seul usage décisionnel de la prédiction trouvé »). `FlowRegulator._prediction_error_factor` lit `recent_surprise()` (`active_inference_surprises`), alimenté par `observe()` seul. | INCONNU (aucune mesure sur l'état du corps citée) | INCONNU. README : « homeostat coupling = prototype ». |
| **Neuro-symbolic governance** ✅ | **L0** — `NokidoGateConsumer` `TOML:1427` ; mesure 20/11 : EXISTE (contre-expertise externe fausse). `forge_golden_rules_ast` non audité. | INCONNU | INCONNU | INCONNU | INCONNU |
| **Autonomous evolution** 🟡 (`forge_mutation_judge`) | INCONNU pour `forge_mutation_judge` (non audité). Boucle voisine : `forge_self_patcher`. | `CYTOKINE_RSI` ← `tools/forge_self_patcher` (`:793,808`) : **C L0 « câblé jusqu'à L3 »** (aucune émission prouvée lue) ; **A L3**. Divergence : A note le câblage, C exige l'émission. | Soif épistémique en léthargie (`forge_epistemic_veille.py:1065`), mutation permise hors NREM (`forge_self_patcher.py:686-700`) : câblé, niveau selon C/A ci-contre. | INCONNU | INCONNU |

### PHYSIOLOGY

| Ligne README | Anatomie | Innervation | Régulation | Physiologie | Autonomie |
|---|---|---|---|---|---|
| **Endocrine** ✅ (`NokidoHormonesListener` + `forge_endocrine`) | **L0** — `forge_endocrine.py` (`DEFAULT_HALF_LIVES` l.153, `RECEPTORS` l.212, `NO_RECEPTOR_REASON` l.235) ; `NokidoHormonesListener` `TOML:623`. | Par signal (détail §2) : **L3** `CORTISOL_FRUSTRATION`, `CORTISOL_QUOTA_CLOUD`, `NORADRENALINE_PRESSION_RAM`, `adrenaline` ; **L2** `TSH_VECTORIZATION` ; **L0–L1** orphelins (`ADRENALINE_HUB_PRESSURE`, `reward_salience`, `melatonin`, `leptin`, `HORMONE_FOCUS`, `agency_dopamine`) ; `ADENOSINE` **inexistante** (0 occurrence `app/*.py`, `tools/*.py`, CONF-C D13 ; AUD-A : INTROUVABLE). 17 lignes « aucun consommateur opérationnel » (CONF-C §5) ; CONF-A §6.3 en liste 11. | **L3** pour les voies ci-dessus (CONF-C et CONF-A d'accord sauf `CYTOKINE_RSI`, voir Cognition). **Cassés/leurres** au 20/11 : `reward`/`punish` (`metadata=` au lieu de `meta=`, `forge_motivation.py:169-181, 233-242`) — **corrigé depuis par `39ef370a0`**, effet post-correctif **non remesuré ici → INCONNU** ; `get_endocrine_levels` (`forge_nervous_system.py:37-42`, `WHERE name=`) ; `pulse_auto_conserve` (0 appelant). | **`CORTISOL_FRUSTRATION` : divergence nette.** **C L3** (« aucun effet attribuable » : 0,9 repasse sous 0,85 en ≈ 297 s ; aucun refus de spawn attribué ; test fragile à l'ordre d'import, 9/9 en lot après correction) ; **A L4** (`test_organ_registre_nr.py:142-179`, `organ_pulse.log` 0,80 → 0,48) *avec réserves de portée et hors-cible*. `CORTISOL_QUOTA_CLOUD` : **C L3** (aucune mesure avant/après du taux de sortie cloud) ; **A L4** sur `should_throttle`/bus, L3 routeur/sampling/gate. `NORADRENALINE_PRESSION_RAM` : **C L3** (L1 faible, « 23 686 émissions » en commentaire `forge_task_executor.py:508`) ; **A L3** (pas de L4). `adrenaline` : L1 prouvé (`lifecycle_actions` 09:10:17Z `snn_spike`), L3 en exécution (`cardiac_pulse.json` 10:31:48, 0,49) ; **pas de L4** (C). | INCONNU. Les demi-vies sont déclarées (L0), la décroissance autonome n'est pas notée par un audit. **Mesure 20/11 `INSULIN_VECTORIZATION`** : COUPLÉ, TRANSDUIT, émetteur vivant (n = 79 919, âge 44 s), 1 consommateur, observé 0,98 (`forge_signal_coupling --json`, job `e9b8ae566dc8`). **Les audits disent L1** (C L1 : lecteur `warmup_rag` jamais exécuté en autonomie, appelant unique `tools/forge_knowledge_pack.py:131`, `batch_size` jamais transmis `forge_rag_warmup.py:701` ; A L1/L0 leurre) : **divergence non résolue ici** — mesure du couplage et audits de code ne portent pas sur la même chose ; aucun n'établit d'effet sur le corps. |
| **Nervous system** ✅ (`NokidoAfferent` + `NokidoOrganPulse`) | **L0** — `NokidoAfferent` `TOML:423`, `NokidoOrganPulse` `TOML:641`, `tools/forge_organ_pulse.py`. | **L3 en exécution** (lag → pouls, voir MCP) ; `critical_events` lu par `tools/forge_coagulation.py:316-401`. `forge_nervous_system.get_endocrine_levels` : lecteur mort (C, A). | **L3** — `critical_events` → tri/escalade/soin ; réfractaire (`forge_coagulation.py:364-378`, journal 08:36Z…09:31Z + 5 NR) ; `_triage` ignore `payload["escalade"]` (`forge_coagulation.py:144,162`, C et A d'accord : deux étages d'escalade contradictoires, 34–57 `flap:* warn` escaladés). | **L4 sur la file** (pouls 08:42Z « 5 non consommés » → 08:52Z « 0 » ; `coagulation.log` 08:46Z `consumed 8`) — **C et A L4**, C précise « pas sur une ressource ». **WAL** : **L4 local** (`execution_traces.db-wal=0.74Go` tronqué 08:32:33Z, « WAL sains » 08:42:39Z ; `test_organ_pulse_wal_soigne_nr`) — récidive 0,73 Go (19/11 22:49Z) et nouveau soin 09:36:45Z : cause non traitée. Cœur sinusal (`forge_cardiac_node`) : **L3 sans effet physiologique** (C : `Cadence.tour` garde son `cycle_s`) ; **A L4 en NR** (`test_cycle_cardiaque_nr`). Divergence C L3 / A L4. | **Pouls : cycle propre** de 600 s (`OP:watch:1219`, pas appelé par le hub) ; boucle WAL « autonome vis-à-vis de `forge_homeostasis_orchestrator` » (A). Niveau d'autonomie non noté → **INCONNU**. |
| **Immune system** 🟡 (`forge_semantic_firewall` + `forge_sovereign_membrane`) | **L0** — `app/forge_semantic_firewall.py` (`pre_flight` `:718-860`) ; `forge_sovereign_membrane.py:128` (cité dans une pile du lag, CONF-A §3A-3). | **Pare-feu `pre_flight`** : **A L3 local synchrone** ; **C INCONNU** (« réflexes de `forge_semantic_firewall` non relus », CONF-C §8). **Immunité adaptative** : `forge_immune_adaptive.check_request` **L0**, seul appelant `main:240` (C et A d'accord). | **A L3** (`pre_flight` : kill-switch, `ring ≤ 0`, injection, DLP). Immunité adaptative : **L0** (`immune_antibodies` appris, jamais lus par un pare-feu). **Coagulation → soin `heal`** : **C L2, simulé** (`"armed": false` 07:41, 08:11, 08:46, 09:16Z ; armer = décision owner, NON AUTORISÉ) ; **A** : remédiation « L1/L2 » (désarmée). Soin d'intégrité armé : **C L3 sans effet** (0 acquitté sur 22). | INCONNU. Soin d'intégrité : 0 acquitté sur 22 ; `heal` en simulation → pas d'effet mesuré attribuable. **A classe l'escalade + soin d'intégrité L4, C L3 sans effet** : divergence. | INCONNU. Coagulation = daemon à boucle propre avec période réfractaire (`REFRACTAIRE_S = 1800`, AUD-C) : niveau d'autonomie non noté. |
| **Cortex ↔ autonomic loop** 🟡 (`forge_epistemic_daemon`) | **L0** — `forge_epistemic_daemon` (cité `:383` par la fiche décision) ; `forge_epistemic_veille.py`. | `CORTISOL_EPISTEMIC` (`forge_epistemic_veille:422`) : **C L0–L2**, **A L2** (arousal de `tempo_now()` seul) ; sans effecteur décisionnel. | **L0** — l'action « réévaluer le périmètre » n'est appliquée par personne (mesure 20/11, `forge_epistemic_daemon:383`). | INCONNU | INCONNU. README : « full coupling not built » — cohérent avec ces cases. |

### NEURAL SUBSTRATE

| Ligne README | Anatomie | Innervation | Régulation | Physiologie | Autonomie |
|---|---|---|---|---|---|
| **Software SNN** ✅ experimental | **L0** — `forge_snn_router.py` (`SNNRouter` actif seulement si un modèle pré-entraîné existe sur disque, `L672-697`) ; `forge_snn_monitor.py` actif si `FORGE_SNN_ENABLED=1` ou `sandbox/snn.wanted` (`ORM:2226`) ; `snn.wanted` présent en arbre partagé (C). | **L3** — `adrenaline` (SNN LIF) → `forge_cardiac_node.innervation:128-136`, `CHRONOTROPES` poids 1,0 `:103` (C et A d'accord) ; `cardiac_pulse.json` 10:31:48 `adrenaline=0.49`, `periode_s=30.4`. Récepteurs nommés `supervisor`/`agt_security` introuvables (NON TRANCHÉ). | **L3** — période du pouls de vie. **C D6** contredit `banc_snn_shadow.py:1` (« le SNN est un PRÉDICTEUR, jamais un régulateur ») : le câblage régule, l'intention reste NON TRANCHÉE. | **C : pas de L4** (seul `dormir` suit le cœur, `Cadence.tour` garde `cycle_s`) ; **A** : L4 en NR pour le cœur (`test_cycle_cardiaque_nr`). Divergence C/A. | INCONNU (activation sous drapeau opt-in) |
| **NPU / edge** 🟡 | INCONNU (`NokidoBrainWorker`, désactivé par défaut depuis 2026-07-24 : déclaré README, non vérifié ici) | INCONNU | INCONNU | INCONNU | INCONNU |
| **Neuromorphic hardware** 🔬 future | INCONNU | INCONNU | INCONNU | INCONNU | INCONNU |

---

## 2. Détail par signal (support des cases « Endocrine » et « Nervous system »)

Niveaux au 20/11. **C** = confrontation Claude, **A** = confrontation AGY ; une seule valeur = accord.

| Signal | Niveau | Preuve clé |
|---|---|---|
| `CORTISOL_FRUSTRATION` (émetteur pouls) | **C L3 / A L4** | `OP:1157-1159` ; `ORM:2706-2712` ; `forge_orchestration_gate._stress:172` ; `forge_cardiac_node:103,128-136` ; neutralisé `forge_sandbox_exec.py:427` |
| `CORTISOL_FRUSTRATION` / `DOPAMINE_SUCCESS` (émetteur `forge_motivation`) | **L0 cassé** au 20/11 (C et A) | `forge_motivation.py:169-181, 233-242` ; `TypeError` avalée ; **corrigé `39ef370a0`**, effet non remesuré → INCONNU |
| `DOPAMINE_SUCCESS` (coagulation) | **C L2 / A L3** | `forge_coagulation.py:393-397` ; dose ≤ 0,034 (`consumed ≤ 17`) sous les seuils 0,3 (`forge_pluripotent_workers.py:237-242`) et 0,4 : décision jamais franchie (C D15) |
| `CORTISOL_QUOTA_CLOUD` | **C L3 / A L3–L4** | `forge_llm_router.py:1613-1622` ; `forge_orchestration_gate.py:205-206` ; `ORM:2709` ; `test_internal_sampling`, `test_endocrine_multisource_nr` |
| `NORADRENALINE_PRESSION_RAM` | **L3** | émetteur `ORM:6167` ; lecteur `tools/forge_task_executor.py:519-592` |
| `INSULIN_VECTORIZATION` | **C L1 / A L1–L0** ; mesure 20/11 : COUPLÉ (0,98) | voir case Endocrine ; divergence non résolue |
| `TSH_VECTORIZATION` | **C L2 / A L3** (via `rag_warmer`) | `forge_pluripotent_workers.py:223-228`, `backfill(limit=300, batch_size=32)` `:146` ; effet inobservable : `embed_backlog` figé à 46061 (07:11Z–09:36Z, instantané de 10–12 h) |
| `ADRENALINE_HUB_PRESSURE` | **C L0–L1 / A L1** | `RECEPTORS` vide `forge_endocrine.py:219` ; absence motivée `:236-239` |
| `adrenaline` (SNN) | **L3** | voir ligne Software SNN |
| `threat_salience` | **L3** (C intermittent, A) | `forge_amygdala:197` → `FlowRegulator` (`orchestrator:231`) ; `test_amygdale_raccordee_nr` |
| `reward_salience` | **L0–L1** : **C L0 / A L0–L1** ; mesure 20/11 : **L1**, aucun consommateur | `forge_amygdala:196-197` ; à l'audit, absent du registre de couplage (orphelin invisible). **Depuis `4b3de952d`** : déclaré dans `app/forge_signal_coupling.py` (+ `tests/nr/test_saillance_orphelins_declares_nr.py`) → visible ; toujours sans consommateur, **niveau post-commit non remesuré → INCONNU** |
| `CYTOKINE_RSI` | **C L0 (câblé jusqu'à L3) / A L3** | voir Autonomous evolution |
| `CORTISOL_EPISTEMIC`, `LEPTIN_MAILBOX_FULL` | **L0–L2** (C) / **L2** (A) | arousal seul ; mailbox_purger `rapport_seulement` (`forge_pluripotent_workers.py:157-185`) |
| `leptin`, `melatonin`, `HORMONE_FOCUS`, `agency_dopamine`, `dopamine`, `oxytocin`/`insulin`/`tsh` minuscules, `DIALOGUE_SATISFACTION` | **L0–L1** | aucun lecteur décisionnel (CONF-C §1a ; CONF-A §2) ; `melatonin` : `RECEPTORS` vide `:229`, motivé `:243-245` |
| `cortisol` (minuscule) | **C L0–L2 / A L3** | lecteurs `forge_amygdala:111`, `FlowRegulator` ; C : sur l'amygdale NON TRANCHÉ |
| `ADENOSINE` | **inexistante** | 0 occurrence `app/*.py`, `tools/*.py` (accord C/A) |

## 3. Les 4 boucles signalées par l'owner (mesures du 20/11, fiche décision)

| Boucle | Mesure | Ce que les audits en disent |
|---|---|---|
| `INSULIN_VECTORIZATION` sans consommateur | **COUPLÉ**, TRANSDUIT, 1 consommateur, observé 0,98 (job `e9b8ae566dc8`) → la contre-expertise externe (« panne ») est fausse | C et A : L1, lecteur `warmup_rag` non appelé en autonomie. **Non réconciliés** : à trancher par une mesure d'effet (voir §5). |
| `reward_salience` / `threat_salience` sans consommateur | **Confirmé L1** pour les deux, absents du registre de couplage (orphelins invisibles) — **faux pour `threat_salience`** côté audits (L3 via `FlowRegulator`, C et A) | `threat_salience` : L3 ; `reward_salience` : L0–L1. La mesure 20/11 mêle les deux ; les audits les séparent. |
| `forge_viable_system` → Police non bouclé | **Partiellement vrai** : appel `orchestrator:839`, escalade persistée, effecteur absent | C L2 / A L1–L2 côté relais, L0 côté Police (`forge_videur` ne lit pas `algedonic:*`). |
| Lag 300 ms–60 s du hub sans réflexe de délestage | **Non mesuré** par la fiche ; chantier roadmap | C : mécanisme ABSENT ; A : ABSENT (réflexe local) + INCAPABLE (voie endocrinienne lente) |

## 4. Divergences C / A à retenir (non fusionnées)

1. `CORTISOL_FRUSTRATION` → frein des spawns : **C L3** (hors cible, ≈ 5 min, neutralisé en sandbox) contre **A L4**.
2. Hamilton : **C L4** (attribution partielle, lignes non relues) contre **A L4 prod / L3 NR**.
3. Cœur sinusal : **C L3 sans effet physiologique** contre **A L4 (NR)**.
4. `TSH_VECTORIZATION` : **C L2** (effet inobservable) contre **A L3**.
5. `DOPAMINE_SUCCESS` (coagulation) : **C L2** (dose sous seuil) contre **A L3**.
6. `CYTOKINE_RSI` : **C L0 câblé jusqu'à L3** contre **A L3**.
7. Soin `heal` / coagulation : **C L2 simulé, soin d'intégrité L3 sans effet** contre **A L4** (escalade, soin d'intégrité).
8. Pare-feu `pre_flight` : **A L3**, **C INCONNU** (non relu).
9. Lag du hub : **C L3** (pouls) contre **A L1/L2** ; accord sur l'absence de réflexe local.

## 5. Limites et suites

- **Non remesuré au 20/11** : l'effet de `39ef370a0` (`forge_motivation`) et de `4b3de952d` (orphelins déclarés). Les niveaux « cassé » ci-dessus décrivent l'état **avant** ces commits.
- **Réserves des audits** : lignes `lifecycle_actions.jsonl` 09:24–09:33Z non relues (Hamilton L4) ; `loop_lag.log` 08:xx non relu ; émetteurs `forge_econome`, `forge_health_diagnostic`, `forge_amygdala`, `forge_agency`, `forge_glymphatic_gc`, `forge_bounded_queue`, `forge_agent_lats` non relus par C ; valeur de `LAFORGE_RAM_THRESHOLD` dans le hub illisible ; moteur appelant `PluripotentWorker.cycle` illisible.
- **Lignes entièrement `INCONNU`** : Census (hors anatomie), CI gate, M2M separation, Sleep/circadian, A2A, M2M, Swarm, AMI, NPU, Neuromorphic. Aucun audit du 20/11 ne les a notées ; ce n'est pas un `NON`.
- **Rattachements** (Hamilton à *Emergency homeostasis*, algédonique à *Emergency homeostasis*, `CYTOKINE_RSI` à *Autonomous evolution*) sont des choix de lecture de cette matrice, pas des affirmations des audits.
- **Le README n'est pas modifié** ; il ne le sera qu'après relecture owner. Le contrôle par `forge_capability_audit` reste à écrire.
- Le fichier `preuve_actionneurs_ram_20261120.md` contient une anomalie qui s'est révélée une méprise de paramètre (`apply` n'appartient pas à `liberer_ram`) : pour mesurer sans agir, lire les handlers, ne jamais appeler l'actionneur.
