# Audit — Maturité physiologique de Nokido et transition vers une régulation distribuée

Date : 2026-11-20 · Auteur : Claude (tâche headless, worktree `claude_headless_616040e1487a`)
Statut : **AUDIT EN LECTURE SEULE**. Aucun code modifié, aucun service touché, aucune requête RAG.

> La demande portait sur une **analyse externe**. Cette analyse est traitée comme une **thèse à vérifier**, pas comme un fait.
> Son texte intégral n'a pas été fourni : je ne l'ai lue qu'à travers le résumé de la consigne (« système autonomique piloté
> par un superviseur central et un cycle périodique » ; propositions : réflexes locaux, signaux endocriniens à décroissance,
> allostasie, perception temporelle SNN, immunité autonome).
>
> **Le « plan conseillé » joint à la tâche était lui aussi inexact.** Il citait `forge_organ_pulse.py:42`, « lecture du compteur
> d'événements OTEL » : cette ligne est un commentaire, et le pouls ne lit aucun compteur OTEL. Il citait aussi
> `forge_coagulation.py:55`, « envoi d'alerte SMTP » : cette ligne est dans `_stamped`, et le module n'envoie aucun SMTP.
> Enfin, il disait le pouls « appelé depuis `forge_hub_async.py` » : faux, c'est un daemon à boucle propre (`watch`, l. 1219).
> Je n'en ai rien repris.

## Ce qui a été lu et exécuté

| Élément | Où | État de lecture |
|---|---|---|
| `forge_homeostasis_orchestrator.py` | `app/` | lu (`tick` l.518-867, `main` l.870-929) |
| `forge_viable_system.py` | `app/` | squelette + `algedonic_to_police` l.288-294 |
| `forge_anatomy_state` | `app/forge_anatomy_state.py` | appelants seuls : `web_hub/app.py:1185` et `tools/forge_organ_loop_test.py:80` |
| `forge_endocrine` | `app/forge_endocrine.py` | docstring, `DEFAULT_HALF_LIVES` l.153, `RECEPTORS` l.212, `NO_RECEPTOR_REASON` l.235 |
| `forge_hormones` | `app/forge_hormones.py` | `HORMONES` l.49, décroissance, bus SSE |
| `forge_proprioception` | `app/forge_proprioception.py` | squelette ; `measure_regulation` décrit par `docs/INTEROCEPTION_ENDPOINTS_PLAN.md` |
| `forge_active_inference.py` | `app/` | squelette + appelants de `observe_signal` (8, dont le pouls) |
| `forge_organ_pulse.py` | `tools/` | lu (checks, `pulse`, `doit_escalader`, `_alert`, `watch`) |
| `forge_coagulation.py` | `tools/` | lu en entier |
| `forge_critical_events.py` | `app/` | `persist`, `unprocessed` |
| « SNNRouter » | `app/forge_snn_router.py:189` | **existe**, mais c'est un routeur **LLM** sur 35 traits textuels, pas un capteur temporel |
| capteur SNN des vitaux | `app/forge_snn_monitor.py` + `forge_resource_manager._sampler_loop` l.2188-2276 | lu ; armé par `sandbox/snn.wanted` (fichier présent) |
| `forge_loop_sentinel.py` | `app/` | lu en entier |
| `forge_videur.py` (audit) | `app/` l.985-1042 | lu |
| `forge_otel_export.py` | `tools/` l.55-85 | partiel (sonde + cache) |
| docs INTEROCEPTION / VSM / ANATOMIE | `docs/` | lus par l'extrait servi (0-5166 car. chacun) ; **la suite des trois documents est ILLISIBLE ici** |
| `organ_map_full.json` | recherche ciblée | 2 entrées lues (voir Q2) |
| `config/services.toml` | recherche ciblée | aucune correspondance pour pouls, coagulation ou homéostasie. **Lanceur ILLISIBLE** (ni lu ni localisé) |

**Journaux lus** : `logs/coagulation.log` et `logs/organ_pulse.log` (19-20/11).

