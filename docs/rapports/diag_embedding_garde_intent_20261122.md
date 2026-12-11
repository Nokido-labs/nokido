# Diagnostic : pourquoi `forge_npu_embedder.get_embed` renvoie `None` dans le hub (2026-11-22)

## 1. Reproduction dans l'environnement du hub

Exécution via `nokido-oauth` (`run`, `action="python"`, interpréteur `[PATH_WIN_2]\miniforge3\envs\laforge_py314\python.exe`, `numpy 2.5.2`, `HOME=None`, `USERPROFILE=[PATH_WIN_1]`) :

```python
import os, numpy as np
from pathlib import Path
from app import forge_npu_embedder as fne

print("numpy:", np.__version__, "HOME:", os.environ.get("HOME"), "USERPROFILE:", os.environ.get("USERPROFILE"))
print("_NPU_PYTHON:", fne._NPU_PYTHON, "exists:", Path(fne._NPU_PYTHON).exists())
print("_NPU_PROBE:", fne._NPU_PROBE, "exists:", Path(fne._NPU_PROBE).exists())
print("embed_via_probe:", fne.embed_via_probe(["test"]))
print("get_npu_embedder:", fne.get_npu_embedder())
print("get_embed:", fne.get_embed(["test"]), "backend:", fne.LAST_EMBED_BACKEND)
```

Sortie observée :
- `embed_via_probe(["test"])` → `None` (retour silencieux, aucune exception ni stderr)
- `get_npu_embedder()` → `None` (retour silencieux, aucune exception ni stderr)
- `get_embed(["test"])` → `None` (`LAST_EMBED_BACKEND = "none"`)

## 2. Cause mesurée par étage

### Étage 1 : `embed_via_probe(texts)` ([forge_npu_embedder.py](file:///%USERPROFILE%/Script%20python%20IA/nokido_worktrees/taches/antigravity_119e118c97f1/app/forge_npu_embedder.py#L130-L157))
La fonction retourne `None` immédiatement sur le garde-fou `if not Path(_NPU_PYTHON).exists() or not Path(_NPU_PROBE).exists(): return None` (aucune exception ni stderr, retour silencieux) :
1. **`_NPU_PYTHON` introuvable (`exists: False`)** : défini par `os.path.expanduser(r"~\miniforge3\envs\ryzen-ai-final\python.exe")`. Sous le compte de service/bac à sable du hub, `USERPROFILE` pointe vers `[PATH_WIN_1]` et non vers le profil de l'owner.
2. **`_NPU_PROBE` absent (`exists: False`)** : `sandbox/npu_probe.py` n'existe pas dans le worktree.
3. **`_NPU_MODEL` absent (`exists: False`)** : `app/models/npu/minilm_int8.onnx` n'existe pas dans le worktree.

### Étage 2 : `get_npu_embedder()` ([forge_npu_embedder.py](file:///%USERPROFILE%/Script%20python%20IA/nokido_worktrees/taches/antigravity_119e118c97f1/app/forge_npu_embedder.py#L190-L217))
La fonction retourne `None` silencieusement avant même d'instancier `NPUEmbedder` :
- L'environnement du hub (`laforge_py314`) utilise **`numpy 2.5.2`**.
- Le garde-fou `if int(_np.__version__.split(".")[0]) >= 2: return None  # NumPy 2.x incompatible silencieux` court-circuite l'initialisation.

## 3. Incompatibilité de dimension (`EXAMPLE_VECS` vs MiniLM)

- Dans [forge_intent_risk.py](file:///%USERPROFILE%/Script%20python%20IA/nokido_worktrees/taches/antigravity_119e118c97f1/app/forge_intent_risk.py#L118), le garde sémantique (`EXAMPLE_VECS`) attend des embeddings de **1024 dimensions** (`# Embedding de l'intention (1024 dims via NPU)`).
- `minilm_int8.onnx` (architecture MiniLM) produit des vecteurs de **384 dimensions** (et est de plus non préparé pour XDNA1 : quantification dynamique `DynamicQuantizeLinear`, 0 opérateur NPU d'après `npu_etape0_execution_prouvee_20261122.md`). Même si `embed_via_probe` aboutissait, les vecteurs 384D seraient incompatibles avec un espace 1024D.

## 4. Recommandation

Ne pas modifier les environnements conda. Pour débloquer le garde sémantique :
1. Remplacer `os.path.expanduser(r"~\...")` pour `_NPU_PYTHON` par un chemin explicite (ou variable d'environnement `LAFORGE_NPU_PYTHON`) pointant vers l'env `ryzen-ai-final`.
2. Fournir `sandbox/npu_probe.py` et un modèle ONNX quantifié statiquement (INT8 QDQ) produisant **1024 dimensions** (ex. BGE-M3 / E5-large) au lieu de `minilm_int8.onnx` (384D).
3. Ajouter un repli explicite (fallback) ou un journal d'avertissement lorsque `embed_via_probe` ou `get_npu_embedder` retourne `None`, afin d'éviter les échecs silencieux.

## 5. Critères de validation post-correctif

1. Depuis un `run_job` (compte de service du hub), `forge_npu_embedder.get_embed(["test"])` retourne un vecteur non-nul de dimension **1024** (`len(vec) == 1024`).
2. `LAST_EMBED_BACKEND` n'est plus `"none"` (ex. `"env_npu"` ou `"cpu"`).
3. `/health` du hub rapporte `npu_counters.risk.backend_counts.none == 0` après appel au garde sémantique.
