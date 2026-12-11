# Diagnostic lecture seule — Pourquoi les deux voies de vectorisation sont muettes (2026-11-18)

Référence : [tsh_attribution_deux_voies_20261118.md](tsh_attribution_deux_voies_20261118.md) (verdict **ILLISIBLE** sur 24 h pour les deux voies).
Règle de preuve : chaque affirmation est étiquetée **OBSERVE**, **DEDUIT** ou **INCONNU**. Aucun balayage de `%NOKIDO_DATA%\embeddings.db` n'a été effectué.

---

## 1. Voie (a) : `forge_rag_warmup.warmup_rag`

- **Appelants réels** :
  - **OBSERVE** : `introspect` (`warmup_rag`) et `grep` sur `app/`, `tools/`, `proxy_deno/` ne trouvent **qu'un seul appelant actif** : `tools/forge_knowledge_pack.py:136-144` (`rebuild_from_source(force=True)`).
  - **OBSERVE** : l'ancien appelant périodique (`app/forge_pluripotent_workers.py:137`, `_action_rag_warmer`) a été **retiré le 2026-07-05** (commentaire explicite : il figeait le tick ~90 s et n'embarquait rien, laissant `embedding=NULL`).
- **Service / processus exécuteur et état** :
  - **OBSERVE** : aucun service dans `proxy_deno/core/services.toml` n'exécute `warmup_rag` ni `forge_knowledge_pack.py` en démon. `rebuild_from_source` est un outil one-shot/CLI.
  - **DEDUIT** : en l'absence d'invocation manuelle ou planifiée de `forge_knowledge_pack.rebuild_from_source()`, `warmup_rag` ne tourne pas en continu.