**Tests exécutés** : 14 fichiers, **80 passed en 40,33 s** :
- `test_hub_boucle_non_bloquee_par_audit_videur_nr`, `test_otel_export_ne_bloque_pas_la_boucle_nr`
- `test_coagulation_escalade_porte_la_cause_nr`, `test_organ_pulse_escalade_apres_traitement_nr`
- `test_organ_pulse_digestion_sans_owner_nr`, `test_organ_registre_nr`, `test_organ_pulse_wal_soigne_nr`
- `test_embolie_absence_soignee_nr`, `test_boucle_hub_hors_gels_mesures_nr`, `test_coagulation_inhibiteur_refractaire_nr`
- `test_hamilton_detresse_non_soi_nr`, `test_differenciation_declare_son_couplage_nr`
- `tests/test_forge_hormones.py`, `test_routing_snn_nr`

**Tentative non aboutie** : rejouer `_triage` sur un payload de pouls (voir Q2-1). Le bac `run`/`oracle` a refusé deux fois :
`THROTTLED … RAM 75.2 %`. Ce point reste donc établi **par lecture du code**, pas par exécution.

---

## Q1 — Boucles de régulation réellement opérationnelles

Légende :
- **DECLARE** : écrit dans une doc ou un docstring.
- **OBSERVE** : le code existe et a un appelant, cité.
- **PROUVE** : un test ou un journal montre l'effet, cité.

Une boucle est *fermée* seulement si l'effet revient au capteur.

