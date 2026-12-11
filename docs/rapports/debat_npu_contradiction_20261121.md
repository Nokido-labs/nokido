# Débat NPU XDNA1 — Rapport du CONTRADICTEUR (2026-11-21)

> [!CAUTION]
> **Posture** : Ce document attaque les thèses T1–T3 et les mesures de l'étude `docs/rapports/npu_charge_reelle_etude_20261121.md` à partir des preuves observables (code, tests NR, journaux `sandbox/jobs/`). Aucune commande shell n'a été exécutée ; les commandes décisives proposées ci-dessous sont prêtes à l'emploi sans installation.

---

## 1. Thèse T1 : « Aucune charge actuelle de Nokido ne justifie le NPU XDNA1 »

- **Verdict** : **INCONNU (non tranché sur les faits ; conclusion prématurée)**
- **Ce qui est établi contre T1 (failles de l'étude `npu_charge_reelle_etude_20261121.md`)** :
  1. **Fréquences et taux de hit cache non mesurés** : dans le tableau A (`npu_charge_reelle_etude_20261121.md:12-14`), les trois pistes (`forge_intent_risk`, `IntentRouter`, vitaux) ont toutes `Fréquence réelle = INCONNU`. Affirmer qu'aucune charge ne justifie le NPU sans connaître le débit réel ni le taux de défaut de cache (`_embed_cache` LRU 500) est une pétition de principe.
  2. **La sonde MiniLM mesure un modèle mal préparé, pas la capacité de XDNA1 sur Transformers** :
     - Dans `job_5b88dc81dab5`, `app/models/npu/minilm_int8.onnx` échoue sur Vitis AI EP (`0` opérateur NPU, `3 VITIS_EP_CPU`, `0` sous-graphe, p50 `9,24 ms` vs `7,60 ms` CPU).
     - Or ce modèle a des **entrées `int64` dynamiques (`batch`, `seq_len`)** et une quantification dynamique, alors que le compilateur Vitis AI EP pour XDNA1 exige des formes statiques (et une quantification statique QDQ/INT8). Le rejet (`3 VITIS_EP_CPU`) prouve seulement que *cet artefact ONNX précis* n'est pas compilable tel quel pour XDNA1, pas que MiniLM est architecturalement impossible sur Phoenix.
     - De plus, l'argument de la doc SDK 1.7.1 muette sur Phoenix × Transformers (`job_f9c8c8044c82`) est une **absence de preuve**, pas une preuve d'impossibilité.
  3. **Charges non couvertes par l'étude** :
     - **TENNs / vitaux temporels (`tools/forge_tenns_multicanal_bench.py`)** : l'étude (`npu_charge_reelle_etude_20261121.md:14`) réduit les vitaux à un « Calcul Python/CPU léger » sans citer `forge_tenns_multicanal_bench.py`. Toutefois, le benchmark Python pur déjà exécuté (seuil statique vs LIF vs polynomial TENNs-like) a donné un verdict négatif pour les modèles temporels sur ce signal (`8,87` faux pos./j pour le seuil contre `18,85` LIF et `14,63` polynomial), donc cette piste ne justifie pas non plus le NPU aujourd'hui.
     - **Vision / Audio / autres `.onnx` ou `.pt` hors `V:`** : l'inventaire `job_f9c8c8044c82` ne recense que 3 fichiers `.onnx` (`bge_m3` 1,1 Go, `quicktest`, `minilm_int8`), mais n'a pas prouvé l'absence de modèles `.pt` ou de pipelines audio/vision (ex. transcription/ASR) ailleurs dans le dépôt.

- **Mesure décisive pour trancher T1 (sans installation)** :
  1. Mesurer la fréquence réelle et le taux de hit cache sur les journaux de production (`IntentRouter` / `forge_intent_risk`), et exporter `minilm_int8.onnx` à **forme statique** (`batch=1, seq_len=128`) pour tester si Vitis AI EP compile au moins un sous-graphe sur `X1` :
  ```powershell
  python tools/bancs/banc_npu_candidats.py --modele app/models/npu/minilm_int8.onnx --batches 1 --n 50
  ```
  *(Si un artefact statique QDQ est fourni à la place de l'actuel `minilm_int8.onnx` dynamique, le banc tranchera entre rejet matériel XDNA1 et simple défaut de préparation du modèle.)*

---

## 2. Thèse T2 : « Deux bancs NPU testaient un journal Vitis FABRIQUÉ, d'où des verts à tort »

- **Verdict** : **RÉFUTÉ (sur le banc lui-même) / ÉTABLI uniquement sur un test NR unitaire**
- **Preuves** :
  1. **Le banc `tools/bancs/banc_npu_execution_reelle.py` et `tools/bancs/banc_npu_candidats.py` ne fabriquent pas de journal** : `analyser_journal_vitis` (`tools/bancs/banc_npu_execution_reelle.py:69-87`) et `evaluer_verdict` (`tools/bancs/banc_npu_execution_reelle.py:90-106`) exigent `operateurs_npu > 0` **et** `sous_graphes_npu > 0` (`Actually running on NPU`). Sur le matériel réel (`job_1f8dd127acf2`), le banc a bien mesuré `398/2/1` et `2,50 ms` vs `9,81 ms`.
  2. **Ce qui était fabriqué (synthétique)** : uniquement la chaîne de test dans `tests/nr/test_banc_npu_candidats_nr.py:59-84` (`test_construire_rapport_separe_compilation_et_batch1`), qui utilisait initialement un faux log (`Operators:` / `CPU 2`) ne reflétant pas le format réel `stat.cpp` d'ORT. Cela a été corrigé en remplaçant la fixture par les lignes **verbatim** de `job_955c38bb16d8` (L22-27).
  3. **Faille résiduelle** : un test NR unitaire avec fixture (même verbatim) ne prouve jamais l'exécution matérielle ; il ne teste que le parseur.

---

## 3. Thèse T3 : « Sans `log_severity_level=1`, Vitis AI EP n'émet pas ses stats : le banc conclut `REPLI_CPU` à tort »

- **Verdict** : **ÉTABLI**
- **Preuves** :
  1. **Observation matérielle directe (`job_5b88dc81dab5`)** : sur le quicktest SDK exécuté **sans** `SessionOptions` (`log_severity_level` par défaut), les compteurs extraits sont `0/0/0` alors que la latence p50 est de `2,73 ms` (identique au NPU `2,81 ms` avec `SessionOptions`, où les stats remontent bien à `398/2/1`).
  2. **Mécanisme dans le code** : `evaluer_verdict` (`tools/bancs/banc_npu_execution_reelle.py:90-106`) classe en `REPLI_CPU` dès que `operateurs_npu == 0` ou `sous_graphes_npu == 0`. Sans `log_severity_level = 1` (et sans `phoenix/4x4.xclbin`), `_sonde_candidat` (`tools/bancs/banc_npu_candidats.py:195-197`) produisait donc mécaniquement un faux négatif `REPLI_CPU` même quand le NPU exécutait le graphe.
  3. **Correctif vérifié par NR** : `test_sonde_npu_emet_les_stats_vitis_et_charge_le_firmware_phoenix` (`tests/nr/test_banc_npu_candidats_nr.py:48-56`) vérifie désormais la présence de `log_severity_level = 1`, `sess_options=so` et `phoenix/4x4.xclbin` dans `_sonde_candidat()`.
  4. **Faille de mesure restante** : se fier uniquement aux logs `stat.cpp` reste fragile si la verbosité ORT change selon les versions ; la latence différentielle (`2,73 ms` vs `9,81 ms` CPU) aurait dû alerter sur un faux `REPLI_CPU`.

---

## 4. Clôture par mesure (intégrateur, 21/11)

| Thèse | Verdict final | Preuve |
|---|---|---|
| T1 « aucune charge ne justifie le NPU » | **Reformulée.** ÉTABLI : aucun modèle EXISTANT ne s'exécute sur XDNA1. INCONNU : qu'une charge le justifie (MiniLM QDQ statique non essayé, fréquences d'appel non mesurées). | job_3d6ea14c41c9 : `minilm_int8.onnx` = quantification DYNAMIQUE (24 `DynamicQuantizeLinear`, 36 `MatMulInteger`) ; formes figées 1×128 → 0 opérateur NPU, partitionneur « arch: IPU_PHX not support … », p50 5,03 ms (session NPU) ≈ 5,11 ms CPU. |
| T2 « journal fabriqué » | **ÉTABLI, précisé** : ce sont les FIXTURES des NR qui étaient synthétiques, pas les bancs ; pour NEURO-4 le banc réel rendait un faux verdict que le NR masquait. | job_1160bed941cd (faux REPLI_CPU) puis job_1f8dd127acf2 (NPU_REEL après correctif). |
| T3 « sans verbosité, pas de stats » | **ÉTABLI.** Remarque du contradicteur appliquée : le verdict croise désormais stats ET latence (désaccord → `INCERTAIN`). | job_5b88dc81dab5 ; `RATIO_LATENCE_NPU_PROBANT` dans `tools/bancs/banc_npu_execution_reelle.py`. |

Affirmations du contradicteur non prouvées au moment de l'écrire, tranchées depuis : « quantification dynamique » (vraie, job_3d6ea14c41c9) ;
la commande proposée (`banc_npu_candidats.py --modele minilm_int8.onnx`) ne convient pas à un modèle à deux entrées int64.
Défaut supplémentaire trouvé pendant le débat : le banc candidats ne se lançait pas en CLI (corrigé `0ccfbeea5`).
Angle mort : l'inventaire .onnx a vu `%USERPROFILE%/.cache` « absent » depuis le compte du job — ILLISIBLE possible (ACL), pas NON.

## 5. Essai MiniLM QDQ statique (GO owner 21/11) — l'INCONNU matériel est levé

`microsoft/MiniLM-L12-H384-uncased` (modèle de `app/forge_npu_embedder.py`), export FP32 formes figées 1×128 (torch 2.4 de
`ryzen-ai-final`), quantification **quark 0.11 XINT8** (80 phrases génériques de calibration), mesure sur 48 phrases
tenues à part (job_5e888addf9c9 ; scripts `C:/tmp/laforge_jobs/npu_qdq/`, artefacts `C:/tmp/laforge_jobs/out/npu_qdq/`).

| Variante | p50 | p95 | Fidélité au FP32 (cosinus moyen / min) |
|---|---:|---:|---|
| FP32 CPU | 16,9 ms | 22,6 ms | référence |
| QDQ XINT8 CPU | 38,1 ms | 48,6 ms | 0,648 / 0,594 |
| QDQ XINT8 NPU | 109,0 ms | 115,0 ms | 0,666 / 0,606 |

Placement NPU : 1 282 opérateurs NPU / 227 CPU, **74 sous-graphes** (compilation 72 s).

**Conclusion mesurée.** XDNA1 EXÉCUTE un Transformer (la matrice AMD « PHX = CNN » ne vaut pas impossibilité) ; mais
fragmenté en 74 sous-graphes, il est **6,4× plus lent que le FP32 CPU**, et la quantification XINT8 détruit la
fidélité des embeddings (cosinus 0,67, exigence ≥ 0,99). Le gain par appel est NÉGATIF : aucune fréquence d'appel ne
rend ce chemin rentable. **T1 final : aucune charge d'embedding actuelle ne justifie le NPU — ÉTABLI par mesure.**
Limite : une seule configuration quark (XINT8 par défaut) ; d'autres schémas (par canal, calibration plus riche,
partition guidée) restent non essayés, mais l'écart de latence (×6,4) et de fidélité est massif.
