# NPU — Fréquences réelles des appels d'embedding candidats (2026-11-21)

> [!NOTE]
> **Posture** : Lecture seule sur le code et les journaux existants (`debat_npu_contradiction_20261121.md` §4). Aucune modification du code de production, aucune bascule NPU, aucun accès à `%NOKIDO_DATA%\embeddings.db` ni `RAGEngine`.

---

## 1. État d'observabilité des appelants (code inspecté)

| Appelant | Fichier / Symbole | Compteur d'appels | Cache hit/miss | Backend journalisé | Verdict |
|---|---|---|---|---|---|
| **(a) Routeur d'intentions** | `app/services/intent_router.py` (`IntentRouter._embed`, `stats()`) | Absent | Absent (`stats()` ne renvoie que `cache_size`, LRU 500 `self._embed_cache`) | Absent (seul un `logger.debug` signale le repli NPU → Ollama sur exception) | **ILLISIBLE** |
| **(b) Contrôle d'intention MCP** | `app/forge_intent_risk.py` (`evaluate_intent` → `get_embed`) | Absent | N/A (`EXAMPLE_VECS` singleton paresseux, `intent_text` non caché) | Absent | **ILLISIBLE** |
| **(c) Autres appelants** | `forge_npu_embedder` / `get_npu_embedder` / `embed_via_probe` | Absent | Absent | Absent | **ILLISIBLE** |

---

## 2. Compteur minimal proposé (non posé)

Pour rendre mesurable `IntentRouter._embed` (`app/services/intent_router.py`), ajouter un compteur minimal dans `IntentRouter.__init__` et l'incrémenter dans `_embed` avant chaque `return` :

```python
from collections import Counter

# dans IntentRouter.__init__ :
self._embed_cache_stats = Counter(hit=0, miss=0)

# dans IntentRouter._embed :
# - sur hit dans self._embed_cache : self._embed_cache_stats["hit"] += 1
# - sur miss (avant calcul NPU/Ollama) : self._embed_cache_stats["miss"] += 1
```

- **NR associé** : `embed_cache_stats` (vérifier que `stats()` expose `cache_hit` / `cache_miss` et que `hit + miss` correspond au nombre d'appels à `_embed`).

---

## 3. Instrument de mesure (lecture seule)

- **Script** : `tools/bancs/mesure_frequences_embedding.py`
- **Test NR hermétique** : `tests/nr/test_mesure_frequences_embedding_nr.py`
- **Commande à lancer par l'intégrateur** :
  ```powershell
  python tools/bancs/mesure_frequences_embedding.py --jours 7 --logs-dir logs
  ```

---

## 4. Calcul du temps CPU/iGPU et gain maximal NPU

- **Référence mesurée** (`debat_npu_contradiction_20261121.md` §4, `job_3d6ea14c41c9`) : MiniLM FP32 à formes figées `1×128` ≈ **5,0 ms** sur CPU (`5,11 ms` CPU vs `5,03 ms` session NPU avec 0 opérateur NPU).
- **Formule** :
  $$\text{temps\_cpu\_jour\_ms} = \frac{\text{total\_appels}_{7\text{j}}}{7} \times 5{,}0\text{ ms}$$
- **Gain maximal théorique d'un NPU** : borné supérieurement par `temps_cpu_jour_ms` (en supposant une latence NPU nulle et 100 % de déport). Tant que les compteurs restent **ILLISIBLE**, le gain réel par jour reste **INCONNU** et doit être tranché par l'exécution du banc sur les journaux de production.
