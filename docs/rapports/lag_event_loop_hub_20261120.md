# Lag de l'event loop du hub (:8766) : mesure, 20/11/2026

Rapport seulement. Aucun code, aucun appel au hub, aucun restart. Sources lues : le code du worktree, et `logs/loop_lag.log` du dépôt principal (lecture seule, marqueurs datés du 19 et du 20/11).

> Le « plan conseillé » joint à la consigne citait `src/hub/event_loop_monitor.py`, `heartbeat.py`, `watchdog.py`, `resource_manager.py`, `LAG_WARNING_MS`, un ping toutes les 5 s et un `grep` sur `hub-YYYYMMDD.log`. Aucun de ces fichiers ni de ces symboles n'existe dans le dépôt. Ce plan n'a pas été repris. Tout ce qui suit vient de fichiers lus.

## (a) Ce qui existe

**Mesure (détecteur)** : `app/forge_loop_sentinel.py`
- `_monitor` (l.96-135) : coroutine qui dort 0,5 s et mesure le retard réel. Si le retard dépasse 300 ms (`threshold_ms=300`, armé par `tools/nokido_hub.py:7425`), elle écrit un `logger.warning` (`_record_lag`, l.88-93), un marqueur daté `=== AAAA-MM-JJ HH:MM:SS lag=Nms` et un marqueur `[loop-lag]` dans `logs/loop_lag.log`.
- La pile du coupable est prise par `faulthandler.dump_traceback_later` pendant le blocage (l.112). Elle est écrite AU-DESSUS du marqueur.
- Un retard supérieur à 30 s est ignoré comme faux positif de veille (`_MAX_REAL_LAG_S`, l.79, l.122).
- Le pool `to_thread` est aussi mesuré (`_mesurer_pool`, l.147).

**Réaction**
1. **Kill watchdog interne** : `start_kill_watchdog` (l.247), thread OS. Si le loop ne traite pas son poke pendant ≥ `LAFORGE_LOOP_KILL_S` (60 s par défaut), il fait `os._exit(1)` et le superviseur relance le hub (l.227-244). Il est armé par `nokido_hub.py:7441`. Le seuil de 60 s est volontaire : à 15 s il provoquait des boucles de respawn (commentaire `nokido_hub.py:7431-7440`, invariant NR `tests/nr/test_loop_kill_seuil_nr.py`).
2. **Pouls** : `tools/forge_organ_pulse.py:115-154` (`_check_event_loop`). Il relit `loop_lag.log` sur une fenêtre de 600 s (`LAG_RECENT_S`). Un seul pic ≥ 1800 ms (`LAG_MS`) donne WARN. Deux pics ≥ 1800 ms, ou un pic ≥ 3600 ms, donnent EMBOLIE. Il ne fait que SIGNALER. `_check_hub` (l.102) sonde `/health` avec un seuil de 2,5 s. La boucle du pouls dort 60 s (l.1241). Cette cadence est lue dans le code, pas mesurée.
3. **`app/forge_resource_manager.py`** : le délestage existe (`ordre_delestage`, l.5232 ; appels l.5404 et l.5744). Il est piloté par la RAM, le disque et `io_mo_s`. Aucune référence à `loop_lag` ou à un lag dans ce fichier en dehors de commentaires (l.1050).
4. **Hamilton** : aucune référence au lag de loop trouvée (grep sur `app/*hamilton*`). Je n'ai pas relu Hamilton en détail.
5. **Watchdog externe** (`forge_service_watchdog`, kill par port) : cité en commentaire (`forge_loop_sentinel.py:195-198`). Je n'ai pas lu sa cadence : UNKNOWN.

## (b) Épisodes mesurés (19/11 00:00 → 20/11 20:47, `loop_lag.log`)

| Palier | Nombre |
|---|---|
| Pics ≥ 300 ms (marqueurs datés) | **437** |
| dont ≥ 1 s | **71** |
| dont ≥ 5 s | **5** : 5227 ms (19/11 07:36), 6747 ms et 6597 ms (19/11 21:31 et 21:33), 10186 ms (20/11 09:39), 5124 ms (20/11 16:12) |
| ≥ 60 s ou WEDGE KILL | **0** |

