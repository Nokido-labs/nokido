# Veille BrainChip Akida / MetaTF : ce qui sert Nokido (2026-11-20)

## Contexte et périmètre utile
- **Matériel Nokido** : NPU AMD XDNA1 (Phoenix, `PCI\VEN_1022&DEV_1502`, SDK RyzenAI 1.7.0 / VitisAI EP), **pas** une puce BrainChip Akida (`docs/rapports/npu_xdna1_inventaire_20261120.md`).
- **Moniteur SNN en production** : `app/forge_snn_monitor.py` (`snntorch`, neurones LIF, réfractaire 1 800 s) ; le banc à armes égales (`tools/bancs/banc_snn_monitor_prod_replay.py`) montre qu'il n'apporte aucun avantage sur un seuil statique et n'anticipe jamais un dépassement.
- **Règle de tri** : tout ce qui dépend du silicium Akida, du runtime matériel Akida ou des modèles propriétaires Akida est **SANS OBJET** pour Nokido, sauf principe algorithmique ou logiciel transférable sur CPU / XDNA1.

---

## 1. Quantification QuantizeML (4 et 8 bits) et conversion `cnn2snn`

- **Doc BrainChip** :
  - `MetaTF` regroupe `akida` (runtime + simulateur), `quantizeml` (quantification), `cnn2snn` (conversion) et `akida-models` (`github:Brainchip-Inc/akida_examples/doc/_extra/llms.txt` `[chunk:9128f370f934c7b8]`).
  - `quantizeml.models.quantize()` quantifie des modèles Keras ou ONNX en entiers basse précision (ex. 8/4/4 bits : `activation_bits=4`), puis `cnn2snn.convert()` convertit le modèle quantifié en modèle Akida (`github:Brainchip-Inc/akida_examples/examples/quantization/plot_1_upgrading_to_2.0.py` `[chunk:a26ecf23cb0c7d83]`, `web:doc.brainchipinc.com/api_reference/cnn2snn_apis` `[chunk:doc_1cdc6ec93b9f945a]`).
- **Ce que Nokido pourrait en faire** :
  - Utiliser `quantizeml` comme outil de quantification 8 bits / 4 bits sur des modèles ONNX/Keras en amont, ou s'en inspirer pour le futur banc NPU INT8 sur XDNA1.
- **Ce qui l'empêche** :
  - `cnn2snn.convert()` produit un modèle au format Akida (`.fbz`), incompatible avec VitisAI EP / ONNX Runtime sur AMD XDNA1.
  - Le banc NPU INT8 sur XDNA1 n'est pas commencé et dispose déjà de l'écosystème RyzenAI 1.7.0 (`onnxruntime_vitisai`, `voe-4.0`).
- **Verdict** : **SANS OBJET** (pour `cnn2snn` et le format Akida) ; **À MESURER** uniquement si l'on veut tester `quantizeml` sur un modèle ONNX avant export, bien que les outils natifs RyzenAI soient plus directs.

---

## 2. TENNs et traitement temporel par événements (anticipation des vitaux)

- **Doc BrainChip** :
  - Les *Temporal Event-Based Neural Networks* (TENNs, dont TENNs-PLEIADES) construisent des noyaux temporels par expansion en polynômes orthogonaux pour traiter des séries temporelles et flux événementiels, réduisant le coût mémoire et calcul par rapport aux convolutions explicites (`https://arxiv.org/html/2405.12179v3` `[chunk:wf_8a817e9a_01]`, `[chunk:wf_8a817e9a_03]`).
  - La documentation BrainChip mentionne également l'architecture Akida 2.0 pour le traitement spatio-temporel (`https://brainchip.com/blog/unlock-your-ai-potential-a-deep-dive-into-brainchips-akida-cloud/` `[chunk:wf_b591d739_04]`).
- **Ce que Nokido pourrait en faire** :
  - Remplacer ou compléter les neurones LIF de `app/forge_snn_monitor.py` (qui échouent à anticiper les dépassements sur le banc `banc_snn_monitor_prod_replay.py`) par une approche à noyaux temporels (type TENNs / TCN à polynômes orthogonaux) pour capturer les tendances des vitaux système (RAM, CPU, latence) avant seuil.
- **Ce qui l'empêche** :
  - L'exécution matérielle TENNs cible Akida 2.0 (absent). Sur CPU/XDNA1, il faut implémenter ou adapter l'architecture en PyTorch/ONNX et la valider sur le banc `banc_snn_monitor_prod_replay.py`.
- **Verdict** : **À MESURER** — piste la plus prometteuse pour l'anticipation des vitaux, à tester sur le replay de production sans dépendre du matériel Akida.

---

## 3. Apprentissage en périphérie (edge learning / on-chip learning)

- **Doc BrainChip** :
  - L'apprentissage en périphérie (*edge learning*) permet d'ajouter de nouvelles classes sur un appareil à faible consommation sans connaître toutes les classes à l'avance (`web:doc.brainchipinc.com/examples/edge/plot_1_edge_learning_kws` `[chunk:doc_3d5169f32229eda0]`).
  - Restriction explicite : *« Edge learning is only supported for Akida 1.0 models and devices. »* (`github:Brainchip-Inc/akida_examples/examples/edge/plot_1_edge_learning_kws.py` `[chunk:60c3096d827a0350]`, `plot_0_edge_learning_vision.py` `[chunk:3e13d384477def5b]`).
- **Ce que Nokido pourrait en faire** :
  - Rien directement : Nokido n'a ni puce Akida 1.0 ni besoin de classification *few-shot* sur silicium Akida.
- **Ce qui l'empêche** :
  - Dépendance stricte au matériel et aux modèles Akida 1.0.
