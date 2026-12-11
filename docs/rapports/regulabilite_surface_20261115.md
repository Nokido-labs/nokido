# Régulabilité de la surface — 2026-11-15

> Audit LECTURE SEULE. Demande owner 15/11 : « la régulation homéostatique doit être fonctionnelle sur chaque brique de Nokido ; le corps et ses prothèses doivent TOUTES être régulables par Nokido ».
> Mesure du jour (fournie par la tâche, non re-mesurée ici) : refus RAM à 84-87 % toute la journée, `liberer_ram` noop, embolie `organ_pulse` (phantom_services, event_loop) escaladée, Docker (vmmemWSL ~3 Go), TraceSidecar 1,5 Go, exécuteurs sans tâche ~1,5 Go chacun.
> Correctifs EN VOL, non refaits ici : `liberer_ram` endort un exécuteur inactif (GPTOSS) ; régulation par la demande (GPTOSS) ; embolie → soin (GLM) ; verrou agy (DEFAUT3).

## 0. Méthode et limites

- Lu : `proxy_deno/core/services.toml` (noms, `disabled`, `essential`, `neverSleep`, ports, lignes 1-2609 par motifs ; blocs NokidoMCP L104-238 et NokidoOllama L240-266 en entier) ; `app/forge_organ_demand.py` (squelette + L1-70) ; `app/forge_resource_manager.py` (`request_resources` L6569-6947, `_heavy_evictable_services` L4222-4437, `_evict_conditions_met` L3884-3936, `classe_hamilton` L5141-5156, `plan_hamilton` L5234-5282, `_sleep_service_verdict` L4545-4579, `docker_release_prothese` L3269-3330, `liberer_ram_pour_hub` L6549-6566, seuils L1098-1099 et L5288) ; `app/forge_mcp_registry.py` L7850-7862 ; `tools/forge_docker_keeper.py` (squelette, `_maybe_release` L1698-1741, `_retient_docker` L1659-1669, `_release_docker` L1369-1425) ; `tools/forge_coagulation.py` (`_triage` L115-156, `_SECURITY`/`_SERVICE` L67-68) ; `tools/forge_organ_pulse.py` (table des contrôles L847-853).
- ILLISIBLE (budget d'outils plafonné à 50 000 car., sous-agents refusés par hook, `read` bridé à 7 lectures/15 min) : `docker_surface_ram` (~L2919, corps non lu) ; `_OWN_CONTAINERS`, `WANT_TTL_S`, `RELEASE_GRACE_S`, `RELEASE_ENABLED` de `forge_docker_keeper.py` (valeurs non lues) ; `ABSENCE_SIGNS` de `forge_organ_pulse.py` (valeur non lue) ; `_HAMILTON_TIERS_LENTS` (valeur non lue) ; le `wave` de la plupart des services (seuls NokidoMCP L114, NokidoOllama L247, NokidoNetcfgProxy L274, NokidoTaskExecutor L1722 = 4, NokidoTaskExecutorAgy L1755 = 5, NokidoServiceCrashWatcher L2601 = 4 ont été vus) ; les `deps`/`heartbeat` sont relevés par motif (lignes citées), pas par bloc complet ; le corps de `tools/forge_task_executor.py` (seuls `_reveil_tache_deposee` L555 et le mot « sieste » vus) ; `tools/forge_llama_keeper.py` hors L726 et L976 ; `tools/forge_lmstudio_keeper.py` ; la liste réelle des conteneurs Docker et des modèles chargés (aucune mesure vive lancée : tâche en lecture seule).
- Ce qui est ILLISIBLE n'est PAS déclaré absent.

## 1. Le régulateur tel qu'il est (ce qui conditionne toutes les lignes)

1. **La demande d'organe n'est consultée par aucun régulateur.** `app/forge_organ_demand.py:26-27` : « CE MODULE NE DECIDE RIEN. Aucun regulateur ne le consulte encore ». Le seul émetteur `acquerir()` vu : `app/forge_circadian.py:941` (relance circadienne d'un service pour un cycle). La couche liveness est interdite d'émettre (`LIVENESS_INTERDITE`, `forge_organ_demand.py:66-71`). Les « demandes » réellement lues par le régulateur sont des **intentions-drapeaux** : `llama_wanted`, `lmstudio_wanted`, `docker_wanted`, `chains_active` (`forge_resource_manager.py:3926-3934`, via `get_active_intents`).
2. **`liberer_ram` = `request_resources(besoin, allow_evict=True, deleguer=False)`** (`forge_mcp_registry.py:7850-7862` → `forge_resource_manager.py:6549-6566`). Échelle : 1bis caches propres (`run_reclaimers`) → 2a Ollama LRU (`_evincer_ollama_lru`, L6517) → 2b llama-server :8091 → 2b-bis éviction par capacité → 2b-ter cumul Hamilton → 2c pause Docker → 2c-bis extinction Docker → 2d restart d'un pilier ballonné (`request_resources`, L6569-6947).
3. **Pourquoi `noop` entre 84 et 87 %** (déduction du code, à confirmer par le journal `_audit_lifecycle`) :
   - 2b-bis exige `_evict_conditions_met()` : urgence = < 2,5 Go **ou** < 15 % libres (`forge_resource_manager.py:1098-1099`, test L3918-3922). À 84 % (16 % libres) et avec > 2,5 Go libres : « pas d'urgence » → 0 candidat. Même en urgence, toute chaîne active, `docker_wanted`, `llama_wanted` ou `lmstudio_wanted` abstient (L3926-3934).
   - 2b-bis ne retient QUE les exécutables `llama-server`, `ollama`, `lms` (`reloadable`, ~L4288 ; filtre L4330) **rattachés à un port du registre superviseur** (`_supervisor_ports`, L4299-4304). Un exécuteur (python + CLI), TraceSidecar (python), vmmemWSL : **hors champ par construction**.
   - 2b-ter (Hamilton, seule voie qui voit TOUT service du registre déclaré au TOML, `plan_hamilton` L5234-5282) ne joue qu'au-dessus de **90 %** (`_EVICT_CUMUL_SEUIL_PCT`, L5288 ; garde L5299 ; appel L6829). À 84-87 % il ne s'arme jamais.
   - 2c-bis (Docker) : abstention si surface ILLISIBLE, gain < seuil, `docker_wanted`, chaîne active ou réfractaire (`docker_release_prothese`, L3291-3316).
   → Dans la bande 84-87 %, le seul levier qui touche exécuteurs/TraceSidecar n'existe pas ; d'où `noop`.
4. **Levier d'endormissement gouverné** : `_sleep_service_verdict` → `POST {superviseur}/sleep/{service}` (`forge_resource_manager.py:4568`), refus si travail en vol sauf urgence vitale (L4555-4562), mémorisation pour rendre (`_retenir_evince`, L4571). Réveil : `forge_supervisor_ctl ensure` → `POST /supervisor/service/start/<nom>` (route rappelée `services.toml:1150` ; procédure 93f3c5fac). Classe de délestage : `classe_hamilton` (L5141-5156) — VITAL si `essential`, `neverSleep`, wave 1-2 ou capacité critique ; DIFFERABLE si `essential=false`, wave ≥ 4 et tier lent ; sinon UTILE.
5. **Attribution RAM** : Hamilton lit la mémoire privée du **pid du registre** (`_memoire_privee_mb(pid)`, L5279) ; 2b-bis lit la mémoire privée des process `reloadable` et remonte au service par filiation ≤ 3 (L4330-4340). Les enfants d'un service (CLI node.exe d'un exécuteur, runner d'ollama) ne sont **pas sommés** par Hamilton : ILLISIBLE dans le plan (le corps de `_memoire_privee_mb` n'a pas été lu).
6. **Signaux** : `organ_pulse` contrôle `phantom_services`, `port_clashes`, `comm_bricks`, `event_loop`, `critical_signals`, `ram`, … (`tools/forge_organ_pulse.py:847-853`). Le consommateur est `forge_coagulation._triage` (L115-156) : soin seulement si les embolies ⊆ `ABSENCE_SIGNS` (L137-141) ; sinon le blob contient « service » (`phantom_services`), mot de `_SERVICE` (L68) → **escalade** « service dégradé » (L142-143). Embolie `phantom_services`+`event_loop` ⇒ escalade : c'est le symptôme du jour (correctif GLM en vol).

Légende des colonnes répétées :
- **AUCUN** (col. 1) = aucun émetteur de demande ou d'intention vu.
- **SUP** (col. 2) = levier gouverné du superviseur (`_sleep_service_verdict` L4545-4579 / réveil `ensure`) — **déclenché par le régulateur seulement via 2b-ter (> 90 %)**, sauf mention.
- **H** (col. 3) = « oui (pid registre, Hamilton L5279), enfants ILLISIBLE ».
- **HB** (col. 5) = battement déclaré → `organ_pulse` `daemon_heartbeats`/`phantom_services` (L847-853) → `coagulation._triage` → escalade (L68, L142-143). **PORT** = port → `port_clashes`/`mute_ports` → même consommateur.
- Un service `disabled=true` est éteint : col. 2 = réveil seul, col. 3 = sans objet tant qu'il dort.

## 2. Table — une ligne par brique

### 2.1 Services de `services.toml`

| Brique (services.toml:ligne) | (1) Demande | (2) Levier sommeil/réveil | (3) RAM lisible | (4) Essentiel | (5) Signal → consommateur | (6) Manque |
|---|---|---|---|---|---|---|
| NokidoMCP (hub) :105 | AUCUN (socle) | AUCUN (essential+neverSleep :123-124) ; caches rendus par 1bis `run_reclaimers` | H + reclaimers (matrice dense ~2,3 Go, :144-145) | oui | HB `sandbox/hub.heartbeat` :133 | aucun pour l'organe ; graisse = 1bis |
| NokidoOllama :241 | `llama_wanted` ne le couvre pas ; modèles : AUCUN | process AUCUN (essential :252) ; modèles : 2a `_evincer_ollama_lru` (L6517) + `OLLAMA_KEEP_ALIVE=30s` :261 | serve : H ; runner : via 2b-bis seulement (filiation, L4334-4340) mais service essential → `predict_impact` ≠ safe | oui | PORT 11434 ; `/api/tags` ment (:242-244) | runner fuyant (dette 26-07) non rattaché/évinçable : voir C4 |
| NokidoNetcfgProxy :269 | AUCUN | AUCUN (essential+neverSleep :279-280) | H | oui | PORT 8767 | — (VITAL assumé) |
| NokidoNetcfgMCP :283 | AUCUN | AUCUN (essential :298) | H | oui | PORT 8768 | lazy ? ILLISIBLE |
| NokidoHubBlackbox :320 | AUCUN | AUCUN (neverSleep :336) | H | oui (neverSleep) | HB :327 | — |
| NokidoCardiacNode :355 | AUCUN | AUCUN (neverSleep :369) | H | oui (neverSleep) | HB :359 | — |
| NokidoDockerKeeper :378 | AUCUN | SUP | H | non (:384) | HB fast :408-409 | c'est l'effecteur Docker : l'endormir coupe la régulation Docker → devrait être neverSleep |
| NokidoAfferent :423 | AUCUN | SUP | H | non (:429) | HB :432 | régulateur endormable : idem |
| NokidoLlamaKeeper :442 | AUCUN | AUCUN (neverSleep :466) | H | oui (neverSleep) | HB slow :457-458 | — |
| NokidoQdrantSidecar :475 (port 8098) | AUCUN | SUP (porteur d'état → exclu de 2b-bis) | H | non (:483) | PORT 8098 | capacité `dense_search` : ILLISIBLE si déclarée |
| NokidoQdrantServer :493 (6333) | AUCUN (deps de EpistemicSoif :993) | SUP (exclu 2b-bis, état) | H | non (:503) | PORT 6333 ; vidage WS par docker_keeper `_tick_vidage_qdrant` | — |
| NokidoLogGuard :515 | AUCUN | SUP | H | non | HB :523 | — |
| NokidoBiblioWorker :531 | AUCUN | SUP | H | non | HB :540 | demande d'ingestion non émise |
| NokidoLMStudioServer :547 | `lmstudio_wanted` (L3933) | disabled :548 ; arrêt `lmstudio_arret_si_inactif` (L3814) ; 2b-bis (`lms`) | 2b-bis (`lms.exe`) + H | non | HB :556 | — (régulé) |
| NokidoGeminiAutonomous :565 | AUCUN | disabled :580 | — | non | HB :585 | — |
| NokidoLMStudioKeeper :590 | AUCUN | disabled :591 | — | non | HB :598 | — |
| NokidoSecretary :605 | AUCUN | SUP | H | non | HB :614 | demande |
| NokidoHormonesListener :623 | AUCUN | SUP | H | non | HB fast :632-633 | capteur endocrinien endormable |
| NokidoOrganPulse :641 | AUCUN | AUCUN (neverSleep :661) | H | oui (neverSleep) | HB :663 (émetteur des embolies) | — |
| NokidoCoagulation :676 | AUCUN | AUCUN (neverSleep :686) | H | oui (neverSleep) | HB :688 (consommateur) | escalade au lieu de soin (GLM en vol) |
| NokidoTdrSentinel :700 | AUCUN | SUP | H | non | HB fast :708 | sentinelle endormable |
| NokidoExegolMCP :719 | AUCUN | disabled :721, réveil `POST :8765/supervisor/...` | — | non | PORT 8770 | — |
| NokidoCTFBrowserMCP :743 | AUCUN | disabled :745 | — | non (neverSleep :755 une fois réveillé) | PORT 8771 | neverSleep = ~300 Mo tenus après réveil (:745) |
| NokidoDenoProxy :760 | AUCUN | AUCUN (essential :771) | H | oui | PORT 8000 | — |
| NokidoDenoHubMCP :775 | AUCUN | SUP | H | non | PORT 8769 | — |
| NokidoHomeostasis :789 | AUCUN | AUCUN (neverSleep :815) | H | oui | HB :817 | — |
| NokidoBrainWorker :820 | AUCUN | disabled :828 | — | non | PORT 5557 | — |
| NokidoBrainWorkerRust :832 | AUCUN | disabled :839 | — | non | PORT 5557 | — |
| NokidoEmbedWorkerIsolated :843 | AUCUN | disabled :850 | — | non | HB :852 | — |
| NokidoGoDispatcher :856 | AUCUN | SUP | H | non | PORT 8779 | — |
| NokidoHebbian :868 | AUCUN | SUP | H | non | HB :877 | — |
| NokidoGraph :884 | AUCUN | disabled :889 | — | non | PORT 7474 | — |
| NokidoGeminiDaemon :904 | AUCUN | disabled :905 (`ensure`) | — | non | HB :913 | — |
| NokidoMultiLLMDaemon :916 | AUCUN | disabled :917 | — | non | HB :925 | — |
| NokidoIngestDaemon :929 | AUCUN | SUP (rallumé owner :930) | H | non | HB :938 | demande d'ingestion non émise |
| NokidoHotFolder :945 | AUCUN | SUP | H | non | HB :954 | — |
| NokidoEpistemicSoif :960 | AUCUN (deps 8099/6333 :993) | SUP | H | non | HB :995 | ses deps ne se traduisent pas en demande d'organe |
| NokidoQdrantSync :1016 | AUCUN | disabled :1032 | — | non | HB :1039 | — |
| NokidoCaddyTLS :1052 | AUCUN | AUCUN (neverSleep :1071) | H | oui | PORT 8443 | — |
| NokidoDeportEmbed :1088 | AUCUN | SUP | H | non | HB slow :1096 | — |
| NokidoEmbedTrigger :1109 | AUCUN | disabled :1110 | — | non | HB :1121 | — |
| NokidoAutonomousLoops :1133 | AUCUN | SUP | H | non | HB :1140 | — |
| NokidoLlamaNative (coder :8091) :1148 | `llama_wanted` (intention) ; `forge_llama_keeper.py:976` l'épargne | disabled :1150 ; arrêt 2b `llamacpp_native_stop` (request_resources) ; arbitrage `arbitrer_pression` | `llamacpp_native_status().ram_gb` + 2b-bis | non | PORT 8091 | régulé (seule brique à demande + levier + arbitrage) |
| NokidoLlamaEmbed (:8099) :1170 | AUCUN (pilier `is_critical`) | 2b-bis si critique ET inactif (L4361-4407) ; 2d restart si ballonné | 2b-bis + H | non (pilier protégé par capacité) | PORT 8099 | demande réelle (backlog) non émise en `acquerir` |
| NokidoLlamaBitnet :1246 | AUCUN | disabled :1248 | — | non | PORT 8093 | — |
| NokidoLlamaReranker :1262 | AUCUN | disabled :1263 ; `_piliers_on_demand` (`forge_llama_keeper.py:726`) | — | non | PORT 8100 | — |
| NokidoLlamaRouter :1275 | AUCUN | disabled :1276 | — | non | PORT 8092 | — |
| NokidoLMStudio :1291 (1234) | `lmstudio_wanted` | `lmstudio_arret_si_inactif` (L3814) | 2b-bis (`lms`) | non (:1300) | PORT 1234 | doublon de NokidoLMStudioServer :547 ? ILLISIBLE |
| NokidoDenoWebHub :1312 | AUCUN | AUCUN (essential :1321) | H | oui | PORT 7401 | — |
| NokidoWebHub :1326 | AUCUN | AUCUN (neverSleep :1343) | H | oui | PORT 7400 | — |
| NokidoSSoTMaintainer :1351 | AUCUN | SUP | H | non | HB :1357 | — |
| NokidoCommWatch :1374 | AUCUN | SUP | H | non | HB :1380 | — |
| NokidoParietalFusion :1388 | AUCUN | disabled :1389 | — | non | HB :1393 | — |
| NokidoPhenomBuffer :1401 | AUCUN | SUP | H | non | HB :1406 | — |
| NokidoGateConsumer :1420 | AUCUN | SUP | H | non | HB :1425 | — |
| NokidoOpenAIProxy :1436 | AUCUN | AUCUN (neverSleep :1458) | H | oui | PORT 7777 | — |
| NokidoGithubBridgeMCP :1471 | AUCUN | SUP | H | non | PORT 8791 | — |
| NokidoPairMCP :1513 | AUCUN | AUCUN (neverSleep :1518) | H | oui | PORT 8793 | — |
| NokidoOpenAITunnel :1559 | AUCUN | AUCUN (neverSleep :1566) | H | oui | PORT 8792 | — |
| NokidoAnthropicIngress :1587 | AUCUN | SUP | H | non | PORT 7776 | — |
| NokidoGeminiIngress :1608 | AUCUN | SUP | H | non | PORT 7778 | — |
| NokidoWebEgress :1622 | AUCUN | SUP | H | non | PORT 7779 | — |
| NokidoRSSWatcher :1639 | AUCUN | SUP | H | non | HB :1646 | — |
| NokidoCapture :1660 | AUCUN | SUP | H | non | ILLISIBLE | — |
| NokidoNetcfgUI :1671 | AUCUN | AUCUN (neverSleep :1685) | H | oui | PORT 7500 | neverSleep pour une UI : à justifier |
| NokidoLlamaPython :1695 | AUCUN | disabled :1696 (~5-6 Go) | — | non | PORT 8090 | — |
| NokidoRecon :1707 | AUCUN | disabled :1709 | — | non | ILLISIBLE | — |
| NokidoChainExecutor :1987 | émet `chains_active` (lu L3928) | SUP | H | non | HB fast :1996 | — |
| NokidoMemoryConsolidator :2003 | AUCUN | SUP (rallumé :2004) | H | non | HB slow :2012 (cycle 12 h :2014) | dort 12 h en tenant sa RAM : demande circadienne non émise |
| NokidoSkillEnricher :2025 | AUCUN | SUP | H | non | HB :2034 | idem (cycle long :2038) |
| NokidoOfflineTrainer :2041 | AUCUN | disabled :2042 | — | non | HB :2054 | — |
| NokidoHandoffWorker :2058 | AUCUN | disabled :2059 | — | non | HB :2081 | — |
| NokidoSkillCurator :2087 | AUCUN | SUP | H | non | HB :2096 (cycle 6 h :2101) | idem |
| **NokidoTraceSidecar :2104** (~1,5 Go mesuré) | AUCUN | SUP — **jamais déclenché < 90 %** (L5288) ; exclu de 2b-bis (python, L4330) | H (pid registre) | non (:2120) | HB slow :2110-2111 | voir C3 ; aucune demande, aucun levier actif à 84-87 % |
| NokidoTraceCollectorRich :2129 | AUCUN | SUP | H | non | HB :2138 | idem TraceSidecar (RSS non mesuré ici) |
| NokidoCowork :2146 | AUCUN | SUP | H | non | HB :2155 | — |
| NokidoLogRetention :2159 | AUCUN | SUP | H | non | ILLISIBLE | — |
| NokidoNightTrainer :2180 | AUCUN | disabled :2181 | — | non | ILLISIBLE | — |
| NokidoSelfPatcher :2191 | AUCUN | disabled :2192 | — | non | ILLISIBLE | — |
| NokidoAutoEvolution :2211 | AUCUN | disabled :2212 | — | non | ILLISIBLE | — |
| NokidoGraphExplorer :2222 | AUCUN | SUP (:2243 false) | H | non | PORT 7420 ; epistemic « graph_explorer DOWN » (inbox) | DOWN non soigné (signal low, consommateur epistemic_daemon) |
| NokidoTuiBridge :2264 | AUCUN | SUP | H | non | PORT 7440 | — |
| NokidoWatchdog :2298 | AUCUN | disabled :2300 | — | non | ILLISIBLE | — |
| NokidoQuotaAlertDaemon :2313 | AUCUN | SUP | H | non | ILLISIBLE | — |
| NokidoSearxng :2333 | `forge_web_fallback` (importe le keeper, demande non lue) | disabled :2334 (`ensure`) | — | non | PORT 8080 | conteneur ou natif : ILLISIBLE |
| NokidoWatchAgent :2345 | AUCUN | disabled :2346 | — | non | ILLISIBLE | — |
| NokidoEgressLock :2363 | AUCUN | disabled :2364 | — | non | ILLISIBLE | — |
| NokidoGitProxy :2378 | AUCUN | disabled :2379 | — | non | PORT 7780 | — |
| NokidoAcpWs :2395 | AUCUN | disabled :2396 | — | non | PORT 7782 | — |
| NokidoA2A :2417 | AUCUN | disabled :2418 | — | non | PORT 7783 | — |
| NokidoHarnessWorker :2433 | AUCUN (`_SERVICE_HARNESS`, `_travail_en_vol` L4522) | SUP (épargné si travail en vol) | H | non | ILLISIBLE | — |
| NokidoAcpWorker :2458 | AUCUN | SUP | H | non | ILLISIBLE | — |
| NokidoDockerMcpGateway :2479 | réveil par hub (`forge_docker_supervisor`) :2480 | disabled :2480 | — | non | ILLISIBLE | — |
| NokidoCIRunner :2529 | AUCUN | AUCUN (neverSleep :2555) | H | oui | ILLISIBLE | neverSleep d'un CI : à justifier |
| NokidoPyExec :2566 | AUCUN | disabled :2567 | — | non | PORT 7402 | — |
| NokidoServiceCrashWatcher :2599 | AUCUN | SUP (wave 4 :2601) | H | non (:2605) | HB slow :2607-2608 | régulateur endormable |

### 2.2 Exécuteurs / CLI prothèses (services.toml)

Commun : `tools/forge_task_executor.py` résident (`services.toml:1722-1724`, `--agent` :1755) ; « sieste » interne avec réveil sur dépôt de tâche (`forge_task_executor.py:555` `_reveil_tache_deposee`) — la sieste est **dans** le process : la RAM reste tenue. Le CLI (claude/codex/vibe/agy/opencode) lancé par tâche ou résident : ILLISIBLE. Hamilton les épargne s'ils ont du travail en vol (`plan_hamilton` L5258-5265) — bonne garde — mais ne s'arme qu'au-dessus de 90 %. Aucun n'émet de demande.

| Brique (ligne) | (1) Demande | (2) Levier | (3) RAM lisible | (4) Ess. | (5) Signal | (6) Manque |
|---|---|---|---|---|---|---|
| NokidoTaskExecutor :1718 (wave 4 :1721) | AUCUN | SUP (>90 %) | H, CLI enfant ILLISIBLE | non | HB :1727 | M-EXE (voir §3) |
| NokidoTaskExecutorAgy (WORKER_CODE) :1750 | AUCUN | SUP (>90 %) | H | non | HB :1764 | M-EXE |
| NokidoAgyRelay :1772 | AUCUN | disabled :1774 | — | non | HB :1783 | — |
| NokidoTaskExecutorAntigravity :1787 | AUCUN | SUP (>90 %) | H | non | HB :1807 | M-EXE ; verrou agy (DEFAUT3, en vol) |
| NokidoTaskExecutorCodex :1818 | AUCUN | SUP (>90 %) | H | non | HB :1831 | M-EXE |
| NokidoTaskExecutorMistral :1839 | AUCUN | SUP (>90 %) | H | non | HB :1850 | M-EXE |
| NokidoTaskExecutorClaude :1860 | AUCUN | SUP (>90 %) | H | non | HB :1871 | M-EXE |
| NokidoTaskExecutorOpencodeGptoss :1879 | AUCUN | SUP (>90 %) | H | non | HB :1890 | M-EXE (correctif GPTOSS en vol) |
| NokidoTaskExecutorOpencodeDefaut2 :1897 | AUCUN | SUP (>90 %) | H | non | HB :1908 | M-EXE |
| NokidoTaskExecutorOpencodeDefaut3 :1912 | AUCUN | SUP (>90 %) | H | non | HB :1923 | M-EXE |
| NokidoTaskExecutorOpencodeDefaut4 :1927 | AUCUN | disabled :1929 | — | non | HB :1938 | — |
| NokidoTaskExecutorOpencodeDefaut5 :1942 | AUCUN | disabled :1944 | — | non | HB :1953 | — |
| NokidoTaskExecutorOpencodeNemotron :1957 | AUCUN | disabled :1959 | — | non | HB :1968 | — |
| NokidoTaskExecutorOpencodeGlm :1972 | AUCUN | SUP (>90 %) ; incident Hamilton 30/10 (L5258-5260) | H | non | HB :1983 | M-EXE |

### 2.3 Conteneurs Docker et moteur

| Brique | (1) Demande | (2) Levier | (3) RAM lisible | (4) Ess. | (5) Signal | (6) Manque |
|---|---|---|---|---|---|---|
| Moteur Docker Desktop + vmmemWSL (~3 Go) | `docker.wanted` / `claim_docker` (`forge_docker_keeper.py:536`) ; importeurs : `forge_watch_agent`, `forge_web_fallback`, `forge_lane_admission`, `forge_gordon`, `forge_docker_supervisor` (introspect) ; intention par étape `intention_docker` (`_retient_docker` L1659-1669) | proactif : `_maybe_release` (L1698-1741, après TTL+grâce, valeurs ILLISIBLES) → `_release_docker` (L1369-1425) ; réactif : 2c pause + 2c-bis `docker_release_prothese` (L3269-3330) | `docker_surface_ram` (~L2919, corps ILLISIBLE) ; abstention si ILLISIBLE (L3292-3294) | non (prothèse, L3277) | HB fast `docker_keeper` (:408-409) | **un conteneur tiers interdit d'éteindre le moteur** (L1414-1417) → vmmemWSL tenu sans demande ; et `_maybe_release` sort sans rien faire si `RELEASE_ENABLED` est faux (L1700, valeur ILLISIBLE) |
| crawl4ai (conteneur propre) | `CRAWL4AI_FLAG` (`_crawl4ai_voulu`, `_demarrer_crawl4ai` du keeper) | `_release_docker` retire le drapeau, `restart=no`, `docker stop` (L1393-1409) | agrégé dans la surface Docker | non | ILLISIBLE | — (régulé) |
| Conteneurs « propres » autres que crawl4ai (`_OWN_CONTAINERS`) | ILLISIBLE (regex non lue) | idem crawl4ai | agrégé | non | ILLISIBLE | lister |
| Conteneurs tiers (hors regex) | AUCUN | AUCUN (« laissés », L1395, L1414-1417) | agrégé, non attribué | non | `_signaler_relache("keeper:tiers …")` (L1734-1735) — consommateur ILLISIBLE | voir C2 |
| NokidoDockerMcpGateway (conteneurs MCP) | hub `forge_docker_supervisor` (:2480) | disabled + réveil ; arrêt : ILLISIBLE | ILLISIBLE | non | ILLISIBLE | — |

### 2.4 Modèles locaux

| Brique | (1) Demande | (2) Levier | (3) RAM lisible | (4) Ess. | (5) Signal | (6) Manque |
|---|---|---|---|---|---|---|
| Ollama — `qwen2.5-coder:1.5b`, `laforge-qwen`, `deepseek-coder:6.7b` (cités services.toml:263-265) | AUCUN (pas de bail ; appelants du routeur ILLISIBLES) | `OLLAMA_KEEP_ALIVE=30s`, `MAX_LOADED_MODELS=1` (:261) ; 2a `_evincer_ollama_lru` (L6517) | via API ollama (`/api/ps` : ILLISIBLE ici ; `/api/tags` ment :242-244) ; part iGPU Vulkan hors RAM système (:263-264) | non | AUCUN propre | runner fuyant hors des trois régulateurs (dette 26-07 rappelée en mémoire) : C4 |
| llama-server coder :8091 (NokidoLlamaNative) | `llama_wanted` | 2b + arbitrage (cf. §2.1) | oui | non | PORT | — |
| llama-server embed :8099 | AUCUN (pilier) | 2b-bis critique-inactif, 2d restart | oui | non | PORT | — |
| llama-server reranker :8100 | AUCUN | `_piliers_on_demand` (`forge_llama_keeper.py:726`) | oui (2b-bis) | non | PORT | — |
| llama-server router :8092 / bitnet :8093 / python :8090 | AUCUN | disabled (:1276, :1248, :1696) | — | non | PORT | — |
| LM Studio :1234 | `lmstudio_wanted` | `lmstudio_arret_si_inactif` (L3814) | `lms.exe` (2b-bis) | non | PORT | modèle chargé dans LM Studio : unload ILLISIBLE |

## 3. Manques classés par RAM récupérable (estimations = mesures fournies par la tâche, non re-mesurées)

1. **M-EXE — exécuteurs résidents sans tâche** : 10 déclarés actifs (Executor, Agy, Antigravity, Codex, Mistral, Claude, GPTOSS, Defaut2, Defaut3, Glm, `disabled=false` ou absent, services.toml:1718-1981 ; nombre réellement vivant ILLISIBLE) × ~1,5 Go ≈ **jusqu'à 15 Go**. Aucune demande ; levier `SUP` existant mais seulement > 90 % (L5288/L5299) ; 2b-bis les exclut (L4330) ; la sieste interne garde la RAM (`forge_task_executor.py:555`). Correctif GPTOSS en vol sur `liberer_ram` : à vérifier qu'il couvre la bande 84-90 % **en régulation proactive**, pas seulement sur appel.
2. **Ollama runner fuyant** : jusqu'à **5,59 Go** (mémoire 26-07). Rattaché au service essentiel NokidoOllama → `predict_impact` ≠ safe ; 2a ne voit que l'API.
3. **Docker / vmmemWSL** : **~3 Go** (2,8 Go vmmem mesurés le 2026-09-05, L3271-3273). Moteur tenu dès qu'un conteneur tiers existe (L1414-1417) ; le réactif 2c-bis n'agit que sur appel de `request_resources`.
4. **TraceSidecar (+ TraceCollectorRich)** : **~1,5 Go** (+ ILLISIBLE). Ni demande ni levier actif < 90 %.
5. **Daemons à cycle long** (MemoryConsolidator 12 h, SkillCurator 6 h, SkillEnricher, Hebbian) : RSS ILLISIBLE ; tenus entre deux cycles faute de demande circadienne (`acquerir` n'est émis que par `forge_circadian.py:941`).
6. **neverSleep discutables** (NetcfgUI :1685, CIRunner :2555, CTFBrowser :755) : RSS ILLISIBLE.
7. **Effecteurs eux-mêmes endormables** (DockerKeeper, Afferent, TdrSentinel, ServiceCrashWatcher, HormonesListener : `essential=false`, pas de neverSleep) : pas de RAM à gagner, mais un risque — Hamilton pourrait endormir un régulateur.

## 4. Correctifs minimaux (sans module neuf)

**C1 — ouvrir la classe DIFFERABLE sous 90 % quand le manque est mesuré.**
Fichier `app/forge_resource_manager.py`, fonction `delester_jusqu_au_manque` (L5291-…) : au-dessus de `_EVICT_URGENCE_LIBRE_PCT` (15 % libres, L1099) mais sous 90 %, autoriser le cumul **restreint aux candidats `classe_hamilton == "DIFFERABLE"`** (L5141-5156) — les exécuteurs oisifs, épargnés s'ils ont du travail en vol (`plan_hamilton` L5258-5265, `_sleep_service_verdict` L4555-4560). À articuler avec le correctif GPTOSS (même zone : ne pas doubler).
NR : `tests/nr/test_delestage_differable_sous_90_nr.py` — à 86 %, manque 2 Go, un exécuteur DIFFERABLE oisif de 1,5 Go et un UTILE : seul le DIFFERABLE est endormi ; un exécuteur avec tâche en vol est épargné.

**C2 — le moteur Docker ne reste pas tenu par un conteneur tiers non réclamé.**
Fichier `tools/forge_docker_keeper.py`, fonction `_release_docker` (L1369-1425) : aujourd'hui `foreign` ⇒ moteur intact (L1414-1417). Minimal : un tiers **sans réclamation** (`_lire_claims`, déjà dans le module) est arrêté par `docker stop` comme les nôtres ; un tiers réclamé garde le moteur, et le motif est rendu. Sans `docker rm`, réversible.
NR : `tests/nr/test_release_docker_tiers_sans_reclamation_nr.py` — `docker ps` simulé {crawl4ai, tiers_x}, claims vides → `docker desktop stop` est appelé ; claims {tiers_x} → moteur intact, motif « tiers réclamé ».

**C3 — déclarer les briques lourdes sans demande comme DIFFERABLE (configuration, pas de code).**
Fichier `proxy_deno/core/services.toml`, blocs NokidoTraceSidecar (:2104) et NokidoTraceCollectorRich (:2129), puis les exécuteurs dont le `wave` n'est pas ≥ 4 (ILLISIBLE pour la plupart, cf. §0) : poser `essential = false`, `wave >= 4`, `heartbeat_tier` lent, pour que `classe_hamilton` (L5151-5154) les classe DIFFERABLE et non UTILE. Inversement, poser `neverSleep = true` sur NokidoDockerKeeper (:378) et NokidoServiceCrashWatcher (:2599), effecteurs/observateurs de la régulation.
NR : `tests/nr/test_classe_hamilton_surface_declaree_nr.py` — lit services.toml : TraceSidecar et chaque `NokidoTaskExecutor*` actif → DIFFERABLE ; DockerKeeper → VITAL.

**C4 — rendre le runner Ollama orphelin au régulateur.**
Fichier `app/forge_resource_manager.py`, fonction `_evincer_ollama_lru` (L6517) : après déchargement par l'API, si un process runner enfant de `ollama serve` reste au-dessus de `min_ram_gb` alors que l'API ne liste plus de modèle, le signaler et le terminer (l'enfant, jamais `serve`), avec `_audit_lifecycle`. Le rattachement par filiation existe déjà (`_is_descendant`, utilisé L4334-4340).
NR : `tests/nr/test_runner_ollama_orphelin_rendu_nr.py` — API vide + runner simulé de 5 Go → action `ollama_runner_orphelin` journalisée, `serve` intact.

**C5 — Hamilton compte les enfants d'un service.**
Fichier `app/forge_resource_manager.py`, fonction `_memoire_privee_mb` (appelée L5279 ; corps ILLISIBLE ici) : sommer la mémoire privée des descendants (profondeur 3, comme `_is_descendant`), pour que le CLI node d'un exécuteur et le runner d'Ollama entrent dans le plan et dans l'ordre de délestage.
NR : `tests/nr/test_hamilton_somme_les_enfants_nr.py` — pid parent 100 Mo + enfant 1,4 Go → `rss_mb` ≈ 1 500.

Hors périmètre (en vol, non refaits) : `_triage` escalade `phantom_services` parce que le mot « service » est dans `_SERVICE` (`forge_coagulation.py:68`, L142-143) — correctif GLM ; `liberer_ram` sur exécuteur inactif et régulation par la demande — GPTOSS ; verrou agy — DEFAUT3.

{"intent":"OK_DONE","pointer_ref":"docs/rapports/regulabilite_surface_20261115.md"}