- Maximum observé : 10,2 s. Rien n'approche les 60 s du watchdog.
- Fréquence : ~230 pics par jour. Les rafales sont nettes : 09:03-09:39 le 20/11 (une vingtaine de pics ≥ 1 s), 21:31-21:50 le 19/11.
- Cause du plus gros pic (20/11 09:39:25, 10 186 ms, pile `loop_lag.log:72030-72090`) : `handle_ask` → `forge_agent_proxy.ask` (l.3962) → `_borner_contexte` (l.412) → `_compter` (l.396) → `forge_tokenizer._count_mistral` (l.199), qui **importe `mistral_common` paresseusement** (pydantic, scan `importlib.metadata`) DANS la boucle. Un import de bibliothèque sur la boucle fige le hub 10 s. Pic jamais retenu comme wedge : sous le seuil de 60 s.
- Je n'ai pas relu la pile des 436 autres pics. Cause probable : des appels synchrones dans des coroutines, famille déjà documentée (`forge_mcp_registry.py:4708`, `5853`, `forge_rag_sql.py:49`).
- Limites : le journal est plafonné à 8 Mo par `forge_log_retention._purge_loop_lag`, donc les pics plus anciens sont tronqués. Les journaux du hub eux-mêmes n'ont pas été lus : le détecteur écrit dans `loop_lag.log`, pas dans un `hub-*.log`.

## (c) Affirmation de la contre-expertise : **PARTIELLEMENT VRAIE**

- **« Détecté sans réflexe local de délestage »** : VRAI. Entre 300 ms et 60 s, le seul acteur est un `logger.warning` plus une écriture de journal. Rien ne retire de la charge. Le délestage existant ignore le lag (RAM, disque, I/O seulement).
- **« Le pouls arrive trop tard »** : VRAI en ordre de grandeur. Il relit un fichier toutes les ~60 s sur une fenêtre de 600 s, avec un seuil à 1800 ms. Un pic de 10 s est signalé après coup, et un pic isolé reste WARN. Il décrit, il ne protège pas.
- **« Le watchdog ne redémarre qu'au-delà de 60 s »** : VRAI (code et NR). C'est voulu, car un seuil plus bas a causé des boucles de respawn.
- **« Lag de 300 ms à 60 s »** : le haut de la plage est NON PROUVÉ. Sur 48 h, le maximum est 10,2 s et aucun kill n'a eu lieu.
- La contre-expertise omet que le détecteur capture la pile du coupable. Le diagnostic existe, c'est l'effecteur qui manque.

## (d) Proposition : réflexe local de délestage, sans système parallèle

Principe : relier la sentinelle, qui mesure déjà, aux organes de délestage, qui existent déjà.

1. **Signal** : `_record_lag` expose un compteur glissant (pics ≥ 1 s sur 60 s) via `stats()`, qui existe déjà. Aucune nouvelle sonde.
2. **Décision** : l'autorégulation de `forge_resource_manager` lit ce compteur comme une `grandeur` de plus, à côté de `io_mo_s` (l.5744), et appelle `ordre_delestage` tel quel. Seuls les organes DIFFÉRABLES sont délestés (doctrine l.5232-5270).
3. **Cible prioritaire (correction à la source)** : sortir `_count_mistral` de la boucle (préchauffage au boot, ou `to_thread`), puisque c'est le pic le plus grave mesuré.
4. **Le pouls** : abaisser son rôle à la visibilité. Il signale la réaction du délestage, il ne l'attend pas.
5. **Ne pas toucher** au seuil de kill (60 s), protégé par son NR.

**NR d'acceptation** (à écrire dans `tests/nr/`, en RED d'abord) :
- `test_lag_declenche_delestage_differable_nr` : injecter 3 pics ≥ 1 s dans le compteur de la sentinelle. `ordre_delestage` doit nommer au moins un service DIFFÉRABLE et épargner les VITAL.
- `test_lag_isole_ne_deleste_pas_nr` : un pic isolé ne déclenche rien (pas de flapping).
- `test_kill_seuil_inchange_nr` : le NR existant `test_loop_kill_seuil_nr.py` reste vert.
- `test_count_tokens_hors_boucle_nr` : `_borner_contexte` n'importe pas `mistral_common` sur le thread de la boucle.

Décision à prendre par l'owner : les seuils (1 s sur 60 s) sont une hypothèse de départ, à fixer après lecture de la distribution ci-dessus (71 pics ≥ 1 s en 48 h).
