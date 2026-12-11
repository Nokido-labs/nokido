# NPU XDNA1 : inventaire (étape 1, lecture seule) — 2026-11-20

Tâche : `job_66b87e33_1795185363_oauth_nkc_nb_cvt_task_assign` (reprise)

## Résumé

- Matériel (périphérique PCI `VEN_1022&DEV_1502`, pilote `amdxdna`, services Windows) : **ILLISIBLE**. Les sondes PowerShell (`Get-PnpDevice`, `Get-CimInstance Win32_PnPEntity`, `pnputil`, `Get-Service`) ont été refusées par le shell (« script block » puis « requires approval »). Aucune contournement n'a été tenté.
- Logiciel (SDK RyzenAI 1.7.0, DLL, configs, modèles, code applicatif) : **lu sur disque**, sources ci-dessous.
- Aucun pilote installé, aucun service touché, aucune écriture hors de ce rapport.

## Limites

- La consigne d'origine n'a pas pu être lue : `task action=status` renvoie `status: failed`, sans champ `description`. Ce rapport s'appuie sur la consigne résolue transmise à l'assignation.
- Les commandes Linux du plan (`ls -R`, `systemctl list-units`) ne s'appliquent pas à cet hôte (Windows 11).
- Une recherche sur l'env conda `ryzen-ai-final` (`~/miniforge3/envs`) a expiré (timeout 20 s) : son existence est **ILLISIBLE**, non « absente ».

## Cible déclarée dans le code

Source : `app/forge_npu.py` (lignes 14-22, 55-56), `app/brain_worker.py` (lignes 85-98).

- Machine : Ryzen 7 8700G (Phoenix). NPU XDNA gen1 (~16 TOPS) → VitisAI EP ; iGPU Radeon 780M → DirectML EP ; CPU → fallback.
- PCI déclaré : `VEN_1022&DEV_1502` (`forge_npu.py`:56). **Non vérifié sur la machine** (sonde refusée).

## Inventaire logiciel

| élément | statut | source |
|---|---|---|
| SDK RyzenAI `C:\Program Files\RyzenAI\1.7.0\` | OK (présent) | Glob `*` sur le dossier |
| `voe-4.0-win_amd64\vaip_config.json` | OK (présent) | Glob |
| `onnxruntime\bin\onnxruntime_vitisai_ep.dll`, `onnxruntime_providers_vitisai.dll`, `onnxruntime.dll`, `DirectML.dll` | OK (présents) | Glob |
| `voe-4.0-win_amd64\xclbins\phoenix\*.xclbin` (1x4, 4x4) | OK (présents) | Glob |
| `xrt\xrt_coreutil.dll` | OK (présent) | Glob |
| `LLM\include\ort_genai.h`, `deployment\onnxruntime-genai.dll` | OK (présents) | Glob |
| `amd_ipu.dll` dans `C:\Windows\System32` | absent de System32 | Glob (la DLL peut vivre ailleurs : non recherchée) |
| `~\Models\phi3-mini-npu-ryzenai` (modèle NPU, `forge_npu_env.py`:123) | absent | Glob |
| `~\Models\phi3-mini-directml\...` (modèle DirectML) | OK (présent) | Glob |
| `~\Models\gemma4\gemma-4-E4B-it-Q4_K_M.gguf` | OK (présent, non lu) | Glob |
| Conda env `ryzen-ai-final` | ILLISIBLE (timeout) | Glob |
| Pilote `amdxdna` (`System32\drivers`, motif `*xdna*`) | non trouvé par le motif | Glob ; non confirmé par le Gestionnaire |
| Périphérique NPU (Gestionnaire de périphériques) | ILLISIBLE (sonde refusée) | PowerShell refusé |
| Services Windows liés au NPU/AMD | ILLISIBLE (sonde refusée) | PowerShell refusé |

## Code applicatif lié au NPU (existence confirmée, contenu partiellement lu)

Source : `Grep` sur `app/` (motif `XDNA|amdxdna|NPU|VitisAI|onnxruntime`) et lecture directe.

- `app/forge_npu.py` : `NPUManager`, cascade NPU (VitisAI) > DirectML > CPU ; cherche `vaip_config.json` dans plusieurs chemins (lu).
- `app/forge_npu_env.py` : gestion de l'env conda `ryzen-ai-final` (Python 3.12, wheels `onnxruntime_vitisai-1.23.2`, `onnxruntime_genai_directml_ryzenai-0.11.2`, `voe-1.7.0`) ; lu entièrement. Il s'appuie sur `C:\Program Files\RyzenAI\1.7.0\env.yaml` (existence non vérifiée).
- `app/brain_worker.py` : importe `forge_npu` si présent, sinon CPU ; embedder BGE-M3 via NPU/DirectML (lignes 85-216).
- `app/forge_ghost_router.py` : essai VitisAI XDNA via l'env dédié, puis DirectML (lignes 272-306).
- `app/forge_dispatchers.py` : `LAFORGE_NPU_PYTHON` pour le cervelet NPU (lignes 57-66).
- Autres fichiers présents (non lus, listés par `Glob **/*npu*`) : `app/forge_npu_direct.py`, `app/forge_npu_embedder.py`, `app/forge_phi3_npu.py`, `tools/forge_npu_bench.py`, `tools/forge_npu_repair_env.py`, `tools/forge_npu_static_bench.py`, `tools/spawn_brain_worker_npu.py`, `tools/test_npu_direct.py`, `config/personas/metier_sp_cialiste_optimisation_mat_rielle_acc_l_ration_igpu_npu.yaml`, tests `tests/nr/test_appui_*npu*_nr.py` et `tests/nr/test_vitals_gpu_npu_nr.py`.
- Faux positifs écartés : `design_handoff_nokido/components/forms/*` (« TextInput » contient `NPU` par sous-chaîne).

## Sonde matérielle du 20/11 ~18 h (job_da9d08874003, `C:/tmp/laforge_jobs/sonde_npu_materiel_20261120.py`, lecture seule via le hub)

- Périphérique : `NPU Compute Accelerator Device`, `PCI\VEN_1022&DEV_1502&SUBSYS_15021022&REV_00`, classe `ComputeAccelerator`, statut **OK** (`Get-PnpDevice -PresentOnly`). Le PCI déclaré dans `forge_npu.py`:56 est donc CONFIRMÉ.
- Pilote : AMD `32.0.20102.3930`, daté du 05/07/2026, `oem180.inf` (`Win32_PnPSignedDriver`).
- Services Windows : **ILLISIBLE** (`Get-Service` refusé au compte du bac à sable : « requiert des privilèges supplémentaires »).
- `C:\Program Files\RyzenAI\1.7.0\env.yaml` : présent. `~\miniforge3\envs\ryzen-ai-final\python.exe` : absent à ce chemin exact (l'env peut vivre ailleurs). `amd_ipu.dll` : absent de `C:\Windows\System32\AMD\` et de `RyzenAI\1.7.0\onnxruntime\bin\`.

## Ce qui reste à faire pour lever les ILLISIBLE

1. Relancer la sonde matérielle en lecture seule (PnP, pilote `amdxdna`, services) depuis un shell autorisé, ou via `nokido introspect`.
2. Vérifier l'existence de l'env conda `ryzen-ai-final` par une recherche ciblée (chemin exact, sans Glob récursif).
3. Vérifier `C:\Program Files\RyzenAI\1.7.0\env.yaml` et la localisation de `amd_ipu.dll`.
4. Lire le contenu des fichiers `forge_npu_direct.py`, `forge_npu_embedder.py` et `forge_phi3_npu.py` pour confirmer leurs dépendances.