| # | Boucle | Capteur (fichier:ligne) | Décideur | Effecteur | Qui déclenche | État |
|---|---|---|---|---|---|---|
| 1 | Pouls → cortisol → frein des spawns | `tools/forge_organ_pulse.py:115-154` (`_check_event_loop`, relit `logs/loop_lag.log`), `:102` (`_check_hub`) | `_alert` `:1140` (pas de cortisol si l'embolie n'est faite que de signes d'absence) | `forge_endocrine.release("CORTISOL_FRUSTRATION", 0.9, ttl 1800)` `:1159` → `app/forge_resource_manager.py:2706-2712` durcit les seuils de 10 points | cycle **propre** du pouls (`watch`, 600 s, `:1219`) | **PROUVE**, voir détail 1 |
| 2 | Pouls → `critical_events` → coagulation → owner / soin | `forge_organ_pulse.py:1186`/`:1199` (`persist`) | `tools/forge_coagulation.py:115` (`_triage`, tri par **mots-clés**) | `_escalate` `:265` → `alerter_owner` ; `run_remediation_cycle` `:385` | cycle **propre** de la coagulation (`watch`, `:412`) | **PROUVE**, voir détail 2 |
| 3 | Gel de boucle → arrêt du hub → relance | `app/forge_loop_sentinel.py:223-226` (poke `call_soon_threadsafe`) | `:227` (gel ≥ 60 s) | `os._exit(1)` `:244`, puis le superviseur relance | **l'organe lui-même** (thread OS dans le hub) | **OBSERVE** : appelant `tools/nokido_hub.py:7408`. Aucun test du kill cité. Non déclenché le 20/11 (gel 10 s < 60 s) |
| 4 | Lag de boucle → diagnostic | `forge_loop_sentinel.py:121-134` (`_monitor`, 0,5 s) | seuil 300 ms `:127` | **aucun** : `_record_lag` `:88-93` écrit un journal et rien d'autre | l'organe lui-même | **PROUVE comme capteur** (`organ_pulse.log` 08:42:39 : `lag max récent=10186ms`). **Boucle OUVERTE** : aucun effecteur |
| 5 | Vitaux → SNN → adrénaline | `forge_resource_manager.py:2199` (`_sample_once`) | `forge_snn_monitor.SNNMonitor.feed` (LIF, réfractaire 1800 s) | `forge_hormones.release("adrenaline", 0.8, receptors=["supervisor","agt_security"])` `:2265` | **thread propre** du sampler | **OBSERVE** pour l'émission. La consommation par `supervisor`/`agt_security` est **ILLISIBLE** (non lue) |
| 6 | Pression RAM → exécuteur de tâches | NORADRENALINE_PRESSION_RAM, publiée par Hamilton (émetteur **ILLISIBLE**, non lu) | `tools/forge_task_executor.py:519` (`_palier_pression`) | `:540` : plus de réclamation à partir du palier GENE, boucle ralentie | **le récepteur lui-même**, à chaque tour | **OBSERVE** |
| 7 | Vectorisation → TSH/INSULIN → taille de lot | `forge_health_diagnostic.py:2486/2498` | `forge_rag_warmup.py:624` (×2 / ÷2) | taille du lot | homéostasie (cycle central) | **OBSERVE**. Mesure citée dans `forge_pluripotent_workers.py:86` : `TSH … LU 0 TRANSDUIT 0` |
| 8 | Charge → seuil de nouveauté | `forge_homeostasis_orchestrator.py:215` (CPU, endocrine, surprise) | `FlowRegulator.get_dynamic_threshold` | `tau_novelty` | **cycle central** (`tick`, 300 s) | **OBSERVE** |
| 9 | Signal algédonique S3 → S5 | `_algedonic_signals(out)` à la fin de `tick` | `forge_viable_system.algedonic_to_police` `:288` : **un simple test de sévérité, 2 lignes** | `persist("algedonic:*")` | cycle central | **OBSERVE**. L'effet est une escalade de plus, pas une régulation |
| 10 | Panne de worker → ADRENALINE_HUB_PRESSURE | `forge_coagulation_cascade.check_embolie` `:212` | seuil de crashs | `release("ADRENALINE_HUB_PRESSURE", 1.0)` `:246` | cycle central (phase « coagulation » du `tick`) | **DECLARE côté récepteur** : `RECEPTORS` vide (`forge_endocrine.py:219`), motivé `:236`. **Boucle OUVERTE par choix** |
| 11 | Sonde OTEL qui se désactive seule | `tools/forge_otel_export.py:55` (`_collector_present`) | `:85` (`_etat_frais`, cache) | plus de sonde tant que le cache est frais | **l'organe lui-même**, à l'appel | **PROUVE** : `test_otel_export_ne_bloque_pas_la_boucle_nr` (2 tests, une seule sonde pour 20 exports) |
| 12 | Période réfractaire de la coagulation | `forge_coagulation.py:366` | `:369` (1800 s) | soin différé | l'organe lui-même | **PROUVE** : `test_coagulation_inhibiteur_refractaire_nr` (5 tests) |
| 13 | Pouls → soin du WAL | `_check_wal_bloat` | `_soigner_wal` | WAL tronqué | cycle propre du pouls | **PROUVE** : `test_organ_pulse_wal_soigne_nr::test_wal_fusionne_surdimensionne_est_soigne` + `organ_pulse.log` 08:32:33 `WAL soignés (tronqués): ['execution_traces.db-wal=0.74Go']` |

**Détail de la boucle 1 (PROUVE).** Trois preuves :
- Tests : `test_organ_registre_nr::test_sous_cortisol_le_frein_mord_plus_tot` et `test_organ_pulse_escalade_apres_traitement_nr::test_le_pouls_n_alerte_l_owner_qu_a_la_persistance`.
- Journal `organ_pulse.log` du 20/11 : cortisol à 0.80 (08:22), 0.71 (08:42), 0.68 (09:06), 0.61 (09:16). On voit la décroissance et la réémission.
- Constat en séance : deux spawns refusés `THROTTLED` à **RAM 75,2 %**, sous le seuil par défaut de 85 %. C'est compatible avec le seuil durci (85 − 10) ; une surcharge par `LAFORGE_RAM_THRESHOLD` n'a pas été lue.

**Détail de la boucle 2 (PROUVE pour l'escalade).** `logs/coagulation.log` contient au 20/11 :
- 08:06:01 `organ_pulse:heartbeat … (cause: ILLISIBLE) — service dégradé` ;
- 07:10:55 `flap:supervisor_reset sev=info (cause: ILLISIBLE)` ;
- environ 25 escalades `flap:* sev=warn` entre 08:26 et 09:16.

Le soin `heal` reste **en simulation** : chaque passe journalise `"armed": false`. Seul le soin d'intégrité est armé (07:25:58, `"armed": true`).

**Conclusion Q1.** Les boucles **réellement fermées et prouvées** sont toutes **lentes** (pouls toutes les 10 min, coagulation toutes les 5 à 30 min), à une exception près : la boucle 11 (OTEL), qui est locale. Elles agissent surtout sur deux effecteurs : **le frein des spawns** et **l'alerte owner**.

La seule boucle rapide et locale sur la boucle asyncio (n° 3) ne sait faire qu'une chose : **tuer le hub**, au bout de 60 s.

---

## Q2 — Briques redondantes, ou centralisées à tort

1. **Deux politiques d'escalade opposées sur le même signal.** C'est le défaut le plus coûteux.
   - Le pouls décide de **ne pas** alerter l'owner à la première occurrence d'un signe soignable (`doit_escalader` `forge_organ_pulse.py:1069-1079`). Il **persiste** alors le signal pour la coagulation (`:1199`), en sévérité `"high"`.
   - La coagulation le trie **par mots-clés sur tout le payload** (`forge_coagulation.py:117`). Toute mention de `service` l'envoie en escalade (`:144`). Par exemple : le warn `phantom_services`, présent dans `msg` au pouls du 20/11 08:42.
   - Sinon, la règle `_sev_num ≥ 0.9` du `"high"` l'envoie aussi en escalade (`:162`).
   - **Conséquence** : la règle « soigner d'abord, alerter seulement si ça persiste » (NR du 19/11) est annulée un étage plus bas.
   - **Trou de test** : `test_organ_pulse_escalade_apres_traitement_nr` ne vérifie que l'appel direct à `alerter_owner`. Aucun test ne fait passer ce signal persisté dans `_triage`.
   - **État : OBSERVE (lecture du code).** Le rejeu a été refusé par la sandbox (THROTTLED).

2. **Le journal de flap contredit la coagulation.**
   - `forge_homeostasis_orchestrator.py`, phase F : « N'ESCALADE RIEN (severity warn) : on observe avant de réguler ».
   - La coagulation escalade pourtant chaque `flap:* sev=warn`, via le mot-clé `service` : environ 25 lignes `[ESCALADE] flap:…` le 20/11 entre 08:26 et 09:16.
   - Elle escalade aussi un `flap:… sev=info` (07:10:55).
   - Ce qui atteint réellement l'owner après le résumé `_resumer_flaps` de `forge_critical_events` est **ILLISIBLE** (non lu).

3. **Trois stocks hormonaux** :
   - `forge_hormones`, en RAM, demi-vie, SSE ;
   - `forge_endocrine`, en SQLite, demi-vie, registre de récepteurs, sommation ;
   - `forge_endocrine_system`, pour les rythmes, qui écrit dans `forge_endocrine`.

   Un « dual-write » recopie certaines hormones (`forge_endocrine.py:168-169`). Il y a donc deux vocabulaires : `adrenaline` d'un côté, `ADRENALINE_HUB_PRESSURE` de l'autre. Il n'y a **pas** à réécrire. Il faut en revanche choisir **une** voie pour le chemin chaud :
   - in-process : `forge_hormones`, sans E/S ;
   - inter-process : `forge_endocrine`.

4. **Deux « coagulations »** :
   - `tools/forge_coagulation.py` draine `critical_events`, dans un daemon propre ;
   - `app/forge_coagulation_cascade.py` surveille les heartbeats des workers et émet ADRENALINE_HUB_PRESSURE, dans le `tick` central.

   **Le même fait, « daemon mort », est détecté au moins trois fois** :
   - `_watchdog_daemons` de l'homéostasie, qui relance ;
   - `_check_daemon_heartbeats` du pouls ;
   - `WATCHED_WORKERS` de la cascade.

   S'y ajoute le heartbeat du superviseur (non lu ici).

5. **Le `tick` d'homéostasie est un fourre-tout séquentiel.** Il enchaîne une vingtaine de phases, dont plusieurs n'ont rien d'homéostatique :
   - `drain_queue` GOAP (exécution de tâches) ;
   - `delivery_integrity` (git) ;
   - `capture_agy` ;
   - `skill_enricher`.

   Elles sont centralisées à tort : chacune hérite de la période de 300 s et de la sérialisation (bornées par `_safe_call`).

6. **Le canal algédonique VSM se réduit à un filtre de sévérité.** `algedonic_to_police` fait 2 lignes de code utile ; le niveau S5 « Police » n'y prend aucune décision propre. Le poids **déclaré** dans `docs/CYBERNETIC_ORGANIZATION_VSM.md` dépasse le poids **réel**.

7. **Des indices pris pour des mesures.**
   - `forge_proprioception.measure_regulation` détecte des « hooks » par recherche de chaînes ; c'est déjà écrit dans `docs/INTEROCEPTION_ENDPOINTS_PLAN.md`.
   - `forge_anatomy_state` n'a pour appelants qu'une API web et un outil de test : c'est de l'affichage, pas de la régulation.

8. **Écarts mineurs.**
   - Le census classe `forge_homeostasis_orchestrator.py` en « Locomoteur/Orchestration » (`organ_map_full.json:124`, par le mot-clé du nom), alors que la doc VSM le place en S3, au SN végétatif.
   - `RECEPTORS["CORTISOL_FRUSTRATION"]` (`forge_endocrine.py:218`) ne liste pas `forge_resource_manager.should_throttle`, son lecteur le plus actif (`:2708`).
   - `tests/nr/test_embolie_absence_soignee_nr.py:16` (`assert … != "soin" or True`) est **un test qui ne peut pas échouer**.

---

## Q3 — Organes qui se régulent déjà sans le superviseur ni un cycle central

Sont retenus ceux dont le **déclencheur est l'organe lui-même ou l'événement**, et non `tick` (homéostasie), `watch` (pouls, coagulation) ou le superviseur.

| Organe | Mécanisme local | Preuve |
|---|---|---|
| `forge_resource_manager.should_throttle` | décide à **chaque spawn** (événement), seuils modulés par le cortisol `:2706-2712` | **PROUVE** : `test_organ_registre_nr` (2 tests sur le cortisol) + refus THROTTLED constatés en séance |
| `forge_otel_export` | se coupe seul quand le collecteur est absent (cache `_etat_frais` `:85`) | **PROUVE** : `test_otel_export_ne_bloque_pas_la_boucle_nr` |
| `forge_loop_sentinel` (thread kill) | arrête le hub au bout de 60 s de gel `:227-244` | **OBSERVE** (`tools/nokido_hub.py:7408`). C'est un réflexe local, mais terminal : la récupération dépend du superviseur |
| `forge_task_executor` | lit le palier de pression RAM et cesse de réclamer `:519/:540` | **OBSERVE** |
| sampler de `forge_resource_manager` | sécrète l'insuline `:2205` et nourrit le SNN `:2230` dans son **propre thread** | **OBSERVE** |
| `forge_coagulation` | période réfractaire `:369` et bail `travail_differe` `:404` | **PROUVE** : `test_coagulation_inhibiteur_refractaire_nr` |
| `forge_videur` | audit chiffré confié à un écrivain unique hors boucle `:985-1003` | **PROUVE** : `test_hub_boucle_non_bloquee_par_audit_videur_nr`. **C'est une correction de structure, pas une régulation** : rien ne s'y module selon un signal |

**Verdict sur la thèse « superviseur central + cycle périodique » : PARTIELLEMENT VRAIE.**
- Le **« cycle périodique » est VRAI** pour tout ce qui est prouvé fermé : les boucles 1, 2 et 13 tournent au rythme d'un daemon (pouls 600 s, coagulation, `tick` 300 s). Aucune boucle rapide ne corrige la boucle asyncio ; la seule qui la surveille en continu (n° 4) n'a pas d'effecteur, et la n° 3 ne sait que tuer.
- Le **« superviseur central » est FAUX** au sens de « décideur central ». Le superviseur relance des processus ; il ne décide d'aucune régulation lue ici. La régulation est répartie entre **trois daemons indépendants** (homéostasie, pouls, coagulation), qui ne se coordonnent que par `critical_events` et l'endocrine, et **des décisions par événement** dans les organes eux-mêmes (`should_throttle`, `forge_task_executor`, `forge_otel_export`).
- Le défaut réel n'est donc pas la centralisation. Il est triple, et chaque point est cité plus haut :
  1. **capteur local sans effecteur local** : `forge_loop_sentinel._record_lag` (`:88-93`) journalise et s'arrête là ;
  2. **effecteur sans rapport avec la cause** : le cortisol durcit le frein des **spawns** (`forge_resource_manager.py:2706-2712`), quelle que soit l'embolie ;
  3. **deux étages d'escalade qui se contredisent** (Q2-1 et Q2-2).

---

## Cas d'école du 20/11 : boucle du hub bloquée jusqu'à 10 s

**Ce qui s'est passé, chaîne par chaîne (code lu, journaux lus) :**

| Étape | Code | Ce qu'elle a fait | Ce qui manquait |
|---|---|---|---|
| Capteur rapide (dans le hub) | `app/forge_loop_sentinel.py:121-134` | mesure le lag toutes les 0,5 s, dump `faulthandler` de la pile coupable dans `logs/loop_lag.log` | `_record_lag` (`:88-93`) n'incrémente que `_events`/`_max_lag_ms` et écrit un journal. **Aucun signal en mémoire n'est publié** pour les autres organes du même processus, et le **nom du coupable** reste dans un dump texte non daté par ligne |
| Effecteur rapide | `:227-244` | seuil de kill à 60 s | rien entre 300 ms (journal) et 60 s (`os._exit`) : un gel de 10 s tombe dans ce trou |
| Capteur lent (pouls) | `tools/forge_organ_pulse.py:115-154` | relit `loop_lag.log` toutes les 600 s, verdict EMBOLIE (`:147-148`) | le `detail` rendu est `lag max récent=…ms` : **le coupable n'est pas extrait**. La ligne `:150-151` renvoie le lecteur à « la pile au-dessus du marqueur » au lieu de la lire |
| Effecteur du pouls | `:1157-1159` | `release("CORTISOL_FRUSTRATION", 0.9)` | le cortisol freine les **spawns** ; ni l'audit du videur ni la sonde OTEL ne sont des spawns. **Effecteur hors cible** |
| Escalade | `:1190-1201` puis `tools/forge_coagulation.py:144` | le pouls persiste le signal « traité par le corps » ; la coagulation le reclasse `escalate` par le mot-clé `service` | `_triage` ne lit pas la clé `escalade` posée par le pouls (`:1199`). La cause ILLISIBLE vient de `_cause_escalade` (`:203-225`), qui n'a trouvé ni `detail`, ni `fault`, ni `points[...]` en embolie dans ce payload. Que le payload de 08:06 ait contenu `points` est **ILLISIBLE** (ligne de `critical_events` non relue) |

**Quel organe aurait pu réagir localement, avec quel signal déjà existant :**

- **Le signal existe déjà, en mémoire, dans le processus du hub** : `forge_loop_sentinel.stats()` (`:275-277`) rend `lag_events` et `max_lag_ms`. Le videur (`forge_videur.capture`, `:1016-1030`) et l'export OTEL tournent **dans le même processus** et pouvaient le lire sans E/S.
- **L'organe qui aurait dû réagir est le videur**, dans sa partie non essentielle : la vue agrégée `forge_videur_audit.noter` (`:1037-1042`) est déclarée « observation seule, ne décide rien ». Elle pouvait être différée sous pression de boucle. Le journal chiffré, lui, ne doit jamais être sauté (non-répudiation).
- **La ligne qui manquait** : aucun site ne lit le signal. Dans les plages lues (pas de recherche sur tout le dépôt), ni `forge_videur.py` (l. 980-1043), ni `forge_otel_export.py` (l. 40-99), ni `should_throttle` (l. 2701-2729) n'appellent `forge_loop_sentinel.stats()`. Le lag de boucle n'entre dans **aucune** décision.
- **Depuis, les deux coupables ont été corrigés par structure, pas par régulation** : écrivain unique hors boucle (`forge_videur.py:985-1003`) et sonde OTEL mise en cache et sortie de la boucle (`forge_otel_export.py:84-99`). Les tests correspondants passent (voir en-tête). Le **prochain** appel bloquant inconnu produira la même chaîne : 10 s de gel, cortisol hors cible, escalade owner.

---

## Q4 — Chemin minimal vers une régulation distribuée et anticipatrice

Principe : **étendre les briques qui ont déjà un capteur**, sans nouveau daemon, sans nouveau bus, sans nouveau stock hormonal.

1. **Rendre le capteur rapide parlant** (`forge_loop_sentinel`). Le thread `LoopKillWatchdog` tourne déjà hors boucle toutes les 2 s (`:202-244`). Quand le battement est en retard (par exemple ≥ 2 s, bien avant 60 s), il peut lire la pile du thread principal par `sys._current_frames()` et retenir la première frame `forge_*`. Le coupable devient une donnée en mémoire (exposée par `stats()`) et une ligne datée (`_mark_dump`, `:44-76`), au lieu d'un dump à lire à la main.
2. **Publier un signal local, sans E/S** : une fonction `sous_pression()` dans le même module, qui lit l'horodatage des derniers lags en RAM. C'est le **signal endocrinien local** que demande l'analyse externe, sous la forme la plus simple : un état in-process à durée de vie bornée. Le choix d'une hormone `forge_hormones` (RAM, demi-vie) est possible, mais pas nécessaire au premier pas.
3. **Brancher les consommateurs non essentiels du hub** sur ce signal : la vue `forge_videur_audit.noter`, l'export OTEL. Le motif existe déjà dans `forge_otel_export._etat_frais` (`:84-86`) : un état frais lu à l'appel décide de faire ou non. C'est le **réflexe local**.
4. **Faire porter la cause jusqu'à l'owner** : le pouls recopie le coupable dans le `detail` de son payload (`_check_event_loop`, `:144-152`), que `_cause_escalade` lit déjà (`forge_coagulation.py:214`).
5. **Mettre les deux étages d'escalade d'accord** : `_triage` respecte la décision du pouls (`escalade` dans le payload) et le principe de la phase F de l'homéostasie pour les `flap:*` en warn/info.
6. **Anticipation, en dernier** : le pouls appelle déjà `forge_active_inference.observe_signal` (8 appelants recensés). Y verser la série des lags donne une surprise, donc une prédiction. **Pas avant les étapes 1-3** : une prédiction sans effecteur local serait une boucle ouverte de plus, comme la n° 4.

Ce chemin ne crée ni système parallèle ni réécriture. Il ne touche pas `tools/nokido_hub.py` (CRITICAL_FILE) : la sentinelle s'y arme déjà par `start()` (`:175-186`).

---

## 5 premiers gestes, classés par utilité mesurable

| # | Geste | Brique à étendre | Test de comportement (perturbation → effet attendu → délai) | Utilité mesurée | Risque |
|---|---|---|---|---|---|
| 1 | La coagulation respecte la décision du pouls : un `organ_pulse:heartbeat` qui porte `escalade` (non escaladé par le pouls) n'est pas reclassé `escalate` par mot-clé | `tools/forge_coagulation.py` `_triage` (`:115-164`), règle explicite avant `:144`, sur le modèle de `:139` | NR pure : `_triage({"kind":"organ_pulse:heartbeat","severity":"high","payload":{"embolies":["event_loop"],"escalade":"premiere_occurrence","warns":["phantom_services"]}})` → voie ≠ `escalate` ; même signal **sans** clé `escalade` (pouls qui a décidé d'alerter) → inchangé. Délai : immédiat (fonction pure). Comble le trou de test de Q2-1 | les 3 escalades « cause: ILLISIBLE » du 20/11 relevaient de ce chemin ou de Q2-2 | masquer une vraie persistance : couvert, car le pouls escalade lui-même à la persistance (`doit_escalader`, test `test_le_pouls_n_alerte_l_owner_qu_a_la_persistance`) |
| 2 | Les `flap:*` en `warn`/`info` sont acquittés par la coagulation, comme le promet la phase F | même fonction, règle sur `kind.startswith("flap:")` | NR pure : `_triage({"kind":"flap:supervisor_reset","severity":"warn","payload":{"service":"x"}})` → `ack` ; `severity="critical"` → inchangé. Délai : immédiat | ~25 escalades `flap:* sev=warn` le 20/11 entre 08:26 et 09:16 (`coagulation.log`) | un flap qui devient grave : il change de sévérité ou passe par `_resumer_flaps` (ce dernier chemin est ILLISIBLE ici, à vérifier avant) |
| 3 | La sentinelle nomme le coupable en mémoire et dans le journal | `app/forge_loop_sentinel.py` `_kill_watchdog` (`:202-244`) + `stats()` | NR : boucle asyncio de test, `time.sleep(3)` dans une fonction `_coupable_de_test` ; attendre ≤ 5 s → `stats()["coupable"]` contient `_coupable_de_test`, et `_check_event_loop` rend un `detail` qui le contient. Délai : ≤ 2 intervalles de 2 s | rend `cause: ILLISIBLE` impossible pour un gel de boucle ; supprime la corrélation manuelle (déjà payée le 26/07, docstring `:47-52`) | `sys._current_frames()` est une lecture : coût négligeable toutes les 2 s. Le thread ne doit rien écrire de plus que la ligne datée existante |
| 4 | Réflexe local : la vue agrégée du videur et l'export OTEL se mettent en sommeil sous pression de boucle | `forge_loop_sentinel.sous_pression()` (nouveau, même module) ; lecteurs : `forge_videur.capture` (`:1037-1042`), `forge_otel_export` (à côté de `_etat_frais`) | NR : injecter 2 lags > 300 ms (`time.sleep` dans la boucle) → 100 appels `capture()` ne font **aucun** appel à `noter` mais 100 entrées d'audit chiffré (via `flush_audit`) ; 30 s sans lag → `noter` reprend. Délai : requête suivante | aucune avant un nouvel incident ; c'est l'assurance contre le **prochain** bloquant inconnu, que les corrections du 20/11 ne couvrent pas | perdre des points de la vue agrégée, qui est de l'observation seule. **Le journal chiffré n'est jamais différé** : à verrouiller par le test |
| 5 | Le cortisol n'est plus relâché pour une embolie `event_loop` seule ; il reste relâché si `ram`/`cpu`/`stuck_jobs` l'accompagnent | `tools/forge_organ_pulse.py` `_alert` (`:1140-1169`), sur le modèle de `_absence_seule` | NR : `_alert` avec `embolies=["event_loop"]` → pas d'appel à `release` (endocrine simulée) ; `["event_loop","ram"]` → `release("CORTISOL_FRUSTRATION", 0.9)`. Délai : immédiat | refus `THROTTLED` à RAM < 85 % pendant un gel de boucle (2 constatés en séance à 75,2 %) | si le gel venait de la charge de spawns, on perd ce frein. À ne livrer **qu'après** le geste 4, qui donne au hub son propre réflexe |

Ordre de livraison conseillé : 1 et 2 (purs, sans risque runtime, effet immédiat sur l'owner), puis 3, puis 4, puis 5.

---

## Ce que l'analyse externe a de faux ou d'invérifiable

| Affirmation (d'après le résumé de la consigne) | Verdict | Fondement |
|---|---|---|
| « Piloté par un superviseur central » | **FAUX** comme décideur ; vrai seulement pour la relance | voir verdict de Q3 : trois daemons indépendants et des décisions par événement |
| « Cycle périodique » | **VRAI** pour les boucles fermées prouvées | boucles 1, 2, 13 (Q1) |
| Proposer des « signaux endocriniens à décroissance » | **FAUX comme nouveauté** : ils existent | `DEFAULT_HALF_LIVES` (`forge_endocrine.py:153`), décroissance de `forge_hormones` ; décroissance observée au journal (cortisol 0.80 → 0.61 le 20/11). Ce qui manque est la **consommation prouvée** (`TSH … LU 0 TRANSDUIT 0`, `forge_pluripotent_workers.py:86` ; ADRENALINE_HUB_PRESSURE sans récepteur, `forge_endocrine.py:219`) |
| « Perception temporelle SNN » à créer | **PARTIELLEMENT FAUX** | « SNNRouter » existe mais route des LLM sur des traits textuels (`forge_snn_router.py:189`). Un SNN temporel sur les vitaux existe (`forge_snn_monitor`, LIF, armé par `sandbox/snn.wanted`) ; la consommation de son adrénaline par `supervisor`/`agt_security` est ILLISIBLE |
| « Réflexes locaux » à créer | **VRAI pour la boucle asyncio**, faux en général | réflexes locaux prouvés : `should_throttle`, OTEL, réfractaire de la coagulation (Q3). Le manque est précis : entre 300 ms et 60 s de gel, rien |
| « Immunité autonome » à créer | **PARTIELLEMENT VRAI** | la coagulation est déjà un daemon autonome avec période réfractaire (PROUVE) ; mais son soin `heal` est **en simulation** (`"armed": false` au journal). Armer est une décision owner, pas un manque d'architecture |
| « Allostasie » | **PARTIELLEMENT présente, anticipation non observée** | déplacement de consigne sous stress : `should_throttle` −10 points sous cortisol (`:2706-2712`), `FlowRegulator.get_dynamic_threshold` (Q1-8). Aucune décision prise **avant** l'écart n'a été trouvée dans le code lu |
| Tout le reste du texte externe | **INVÉRIFIABLE** | texte intégral non fourni ; seul le résumé de la consigne a été lu |

---

## Limites de cet audit

- Les documents `docs/INTEROCEPTION_ENDPOINTS_PLAN.md`, `docs/CYBERNETIC_ORGANIZATION_VSM.md` et `docs/RULES_ANATOMIE_DU_CORPS.md` n'ont été lus que sur leurs 5 166 premiers caractères : la suite est **ILLISIBLE** ici.
- Non lus, donc **ILLISIBLES** (jamais « absents ») : le lanceur des daemons pouls/coagulation, l'émetteur de NORADRENALINE_PRESSION_RAM, les consommateurs de l'adrénaline du SNN, `_resumer_flaps`, la ligne `critical_events` de l'escalade de 08:06.
- Q2-1 est établi par lecture du code : le rejeu de `_triage` a été refusé par la sandbox (THROTTLED, RAM 75,2 %). Le geste 1 commence justement par ce test.
- Aucun code modifié, aucun service redémarré, aucune requête RAG, aucun push.
