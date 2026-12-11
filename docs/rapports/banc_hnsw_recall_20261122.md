# Banc HNSW — Mesure de rappel@10 et latence sur échantillon borné (22/11/2026)

> **Statut** : **mesure bornée sur échantillon FTS** (`N <= 2 000`, plafond dur appliqué ; aucun chargement de `faiss_index.bin` complet, aucun balayage de `rag_chunks.embedding`).

---

## 1. Changements apportés au banc (consigne AGY `gain3_correction_banc_hnsw_borne_20261122`)

1. **Suppression totale du chargement complet de `faiss_index.bin`** (`tools/bancs/banc_hnsw_recall.py`) :
   - Ajout de la garde `refuser_chargement_index_complet()` qui refuse le démarrage (`RuntimeError`, code retour `2` en CLI) dès qu'un chemin `--index-path` (ex. `%NOKIDO_DATA%\faiss_index.bin`) est fourni.
   - Ajout du contrôle statique AST `verifier_absence_chargement_complet()` interdisant `RAGEngine`, `read_index`, `load_checkpoint` et tout `.load()` hors désérialisation de données locales (`np.load`, `json.load`, etc.).
   - `stat_checkpoint_reel()` se limite à `Path.exists()` / `Path.stat()` sans jamais ouvrir ni lire de fichier d'index.
2. **Échantillon borné avec plafond dur (`PLAFOND_ECHANTILLON = 2 000`, `PLAFOND_QUERIES = 500`)** :
   - `valider_bornes_echantillon()` rejette tout palier `> 2 000` avant tout accès DB ou réseau.
   - `charger_textes_fts()` extrait uniquement `N + n_queries` textes distincts via `SELECT rowid, text FROM rag_chunks_fts WHERE rag_chunks_fts MATCH ? LIMIT ?` après vérification `EXPLAIN QUERY PLAN` (`SCAN rag_chunks_fts VIRTUAL TABLE INDEX 0:M3`, refus de `COUNT(*)`, `embedding` et scan direct de `rag_chunks`).
   - Vectorisation locale via `:8099` (`bge-m3`, `app.forge_embed_router._llama8099_call`), avec construction en mémoire d'un `faiss.IndexHNSWFlat` vierge face à `faiss.IndexFlatIP` sur les mêmes vecteurs.
3. **Tests de non-régression (`tests/nr/test_hnsw_recall_mesure_nr.py`, 9/9 verts)** :
   - Couverture des paramètres réels `VectorIndex` (`dim=1024, M=32, efConstruction=200, efSearch=64, METRIC_INNER_PRODUCT`), du calcul dynamique de `recall@10`, du refus FTS (`COUNT(*)`, `embedding`, absence de `LIMIT`, scan `rag_chunks`), du refus au démarrage sur `faiss_index.bin`, du contrôle AST et du plafond dur `2 000`.

---

## 2. Protocole et garde-fous du tir mesuré

- **Date (UTC)** : `2026-11-22T20:01:29.974472+00:00`
- **Commande** : `python tools/bancs/banc_hnsw_recall.py --paliers 500 1000 2000 --queries 200 --max-chars 512 --cache C:/tmp/banc_hnsw_cache.npz --out-json C:/tmp/banc_hnsw_res_20261122.json --out-md ...`
- **Base FTS source** : `%NOKIDO_DATA%\embeddings.db` (requête `rag_chunks_fts MATCH ? LIMIT ?`, `EXPLAIN QUERY PLAN` vérifié : `[{'terme': 'python', 'plan': [[3, 0, 156, 'SCAN rag_chunks_fts VIRTUAL TABLE INDEX 0:M3']]}]`)
- **Embedder local** : `:8099` (`bge-m3`, via `_llama8099_call`, `max_chars=512`, `seed=42`)
- **Index comparés** : `faiss.IndexHNSWFlat(dim=1024, M=32, METRIC_INNER_PRODUCT)` (`efConstruction=200`, `efSearch=64`) construit uniquement sur les vecteurs de l'échantillon, face à `faiss.IndexFlatIP(dim=1024)` sur les **mêmes** vecteurs.
- **Plafond dur d'échantillon** : `2000` chunks ; **requêtes hors corpus** : `200` (`k=10`).
- **Refus chargement index complet** : `True`.
- **Temps de vectorisation** : `0.0` s sur ce tir (reprise sur cache NPZ `C:/tmp/banc_hnsw_cache.npz` ; vectorisation initiale mesurée via `:8099` dans `C:/tmp/banc_hnsw_res.json` : corpus `484.473` s, requêtes `41.85` s) ; RAM vecteurs corpus `7.81` Mio (`rss_fin_mb`: `null` sous `ctypes` non typé).

