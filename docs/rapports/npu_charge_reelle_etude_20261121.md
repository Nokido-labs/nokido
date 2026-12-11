# Étude NPU XDNA1 : recherche d'une charge réelle dans Nokido (2026-11-21)

> [!IMPORTANT]
> **Verdict exécutif** : **aucun candidat réel de production ne justifie actuellement le NPU XDNA1 (Phoenix / Ryzen 7 8700G)** sans fabriquer artificiellement un nouveau classifieur CNN INT8. Les trois pistes examinées utilisent soit des embeddings texte Transformer (BGE-M3 1024D / MiniLM 384D) incompatibles avec la cible CNN INT8 XDNA1, soit des signaux tabulaires/scalaires légers sans modèle CNN existant.

---

## A. Cartographie des charges réelles

| Piste | Source exacte | Forme d'entrée & lot réel | Cache existant | Chemin actuel CPU/iGPU | Fréquence réelle | Criticité & coût d'erreur |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Immunité (`forge_intent_risk`)** | `app/forge_intent_risk.py:72-154` (`evaluate_intent`) | Texte concaténé (`name + description`), `batch=1` (`get_embed([intent_text])`), attendu **1024 D** (BGE-M3) | `EXAMPLE_VECS` sous `_EXAMPLE_VECS_LOCK` (exemples calculés une fois) | `forge_npu_embedder.get_embed` -> `embed_via_probe` puis singleton CPU/DML (`app/forge_npu_embedder.py:160-170`) | `INCONNU` (non mesuré en exécution dans cette étude) | **Haute** (porte Human-in-the-Loop avant dispatch MCP ; faux négatif = action destructrice non bloquée) |
| **Routage sémantique (`IntentRouter`)** | `app/services/intent_router.py:93-138` (`_embed`) | Texte requête (`text[:1200]`), `batch=1` (`embed_batch([text])`), attendu **BGE-M3** | Cache LRU 500 entrées (`self._embed_cache`) | `get_npu_embedder()` puis repli Ollama HTTP (`self._ollama_url`) | `INCONNU` (non mesuré en exécution dans cette étude) | **Moyenne** (bypass LLM si intention connue ; erreur = mauvais routage ou perte d'espace vectoriel si changement de modèle) |
| **Traitement des vitaux** | `app/forge_vitals_channels.py` / `app/forge_resource_manager.py` | 13 signaux cognitifs / historique JSONL scalaire | Sans objet | Calcul Python/CPU léger | `INCONNU` | **Haute** (décision physiologique/régulation ; aucune dégradation tolérée) |

---

## B. Compatibilité matérielle XDNA1 (Ryzen 7 8700G — Phoenix)

- **Matériel & SDK** : Ryzen 7 8700G (Phoenix, XDNA1), cible `X1`, firmware `phoenix/4x4.xclbin`, environnement `ryzen-ai-final` (SDK 1.7.1, capacité prouvée sur le quicktest CNN : 398 opérateurs NPU / 2 CPU, `Actually running on NPU 1`, p50 2,50 ms NPU vs 9,81 ms CPU).
- **Périmètre pris en charge** : modèles **CNN INT8** à formes d'entrée fixes/maîtrisées.
- **Exclusions confirmées** :
  - **MiniLM (384 D)** et **BGE-M3 (1024 D)** / reranker BGE : architectures Transformer NLP, non retenues sur XDNA1 (et espaces vectoriels non substituables entre 384 D et 1024 D).
  - **LLM OGA / NLP BF16** : hors périmètre XDNA1.
  - **Fabrication d'un classifieur CNN** pour occuper le NPU : explicitement exclue.

---

## C. Banc à armes égales & D. Preuve et qualité

Le banc comparatif est implémenté dans `tools/bancs/banc_npu_candidats.py` :
- Réutilise `analyser_journal_vitis`, `evaluer_verdict`, `resoudre_interpreteur` et `decoder_tolerant` de `tools/bancs/banc_npu_execution_reelle.py` (aucun second parseur).
- Compare **NPU (`VitisAIExecutionProvider`, cible `X1`)**, **Radeon 780M (`DmlExecutionProvider`)** et **CPU (`CPUExecutionProvider`, contrôle négatif)**.
- Sépare explicitement la **compilation à froid** (`compilation_ms`) de l'inférence à chaud (`p50_ms`, `p95_ms`, `debit_items_s`), sur lots réels incluant `batch=1`.
- Mesure la **qualité** (`evaluer_qualite_sorties` : cosinus moyen, accord top-1, écart max par rapport à la référence CPU FP32).
- Tests NR hermétiques : `tests/nr/test_banc_npu_candidats_nr.py`.

### Commande d'exécution matérielle (à lancer par l'intégrateur)

```powershell
python tools/bancs/banc_npu_candidats.py --modele <chemin_modele_cnn_int8.onnx> --batches 1,4,16 --n 50
```

---

## Classement final & inconnues restantes

1. **Aucun candidat retenu** (intérêt × faisabilité = 0 sur l'existant : les 2 charges sémantiques sont des Transformers 1024D/384D incompatibles XDNA1, et les vitaux n'ont pas de modèle CNN).
2. **Inconnues restantes** : fréquences d'appels en production et taux de hit cache réels (`INCONNU` sans lecture des journaux/compteurs en environnement d'exécution), consommation électrique (`conso_w = INCONNU` sans sonde matérielle dédiée).

## Corrections de l'intégrateur (21/11)

1. NR `test_construire_rapport_separe_compilation_et_batch1` : le journal Vitis était SYNTHÉTIQUE
   (« [Vitis AI EP] Operators: » / « CPU 2 ») et ne ressemblait pas à ce qu'émet ORT ; remplacé par les lignes
   VERBATIM de job_955c38bb16d8 (horodatage, « No. of Operators », « VITIS_EP_CPU »). Le banc était juste.
2. Sonde candidate : session ouverte SANS `SessionOptions` → verbosité par défaut, aucune ligne `stat.cpp`,
   donc `REPLI_CPU` garanti sur le matériel quel que soit le placement ; et `xclbin` vide sans
   `XLNX_VART_FIRMWARE`. Correctif : `log_severity_level = 1` pour le NPU, firmware `phoenix/4x4.xclbin` du SDK
   installé par défaut (comme `banc_npu_execution_reelle`). NR `test_sonde_npu_emet_les_stats_vitis_*` : rouge
   1/18 avant, vert 18/18 après.
3. La conclusion « aucun candidat retenu » tient : elle ne dépend pas des fréquences d'appel restées INCONNUES,
   puisque les deux charges sémantiques sont des Transformers hors périmètre XDNA1 (CNN INT8).
