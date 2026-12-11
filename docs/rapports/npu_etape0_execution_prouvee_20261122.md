# NPU étape 0 : exécution prouvée sur XDNA1 (2026-11-22)

**Verdict : `NPU_PROUVE` sur le modèle quicktest du SDK. Pour le reranker servi par Nokido : non exécutable sur le NPU en l'état.** Ce reranker n'existe qu'en GGUF (llama.cpp) et il n'y a aucun ONNX sur disque. Le produire demande un téléchargement, que l'owner doit décider (§4).

Banc : `tools/bancs/banc_npu_etape0.py` (NR `tests/nr/test_banc_npu_etape0_nr.py` : 4 tests, rouges puis verts). Le parseur et le verdict viennent de `banc_npu_execution_reelle` ; ce banc n'en crée pas d'autre.
Mesure : **job_1999c3c0998b** (run_job, rc 0, n = 1 000 par backend). Elle est recoupée par un `trusted_script` de `banc_npu_execution_reelle.py --n 1000` lancé le même jour : 398/2/1, NPU p50 2,53 ms contre CPU 7,27 ms, `NPU_REEL`.

## 1. Cause de `operateurs_npu: 0` (mesurée, déjà corrigée)

| Banc | Cause | Preuve |
|---|---|---|
| quicktest, job_1160bed941cd | **Erreur de parseur, pas repli matériel.** La ligne ORT réelle commence par un horodatage (`2026-11-21 01:02:00.63 [I:onnxruntime:, stat.cpp:204 …]  NPU 398`) et la regex du compteur était ancrée en début de ligne. | Corrigé par `609658d23`. job_1f8dd127acf2 donne 398 opérateurs NPU, puis `NPU_REEL`. |
| quicktest sans verbosité, job_5b88dc81dab5 | Sans `log_severity_level = 1`, VitisAI EP n'émet pas ses statistiques : on lit 0/0/0 alors que la latence est de 2,73 ms. | Corrigé par `9f4ffedde` : le verdict croise désormais statistiques et latence ; un désaccord donne `INCERTAIN`. |
| `app/models/npu/minilm_int8.onnx`, job_3d6ea14c41c9 | **Modèle non préparé pour XDNA1** : quantification dynamique (24 `DynamicQuantizeLinear`, 36 `MatMulInteger`). Même avec les formes figées 1×128 : 0 opérateur NPU, et le partitionneur répond « arch: IPU_PHX not support … ». | `docs/rapports/debat_npu_contradiction_20261121.md` §4. |

Deux causes envisagées au départ ont donc été écartées par la mesure : l'environnement et le cache. `ryzen-ai-final` exécute bien sur le NPU.

## 2. Artefact de partition (job_1999c3c0998b)

Modèle : `C:\Program Files\RyzenAI\1.7.1\quicktest\test_model.onnx`. IR 7, 386 nœuds, **dont 260 QuantizeLinear/DequantizeLinear (INT8 QDQ statique)**. Entrée `input [batch_size, 3, 32, 32]`, envoyée en batch = 1.
Session : `VitisAIExecutionProvider`, `target X1`, `xclbin phoenix/4x4.xclbin`, `log_severity_level = 1`.

