# Débat collégial NPU XDNA1 — Position Antigravity (2026-11-21)

## 1. Inventaire des charges CNN / vision / audio dans le code

| Fichier:ligne | Fonction / Symbole | Modèle actuel | Fréquence plausible | Nature réelle |
|---|---|---|---|---|
| `tools/forge_vision_som.py:37-58` | `detect(png_path)` | Aucun (scaffold `NotImplementedError` / `RuntimeError`, prévoit `florence` ou `omniparser`) | INCONNU (fallback si arbre a11y/DOM vide) | Scaffold vision non câblé |
| `app/forge_perception_vlm.py:143-206` | `analyze_image(...)` | VLM Ollama (`http://localhost:11434/api/generate`) | INCONNU (à la demande) | VLM distant local (Ollama), pas un CNN autonome |
| `tools/forge_video_observe.py:79-88` | `transcribe(video, model_size)` | `faster_whisper.WhisperModel(..., device="cpu", compute_type="int8")`, `vad_filter=True` | INCONNU (observation vidéo ponctuelle) | Transformer ASR (Whisper) + VAD interne |
| `app/forge_npu_embedder.py` / `app/forge_intent_risk.py` | `IntentRouter` / embeddings | `MiniLM-L12-H384-uncased` | INCONNU (non mesuré en prod) | Transformer (déjà testé QDQ XINT8) |

Aucun CNN lourd (ResNet, MobileNet, YOLO, PaddleOCR, EasyOCR) n'est câblé ni exécuté dans `app/` ou `tools/`.

## 2. Position par rôle candidat

| Rôle candidat | Verdict | Mesure qui tranche & critère d'abandon (sans installation) |
|---|---|---|
| **Embeddings texte / Transformers** (`forge_npu_embedder`, `forge_intent_risk`, `IntentRouter`) | **REJETÉ** | Déjà tranché par `job_5e888addf9c9` (`109,0 ms` NPU vs `16,9 ms` FP32 CPU, 74 sous-graphes, cosinus `0,666`). Critère d'abandon atteint. |
| **Vision Set-of-Mark** (`tools/forge_vision_som.py:37-58`, futur détecteur UI CNN/YOLO) | **CONDITIONNEL** | Uniquement si un détecteur CNN pur est câblé et appelé en boucle. Commande : `python tools/bancs/banc_npu_candidats.py --modele <modele_vision.onnx> --batches 1 --n 50`. Abandon si `operateurs_npu == 0`, `sous_graphes_npu > 5`, ou `p50_npu >= p50_cpu`. |
| **VLM Ollama & ASR vidéo** (`app/forge_perception_vlm.py`, `tools/forge_video_observe.py`) | **REJETÉ** | Architectures Transformer/VLM incompatibles avec le gain XDNA1 observé, et appels ponctuels. |

## 3. Ce que le panel a pu manquer ou mal lire

- **Absence de charge CNN active dans le dépôt** : sans accès au code, le panel ne pouvait pas constater que `tools/forge_vision_som.py` est un scaffold non câblé (`NotImplementedError`), que `app/forge_perception_vlm.py` délègue à Ollama et que `tools/forge_video_observe.py` tourne déjà sur `faster_whisper` CPU `int8`.
- **Conclusion sur l'hypothèse owner** : l'hypothèse « il doit forcément y avoir un rôle possible pour le NPU » est **non vérifiée sur le code actuel**. Le NPU XDNA1 reste sans rôle rentable tant qu'une charge CNN lourde et fréquente (ex. détection UI en boucle) n'est pas réellement intégrée.
