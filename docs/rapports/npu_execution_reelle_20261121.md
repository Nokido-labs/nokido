# Banc NPU XDNA1 : execution reelle (reprise NEURO-4 FINAL), 2026-11-21

## Corrections par rapport a la livraison AGY (b62278a89 / 1a4a465bc)

1. Interpreteur : `--python`, sinon `LAFORGE_PYTHON`, sinon la racine miniforge de `sys.executable` (`.../miniforge3/envs/<env>/python.exe` -> `.../miniforge3/envs/ryzen-ai-final/python.exe`). Jamais `Path.home()` (profil du compte bac a sable).
2. Modele : celui du quicktest du SDK 1.7.1 (`quicktest/test_model.onnx`), supporte par le NPU. `IR_VERSION_MAX = 11` documente la limite de l'onnxruntime 1.23.2.
3. Trace d'erreur : on garde la FIN (`queue_trace`), donc l'exception.
4. Verdict : `NPU_REEL` seulement si « Actually running on NPU N » (N >= 1) ET operateurs NPU > 0. `get_providers()` ne prouve rien. Sinon `REPLI_CPU` avec latences p50/p95.

## Correction du parseur (faux REPLI_CPU de la livraison precedente)

Mesure de l'integrateur (job_ab8ff9528bae, `--python` explicite) : verdict `REPLI_CPU` FAUX alors que la latence modele du quicktest est NPU p50 2,70 ms contre CPU 9,42 ms (x3,5), `sous_graphes_npu: 1`, mais `operateurs_npu: 0`.

Cause : la regex `^\s*NPU\s+(\d+)\s*$` ignorait le prefixe ORT (`[I:onnxruntime:, stat.cpp:204 stat.cpp]`). De plus les blocs « Operators » et « Subgraphs » portent chacun une ligne `NPU n`.
Correctif : prefixe optionnel + espaces variables, et distinction des blocs par le dernier en-tete (`No. of Operators` / `No. of Subgraphs`). Sur les lignes reelles : operateurs NPU 398, operateurs CPU (VITIS_EP_CPU) 2, sous-graphes NPU 1 -> `NPU_REEL`. Journal sans « Actually running » -> `REPLI_CPU`. Stdout et stderr sont concatenes avant analyse.

## Preuve de reference

job_955c38bb16d8 : quicktest officiel dans `ryzen-ai-final` : `No. of Operators : NPU 398 / VITIS_EP_CPU 2`, `Actually running on NPU 1`.
job_ab8ff9528bae : latence NPU p50 2,70 ms vs CPU 9,42 ms (x3,5).

## Verification

- NR : 9 tests (6 lignes reelles -> 398/2/1 NPU_REEL, stdout+stderr, sans « Actually running » -> REPLI_CPU, fournisseurs seuls, ILLISIBLE, fin de trace, resolution `LAFORGE_PYTHON`, repli `sys.executable` simule sous `miniforge3/envs/laforge_py314`, IR/decodage), rouges avant le code.
- Le banc n'a PAS ete execute sur le materiel ici (l'executeur n'autorise que pytest) ; la mesure x3,5 vient de l'integrateur.

## Correction de l'integrateur (21/11, apres le banc reel)

Banc reel de cette livraison (job_1160bed941cd, sans `--python` ni `LAFORGE_PYTHON`) : interpreteur
`ryzen-ai-final` bien resolu, latence NPU p50 2,54 ms contre CPU 9,30 ms, MAIS verdict `REPLI_CPU`
(`operateurs_npu: 0`). Le NR etait vert a tort : ses lignes « reelles » avaient perdu l'HORODATAGE.

Cause : la ligne ORT reelle commence par un horodatage AVANT le crochet
(`2026-11-21 01:02:00.6318846 [I:onnxruntime:, stat.cpp:204 stat.cpp]    NPU   398`) ; la regex du
compteur etait ancree en debut de ligne (`.match`). Correctif : compteur cherche en fin de ligne
(`.search`). NR : lignes VERBATIM de job_955c38bb16d8 (horodatage, CRLF, indentation) ; rouge 1/11
avant, vert 11/11 apres.

Mesure apres correctif (job_1f8dd127acf2, n = 3 000) : `NPU_REEL`, operateurs NPU 398 / CPU 2,
1 sous-graphe ; NPU p50 2,50 ms / p95 2,78 ms contre CPU p50 9,81 ms / p95 15,46 ms (x3,9).

Portee : la CAPACITE est prouvee sur le modele du quicktest. Aucun organe de Nokido n'envoie encore de
charge au NPU ; l'etude d'une charge reelle qui le justifie est un chantier separe (GO owner 21/11,
etude seulement, aucune bascule de production).