- **Interrupteurs / conditions bloquantes** :
  - **OBSERVE** : `warmup_rag` (`app/forge_rag_warmup.py:617-716`) lit `TSH_VECTORIZATION` et `INSULIN_VECTORIZATION` pour moduler `batch_size` (boost ×2 si `TSH > 0.4`, frein proportionnel jusqu'à `0.125×` si `INSULIN > 0.4`, plancher `16`), mais **ne se coupe pas** sur ces hormones.
  - **OBSERVE** : si une boucle `asyncio` est déjà active dans le thread appelant (`asyncio.get_running_loop()`), `warmup_rag` retourne immédiatement `{"ok": False, "err": "event_loop_busy"}` (L697-699).
  - **OBSERVE** : `warmup_rag` appelle `_warmup_app_index()` et `forge_conv_indexer.index_all(limit_sessions=10)` ; il **n'appelle pas** `backfill()` et ne vectorise pas le backlog `embedding IS NULL`.
- **Où écrirait-elle une trace et pourquoi les journaux sont muets** :
  - **OBSERVE** : `warmup_rag` écrit via `logger.info` / `logger.warning` du module `app/forge_rag_warmup.py` (flux standard du processus appelant).
  - **DEDUIT** : les 6 journaux inspectés dans `tsh_attribution_deux_voies_20261118.md` (`organ_pulse.log`, `hub_boot.log`, `service_monitor.log`, `coagulation.log`, `post_commit.log`, `task_executor.log`) sont muets simplement parce que **aucun service périodique n'appelle `warmup_rag`**.

---

## 2. Voie (b) : `_action_rag_warmer` → `forge_embed_backfill_cool.backfill`

- **Appelants réels** :
  - **OBSERVE** : `app/forge_homeostasis_orchestrator.py:645-657` instancie `PluripotentWorker` et appelle `worker.cycle()` sous `_safe_call("pluripotent", worker.cycle)` (timeout 90 s) tous les `RYTHME_PLURIPOTENT` ticks (`tc % RYTHME_PLURIPOTENT == 0`).
  - **OBSERVE** : dans `app/forge_pluripotent_workers.py:222-279`, `ROLE_CATALOG` associe `rag_warmer` à `TSH_VECTORIZATION >= 0.1` et `perceive_environment()` choisit le rôle ayant le signal le plus élevé.
- **Service / processus exécuteur et état** :
  - **OBSERVE** : le service `NokidoHomeostasis` (`proxy_deno/core/services.toml:788-817`, `disabled = false`, `neverSleep = true`, `logboot = true`, `args = ["app/forge_homeostasis_orchestrator.py", "--daemon"]`) est **VIVANT** : `sandbox/homeostasis_orchestrator.heartbeat` a un âge de **6,5 s** (`ts = 2026-11-18T21:28:35`, `tick = 900`).
  - **OBSERVE** : en revanche, la cible d'embedding `:8099` (`NokidoLlamaEmbed`) **ne répond pas** : `GET http://127.0.0.1:8099/health` a expiré (`URLError: timed out` à 21:29:49).
- **Interrupteurs / conditions bloquantes** :
  - **OBSERVE** : `INTERRUPTEUR = sandbox/embed_backfill.off` (`tools/forge_embed_backfill_cool.py:147`) est **absent** (seul `embed_backfill.off.retire_20261025` existe dans `sandbox/`).
  - **OBSERVE** : `backfill()` (`tools/forge_embed_backfill_cool.py:170-280`) possède deux gardes actifs :
    1. `should_throttle(cpu_max=92, ram_max=90)` : boucle d'attente de 5 s tant que `cpu > 92%` ou `ram > 90%` (RAM mesurée à `87,8 %` dans le rapport précédent, proche du seuil).
    2. `MIN_FREE_GB = 5.0` sur le disque de `DB`.
  - **DEDUIT** : même lorsque `PluripotentWorker` se différencie en `rag_warmer` et appelle `backfill(limit=300, ...)`, l'appel `brain_batch()` vers `:8099` bloque jusqu'au timeout de `_safe_call` (90 s), ou `backfill()` reste bloqué dans `should_throttle` si la RAM dépasse 90 %.
- **Où écrirait-elle une trace et pourquoi les journaux sont muets** :
  - **OBSERVE** : `forge_embed_backfill_cool.py:37-38` configure `logger = logging.getLogger("cool_backfill")` avec `logging.basicConfig(level=logging.INFO, ...)` (sortie `stderr`/`stdout` du processus `NokidoHomeostasis`), et `_action_rag_warmer` retourne un `dict` à `forge_homeostasis_orchestrator.py` sans écrire dans un fichier de log dédié.
  - **OBSERVE** : `NokidoHomeostasis` tourne avec `logboot = true` (`tools/forge_logboot.py`), et aucun fichier `*homeostasis*` ou `*backfill*` n'a été trouvé dans `logs/` ni `logs/boot/`.
  - **DEDUIT** : les 6 journaux inspectés dans `tsh_attribution_deux_voies_20261118.md` ne reçoivent **ni** `stdout`/`stderr` de `NokidoHomeostasis` **ni** le retour de `_action_rag_warmer`, ce qui explique leur silence total même lorsque `NokidoHomeostasis` est actif (`tick = 900`).

---

## 3. Proposition d'instrumentation minimale (sans balayage RAG)

**Objectif** : rendre le débit de chaque voie lisible par fenêtre glissante (1 h / 6 h / 24 h), sans moyenne all-time et sans aucun `SELECT COUNT(*)` sur `%NOKIDO_DATA%\embeddings.db`.

1. **Table ou journal append-only indexé par horodatage** (ex. table `vectorization_events(ts REAL, voie TEXT, ok INTEGER, chunks_processed INTEGER, chunks_skipped INTEGER, err TEXT)` avec index `CREATE INDEX idx_vec_events_voie_ts ON vectorization_events(voie, ts)` dans une base d'état dédiée ou `sandbox/vectorization_events.jsonl` borné par rotation).
2. **Émission en fin de cycle (O(1))** :
   - Voie (a) `warmup_rag` : 1 ligne à la sortie de `warmup_rag()` avec `voie='warmup_rag'`, `chunks_processed=n_processed`.
   - Voie (b) `rag_warmer` : 1 ligne à la sortie de `_action_rag_warmer()` avec `voie='rag_warmer'`, `chunks_processed=res.get('success', 0)`, `chunks_skipped=res.get('skipped', 0)`, `err=res.get('stopped') or err`.
3. **Lecture par fenêtre (O(log N + k))** :
   - Requête bornée par `WHERE voie = ? AND ts >= ?` (jamais de moyenne all-time, jamais de scan de `rag_chunks`), donnant directement sur 1 h / 6 h / 24 h : nombre d'appels, succès/échecs, et somme des chunks vectorisés.