| Indicateur (statistiques VitisAI EP, journal ORT `stat.cpp`) | Valeur |
|---|---|
| Opérateurs sur le NPU | **398** |
| Opérateurs sur VITIS_EP_CPU | 2 |
| « Actually running on NPU » (sous-graphes) | **1** |
| Compilation à froid de la session NPU | 12,5 s (signature d'une compilation AIE ; un repli CPU coûte ~0 s) |

Ces trois signaux concordent : statistiques de placement, coût de compilation et latence (§3).
Limite de l'artefact : `vitisai_ep_report.json` est **ABSENT** du `cache_dir` demandé (`C:\tmp\npu_etape0`, 0 fichier). Les options `cache_dir`/`cache_key` n'ont probablement pas été prises en compte sous ces noms par l'EP 1.23.2, et le rapport a dû être écrit dans le cache par défaut, que je n'ai pas localisé. C'est une hypothèse, non vérifiée. La preuve de placement repose donc sur le journal ORT de l'EP, pas sur ce fichier.

## 3. Chiffres : mêmes entrées, NPU contre CPU

64 entrées fixes (graine 20261122) pour l'écart des sorties ; 1 000 inférences par backend pour la latence.

| Backend | p50 | p95 |
|---|---:|---:|
| NPU (VitisAI) | **2,45 ms** | 2,62 ms |
| CPU (CPUExecutionProvider) | 9,58 ms | 12,21 ms |

Accélération p50 : ×3,9. C'est cohérent avec job_1f8dd127acf2 (2,50 contre 9,81 ms).

| Écart des sorties, NPU contre CPU | Valeur |
|---|---|
| Cosinus moyen / minimum | 0,99847 / 0,99420 |
| Accord top-1 | 98,4 % (63 sur 64) |
| Écart absolu maximal | 0,875 |

Réserve : la référence CPU exécute **le même graphe QDQ** (quantification simulée en FP32). Il ne s'agit pas d'un original FP32 non quantifié, que le SDK ne fournit pas. L'écart mesure donc la fidélité du NPU à l'arithmétique INT8 de référence ; il ne mesure pas la perte due à la quantification elle-même.

## 4. Le reranker que Nokido sert

- Service : `NokidoLlamaReranker` (`proxy_deno/core/services.toml`, capacité `reranking`, rallumé par `rerank.wanted`). Moteur llama.cpp, `-ngl 99` (GPU).
- Poids : `data/llm_models/bge-reranker-v2-m3-Q8_0.gguf`, 635,7 Mo, format **GGUF** (octets magiques). VitisAI EP ne lit que l'ONNX : **ce poids ne peut pas aller sur le NPU tel quel.**
- ONNX du reranker : aucun dans `data/llm_models`, `app/models` ni `C:\tmp\laforge_jobs\out` (recherche bornée à 3 niveaux). Le cache HF de l'owner (`~\.cache\huggingface\hub`) est **ILLISIBLE** depuis le compte du job. Cela ne prouve pas qu'il soit absent.

**Ce qu'il faudrait faire (décision owner, non fait ici)**

Il faut télécharger les poids HF FP32 (~2,3 Go, réseau sortant), les exporter en ONNX à formes figées (1×256 ou 1×512), puis les quantifier en INT8 QDQ avec quark. Commande, dans l'env existant, sans installation si `transformers` y est présent (non vérifié) :

```
%USERPROFILE%\miniforge3\envs\ryzen-ai-final\python.exe -c "from huggingface_hub import snapshot_download; print(snapshot_download('BAAI/bge-reranker-v2-m3', allow_patterns=['*.json','*.safetensors','sentencepiece.bpe.model']))"
```

Si `transformers` ou `huggingface_hub` manque, il faut une installation dans un env conda : interdit ici, à décider par l'owner.

Pronostic, à titre d'**hypothèse** et non de mesure : le reranker est un XLM-R large (24 couches, 1 024 de largeur), environ 50 fois plus lourd que MiniLM-L12. Or MiniLM QDQ XINT8 a été mesuré à 74 sous-graphes, ×6,4 plus lent que le CPU FP32, avec un cosinus de 0,67 (debat §5). Le gain attendu sur XDNA1 est donc négatif, et le reranker GGUF sur iGPU reste le chemin servi.

## 5. Verdicts

| Cible | Verdict |
|---|---|
| Exécution d'un modèle sur XDNA1 (quicktest INT8 QDQ, batch 1) | **NPU_PROUVE** : 398 opérateurs NPU, 1 sous-graphe, ×3,9, cosinus 0,998 |
| Reranker servi (`bge-reranker-v2-m3`) | **BLOQUE** (artefact) : GGUF seulement ; l'ONNX demande un téléchargement, et peut-être une installation, à décider par l'owner |

Aucune installation, aucune modification d'env conda ni du chemin de production, aucun accès à RAGEngine ni à `%NOKIDO_DATA%\embeddings.db`.
