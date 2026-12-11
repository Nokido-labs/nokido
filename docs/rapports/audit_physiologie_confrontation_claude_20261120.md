# Audit physiologique, second tour : confrontation (Claude, 20/11/2026)

Statut : **LECTURE SEULE**. Je n'ai modifié aucun code, redémarré aucun service, poussé aucun commit, et je n'ai fait aucune requête RAG.
Je n'ai pas non plus interrogé la table `endocrine_signals`, car elle vit dans `RAG/embeddings.db` : les niveaux hormonaux cités ici viennent
uniquement des journaux.

Entrées :
- `docs/rapports/audit_maturite_physiologique_claude_20261120.md`, appelé plus bas **C1** (mon tour 1) ;
- `docs/rapports/audit_maturite_physiologique_agy_20261120.md`, appelé plus bas **AGY**.

Rôle : relire AGY contre le code, puis reclasser **les deux** rapports sur l'échelle L0-L4, sans chercher à confirmer une thèse.
Mon propre tour 1 est traité comme le rapport AGY. Ses erreurs sont listées à part, en §3 bis.

---

## 0. Méthode, intégrité, preuves exécutées

**Intégrité.**
- `git status` du worktree : propre. Seul `.claude_headless_mcp.json` n'est pas suivi.
- Je n'ai pas fait les `git fetch` / `checkout` du plan conseillé : le Bash de l'exécuteur ne les permet pas, et la tâche est en lecture seule.
- Je n'ai pas comparé les etag : je n'avais pas de sonde disponible. Les sources ont été relues en entier, ce que la carte d'attention déclare correct.
- Les journaux ne sont pas versionnés. Je les ai lus dans l'arbre partagé, par l'outil `read` du hub.

**Échelle et règle de notation.**
- Le niveau d'un signal ou d'une boucle est le **plus haut niveau atteint par une chaîne de preuves continue**.
- Quand le code est câblé plus loin que ce qui est prouvé, je l'écris : par exemple « L1 (câblé jusqu'à L3) ».
- Une occurrence textuelle ne compte jamais pour L2.
- L4 exige une mesure avant/après de l'état du corps.

**Fuseaux horaires.**
- `organ_pulse.log`, `coagulation.log` et `lifecycle_actions.jsonl` sont en **UTC (Z)**.
- Les marqueurs `===` de `loop_lag.log` et `cardiac_pulse.json` sont en **heure locale (UTC+1)**.

**Journaux lus.**
- `logs/organ_pulse.log` (19/11 22:39Z → 20/11 09:26Z) ;
- `logs/coagulation.log` (20/11) ;
- `logs/loop_lag.log` (queue de 240 Ko : elle commence après 09:49 locales, **les dumps de 08:xx ne sont plus dans la partie lisible**) ;
- `sandbox/lifecycle_actions.jsonl` (20/11 09:07Z → 09:33Z) ;
- `sandbox/cardiac_pulse.json` (10:31:48 locales) ;
- `sandbox/snn.wanted`.

**Tests exécutés.** 9 fichiers en un seul lot (`python -m pytest`) : **62 passed, 3 failed**.
- `tests/test_homeostat_adaptive_thresholds.py` : 2 tests échouent (`test_recent_surprise_shape`, `test_recent_surprise_distincte_de_all_time`). Cause : `sqlite3.OperationalError: unable to open database file` à `app/forge_active_inference.py:499`. La base d'inférence active est absente de ce worktree : c'est un échec d'environnement. Les 8 autres tests passent.
- `tests/nr/test_organ_registre_nr.py::test_sous_cortisol_le_frein_mord_plus_tot` **échoue en lot et passe seul** (9/9 en isolé).
  - Explication : le mock remplace `forge_endocrine.read`, alors que `should_throttle` importe `nokido_agent.app.forge_endocrine` (`forge_resource_manager.py:2707`).
  - Ce sont deux objets module distincts selon l'ordre d'import. **La preuve du tour 1 sur le frein par cortisol dépend donc de l'ordre des tests.**
- Fichiers verts : `test_endocrine_multisource_nr`, `test_internal_sampling`, `test_should_throttle_disk`, `test_amygdale_raccordee_nr`, `test_cycle_cardiaque_nr`, `test_coagulation_inhibiteur_refractaire_nr`, `test_hamilton_detresse_non_soi_nr`.

**Sonde shell refusée.** Mes `findstr` ont été refusés `THROTTLED` à RAM 78,3-78,6 %. Je m'en sers comme preuve plus bas (§1, ligne P1).
Conséquence au premier passage : les affirmations d'AGY qui demandaient une recherche dans tout le dépôt étaient marquées **NON TRANCHE**. La passe de correction ci-dessous en tranche plusieurs.

