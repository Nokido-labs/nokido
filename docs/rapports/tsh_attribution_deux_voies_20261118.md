# Mesure lecture seule — Attribution RAM et deux voies de vectorisation (2026-11-18)

## 1. Attribution de la pression RAM (`attribuer_pression()`)

- **Verdict** : **CONFIRME**
- **Source** : `app/forge_resource_manager.py:615` (`attribuer_pression()`), exécuté via `run action=python` à `ts = 1795030145.55`.
- **État système au moment de la mesure** :
  - RAM physique (`psutil.virtual_memory()`) : `87.8 %` (`20.77 Go / 23.67 Go`).
  - `INSULIN_VECTORIZATION` (`%NOKIDO_DATA%\embeddings.db`, table `endocrine_signals`) : `level = 1.0`, `source = 'forge_resource_manager._sampler_loop'`, `reason = 'satiete ressources : RAM 79.3% dans [65.0, 78.0]'`, `renew_count = 405`, `released_at = '2026-11-18 19:28:30'`.
  - `TSH_VECTORIZATION` (`%NOKIDO_DATA%\embeddings.db`, table `endocrine_signals`) : `level = 1.0`, `source = 'health_diagnostic'`, `reason = 'pct_vectorized=1.7% < 95% cible (19667 non-vec)'`, `renew_count = 117`, `released_at = '2026-11-18 19:26:30'`.
- **Ventilation par classe** :
  - **Verdict `attribuer_pression()`** : `NOYAU` (*part dominante de la mémoire engagée lisible*, `illisibles = 0`).
  - **SOI (Nokido)** : `10.63 Go` (top : `NokidoTraceSidecar` `1.47 Go`, `task_executor_antigravity.heartbeat` `1.44 Go`, `descendant de hub.heartbeat` `0.80 Go`).
  - **NON_SOI** : `10.52 Go` (top : `firefox.exe` pid 7100 `1.01 Go`, pid 15596 `0.96 Go`, pid 17060 `0.92 Go`).
  - **NOYAU** : `11.96 Go` (`noyau_pagine_gb = 8.52 Go`, `noyau_non_pagine_gb = 3.44 Go`).
  - **INCERTAIN** : `0.05 Go`.
- **Part de Nokido dans la RAM qui déclenche le frein** : `10.63 Go` sur `33.16 Go` de mémoire engagée attribuée (`32.1 %`), soit l'équivalent de `51.2 %` des `20.77 Go` de RAM physique utilisée.

---

## 2. Deux voies séparées (1 h / 6 h / 24 h)

### 2.a. Voie `forge_rag_warmup.warmup_rag` (`app/forge_rag_warmup.py:617-680`)
- **Verdict** : **ILLISIBLE**
- **Traces (1 h / 6 h / 24 h)** : `0` exécution relevée dans les 4 derniers Mo de `logs/organ_pulse.log`, `logs/hub_boot.log`, `logs/service_monitor.log`, `logs/coagulation.log`, `logs/post_commit.log`. (L'unique occurrence dans `logs/task_executor.log` à `2026-11-18 18:37:28` provient du texte d'une tâche déléguée.)
- **Chunks traités / lots refusés par plafond** : **ILLISIBLE** (aucune trace d'exécution dans les journaux ; tâche en lecture seule, ajout de logs INFO hors périmètre).

### 2.b. Voie `_action_rag_warmer` -> `forge_embed_backfill_cool.backfill` (`app/forge_pluripotent_workers.py:133-151`)
- **Verdict** : **ILLISIBLE**
- **Traces (1 h / 6 h / 24 h)** : `0` occurrence de `rag_warmer`, `embed_backfill_cool` ou `backfill(` dans les 4 derniers Mo de `logs/organ_pulse.log`, `logs/hub_boot.log`, `logs/service_monitor.log`, `logs/coagulation.log`, `logs/post_commit.log`, `logs/task_executor.log`.
- **Chunks traités / lots refusés par plafond** : **ILLISIBLE** (aucune trace d'exécution dans les journaux ; tâche en lecture seule, ajout de logs INFO hors périmètre).

---

## 3. Instantané frais (`forge_memory_availability.snapshot()`)

- **Verdict** : **ILLISIBLE**
- **État mesuré** : `forge_memory_availability.snapshot()` retourne `measured_at = 1794950983.28`, soit `age_s = 79185.1 s` (~`22.0 h`, supérieur au seuil `age_s < 600`).
- **Impossibilité de rafraîchissement sans balayage** : `forge_memory_availability.rafraichir()` (`app/forge_memory_availability.py:241-309`) appelle `compteurs(conn)` (`app/forge_memory_availability.py:342-393`), qui exécute des `SELECT count(*) FROM rag_chunks` et `GROUP BY` sur `%NOKIDO_DATA%\embeddings.db`. Tout balayage de `%NOKIDO_DATA%\embeddings.db` étant interdit par la consigne, aucun instantané frais ne peut être produit ici (verdict **ILLISIBLE** conforme à la consigne).

---

## 4. Étiquettes

- **Verdict** : **CONFIRME**
- **TEI Modal** : `DISABLED_BY_POLICY` (campagne en attente par choix owner).
- **`vector_refused`** : `REFUSED_BY_POLICY` défini dans `app/forge_memory_availability.py:112-138` (`statut_vectoriel` et `vectorisable` : `tier(source, domain) not in VECTORISABLES` ou `doc_de_tiers_froide(domain)` via `forge_tier_policy.DOCS_FROIDS_SQL`).
