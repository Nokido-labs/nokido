# Évaluation détecteur d'interface (UI) sur NPU XDNA1 — 21/11/2026

## 0. Vérification de licence (BLOQUANT)

- **Candidat évalué** : `microsoft/OmniParser-v2.0` (Hugging Face).
- **`icon_detect` (`model.pt`, YOLOv8)** : licence **AGPL-3.0** → **REFUSÉ** (incompatible).
- **`icon_detect_v3` (`icon_detect_v3/model.pt`, YOLOv9-E)** : licence **MIT** → licence compatible.
- **Format ONNX** : le dépôt officiel `microsoft/OmniParser-v2.0` ne publie que des poids PyTorch (`model.pt`). Les conversions ONNX communautaires recensées (`onnx-community/OmniParser-v2.0_icon_detect`) portent sur `icon_detect` (**AGPL-3.0**), et non sur `icon_detect_v3` (MIT).
- **Règle d'environnement** : l'export `.pt` → `.onnx` nécessite `ultralytics`, dont l'installation est **interdite**.
- **Verdict étape 0** : **BLOQUÉ (décision owner)** — aucun téléchargement ni export effectué. Aucun poids n'est déposé dans l'arbre.

## 1. Banc livré (prêt à exécuter dès qu'un ONNX MIT/Apache/BSD est fourni)

- Script : `tools/bancs/banc_detecteur_ui.py`
- Tests NR hermétiques : `tests/nr/test_banc_detecteur_ui_nr.py`
- Mesures couvertes :
  - **Vérité terrain locale** : captures et boîtes DOM (`a, button, input, select, textarea, [role=button], [onclick], [tabindex]`) restreintes à `localhost` / `127.0.0.1` / `::1` (`est_url_locale`).
  - **Qualité** : précision, rappel, F1, vrais positifs, faux positifs, manqués, IoU moyen à `IoU >= 0.5`.
  - **Accélération XDNA1** : stats Vitis (`analyser_journal_vitis`) + verdict à deux observateurs (`evaluer_verdict`), latences p50/p95 CPU FP32 vs NPU, CPU consommé par inférence, coût pré/post-traitement compté à part.
  - **Dégradation XINT8** : écart de précision, rappel, F1 et IoU moyen entre FP32 et XINT8 (`comparer_fp32_xint8`).
  - **Limite fonctionnelle** : des régions candidates (boîtes englobantes) ne prouvent pas la compréhension du sens d'un bouton ni de l'intention de l'interface.

## 2. Commande pour l'intégrateur (une fois le modèle ONNX déposé hors arbre)

```powershell
python -m tools.bancs.banc_detecteur_ui --model C:/tmp/laforge_jobs/out/ui_det/model.onnx --captures-dir captures/
```