**Passe de correction (après l'avis du conseiller, même journée).** Cette passe a revérifié le rapport contre le code, les journaux et les tests.

- **Recherches sur tout le dépôt**, par l'explorateur local et le graphe d'appels AST :
  - `adenosine|ADENOSINE|adénosine` donne **0 occurrence** dans `app/*.py` et `tools/*.py` ;
  - `warmup_rag` n'a qu'un appelant, `tools/forge_knowledge_pack.py:131` (outil manuel) ;
  - `perceive_environment` est appelé par `PluripotentWorker.cycle:305` ;
  - les seuls lecteurs de `forge_loop_sentinel` sont `nokido_hub.py:7422-7425` (armement) et `forge_mcp_registry.py:7612` (affichage).
- **Code relu en plus** :
  - `forge_pluripotent_workers.py:78-257` (rôles et seuils) ;
  - `forge_heartbeat.Cadence:202-279` ;
  - `nokido_hub.py:1135-1160`, `:1340-1454` et `:7414-7438` ;
  - `forge_span.py`, en entier ;
  - `forge_coagulation.py:68`, `:105-184` et `:330-435`.
- **Tests relancés en deux lots**, **80 passed** (58 en 34,34 s, puis 22 en 1,57 s) :
  - `test_regulation_graduee_intention_nr`, `test_oscillation_sommeil_reveil_nr`, `test_cycle_cardiaque_nr`, `test_amygdale_raccordee_nr` ;
  - `test_endocrine_multisource_nr`, `test_otel_export_ne_bloque_pas_la_boucle_nr`, `test_hub_boucle_non_bloquee_par_audit_videur_nr` ;
  - `test_coagulation_inhibiteur_refractaire_nr`, `test_organ_registre_nr` (9/9 **dans le lot**), `test_pression_ram_recepteur_declare_nr` ;
  - `test_internal_sampling`, `test_should_throttle_disk`, `test_homeostat_adaptive_thresholds` (**10/10** : la base d'inférence active était lisible pendant cette passe).
- **Journal non relu.** `sandbox/lifecycle_actions.jsonl` a tourné entre-temps : sa queue ne contient plus que 09:49:48Z-09:51:52Z, des lignes `hamilton_arme` émises depuis le processus `nokido_hub`. Les lignes 09:24-09:33Z citées en §1b et §6 viennent du premier passage et **n'ont pas pu être relues** dans cette passe.

Les corrections de cette passe sont signalées par **[corrigé]** dans le texte.

---

## 1. Table endocrinienne (et signaux nerveux qui en tiennent lieu)

Dernière colonne : **« Aucun consommateur opérationnel identifié »**. « oui » veut dire qu'aucun lecteur ne change une décision.

### 1a. Hormones

| Signal | Émetteur réel (fichier:ligne) | Lecteur réel (chemin d'exécution) | Condition de déclenchement | Modification de comportement | Effet mesuré | Niveau | Aucun consommateur op. |
|---|---|---|---|---|---|---|---|
| **CORTISOL_FRUSTRATION** (glande : pouls) | `tools/forge_organ_pulse.py:1157-1159`, `release(0.9, ttl 1800)` dans `_alert`, appelé par `watch:1228-1229` toutes les 600 s, si EMBOLIE hors absence/digestion (`:1140`) | (a) `forge_resource_manager.should_throttle:2706-2712`, appelé **avec le seuil par défaut** par `forge_handoff._resource_gate:1377`, `_throttled:830`, `run_swarm:795`, `forge_docker_monitor._should_throttle:194`, `forge_embed_backfill_cool.backfill:170`, `nokido_hub.resource_should_spawn:6399`, `brain_pick:7362`. **Neutralisé** dans `forge_sandbox_exec.spawn_as_sandbox:427` (`cortisol_threshold=1.01`). (b) `forge_orchestration_gate._stress:172` → `learn_adjust:194-195`. (c) `forge_cardiac_node.innervation:128-136` (poids 0,5, `:103`). | (a) niveau décru ≥ 0,85 ; (b, c) continue | (a) seuils RAM/CPU/GPU − 10 pts ; (b) la voie LLM bascule plus tôt ; (c) période cardiaque raccourcie | **Aucun effet attribuable.** Avec une demi-vie de 3600 s (`forge_endocrine.py:160`), 0,9 passe sous 0,85 en ≈ 297 s : le durcissement ne dure qu'≈ 5 min par émission. Le pouls relit 0,80 dix minutes après chaque émission (08:12Z, 08:22Z, 08:32Z, 08:52Z). Aucun refus de spawn attribué au cortisol n'a été trouvé (voir P1) | **L3** (code + test fragile ; journal L1) | non (consommateurs présents, **hors cible**) |
| CORTISOL_FRUSTRATION (glande : `forge_motivation.punish`) | `app/forge_motivation.py:235-240` passe `metadata=` (`:239`) | — : la signature de `forge_endocrine.release:372-380` n'accepte que `meta=` (`:379`), aucun `**kw`. `TypeError` avalée en `logger.debug` (`:241-242`) | — | aucune : l'émission n'a jamais lieu | — | **L0 (cassé)** | oui (aucun signal émis) |
| DOPAMINE_SUCCESS (glande : coagulation) | `tools/forge_coagulation.py:393-397` si `consumed > 0`, niveau `min(0.8, consumed/500)` (`:396`) | **[corrigé]** rôle `watch_refresher` (`forge_pluripotent_workers.py:237-242`, seuil **0,3**), qui pose `sandbox/kick_biblio_worker.signal` (`:188-194`) ; persona (seuil 0,4 selon AGY, non relu) | `consumed > 0` | aucune au 20/11 | **[corrigé]** au 20/11, `consumed` vaut au plus 17 (08:11:02Z), soit une dose de **0,034**, sous les deux seuils. Aucune décision n'est franchie | **L2** (chemin lecteur réel ; décision jamais atteinte) | **oui en pratique** (dose structurellement sous les seuils, sauf drain de plus de 150 signaux) |
| DOPAMINE_SUCCESS (glande : `forge_motivation.reward`) | `app/forge_motivation.py:169-180` passe `metadata=` (`:173`) | — : même `TypeError`, avalée `:181-182` | — | aucune | — | **L0 (cassé)** | oui |
| **CORTISOL_QUOTA_CLOUD** | `forge_econome:97`, `forge_health_diagnostic:2543` (cités par AGY, non relus) | `forge_llm_router.py:1613-1622` (> 0,5 : chaîne réduite aux slots locaux + `gemini_cli`) ; `forge_orchestration_gate.py:205-206` (≥ 0,5 : voie CLOUD exclue) ; `should_throttle:2709` ; `forge_internal_sampling` (test) | > 0,5 / ≥ 0,5 / ≥ 0,85 | cascade locale forcée, escalade cloud bloquée | aucune mesure avant/après (taux de sortie cloud) lue | **L3** (tests `test_internal_sampling`, `test_endocrine_multisource_nr` verts ; code du routeur et du gate relu) | non |
| **NORADRENALINE_PRESSION_RAM** | `forge_resource_manager.py:6167`, dans `publier_palier_pression`, appelé par `_regulation_hamilton_tick:6299-6303`, appelé par `_sampler_loop` (thread de 3 s) | `tools/forge_task_executor.py:519-535` (`_palier_pression`, lu à chaque tour) → `_reclamation_permise:538-540`, `_intervalle_boucle:543-545`, `_geste_delegation:585-592` | palier RALENTISSEMENT, GENE, DETRESSE ou CRITIQUE (`palier_pression_ram:6139-6156`) | ×2 sur l'intervalle de boucle ; plus de réclamation ; délégation gelée | aucun journal de l'exécuteur lu. L1 seulement par la mesure citée en commentaire (`forge_task_executor.py:508` : « 23 686 émissions » au 18/11) | **L3** (code ; L1 faible) | non |
| **INSULIN_VECTORIZATION** | `forge_resource_manager._secreter_insuline`, appelé `:2205` à chaque tick du sampler | `forge_rag_warmup.warmup_rag:642` : `batch_size` est calculé (`:657-669`) **mais jamais transmis** (`_asyncio.run(_warmup_app_index())` `:701`). Pire : `_transduire("INSULIN_VECTORIZATION")` (`:678`) **déclare** une transduction qui n'a pas d'effet. **[corrigé]** De plus, le seul appelant de `warmup_rag` est l'outil manuel `tools/forge_knowledge_pack.py:131`, et le lien avec le worker est retiré depuis le 05/07 (`forge_pluripotent_workers.py:137-141`) : ce lecteur ne tourne **jamais** en autonomie | > 0,4 | **aucune** | — | **[corrigé] L1** (33 273 émissions, `forge_pluripotent_workers.py:87`) ; aucun lecteur exécuté en production | **oui** |
| TSH_VECTORIZATION | `forge_health_diagnostic:2486` ; `forge_endocrine_system.py:203` (rythme BOOST) | `forge_rag_warmup.py:641-652` (même leurre, outil manuel) ; **[corrigé, relu]** rôle `rag_warmer` (`forge_pluripotent_workers.py:223-228`, seuil 0,1), puis `_action_rag_warmer`, puis `backfill(limit=300, batch_size=32)` (`:146`). La différenciation est appelée par `PluripotentWorker.cycle:305` ; le moteur qui appelle `cycle` est **ILLISIBLE** ici | > 0,1 (rôle) ; > 0,4 (warmup) | le worker se différencie en vectoriseur et draine au plus 300 chunks | **[corrigé]** effet **inobservable** : `embed_backlog` reste figé à **46061** de 07:11Z à 09:36Z, sur un instantané vieux de 36 079 à 44 782 s (`organ_pulse.log`). La remédiation écrit « mesure trop vieille pour décider d'une panne » (`coagulation.log`, 07:41Z) | **L2** | non (un chemin existe), effet non mesurable |
| ADRENALINE_HUB_PRESSURE | `forge_coagulation_cascade:246` ; `forge_health_diagnostic:2525` ; `forge_endocrine_system.py:201` (CONSERVE) | **aucun** : `RECEPTORS` vide `forge_endocrine.py:219`, absence motivée `:236-239`. Lecture par sous-chaîne dans `forge_subjective_time` (AGY, non relu) | — | aucune | — | **L0-L1** | **oui** |
| **adrenaline** (bus `forge_hormones`, SNN) | `forge_resource_manager.py:2263-2276` (si `sandbox/snn.wanted`, présent) | `forge_cardiac_node.innervation:128-136` (`CHRONOTROPES` poids 1,0 `:103`) → `periode_pour:154-163` → `sandbox/cardiac_pulse.json`, lu par `forge_heartbeat.Cadence._accorder` | tir LIF du SNN | période du **pouls de vie** de chaque daemon | **L1 prouvé** : `lifecycle_actions` 09:10:17Z `snn_spike backend=snntorch`. **L3 en exécution** : `cardiac_pulse.json` 10:31:48 `adrenaline=0.49` retenue, `periode_s=30.4`. **Pas de L4** : `Cadence.tour` garde son `cycle_s` propre, seul `dormir` suit le cœur | **L3** | non. Mais l'effet est sans portée physiologique, et les récepteurs nommés `supervisor` / `agt_security` restent introuvables (NON TRANCHE) |
| threat_salience | `forge_amygdala:197` ← `forge_semantic_firewall` / `forge_critical_events` (AGY) | `forge_homeostasis_orchestrator` `FlowRegulator._endocrine_factor` (déclaré `forge_endocrine.py:230`) → `tau` de nouveauté, au `tick` de 300 s | niveau > 0 | `tau` × 1,0 à 1,5 | aucune mesure sur l'état du corps. **[corrigé]** Désaccord temporel : le signal est publié avec `ttl_s=120` (`forge_endocrine.py:170`) mais lu au `tick` de 300 s. Un événement isolé n'est vu qu'environ 2 fois sur 5 | **L3** (test `test_amygdale_raccordee_nr` vert), intermittent | non |
| CYTOKINE_RSI | `tools/forge_self_patcher` (`transe_de_guerison`, AGY : `:793`, `:808`) | `forge_epistemic_veille.py:1065` (léthargie de la soif) ; `forge_self_patcher.py:686-700` (mutation autorisée) | > 0 | soif suspendue ; mutation permise hors NREM | — | **L0 (câblé jusqu'à L3)** : aucune émission prouvée lue | non |
| CORTISOL_EPISTEMIC | `forge_epistemic_veille:422` (AGY) | `forge_subjective_time` (arousal ; déclaré `forge_endocrine.py:227`) | — | arousal seul | — | L0-L2 | **oui** (aucun effecteur décisionnel identifié ; NON TRANCHE au-delà de l'arousal) |
| LEPTIN_MAILBOX_FULL | `forge_health_diagnostic:2511` (AGY) | `forge_pluripotent_workers` mailbox_purger, `rapport_seulement` (AGY, non relu) | unread > 50 % | compte, ne purge rien | — | L0-L2 | **oui** (selon AGY, non contre-vérifié) |
| leptin (bus) | `forge_bounded_queue:170` (AGY) | aucun lecteur applicatif | saturation de file | aucune | — | L0 | **oui** |
| melatonin | `forge_glymphatic_gc:178` (AGY) | **aucun** : `RECEPTORS` vide `forge_endocrine.py:229`, motivé `:243-245` | — | aucune | — | L0 | **oui** |
| HORMONE_FOCUS | `forge_endocrine_system.py:200` (CONSERVE) et `:205` (retour NORMAL) | aucun ; absent de `RECEPTORS`, donc `_warn` à chaque émission (`forge_endocrine.py:398-401`) | `set_rhythm(CONSERVE)` ; `pulse_auto_conserve` a 0 appelant (`get_function_dependencies`) | aucune | — | L0 | **oui** |
| reward_salience | `forge_amygdala:196-197` (AGY) | aucun (absent de `RECEPTORS`) | — | aucune | — | L0 | **oui** |
| agency_dopamine | `forge_agency:105` (AGY) | aucun | — | aucune | — | L0 | **oui** |
| cortisol / dopamine (minuscules) | `forge_agent_lats:193,275` (AGY) | cortisol : `forge_amygdala:111`, `FlowRegulator` (AGY). **Lecteur mort** : `forge_nervous_system.get_endocrine_levels:37-42` interroge `WHERE name=…`, alors que la colonne s'appelle `hormone` (`forge_endocrine.py:325-326`) ; l'exception est avalée (`:47-48`) et la fonction rend toujours (0, 0) | — | cortisol : facteur de menace ; dopamine : affichage seul | — | L0-L2 | **oui pour dopamine** ; non pour cortisol (NON TRANCHE sur l'amygdale) |
| DIALOGUE_SATISFACTION | **aucun émetteur** (`NO_RECEPTOR_REASON`, `forge_endocrine.py:240-242`) | aucun | — | — | — | L0 (vocabulaire réservé) | **oui** |
| ADENOSINE | **[corrigé] ABSENTE** : la regex `adenosine\|ADENOSINE\|adénosine` donne 0 occurrence dans `app/*.py` et `tools/*.py` | — | — | — | — | inexistante (ni L0) | **oui** : le signal n'existe pas |
| oxytocin, insulin, tsh (minuscules) | aucun émetteur (AGY, `forge_hormones.py:60-89`) | affichage seul (`forge_anatomy_state`) | — | — | — | L0 | **oui** |

### 1b. Signaux nerveux et métaboliques (non hormonaux) qui portent une régulation

| Signal | Émetteur réel | Lecteur réel (chemin d'exécution) | Condition | Modification de comportement | Effet mesuré | Niveau | Aucun consommateur op. |
|---|---|---|---|---|---|---|---|
| **Lag de la boucle du hub** | `app/forge_loop_sentinel.py:121-134` (`_monitor`, 0,5 s) → `_record_lag:88-93` + marqueur daté `:130` | (i) `tools/forge_organ_pulse._check_event_loop:115-152`, **autre processus, relit le fichier toutes les 600 s** → verdict EMBOLIE `:147-148` → `_alert` (cortisol `:1159`, `persist` `:1199` ou `alerter_owner` `:1204`). (ii) `stats():275-277`, lu seulement par l'outil d'observation `forge_stats` (`forge_mcp_registry.handle_forge_stats:7600`). **Aucun lecteur décisionnel dans le processus du hub** | ≥ 2 pics ≥ 1800 ms, ou 1 pic ≥ 3600 ms, en fenêtre récente | cortisol, signal de coagulation, alerte owner | **L3 en exécution** : `organ_pulse.log` EMBOLIE `event_loop` à 08:02Z (4157 ms), 08:12Z (2720), 08:22Z (3604), 08:42Z (10186), puis cortisol relu à 0,80. **Aucun effet sur le lag** : 10186 ms à 08:42Z, et encore 1440 ms à 10:29:48 locales | **L3** | **oui, dans le hub** |
| Gel ≥ 60 s | `forge_loop_sentinel._kill_watchdog:202-244` (thread OS, armé à `tools/nokido_hub.py:7423-7425`) | lui-même : `os._exit(1)` `:244`, puis le superviseur relance | gel ≥ `LAFORGE_LOOP_KILL_S` (60) `:227` | arrêt du hub | jamais déclenché le 20/11 (max 10,2 s) ; aucun test du kill cité. **[corrigé]** Des kills passés sont **décrits** en commentaire (`tools/nokido_hub.py:7431-7438` : 22 kills relevés, puis 6 kills en 4 jours au seuil de 60 s, et la boucle de relance au seuil de 15 s), mais je n'ai pas relu ce journal | **L0 (câblé jusqu'à L3)** ; L1 seulement par commentaire | non |
| **RAM plancher 60 s → Hamilton** | `_sampler_loop` → `_regulation_hamilton_tick:6273-6354` | `regulation_hamilton_ram:6175-6270` → `_ordre_superviseur` `:6312-6313` (sleep/wake) | plancher ≥ 78 % (seuil de sommeil) ; reprise sous le plafond de 73 % | sommeil des services DIFFÉRABLES, du plus gros au plus petit | **L4.** 09:24:59Z RAM 78,3 % → 4 sommeils (HotFolder 534 Mo, GraphExplorer 427, AutonomousLoops 205, GithubBridge 88) → 09:28:01Z 77,2 %. 09:29:05Z RAM 79,0 % → sommeil de TaskExecutorClaude (1515 Mo) et OpencodeGlm → 09:31Z 77,5 %, 09:32Z 73,7 %, 09:33Z 69,7 %. **Attribution partielle** : une éviction LRU d'ollama (1,09 Go, 09:29:54Z, déclenchée par le gate P1) est simultanée | **L4** | non |
| RAM → gate P1 (spawns sandbox) | `forge_sandbox_exec.spawn_as_sandbox:415-562` | `should_throttle(cortisol_threshold=1.01, tdr_quarantine=False)` `:427` → éviction (`request_resources`) ou refus `:548-562` | seuil RAM du processus hub : **valeur ILLISIBLE**. Les refus ont lieu à 75,2 % (tour 1) et 78,3-78,6 % (ici), donc le seuil n'est pas 85 ; le `.env` des tests donne 95 | spawn refusé ; résidents inactifs évincés | refus constatés sur mes propres sondes ; éviction de 1,09 Go journalisée. Effet sur la RAM non isolé | **L3 en exécution** | non |
| daemons_stale → surprise (z) | `tools/forge_organ_pulse.py:372` (`forge_active_inference.observe_signal`) | même fonction, `:382-384` | phase `boot*` et `z ≤ BOOT_Z_TOLERANCE` | CLEAR ou WARN au lieu de WARN ou EMBOLIE au réveil | — | **L3** (code). **Seul usage décisionnel de la prédiction trouvé** | non |
| critical_events (file) | `forge_organ_pulse:1186/1199`, flap journal, homéostasie | `tools/forge_coagulation.coagulate:316-401` (daemon `watch:412`) | toute ligne non traitée | tri, escalade, soin, marquage | **L4 sur la file** : pouls 08:42Z « 5 signaux critiques non consommés » → 08:52Z « 0 ». Coagulation 08:46Z `consumed 8` | **L4** (sur la file, pas sur une ressource) | non |
| wal_bloat | `_check_wal_bloat` (pouls) | `_soigner_wal` (même organe) | WAL > 0,5 Go | troncature | **L4** : 08:32:33Z `execution_traces.db-wal=0.74Go` tronqué, puis « WAL sains ». **Récidive** : 0,73 Go le 19/11 à 22:49Z. La cause n'est pas traitée | **L4** (boucle locale) | non |
| Période réfractaire de la coagulation | `forge_coagulation.py:364-372` | même fonction | dernier soin < `REFRACTAIRE_S` | soin différé | journal : « differe: periode refractaire » à 08:36Z, 09:01Z, 09:11Z, 09:26Z, 09:31Z ; soins exécutés à 08:46Z puis 09:16Z | **L3** (en exécution + 5 tests) | non |
| **[corrigé]** Coagulation → remédiation `heal` | `_triage`, voie `heal` (`forge_coagulation.py:155-161`) | `run_remediation_cycle(armed=armed)` (`:385`) | voie `heal` hors période réfractaire | **aucune action réelle** : la passe est simulée | `coagulation.log` : `"armed": false` à 07:41, 08:11, 08:46 et 09:16Z | **L2** (consommé, non exécuté : **NON AUTORISÉ**, l'armement est une décision de l'owner) | non |
| **[corrigé]** Coagulation → soin d'intégrité | voie `soin` (`:146-153`) | `_soigner_integrite(armed or armed_integrite)` (`:351`) | constat d'intégrité de livraison | relecture des constats, acquittement éventuel | `coagulation.log` 07:25:58Z et 07:56:01Z : `"armed": true`, « 22 constat(s) relu(s), **0 acquitté(s)** », 21 illisibles. Aucun changement d'état | **L3 sans effet** | non |
| Sonde OTEL en cache | `tools/forge_otel_export.py:84-121` | lui-même | état frais < 60 s | pas de sonde dans la boucle | — | **L3** (2 tests du tour 1) | non |

---

## 2. Cas de l'embolie du 20/11 (deux problèmes séparés)

### A. Défaillance technique : pourquoi un chiffrement d'audit et une sonde TCP tournaient dans la boucle du hub

**Videur.**
- `capture()` est **synchrone par construction**. Elle fait un chiffrement DPAPI (`_encrypt`), une lecture du dernier maillon (`_last_chain`) puis un ajout au fichier (`app/forge_videur.py:967-978`).
- Avant le correctif, `capture` appelait `_append_audit` directement. `git diff HEAD~40` montre la ligne retirée : `-    _append_audit(rec)`.
- La protection existait déjà, mais **par site d'appel et non dans la fonction**. `app/forge_hub_gate.py:270-273` passe par `asyncio.to_thread`, en citant les incidents des 15/08 et 17/08.
- D'autres sites d'appel synchrones restaient dans le processus du hub. **[corrigé, relu]** Chaque route d'organe passe par `_exiger_identite` (`tools/nokido_hub.py:1152`). Celle-ci appelle `_resolve_ring(request)`, une fonction **synchrone** (`def`, `:1276`), depuis un gestionnaire `async`. `_resolve_ring` appelle `capture` en direct (`:1380`, jeton de capacité ; `:1446`, chemin videur). Chaque requête authentifiée payait donc, sur le fil de la boucle, un chiffrement DPAPI, une relecture de maillon et une écriture. Chaque nouveau site d'appel réintroduisait le blocage.
- **Quel site a bloqué le 20/11 : NON TRANCHE.** Les dumps de 08:xx ne sont plus dans la queue lisible de `loop_lag.log`.
- Correctif : la détection de boucle est maintenant **dans** la fonction, avec un écrivain unique (`forge_videur.py:985-1003`).

**OTEL.**
- Chaîne d'appel : `app/forge_span.span:58` → `export_span:171` → `_get_tracer` → `_collector_present`, qui fait un `socket.create_connection` synchrone (`tools/forge_otel_export.py:55-73`).
- **[corrigé, relu]** L'export est appelé dans le `finally` de **chaque** `with span(...)` (`app/forge_span.py:108-119`), juste après une écriture synchrone dans `audit.db` (`:91-103`). Cette écriture reste synchrone après le correctif. C'est un constat, pas une proposition.
- D'après le diff, l'ancienne sonde tournait sous `_lock`, avec un timeout de 0,5 s, et son résultat était mémorisé **une fois par processus** (`_disabled_reason`).
- Le docstring du NR (`tests/nr/test_otel_export_ne_bloque_pas_la_boucle_nr.py:4-6`) parle pourtant de blocages de **4 à 10 s**. **Le mécanisme exact de ces 4-10 s n'est pas expliqué par le diff : NON TRANCHE.**
- Correctif : sonde de fond et cache de 60 s (`:84-121`).

**Racine commune.**
- Aucune barrière structurelle n'interdit une E/S synchrone dans le chemin asyncio du hub. La règle tient par convention, site par site.
- **La classe de défaut persiste après les deux correctifs.** `loop_lag.log` du 20/11 à 10:29:48 et 10:29:50 locales : lags de 1440 ms et 1328 ms.
- La pile coupable est `forge_authz_shadow.observer:704` (`pathlib.stat`), appelé par `nokido_hub.py:7200`, dans le middleware `_AuthzShadowMW.dispatch`. C'est le même motif, sur une troisième brique.

### B. Absence de réponse physiologique

1. **Organe qui portait la charge.** Le hub `NokidoMCP`, qui n'a qu'une boucle asyncio. La charge, ce sont les appels d'outils entrants. Chacun traversait un chemin bloquant, donc chaque appel gelait toute la boucle.
2. **A-t-il reçu le signal ?** Oui, il l'avait en mémoire, dans son propre processus : `forge_loop_sentinel._events` / `_max_lag_ms` (`:84-91`), exposés par `stats()` (`:275`). Mais **aucun chemin de décision du hub ne les lit**. Le seul lecteur est l'outil d'observation `forge_stats`. Le pouls, un autre processus, ne reçoit le signal qu'à travers un fichier, avec **jusqu'à 600 s de retard** (`watch:1219-1229`).
3. **Avait-il un réflexe de réduction de charge ?** **Non, aucun réflexe indexé sur le lag.**
   - Entre 300 ms et 60 s, la sentinelle ne fait qu'écrire un journal (`:88-93`). Son seul effecteur, `os._exit`, attend 60 s (`:227`).
   - Des effecteurs qui réduisent la charge existent ailleurs, mais **ils sont indexés sur la RAM** :
     - palier de noradrénaline → les exécuteurs cessent de réclamer (`forge_task_executor.py:538-540`) ;
     - Hamilton → sommeil d'exécuteurs (`forge_resource_manager.py:6312-6313`).
4. **L'a-t-il exécuté ?**
   - Côté lag : il n'y avait rien à exécuter.
   - Ce qui s'est déclenché, c'est le pouls : cortisol à 0,9. Mais (a) le cortisol freine les **spawns**, pas les requêtes ; (b) il est neutralisé dans le gate sandbox (`forge_sandbox_exec.py:427`) ; (c) il ne dépasse 0,85 qu'≈ 5 min par émission.
   - Côté RAM, Hamilton avait endormi trois exécuteurs (pouls 08:42Z : `endormi(s): task_executor_codex, task_executor_mistral, task_executor_opencode_gptoss`). Au même pouls, le lag atteignait **10 186 ms**.
5. **Pourquoi la charge n'a pas baissé, ou pourquoi baisser la charge n'aurait pas suffi.**
   - Aucun lecteur ne transforme le lag en geste.
   - Et même câblés, les effecteurs existants réduisent le **débit** d'appels, pas la **durée** du blocage subi par chaque appel. Moins d'appels donnent moins de gels, mais chaque appel restant gèle encore toute la boucle.

**Conclusion pour B : mécanisme ABSENT.**
- Le seul mécanisme capable de corriger ce cas serait un réflexe du hub qui diffère ou saute son travail non essentiel sous lag. Il n'existe nulle part. Preuves :
  - `forge_loop_sentinel.py:88-93` : le lag n'a aucun effet hors journal ;
  - `:227` : le seul effecteur se déclenche à 60 s ;
  - `forge_videur.py:1037-1042` : la vue agrégée s'exécute sans condition ;
  - `forge_otel_export.py:84-121` : aucune condition sur le lag ;
  - aucun lecteur de `stats()` dans une décision.
- Les mécanismes voisins sont de deux natures :
  - **NON CÂBLÉS** au lag, et de toute façon **INCAPABLES** sur une cause par appel : sommeil Hamilton, palier des exécuteurs ;
  - **câblé mais hors cible** : le cortisol.

---

## 3. Désaccords avec le rapport AGY (point par point, non fusionnés)

| # | Affirmation AGY | Ma position | Ce qui tranche |
|---|---|---|---|
| D1 | `logs/coagulation.log` INTROUVABLE (en-tête, boucle 1) | Le fichier existe. Les journaux ne sont pas versionnés : il manquait seulement dans le worktree d'AGY | Lu ici : 97 lignes le 20/11, dont `08:06:01Z [ESCALADE] organ_pulse:heartbeat` |
| D2 | Boucle 2 **PROUVE** : cortisol → « throttling anticipé au spawn » | **Contesté.** Le chemin de spawn des agents ignore le cortisol. L'effet « moins de sorties cloud » n'est pas mesuré : la boucle est en **L3**, pas prouvée au sens d'un effet sur le corps | `app/forge_sandbox_exec.py:427` (`cortisol_threshold=1.01`) et commentaire `:420-426` |
| D3 | « Seul `forge_organ_pulse` émet encore CORTISOL_FRUSTRATION » | Accord sur le fait. **Désaccord sur la conséquence**, qu'AGY ne tire pas : le gate lit ce cortisol comme des « échecs de route ». En réalité il porte une embolie du corps, donc la voie LLM bascule plus vite **pendant une embolie** | `forge_orchestration_gate.py:169` (docstring : afférent = `punish`), `:194-195` ; `forge_motivation.py:239` (cassé) |
| D4 | Boucle 3 PROUVE par `tests/test_homeostat_adaptive_thresholds.py:47-71` | Au premier passage, 8 tests sur 10 du fichier passaient, faute de base. **[corrigé]** À la passe de correction, ils passent tous (10/10). Le désaccord porte sur le niveau, pas sur les tests : l'effet est un `tau` de détecteur, donc **L3**. L'expiration de `threat_salience` (120 s) contre le tick de 300 s rend en plus la boucle intermittente | exécution pytest (§0) ; `forge_endocrine.py:170` ; `forge_homeostasis_orchestrator.py:229-235` |
| D5 | Boucle 7 PROUVE : le cœur « adapte le battement commun » | Accord sur L3. **Désaccord sur la portée** : la période ne règle que le pouls de vie. Le travail suit `cycle_s`, et non le cœur. Effet physiologique nul ; sous stress, la tachycardie ne fait qu'ajouter des écritures de heartbeat | `app/forge_heartbeat.py` `Cadence.tour` (`cycle_s`) contre `Cadence.dormir`/`_accorder` (`tick_s`) |
| D6 | « Le SNN est un PRÉDICTEUR, jamais un régulateur » (`banc_snn_shadow.py:1`) | Le **câblage** le contredit : l'adrénaline du SNN est un chronotrope de poids 1,0 et modifie la période cardiaque (L3 observé en exécution). L'intention reste NON TRANCHE ; le fait, lui, est tranché | `forge_cardiac_node.py:103`, `:128-136` ; `forge_resource_manager.py:2265-2276` ; `cardiac_pulse.json` 10:31:48 `adrenaline=0.49` |
| D7 | Boucle 1 Hamilton **OBSERVE** (« exécution live non sondable en lecture seule ») | Elle est sondable, et **mesurée : L4** (attribution partielle) | `sandbox/lifecycle_actions.jsonl` 09:24:59Z, 09:29:05Z → 09:33:11Z 69,7 % |
| D8 | Q3 : `forge_loop_sentinel` est un « réflexe local » qui réfute la thèse | **Partiellement contesté.** Son seul effecteur est un arrêt à 60 s. Entre 300 ms et 60 s, rien ne se passe. Ce n'est pas une régulation de charge | `forge_loop_sentinel.py:88-93`, `:227` |
| D9 | TSH lu par `rag_warmer` → « drainage borné » (OBSERVE) | **[corrigé, tranché]** Le chemin existe : rôle à seuil 0,1 (`:223-228`), puis `backfill(limit=300, batch_size=32)` (`:146`), appelé par `cycle:305`. La mesure « LU 0 » (`:86`) date du 20/09, avant l'ajout de `_observer_signal` (`:81-106`). Accord sur **L2**. Que le drainage fasse baisser l'arriéré reste **NON TRANCHE** : le capteur est figé à 46061, sur un instantané de 10 à 12 h | `forge_pluripotent_workers.py:81-146`, `:223-228` ; `organ_pulse.log` (`embed_backlog`) |
| D10 | INSULIN : « effet réel nul » | Accord, avec une aggravation : `_transduire` enregistre une **fausse transduction**, ce qui fausse aussi la mesure du couplage. L'appel réel est à `:701` (AGY écrit `:705`) | `forge_rag_warmup.py:678`, `:701` |
| D11 | `forge_watch_agent_worker` se met en pause seul (`L174-175`) | Non relu | **NON TRANCHE** |
| D12 | `forge_endocrine_system` pointe sur `RAG/embeddings.db`, donc `readonly database` | Le chemin est confirmé ; l'erreur `readonly` n'a pas été exécutée | `forge_endocrine_system.py:76` ; conséquence **NON TRANCHE** |
| D13 | ADENOSINE INTROUVABLE | **[corrigé]** Accord | regex à 0 occurrence dans `app/*.py` et `tools/*.py` |
| D14 | Q3-1 : le sampler « s'auto-régule » et cite `should_throttle` comme garde local « durci sous cortisol » | Le durcissement existe (`:2706-2712`), mais il est contourné sur le chemin sandbox et ne dure qu'≈ 5 min par émission | `forge_sandbox_exec.py:427` ; demi-vie `forge_endocrine.py:160` ; niveaux à 0,80 dans `organ_pulse.log` |
| D15 | **[corrigé]** `DOPAMINE_SUCCESS` : « directive persona (≥ 0,4) ; kick biblio (≥ 0,3) », OBSERVE (table l.108) | **Désaccord sur l'effet.** La coagulation dose `consumed/500` : au plus 0,034 le 20/11, sous les deux seuils. Le seul émetteur vivant n'atteint jamais ses lecteurs ; il n'y a **aucun consommateur opérationnel en pratique** | `forge_coagulation.py:396` ; `forge_pluripotent_workers.py:237-242` ; `coagulation.log` 08:11:02Z (`consumed: 17`) |
| D16 | **[corrigé]** Boucle 5 : « remédiation bornée… PROUVE » (l.34) | **L2 pour le soin `heal`**, qui reste en simulation (`"armed": false` à chaque passe du 20/11). Le soin d'intégrité est armé mais sans effet (0 acquitté sur 22). Seules l'escalade et le drainage de la file sont en exécution. AGY omet aussi que `_triage` ignore la clé `escalade` du pouls | `coagulation.log` 07:25:58Z à 09:16:09Z ; `forge_coagulation.py:144`, `:385` ; `forge_organ_pulse.py:1199` |
| D17 | **[corrigé]** Boucle 4 : sentinelle « lancée par `tools/nokido_hub.py` (`L7423`) » ; dump « sur `lag > threshold` » | Ligne 7423 : c'est l'import ; l'appel est à **l.7425**. Le dump `faulthandler` est **armé avant chaque tick**, sans condition (`forge_loop_sentinel.py:110-112`). Le seuil ne déclenche que la ligne datée et `_record_lag` (`:127-134`). Point mineur, sans effet sur le niveau | `tools/nokido_hub.py:7422-7425` ; `forge_loop_sentinel.py:108-134` |
| D18 | **[corrigé]** INSULIN : le lecteur `warmup_rag` est « le seul déclaré », effet nul | Accord, et c'est pire : le lecteur ne tourne **jamais** en autonomie. Son seul appelant est un outil manuel | graphe d'appels : `tools/forge_knowledge_pack.py:131` |
| D19 | **[corrigé]** Boucle 1 Hamilton : AGY ne mentionne aucun effet secondaire | L'oscillation sommeil/réveil est **mesurée et figée en NR** le 7/11 : 33 mises en sommeil en 3 s, 33 reprises, puis 35 rendormis en 2 min. La baisse de RAM de cette fenêtre (84,1 → 58,3 %) revenait surtout à `forge_docker_keeper` (5,43 Go), pas à Hamilton (1,8 Go visés) | `tests/nr/test_oscillation_sommeil_reveil_nr.py:4-11` (5/5 verts) |

### 3 bis. Corrections de mon propre tour 1 (C1)

| # | Affirmation C1 | Correction | Ce qui tranche |
|---|---|---|---|
| E1 | Boucle 1 PROUVE ; « refus THROTTLED à 75,2 %, compatible avec le seuil durci (85 − 10) » | **FAUX.** Le gate sandbox neutralise le cortisol. Le refus vient d'un seuil RAM propre au processus hub, dont la valeur est ILLISIBLE. Boucle 1 reclassée en **L3** | `forge_sandbox_exec.py:427` ; mes refus à 78,3-78,6 % avec un cortisol à 0,54 (pouls 09:26Z) |
| E2 | Test `test_sous_cortisol_le_frein_mord_plus_tot` vert | Au premier passage, il échouait en lot et passait seul : c'est une dépendance à l'ordre, due à la double identité du module `forge_endocrine`. **[corrigé]** Dans le lot de 58 tests de la passe de correction, il passe (9/9) : l'échec n'est pas reproduit dans cet ordre. La fragilité reste plausible, mais elle n'est pas prouvée de façon stable | exécution pytest, §0 |
| E3 | Boucle 5 : consommation de l'adrénaline ILLISIBLE | Elle est consommée par le cœur, en **L3** observé | `cardiac_pulse.json` ; `forge_cardiac_node.py:103` |
| E4 | Boucle 6 : émetteur de la noradrénaline ILLISIBLE | `forge_resource_manager.py:6167`, via `_regulation_hamilton_tick`, appelé par `_sampler_loop` | `get_function_dependencies` |
| E5 | Boucle 7 TSH/INSULIN → taille de lot : OBSERVE | **Leurre** : `batch_size` n'est jamais transmis | `forge_rag_warmup.py:701` |
| E6 | Q4-3 : « tableau d'escalade cause ILLISIBLE » expliqué par l'absence de `points` | `_points_embolie` (`forge_organ_pulse.py:1098-1102`) et `_causes_embolie` (`forge_coagulation.py:187-200`) existent, et devraient produire une cause. Que la cause reste ILLISIBLE à 08:06:01Z est **NON TRANCHE** (code chargé par le daemon ?) | `coagulation.log` 08:06:01Z |
| E7 | **[corrigé]** La sentinelle est armée à `tools/nokido_hub.py:7408` | L'appel est à **l.7425** (import à l.7422-7423) | `tools/nokido_hub.py:7422-7425` |
| E8 | **[corrigé]** Silence sur `forge_motivation` | Les émetteurs `reward` et `punish` sont cassés par `metadata=` : AGY avait raison, C1 l'avait manqué | `forge_endocrine.py:372-380` (paramètres nommés, sans `**kwargs`) ; `forge_motivation.py:169-181`, `:234-239` |
| E9 | **[corrigé]** Coagulation : le soin `heal` est le soin du corps | Il est en simulation (`"armed": false`), et le soin d'intégrité armé n'a acquitté aucun constat sur 22 | `coagulation.log` 07:25:58Z à 09:16:09Z |

### 3 ter. Reclassement des boucles des deux rapports

| Boucle | C1 (tour 1) | AGY | **Niveau reclassé** |
|---|---|---|---|
| Pouls → cortisol → frein des spawns | PROUVE | (AGY 2) PROUVE | **L3** (effet non attribuable, hors cible) |
| Pouls → critical_events → coagulation | PROUVE | (AGY 5) PROUVE | **L4 sur la file**, L3 sur l'escalade (bruit, voir §5) |
| Gel → kill → relance | OBSERVE | (AGY 4) OBSERVE | **L0, câblé jusqu'à L3** (jamais exercé) |
| Lag → diagnostic | capteur PROUVE, boucle ouverte | inclus dans 4 | **L3** (pouls), aucun effet sur le lag |
| Vitaux → SNN → adrénaline | OBSERVE | partiel | **L3** (cœur), pas de L4 |
| Pression RAM → exécuteur | OBSERVE | (AGY 1) OBSERVE | **L3** (code) |
| Pression RAM → Hamilton → sommeil | — | (AGY 1) OBSERVE | **L4** (attribution partielle) |
| TSH → `rag_warmer` → `backfill` | OBSERVE | OBSERVE | **[corrigé] L2** (effet inobservable, capteur figé) |
| INSULIN → taille de lot | OBSERVE | leurre | **[corrigé] L1** (lecteur jamais exécuté en autonomie) |
| Coagulation → soin `heal` | (inclus) | (AGY 5) PROUVE | **[corrigé] L2** (simulé : NON AUTORISÉ) |
| Coagulation → soin d'intégrité | — | (inclus) | **[corrigé] L3 sans effet** (0 acquitté sur 22) |
| Coagulation → dopamine → `watch_refresher` | — | OBSERVE | **[corrigé] L2** (dose de 0,034, sous le seuil de 0,3) |
| Charge, menace, surprise → `tau` | OBSERVE | (AGY 3) PROUVE | **L3** |
| Algédonique S3 → S5 | OBSERVE | déclaratif | **L2** (un dict rendu, `forge_viable_system.py:288-294` ; `s5_gate_allocation` : 0 appelant) |
| Panne de worker → ADRENALINE_HUB_PRESSURE | ouverte par choix | orpheline | **L0-L1, aucun consommateur** |
| OTEL qui se coupe seul | PROUVE | — | **L3** (test) |
| Réfractaire de la coagulation | PROUVE | inclus dans 5 | **L3** (en exécution) |
| Pouls → soin du WAL | PROUVE | — | **L4 local** (récidive) |
| CYTOKINE_RSI ↔ soif | — | (AGY 6) OBSERVE | **L0, câblé jusqu'à L3** |
| Cœur sinusal → cadence | — | (AGY 7) PROUVE | **L3**, sans effet physiologique |
| Immunité adaptative | — | non branchée | **L0** (`check_request` : seul appelant `main:240`) |
| `pulse_auto_conserve` | — | no-op | **L0** (0 appelant) |

---

## 4. Effets secondaires et oscillations connus

1. **Oscillation de Hamilton.** `NokidoTaskExecutorAntigravity` est réveillé à 09:09:23Z (RAM 65,7 %), rendormi à 09:26:59Z (78,1 %, 1496,8 Mo), puis passé en `ARRETER` à 09:29:05Z. L'hystérésis existe (seuil 78 %, plafond de reprise 73 %), mais le cycle dure ≈ 18 min.
2. **Hamilton → flaps → escalades à l'owner.** À 09:31:09Z, la coagulation escalade 6 flaps `sev=warn`. Cinq d'entre eux concernent des services endormis par Hamilton entre 09:24:59Z et 09:29:05Z : HotFolder, AutonomousLoops, GithubBridgeMCP, GraphExplorer et OpencodeGlm. La corrélation porte sur le nom et l'heure ; **la causalité n'est pas prouvée**. Le tri par mot-clé `service` (`forge_coagulation.py:144`) envoie ces flaps à l'owner.
3. **La coagulation contredit le pouls.** À 08:06:01Z, elle escalade `organ_pulse:heartbeat` alors que le pouls avait décidé de ne pas alerter à la première occurrence (`forge_organ_pulse.py:1198-1201`). Le tri par mots-clés l'a reclassé (`forge_coagulation.py:144`).
4. **Le cortisol se prolonge au-delà de son TTL.** Il est émis avec `ttl_s=1800`, mais on le relit à 0,61 à +34 min (09:16Z) et à 0,54 à +44 min (09:26Z). Le TTL ne l'éteint pas à 30 min dans ce que le pouls lit.
5. **Le cortisol du pouls change de sens en route.** Le gate le lit comme des « échecs de route » et bascule de voie plus vite (`forge_orchestration_gate.py:194-195`), alors qu'il signale une embolie. Le cœur, lui, accélère (poids 0,5).
6. **WAL récidivant.** Le WAL atteint 0,73-0,74 Go, est tronqué, puis revient. Le soin traite le symptôme. **[corrigé]** Nouveau soin à 09:36:45Z (`organ_pulse.log`), une heure après celui de 08:32:33Z.
7. **[corrigé] Iatrogénie passée du cortisol, documentée dans le code.**
   - Le 29/07 : 471 spawns refusés en 5 min sur des ressources saines. Le cortisol relâché pour une absence de daemons empêchait précisément de les relancer (`forge_organ_pulse.py:1122-1136` ; `forge_resource_manager.py:2687-2697`).
   - Le 07/07 : cortisol « latché chronique », qui a conduit à le neutraliser dans la sandbox (`forge_sandbox_exec.py:420-426`).
   - Le garde d'absence actuel est **vu en exécution** le 20/11 : « cortisol NON relâché — embolie d'ABSENCE seule » à 07:21:49Z et 07:52:07Z.
8. **[corrigé] Le régulateur RAM vit dans le processus qui gèle.** Les lignes `hamilton_arme` de `lifecycle_actions.jsonl` sont émises par le processus `nokido_hub` (cmdline de la ligne 09:49:48Z). Le sampler et Hamilton sont des threads du hub, et non sa boucle asyncio. Un gel de cette boucle ne les arrête donc pas, d'après le code : `_sampler_loop` tourne en thread (`forge_resource_manager.py:2188`).

---

## 5. Verdict

**B : thèse PARTIELLEMENT CONFIRMÉE.** La régulation existe par endroits, mais elle est incomplète, peu observable, et souvent hors cible. Le travail consiste à réparer les boucles manquantes.

**Décompte :**
- **L4 : 3 boucles.**
  - Hamilton (RAM → sommeil des services → RAM en baisse). C'est **la seule boucle L4 inter-organes qui agit sur une ressource**, et son attribution est partielle.
  - Drainage de `critical_events`.
  - Soin du WAL (local, récidivant).
- **L3 en exécution : 5.** Lag → pouls → cortisol ; adrénaline SNN → cœur ; gate P1 RAM → refus et éviction ; réfractaire de la coagulation ; cortisol relâché puis relu.
- **L3 par code ou test : 8.** Cortisol → `should_throttle` (test fragile) ; cortisol → gate ; CORTISOL_QUOTA_CLOUD → routeur, échantillonnage et gate ; threat_salience → `tau` ; noradrénaline → exécuteur ; CYTOKINE_RSI ; cache OTEL ; z au boot.
- **Cassés ou leurres : 5.** `reward`, `punish`, warmup INSULIN/TSH, `get_endocrine_levels`, `pulse_auto_conserve`.
- **Sans consommateur opérationnel : 17 lignes « oui »** **[corrigé]**.
  - 16 dans la table 1a. Deux émetteurs sont cassés (`reward`, `punish`). La dopamine de la coagulation est « oui en pratique » (dose sous les seuils). L'ADENOSINE est inexistante.
  - TSH sort de la liste : son chemin vers `rag_warmer` est relu en L2.
  - 1 dans la table 1b : le lag, dans le hub.
- **[corrigé] Effets nuls ou non autorisés.** Le soin `heal` est simulé (L2, NON AUTORISÉ). Le soin d'intégrité est armé mais sans effet (L3).
- **Réserve sur la L4 de Hamilton.** Les lignes 09:24-09:33Z de `lifecycle_actions.jsonl` ont été lues au premier passage. Le fichier a tourné depuis, et elles n'ont pas pu être relues dans la passe de correction. Si l'on écarte cette boucle, il reste **2 boucles L4**, aucune inter-organes agissant sur une ressource. Le verdict ne change pas : **B** contre A tient par les L3 inter-organes en exécution (adrénaline → cœur, lag → pouls → cortisol), et **B** contre C par l'absence de toute L4 inter-organes indiscutable sur une ressource. Le drainage de `critical_events` agit sur une file, pas sur une ressource.

**Pourquoi pas C.** Une seule boucle L4 inter-organes agit sur une ressource. Surtout, la perturbation du 20/11 (lag de la boucle) **n'a déclenché aucune boucle capable de la réduire**. Son seul consommateur décisionnel (pouls → cortisol) agit hors cible.

**Pourquoi pas A.** La boucle Hamilton → superviseur → RAM fonctionne et elle est mesurée. Plusieurs voies endocriniennes atteignent L3, et des décisions locales existent (gate P1, exécuteurs, réfractaire). Les boucles inter-organes ne sont donc pas « largement inopérantes ».

---

## 6. Listes finales

### Boucles PROUVÉES (L4)

1. **RAM plancher → Hamilton → sommeil des services DIFFÉRABLES → baisse de la RAM.**
   - Preuve : `sandbox/lifecycle_actions.jsonl` 20/11 09:24:59Z-09:33:11Z (78,3 % → 69,7 %).
   - Réserves : attribution partielle (éviction ollama simultanée) ; oscillation et flaps (§4) ; oscillation du 7/11 figée en NR (D19).
   - **[corrigé]** Lu au premier passage seulement : le fichier a tourné et ces lignes n'ont pas été relues (§0).
2. **critical_events → coagulation → file drainée.**
   - Preuve : pouls 08:42Z « 5 non consommés », 08:52Z « 0 » ; `coagulation.log` 08:46Z `consumed 8`.
   - Réserve : l'effet porte sur une file, pas sur une ressource.
3. **wal_bloat → soin du WAL (boucle locale du pouls).**
   - Preuve : 08:32:33Z, 0,74 Go tronqués, puis « WAL sains » à 08:42:39Z.
   - Réserve : récidive, avec un nouveau soin à 09:36:45Z **[corrigé]**.

### Boucles OUVERTES, avec le maillon manquant

| Boucle | Maillon manquant (fichier:ligne) |
|---|---|
| Lag de boucle → hub | lecteur décisionnel dans le processus du hub : `stats()` (`forge_loop_sentinel.py:275`) n'entre dans aucune décision. Entre 300 ms et 60 s, aucun effecteur (`:88-93`, `:227`) |
| Pouls → cortisol → frein des spawns | condition atteinte ≈ 5 min seulement par émission (demi-vie `forge_endocrine.py:160` contre seuil `forge_resource_manager.py:2709`) ; neutralisée sur le chemin sandbox (`forge_sandbox_exec.py:427`) ; aucune mesure avant/après |
| Cortisol → escalade du gate | émetteur porteur du bon sens : `punish` est cassé (`forge_motivation.py:239`) |
| Récompense → dopamine | émetteur cassé (`forge_motivation.py:173`) |
| INSULIN / TSH → taille de lot | transmission de `batch_size` à `_warmup_app_index` (`forge_rag_warmup.py:701`) ; la fausse transduction `:678` masque l'absence |
| Adrénaline SNN → ? | effet au-delà du pouls de vie (`forge_heartbeat.Cadence.tour` ignore le cœur) ; récepteurs `supervisor` / `agt_security` non trouvés |
| Noradrénaline → exécuteur | mesure de l'effet (journal de réclamations refusées) : non lue, non trouvée |
| CORTISOL_QUOTA_CLOUD → routeur | mesure avant/après du taux de sortie cloud |
| Panne de worker → ADRENALINE_HUB_PRESSURE | récepteur (`forge_endocrine.py:219`, absence motivée `:236-239`) |
| Algédonique → S5 | effecteur : `algedonic_to_police` rend un dict (`forge_viable_system.py:288-294`) ; `s5_gate_allocation` a 0 appelant |
| Immunité adaptative | appelant en production de `forge_immune_adaptive.check_request` (seul appelant : `main:240`) |
| Gel ≥ 60 s → kill | preuve d'exercice : jamais déclenché, aucun test du kill cité |
| Flap → coagulation | tri cohérent avec la phase F « n'escalade rien » : le mot-clé `service` (`forge_coagulation.py:144`) escalade chaque `flap:* warn` |
| Lecteur endocrinien nerveux | `forge_nervous_system.get_endocrine_levels:37-42` (colonne `name` inexistante) |
| Rythme CONSERVE automatique | `forge_endocrine_system.pulse_auto_conserve` : 0 appelant ; corps réduit à `pass` (`:327-329`) |
| **[corrigé]** TSH → baisse de l'arriéré | mesure de l'effet : `embed_backlog` est figé à 46061 sur un instantané de 10 à 12 h (`organ_pulse.log`) ; le moteur qui appelle `PluripotentWorker.cycle` est ILLISIBLE |
| **[corrigé]** Drainage → dopamine → `watch_refresher` | dose : `min(0.8, consumed/500)` (`forge_coagulation.py:396`) reste sous le seuil de 0,3 (`forge_pluripotent_workers.py:240`) |
| **[corrigé]** Coagulation → soin `heal` | autorisation : `armed: false` (décision de l'owner, **NON AUTORISÉ**) |
| **[corrigé]** Coagulation → soin d'intégrité | effet : 0 acquitté sur 22, 21 constats illisibles (`coagulation.log` 07:25:58Z) |
| **[corrigé]** Menace → `tau` | adéquation temporelle : `ttl_s=120` (`forge_endocrine.py:170`) contre un tick de 300 s |

### CONSOMMATEURS MANQUANTS (signal → organe propriétaire)

| Signal | Organe émetteur, propriétaire du signal | Consommateur manquant ou attendu |
|---|---|---|
| lag de boucle (`stats()`) | `forge_loop_sentinel` (dans le hub) | travail non essentiel du hub : `forge_videur` (vue agrégée `:1037-1042`), `forge_otel_export`, `forge_authz_shadow.observer` (coupable à 10:29 locales) |
| ADRENALINE_HUB_PRESSURE | `forge_coagulation_cascade` (+ `forge_health_diagnostic`, `forge_endocrine_system`) | aucun récepteur déclaré |
| melatonin | `forge_glymphatic_gc` | récepteurs nommés sur le bus (supervisor, autonomy, orchestrator) : aucun lecteur |
| leptin (bus) | `forge_bounded_queue` | producteurs de la file (aucun frein) |
| reward_salience | `forge_amygdala` | aucun |
| agency_dopamine | `forge_agency` | aucun |
| HORMONE_FOCUS | `forge_endocrine_system` | aucun (non déclaré) |
| CORTISOL_EPISTEMIC | `forge_epistemic_veille` | aucun effecteur décisionnel (arousal seul) |
| LEPTIN_MAILBOX_FULL | `forge_health_diagnostic` | mailbox_purger en rapport seul (selon AGY) |
| INSULIN_VECTORIZATION | `forge_resource_manager` | `forge_rag_warmup` (lecteur leurre) ; backfill à lot fixe (selon AGY) |
| dopamine (minuscule) | `forge_agent_lats` | aucun hors affichage |
| DIALOGUE_SATISFACTION | aucun émetteur | aucun |
| anticorps `immune_antibodies` | `forge_immune_adaptive` | pare-feu : `check_request` jamais appelé en production |
| signal algédonique | `forge_homeostasis_orchestrator` / `forge_viable_system` | S5 et `forge_videur` : aucune décision de périmètre |
| **[corrigé]** DOPAMINE_SUCCESS (dose de la coagulation) | `tools/forge_coagulation` | `watch_refresher` et persona : présents, jamais atteints (0,034 contre 0,3 et 0,4) |
| **[corrigé]** ADENOSINE | aucun : le signal n'existe pas | — |

Je ne propose aucune architecture nouvelle. Les listes ci-dessus décrivent l'état du code et des journaux au 20/11.

---

## 7. Actions correctives (réparations de l'existant, aucune architecture nouvelle)

**[corrigé]** Cette section est ajoutée à la demande du conseiller. Chaque action répare un maillon déjà cité. Aucune ne crée de module, de daemon, de bus ni d'hormone.

| # | Action | Maillon réparé | Preuve de réparation attendue |
|---|---|---|---|
| 1 | `forge_motivation.reward` et `punish` : `metadata=` remplacé par `meta=` | émetteurs cassés (D11, E8) | sur une base isolée, `forge_endocrine.read("DOPAMINE_SUCCESS")` et `read("CORTISOL_FRUSTRATION")` sont > 0 après appel |
| 2 | `forge_rag_warmup.warmup_rag` : ne compter `_transduire` que si la taille de lot calculée atteint réellement l'indexeur | fausse transduction (D10, D18) | sous insuline à 0,9, la taille transmise est inférieure au nominal ; sinon, aucune transduction n'est comptée |
| 3 | `forge_coagulation._triage` : respecter `payload["escalade"]` posé par le pouls, et acquitter les `flap:*` en warn ou info (phase F) | deux étages d'escalade contradictoires (§4, points 2 et 3) | NR pure sur `_triage` avec les payloads du 20/11 (08:06:01Z et 09:31:09Z) |
| 4 | Rafraîchir le capteur `embed_backlog`, dont l'instantané a 10 à 12 h | effet TSH inobservable (D9) | âge de l'instantané < 7200 s dans le pouls |
| 5 | Journaliser, au site de chaque effecteur des boucles L3 inter-organes, le niveau du signal lu et l'état du corps avant/après, dans les journaux existants | aucune L4 inter-organes mesurable (§5) | une boucle passe en L4 sur journal avant/après |
| 6 | Décision de l'owner, hors du ressort de l'audit : armer ou non le soin `heal` | soin simulé (D16, E9) | `"armed": true` au journal, puis un effet constaté |

---

## 8. Limites

- **`logs/loop_lag.log`** : la queue lisible ne couvre que la fin de matinée (09:38:22Z-09:42:33Z à la passe de correction). Les piles de 08h, qui nommaient le videur et la sonde OTEL selon le NR, **n'ont pas été relues**. Le point §2A OTEL reste donc NON TRANCHE sur la répétition des blocages de 4 à 10 s.
- **`sandbox/lifecycle_actions.jsonl`** a tourné : la L4 Hamilton repose sur la lecture du premier passage (§0).
- **Historique** : sans `git log`, l'état « avant » vient de `git diff HEAD~40`, qui peut différer de l'état en service à 08h.
- **Non relus, donc jamais comptés comme prouvés** :
  - les émetteurs `forge_econome`, `forge_health_diagnostic`, `forge_amygdala`, `forge_agency`, `forge_glymphatic_gc`, `forge_bounded_queue`, `forge_agent_lats` et `forge_self_patcher` ;
  - les réflexes de `forge_semantic_firewall` et de `forge_watch_agent_worker` ;
  - le moteur qui appelle `PluripotentWorker.cycle` ;
  - la valeur de `LAFORGE_RAM_THRESHOLD` dans le processus hub ;
  - le journal des `alerter_owner` du pouls (logger `_jlog`).
- Aucun code modifié, aucun service redémarré, aucune requête RAG, aucun push.