- **Verdict** : **SANS OBJET**.

---

## 4. Exécution logicielle sans puce Akida (simulation CPU)

- **Doc BrainChip** :
  - Par défaut, les modèles Akida sont mappés sur un backend logiciel et exécutés sur le CPU hôte (`web:doc.brainchipinc.com/user_guide/akida` `[chunk:doc_22aae7b473ec42fb]`).
  - `akida.devices()` renvoie `[]` sans matériel, ce qui est normal : tous les guides et exemples fonctionnent sur le simulateur logiciel (`web:doc.brainchipinc.com/installation` `[chunk:doc_9a7951da801a947b]`).
  - En revanche, la mesure de puissance électrique est impossible sans silicium (`akida run` échoue avec `No devices detected...`) ; on peut seulement vérifier l'occupation matérielle virtuelle (`web:doc.brainchipinc.com/power_number` `[chunk:doc_db9d38f54360c703]`).
- **Ce que Nokido pourrait en faire** :
  - Permettrait de prototyper ou valider fonctionnellement un graphe Akida/TENNs sur CPU avant toute cible matérielle, mais **ne permet pas** de mesurer la latence réelle ni la consommation sur XDNA1.
- **Ce qui l'empêche** :
  - Le simulateur CPU émule l'architecture Akida, pas XDNA1 : aucun gain de performance ni d'énergie mesurable pour la machine hôte.
- **Verdict** : **SANS OBJET** pour la production Nokido (utile uniquement comme bac à sable de maquettage si l'on évalue un modèle TENNs).

---

## 5. Licence et conditions d'usage de MetaTF

- **Doc BrainChip** :
  - **Non sourcé** dans le corpus RAG interrogé : les recherches sur `MetaTF license`, `EULA`, `Apache`, `MIT` dans `veille_npu` n'ont retourné aucun texte de licence BrainChip/MetaTF.
- **Ce que Nokido pourrait en faire** :
  - Vérifier manuellement les conditions de licence sur PyPI / dépôt officiel avant toute intégration de `metatf`, `quantizeml` ou `akida` dans les dépendances de Nokido.
- **Ce qui l'empêche** :
  - Absence de source RAG vérifiée sur les termes commerciaux ou open-source de MetaTF.
- **Verdict** : **À MESURER** (vérification juridique/licence requise avant toute installation de paquet).

---

> **Décision owner 20/11 ~19 h (après vérification de l'EULA, faits apportés par l'owner).** EULA MetaTF : usage personnel et interne uniquement ; aucun service pour des tiers ; un seul support matériel ; benchmarks et tests NON publiables sans autorisation écrite préalable ; modifications et œuvres dérivées revendiquées par BrainChip. PyPI : `akida` 2.19.3 propriétaire ; `quantizeml` 1.2.5, `cnn2snn` 2.19.3, `akida-models` 1.14.2 Apache 2.0, mais le méta-paquet `metatf` installe les quatre. **Installation de `metatf` / `akida` SUSPENDUE** (même en environnement isolé) jusqu'à une réponse écrite de BrainChip (sales@brainchipinc.com) sur : simulateur CPU en usage personnel, benchmarks privés et publiables, usage dans un projet open source, droits sur les adaptations. La comparaison TENNs / LIF / seuil se prépare SANS MetaTF, sur `tools/forge_tenns_multicanal_bench.py`.

## 6. Principes réutilisables sans Akida (parcimonie, calcul sur changement)

- **Doc BrainChip** :
  - Régularisation pour réduire les activations inutiles (parcimonie / *sparsity*) dans les modèles spatio-temporels (`github:Brainchip-Inc/akida_examples/examples/spatiotemporal/plot_1_eye_tracking_cvpr.py` `[chunk:dd923feb90c8ae2a]`).
  - Principe général du traitement événementiel (*static-suppression*) : ne traiter l'information que lorsqu'il y a un changement nouveau, au lieu d'échantillonner uniformément tous les canaux (`jeshraghian_snntorch/docs/tutorials/tutorial_1.rst` `[chunk:a4d3628ad583f0e6]`).
- **Ce que Nokido pourrait en faire** :
  - Appliquer le **calcul sur changement** (delta-encoding / seuillage de variation) en amont de `forge_snn_monitor.py` ou des sondes vitaux pour éviter d'évaluer des métriques stables à chaque cycle.
- **Ce qui l'empêche** :
  - Rien sur le plan matériel : c'est un principe logiciel pur, testable immédiatement sur CPU.
- **Verdict** : **UTILE** — applicable dès maintenant dans le monitoring des vitaux sans aucune dépendance BrainChip.

---

## Synthèse décisionnelle

| Axe | Verdict | Action recommandée pour Nokido |
|---|---|---|
| 1. QuantizeML & `cnn2snn` | **SANS OBJET** (conversion Akida) | Rester sur les outils RyzenAI 1.7.0 pour le banc NPU INT8 XDNA1. |
| 2. TENNs (temporel / événements) | **À MESURER** | Tester une architecture à noyaux temporels (PyTorch/ONNX) sur `banc_snn_monitor_prod_replay.py`. |
| 3. Edge learning | **SANS OBJET** | Aucune action (limité à Akida 1.0). |
| 4. Simulation CPU sans Akida | **SANS OBJET** | Ne reflète ni les perfs ni l'énergie de XDNA1. |
| 5. Licence MetaTF | **À MESURER** | **Non sourcé** dans le RAG ; vérifier avant tout `pip install`. |
| 6. Parcimonie & calcul sur changement | **UTILE** | Filtrer les métriques vitaux sur delta/changement avant inférence. |
