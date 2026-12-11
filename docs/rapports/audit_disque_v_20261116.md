# Audit du disque V: — 16/11/2026 (lecture seule)

Demande owner : « audit de V:, il y a de la place à récupérer (une db de 52 Go) ». Aucune écriture, aucun balayage
de table : parcours des fichiers, PRAGMA d'en-tête, `max/min(rowid)` (descente de B-arbre), API Qdrant.
Jobs : `job_353df887d2f4`, `job_7378f9de30cc`, `job_1863614a7adb` ; données `C:/tmp/audit_v_*.json`.

## Disque

100 Go, **68,6 utilisés**, 31,4 libres. 845 fichiers ; illisibles : `$RECYCLE.BIN`, `System Volume Information` (attendu).

| Occupant | Taille |
|---|---|
| `%NOKIDO_DATA%\embeddings.db` | **49,63 Go** (WAL 0,06 Go) |
| `%NOKIDO_DATA%\qdrant_server` (collection `nokido_sovereign_rag`, 1,61 M points, dense + colbert) | **16,89 Go** |
| `execution_traces.db`, `audit.db`, `longmemeval`, `sft` | < 2 Go au total |

Aucune sauvegarde ni dump oublié sur V:. Les « doublons » dense/colbert d'un même segment Qdrant sont normaux.

## `embeddings.db` : l'espace n'est PAS libre, il est occupé

`freelist_count` = 293 502 pages sur 13 009 410 → **1,12 Go libres (2,3 %)** : un VACUUM seul rendrait ~1 Go.

| Table | Lignes (borne haute, rowid) | Lecture |
|---|---|---|
| `rag_chunks` | ≤ 11,68 M | données vivantes (texte + BLOB `embedding` 1024D quand calculé) |
| `rag_fts` / `rag_fts_content` | ≤ **15,15 M** | FTS5 **avec contenu** : seconde copie du texte ; ~3,5 M lignes de plus que `rag_chunks` (fantômes probables) |
| `rag_chunks_fts` | ≤ 11,68 M | FTS5 external-content (index seul) |
| `rag_fts_cibles_20260823` | ≤ 6,56 M | table de travail du 23/08, **citée par aucun code** |
| `rag_fts_fantomes_20260823` | ≤ 0,50 M | idem |
| `network_log` | ≤ 1,04 M | journal réseau dans la base RAG |
| `qdrant_sync_pending` | ≤ 0,43 M | arriéré de synchronisation vers Qdrant |
| `rag_snapshots` | ≤ 9 385 (17/10 → 16/11) | **sain** : le janitor (incident du 06/07) tient |

## Pistes de récupération (aucune appliquée)

1. **`rag_fts` à contenu** — le texte vit deux fois. Passer `rag_fts` en external-content (comme `rag_chunks_fts`) ou
   fusionner les deux index lexicaux (67 modules lisent `rag_fts`, 16 `rag_chunks_fts`) : gain potentiellement le plus
   gros, chantier d'architecture.
2. **Fantômes de `rag_fts`** (~3,5 M lignes sans chunk) : `tools/forge_fts_repair.py` existe.
3. **Tables orphelines du 23/08** : export hors V: puis DROP.
4. **`network_log`** : rétention (`tools/forge_log_retention.py`).
5. **Vecteurs en double** (BLOB SQLite + Qdrant dense/colbert) : décision d'architecture.

Rendre l'espace au disque exige ensuite un VACUUM, qui demande ~la taille de la base en espace libre : 31 Go libres
sur V: < 49,6 Go → `VACUUM INTO` vers un autre volume puis bascule (`tools/forge_db_compact_full.py`,
`forge_db_swap.py` existent), hub endormi pendant l'opération.

## Mesure exacte (`dbstat` agrégé, accord owner, `job_83f87bf7f68b`, 21 min, lecture seule)

Total 48,51 Go (SQLite 3.53.0). Données brutes : `C:/tmp/audit_v_dbstat_20261116.json`.

| Objet | Go |
|---|---|
| `rag_chunks` (table : texte + BLOB `embedding` + méta) | 24,25 |
| index de `rag_chunks` (≥ 20 index ; `idx_domain` et `idx_rag_domain` 0,23 Go chacun : doublon probable) | 4,59 |
| `rag_fts_content` (seconde copie du texte) | 9,92 |
| `rag_chunks_fts_data` / `rag_fts_data` (index lexicaux) | 3,60 / 3,30 |
| `rag_fts_fantomes_20260823` (orpheline) | 0,97 |
| `network_log` | 0,52 |
| `rag_chunks_cold_storage` | 0,50 |
| `rag_snapshots` | 0,02 |

Gains chiffrés (avant VACUUM INTO, qui seul rend l'espace au disque) :
- table orpheline du 23/08 : ~1 Go, sûr après export ;
- index en double / inutilisés de `rag_chunks` : part des 4,6 Go, à prouver index par index (requêtes qui les utilisent) ;
- `rag_fts_content` : jusqu'à ~9,9 Go, MAIS `rag_fts` porte aussi du contenu absent de `rag_chunks` (veille,
  `forge_introspect`) : migration vers l'external-content, pas suppression ;
- `network_log` : ~0,5 Go par rétention.