---

## 3. Résultats mesurés (rappel@10 et latence)

| N (échantillon) | recall@10 (moy) | recall min / p05 / p50 | parfait (=1.0) | HNSW p50 / p95 (ms) | FlatIP p50 / p95 (ms) | Speedup p50 / p95 | Checkpoint HNSW (Mio) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 500 | **0.9910** | 0.800 / 0.900 / 1.000 | 0.925 | 0.056 / 0.102 | 0.033 / 0.111 | 0.59x / 1.091x | 2.082 |
| 1000 | **0.9870** | 0.800 / 0.900 / 1.000 | 0.890 | 0.085 / 0.156 | 0.061 / 0.135 | 0.726x / 0.863x | 4.165 |
| 2000 | **0.9580** | 0.300 / 0.700 / 1.000 | 0.850 | 0.106 / 0.163 | 0.132 / 0.189 | 1.238x / 1.158x | 8.331 |

### Grille de croisement (sous-échantillons)

| N | recall@10 | HNSW p50 (ms) | FlatIP p50 (ms) | Speedup p50 | Speedup p95 |
|---:|---:|---:|---:|---:|---:|
| 500 | 0.9920 | 0.065 | 0.042 | 0.645x | 0.716x |
| 1000 | 0.9890 | 0.083 | 0.073 | 0.877x | 0.802x |
| 2000 | 0.9570 | 0.121 | 0.154 | 1.274x | 1.163x |

- **Point de croisement p50 (`speedup >= 1.0`)** : `INTERPOLE` à `N = 1 310` (intervalle `[1000, 2000]`, ratios `[0.877, 1.274]`).
- **Point de croisement p95 (`speedup >= 1.0`)** : `INTERPOLE` à `N = 1 548` (intervalle `[1000, 2000]`, ratios `[0.802, 1.163]`).

---

## 4. Limites explicites

- **Échantillon borné (`N <= 2 000`)** : mesure la qualité relative `IndexHNSWFlat(M=32, efSearch=64)` vs `IndexFlatIP` sur des chunks tirés par FTS (mots-clés `TERMES_FTS_DEFAUT`, tronqués à `max_chars=512`), pas sur la totalité du corpus de production (`%NOKIDO_DATA%\embeddings.db`, ~47,6 Go).
- **Au-delà de `N = 2 000`** : les paliers `5 000` et `20 000` ne sont pas exécutés sous le plafond dur de `2 000` ; le comportement asymptotique du speedup à très grande échelle reste donc `UNKNOWN` (non extrapolé).
- **Absence de `faiss_index.bin` réel** : `stat_checkpoint_reel()` indique `exists: false` pour tous les chemins globaux sondés au moment du tir ; le banc construit un `IndexHNSWFlat` vierge en mémoire uniquement sur l'échantillon.
- **Variabilité de latence micro-seconde** : les mesures unitaires (`~0.03–0.19 ms`) sur petit corpus en cache L3 dépendent de la charge CPU locale au moment du tir (le tir initial `C:/tmp/banc_hnsw_res.json` donnait un croisement p50 interpolé à `N = 988` contre `N = 1 310` ici).
