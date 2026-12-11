# Mesure lecture seule — Débit de vectorisation, TSH et Insuline (2026-11-18)

## 1. Synthèse exécutive

La coexistence chronique de `TSH_VECTORIZATION` à saturation (`1.0`, `renew_count=110`) et `INSULIN_VECTORIZATION` à saturation (`1.0`, `renew_count=296`) ne traduit pas un simple pic de demande à lisser : **le récepteur TSH est structurellement neutralisé par le frein insulinique (RAM à 88.8 %) et l'absence de capacité d'embedding locale active**.

**Conclusion : capacité à ajouter** (et non demande à lisser), en priorité via l'activation de la voie cloud plafonnée (Cloudflare Workers AI + relais TEI Modal, budget 5 $, campagne en attente) pour résorber les `726 238` chunks `vector_pending` sans alourdir la RAM locale.

---

## 2. Mécanismes mesurés (code source)

| Composant | Source (`fichier:ligne`) | Mécanisme observé |
|---|---|---|
| **Émetteur TSH** | `Nokido/app/forge_health_diagnostic.py:207-218, 2480-2486` | `_audit_rag_chunks_mesure` mesure une fenêtre des `_RAG_FENETRE_NULL` derniers `rowid` (sans `COUNT(*)` global). `pct_vectorized = 1.3 %` (< `_ALARME = 80.0 %`) -> `TSH_VECTORIZATION = 1.0`. |
| **Émetteur Insuline** | `app/forge_resource_manager.py:1585-1635` | `_secreter_insuline(ram_pct)` (appelé depuis `_sampler_loop`) compare la RAM à `[65.0, 78.0]` (`_SUPERVISOR_WAKE_RAM_THRESHOLD`, `_SUPERVISOR_SLEEP_RAM_THRESHOLD`). À `RAM = 88.8 %`, `_urgence_ram` sature à `1.0` -> `INSULIN_VECTORIZATION = 1.0`. |
| **Récepteur Warmup** | `app/forge_rag_warmup.py:617-680` | `warmup_rag` lit `TSH` et `INSULIN`. Si `TSH > 0.4`, `batch_size *= 2`. Ensuite, si `INSULIN > 0.4`, le frein s'applique **après** le boost : `_facteur = 0.5 * (1.0 - 0.75 * (min(insulin, 1.0) - 0.4) / 0.6)`, soit `0.125` à `INSULIN = 1.0` (borné à `max(16, ...)`). Le frein l'emporte systématiquement. |
| **Worker Pluripotent** | `app/forge_pluripotent_workers.py:133-151` | `_action_rag_warmer` appelle `forge_embed_backfill_cool.backfill(limit=300, batch_size=32, sleep_between=0.0, cpu_max=92, ram_max=90)` via `:8099`. |

---

## 3. État des signaux et du corpus (mesures live)

### 3.1 Signaux endocriniens (`%NOKIDO_DATA%\embeddings.db`, table `endocrine_signals`)
- **`TSH_VECTORIZATION`** : `level = 1.0`, `source = 'health_diagnostic'`, `reason = 'pct_vectorized=1.3% < 95% cible (19741 non-vec)'`, `renew_count = 110`.
- **`INSULIN_VECTORIZATION`** : `level = 1.0`, `source = 'forge_resource_manager._sampler_loop'`, `reason = 'satiete ressources : RAM 88.8% dans [65.0, 78.0]'`, `renew_count = 296`.

### 3.2 Disponibilité mémoire (`forge_memory_availability.snapshot()`, `age_s = 72 393.9 s`)
- `total` : `10 620 206` chunks
- `vector_available` : `2 447 655` chunks
- `vector_pending` : `726 238` chunks
- `vector_refused` : `6 294 185` chunks
- `lexical_available` : `9 798 091` chunks

### 3.3 Journaux système (`Nokido/logs/`)
- `organ_pulse.log` (derniers 500 Ko) : **84 occurrences** de `[ANTI-EMBOLIE] EMBOLIE — embolies=['embed_backlog']`.
- `service_monitor.log` (derniers 200 Ko) : **0 occurrence** pour `8099`, `embed` ou `bge`.
- `hub_boot.log` (derniers 500 Ko) : **0 occurrence** pour `rag_warmer`, `warmup_rag`, `backfill`, `8099`.

---

## 4. Ventilation par voie et par statut (4 états distincts)

| Voie | Statut | Détails & Source |
|---|---|---|
| **Corpus refusé par politique** | `DISABLED_BY_POLICY` | `6 294 185` chunks (`vector_refused`, `forge_memory_availability.snapshot()`). |
| **Embedder local `:8099` / `backfill_cool`** | `RESOURCE_UNAVAILABLE` | Absent de `service_monitor.log` (0 hit dans les derniers 200 Ko) et `RAM = 88.8 %` proche du plafond `ram_max = 90` (`forge_pluripotent_workers.py:146`). |
| **`forge_rag_warmup` (`warmup_rag`)** | `ACTIVE_SATUREE` | Récepteur actif mais bridé au plancher par `INSULIN_VECTORIZATION = 1.0` (`_facteur = 0.125`, `forge_rag_warmup.py:668-669`). |
| **TEI Modal / Cloudflare (`forge_embed_modal_campagne.py`)** | `ACTIVE_SOUS_EXPLOITEE` | Campagne cloud prête (`Nokido/tools/forge_embed_modal_campagne.py:1-24`, budget mensuel plafonné 5 $, `BGE-M3 1024D`), en attente d'exécution. |

---

## 5. Conclusion

1. **Le récepteur TSH ne réduit pas le déficit** : bien que `TSH_VECTORIZATION = 1.0` double théoriquement `batch_size`, `INSULIN_VECTORIZATION = 1.0` (RAM `88.8 %` > `78.0 %`) applique immédiatement un facteur `0.125` qui neutralise l'accélérateur.
2. **Décision recommandée : ajouter de la capacité externe** (lancer la campagne `forge_embed_modal_campagne.py` dans l'enveloppe plafonnée de 5 $) plutôt que de lisser la demande, car la RAM locale est déjà saturée (`88.8 %`) et l'embolie `embed_backlog` (`726 238` chunks `vector_pending`) persiste.
