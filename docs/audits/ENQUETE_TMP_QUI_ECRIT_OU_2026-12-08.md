# Enquête « C:/tmp s'entasse » : qui écrit où (2026-12-08)

Lecture seule : rien n'a été supprimé, déplacé ni nettoyé. Aucun code de production modifié.

## 0. Mesure et dénominateur

| Source | Mo | Fichiers | Limite |
|---|---|---|---|
| Owner, `job_ea10c8684603` (07/12) | 13 694 | 360 081 | — |
| Cette enquête (08/12), `os.scandir`, compte `LaForgeSbxOffline` | 13 558 | 350 035 | 902 entrées illisibles (dont 241 dans `drafts`, 42 dans `p0s`) ; aucun dossier tronqué |

Les deux mesures ne sont pas rapprochées : comptes et dates diffèrent. Mo = 10^6 octets.
Racine en vrac : **5 481 fichiers, 705 Mo**, dont 3 730 `.py` (10 Mo), 3 `.tar` (234 Mo), 126 `.log` (133 Mo), 13 `.db` (84 Mo). 400 dossiers de premier niveau.

## 1. Ce que couvrent les trois organes

| Organe | Couvre | Ne couvre pas |
|---|---|---|
| `tools/forge_audit_copies_hors_depot.py::scanner_references`, `::main` | Références du code à `C:/tmp` (exécution, données, commentaire) ; inventaire des **exécutables** présents sous `C:/tmp`. Signale seulement. | Les références « données » sont comptées, jamais cartographiées. Aucune taille par dossier, aucun autre type de fichier, aucun compte. |
| `tools/forge_log_retention.py::_purge_laforge_jobs` | Racine de `C:/tmp/laforge_jobs` (sorties 7 j, scripts et journaux 30 j, dossiers `bt_*`, `fouille_*`, `essai_*`). En mode `applique` (`proxy_deno/core/services.toml:2278`). | Les autres sous-dossiers, dont `ext/` (1 117 Mo) et `out/` (1 007 Mo), comptés « hors décision ». |
| même fichier, `::_purge_runtime_lanes` | Lignes de `C:/tmp/laforge_lanes.db`. | Le fichier lui-même. |
| même fichier, `::_purge_workspace_tmp`, `::_purge_worktrees_de_preuve` | TEMP du bac et racines de preuve inscrites. | Les copies d'arbre posées à la main dans `C:/tmp`. |
| `tools/cleanup_stale_jobs_20260708.py::main` | Groupes de fichiers de `C:/tmp/nokido_jobs`. Script ponctuel. | Tout le reste. Le chemin est hérité (`app/forge_job_runner.py:36`). |

**Constat : en dehors de la racine de `laforge_jobs`, de `nokido_jobs` et de la base des voies, aucun des trois organes ne borne `C:/tmp`.**

Deux angles morts de détection, lus dans le code :
- ~~`config/bancs_amelioration.json:50` lance `{python} C:/tmp/laforge_jobs/invsqrt/juge_invsqrt.py`. `_CONTEXTE_EXEC` ne reconnaît pas `{python}` : la ligne est rangée « citée », pas « LANCE ».~~
  **CORRIGÉ 08/12 (mesure job_2b2295014e1e) : affirmation FAUSSE.** `scanner_references` classe cette ligne `LANCE`
  (`\bPY\b` insensible à la casse matche l'extension `.py`). Effet inverse observé : `bancs_amelioration.json:178`, une
  simple `_note` citant un `.py`, est aussi classée `LANCE` — sur-détection, côté prudent.
- `tests/nr/test_aucun_executable_hors_depot_nr.py::_scanner` ne voit que les littéraux passés directement à un appel. Deux lancements réels passent par une constante et lui échappent, contre l'invariant qu'il garde : `tools/make_tiny_onnx.py:9` (lancé ligne 16) et `app/forge_soif_instruments_prives.py:1684` (lancé ligne 1709). Il ne lit que les `.py` : `services.toml:85` et `bancs_amelioration.json:50` lui sont invisibles.

## 2. Carte « qui écrit où »

Périmètre : lignes de `app/` et `tools/` trouvées par `C:[/\]+tmp` ou `gettempdir`. Retenu : valeur par défaut, `cwd`, ouverture, création ou lancement. Écarté : commentaires, docstrings, messages d'aide, motifs de garde, listes de racines lues, `_attic/`, tests. Le tri est fait à la lecture de la ligne, pas par exécution : une valeur par défaut surchargeable est comptée comme écrivain **potentiel**.

Compte : `Trusted` = LaForgeTrusted déclaré dans le code ; `ILLISIBLE` = aucune preuve lue. Chemins relatifs à `C:/tmp`.

| Écrivain (fichier:ligne) | Cible | Compte | Nature |
|---|---|---|---|
| app/forge_agent_proxy.py:1964 | (racine, workdir agy) | ILLISIBLE | brouillon |
| app/forge_agent_proxy.py:2195 | claude_clean | ILLISIBLE | identité et cache CLI |
| app/forge_agent_proxy.py:2234 | (racine, cwd) | ILLISIBLE | brouillon |
| app/forge_agent_proxy.py:2993 | (racine, cwd) | ILLISIBLE | brouillon |
| app/forge_agent_proxy.py:3046 | codex_*.txt | ILLISIBLE | brouillon |
| app/forge_cli_harness.py:490 | (racine, cwd) | ILLISIBLE | brouillon |
| app/forge_docker_agent.py:678 | nokido_dd_sauvegardes | ILLISIBLE | sauvegarde |
| app/forge_git_egress.py:153 | forge_git_egress.allow | ILLISIBLE | état |
| app/forge_lane_admission.py:53 | laforge_lanes.db | ILLISIBLE | état |
| app/forge_mcp_registry.py:1457 (et 1467, 1489, 1499, 1523, 1532) | recon_breaker.log | ILLISIBLE | journal |
| app/forge_narrator.py:183 | nokido_narrative_self.txt | ILLISIBLE | état |
| app/forge_oauth_mutex.py:34 | laforge_lanes.db | ILLISIBLE | état |
| app/forge_phenomenological_buffer.py:36 | nokido_phenom_stream.json | ILLISIBLE | état |
| app/forge_sandbox_exec.py:1405 | (racine, cwd par défaut) | bac LaForgeSbx* | brouillon |
| app/forge_sandbox_exec.py:1454 | (racine, cwd par défaut) | bac LaForgeSbx* | brouillon |
| app/forge_wasm_cervelet.py:156 | wm_cache | ILLISIBLE | cache |
| tools/audit_rfc_compliance.py:392 | audit_rfc_compliance.log | ILLISIBLE | journal |
| tools/bancs/banc_npu_etape0.py:32 | npu_etape0 | ILLISIBLE | cache |
| tools/cleanup_stale_jobs_20260708.py:15 | nokido_jobs (supprime) | Trusted | purge |
| tools/deploy_hub_bundle.py:39 | hub-compiled.js (source lue) | ILLISIBLE | livrable |
| tools/dist_promotion.py:51-53 | nokido-dist, nokido-dist-essai, nokido-release | ILLISIBLE | copie d'arbre, livrable |
| tools/embed_rebuild_job.bat:9 | embed_rebuild.log, embed_*.txt | ILLISIBLE | journal |
| tools/embed_stop_after.bat:9 | embed_STOPPED.txt | ILLISIBLE | état |
| tools/forge_background_review.py:42 | bg_review | ILLISIBLE | état |
| tools/forge_boot_diagnostic.py:382 | nokido_proc_tracker (repli) | ILLISIBLE | journal |
| tools/forge_ci_reference.py:34 | corrections | ILLISIBLE | journal |
| tools/forge_cli_clean_setup.py:68 | claude_clean | ILLISIBLE | identité et configuration |
| tools/forge_cli_clean_setup.py:70 | gemini_home/.gemini | ILLISIBLE | identité et configuration |
| tools/forge_client_bootstrap.py:23 | harmonize | ILLISIBLE | brouillon |
| tools/forge_db_merge_final.py:16 | embeddings_final.db | ILLISIBLE | copie de base |
| tools/forge_db_recover_gold.py:20-21 | recover_clean.sql, recover_quarantine.sql | ILLISIBLE | sauvegarde |
| tools/forge_debate_job.py:674 | debate_result.json | ILLISIBLE | livrable |
| tools/forge_embed_backfill_jina.py:45-46 | embed_backfill_*.json | ILLISIBLE | cache |
| tools/forge_endpoint_monitor.py:177 | endpoint_monitor.json | ILLISIBLE | livrable |
| tools/forge_epistemic_daemon.py:1504 | epistemic_daemon.log (repli) | ILLISIBLE | journal |
| tools/forge_font_vendor.py:21 | nokido_font_vendor | ILLISIBLE | brouillon |
| tools/forge_gemini_keeper.py:46 | gemini_home | ILLISIBLE | identité et cache CLI |
| tools/forge_gordon.py:46 | gordon_home | ILLISIBLE | configuration |
| tools/forge_hub_reload.py:21 | hub_reload.log | ILLISIBLE | journal |
| tools/forge_kaggle_cfg_from_env.py:29 | kaggle_cfg | ILLISIBLE | secret (à sortir de C:/tmp) |
| tools/forge_kaggle_embed_export.py:21 | kaggle_embed | ILLISIBLE | cache (export) |
| tools/forge_llm_ondemand.py:71 | llm_ondemand.log | owner, à la demande (services.toml:1338) | journal |
| tools/forge_metier_pool.py:227 | metier_personas | ILLISIBLE | livrable en attente |
| tools/forge_npu_static_bench.py:103 | npu_static | Trusted | cache |
| tools/forge_organ_loop_test.py:214 | organ_gap | ILLISIBLE | livrable |
| tools/forge_owner_bridge.py:40 | owner_bridge | ILLISIBLE | état |
| tools/forge_path_portabilize.py:91 | path_portabilize_report.json | ILLISIBLE | livrable |
| tools/forge_provider_auth_audit.py:27 | provider_auth_audit.json | ILLISIBLE | livrable |
| tools/forge_provision_clients.py:38 | mcp_client_configs.txt | ILLISIBLE | livrable |
| tools/forge_pypi_freshvenv.py:44 | nokido_freshvenv | ILLISIBLE | venv |
| tools/forge_pypi_prototype.py:46 | nokido_chantier_pypi | ILLISIBLE | copie d'arbre |
| tools/forge_pypi_prototype_layout.py:45 | nokido_chantier_pypi | ILLISIBLE | copie d'arbre, venv |
| tools/forge_pypi_wheel.py:54 | nokido_build_src | ILLISIBLE | copie d'arbre |
| tools/forge_pyspy_profiler.py:37 | nokido_bin | Trusted | cache (binaire) |
| tools/forge_qdrant_parity.py:73 | rag_parity_verdict_native.json | ILLISIBLE | livrable |
| tools/forge_qdrant_server.py:23 | qdrant_server.log | ILLISIBLE | journal |
| tools/forge_recon_breaker.py:28 | nokido_recon_buckets | ILLISIBLE | état |
| tools/forge_reindex_deport.py:47 | reindex_deport.log | ILLISIBLE | journal |
| tools/forge_release_assets.py:565 | laforge-release/v* | ILLISIBLE | livrable |
| tools/forge_release_chaine.py:31-33 | nokido-dist, nokido-release, nokido-wiki-build | ILLISIBLE | copie d'arbre, livrable |
| tools/forge_ssh_ops.py:28 | nokido_ssh | ILLISIBLE | secret (à sortir de C:/tmp) |
| tools/forge_strategy_swarm.py:105 | strategy_plan.json | ILLISIBLE | livrable |
| tools/forge_swe_smoke_launch.py:15-17 | swebench, swe_smoke.log | Trusted | brouillon, journal |
| tools/forge_swe_smoke_restart.py:18-20 | swebench, swe_smoke.log | ILLISIBLE | brouillon, journal |
| tools/forge_swebench_bg.py:66-73 | swebench_work, swebench_runner.log | ILLISIBLE | brouillon, journal |
| tools/forge_swebench_detach.py:21 | swebench_bg.log | ILLISIBLE | journal |
| tools/forge_tinygrad_poc.py:32-38 | tinygrad_poc.log, tinygrad_libs, tinygrad_cache | ILLISIBLE | journal, venv, cache |
| tools/forge_tls_caddy.py:150 | nokido_tls_caddy.cmd | ILLISIBLE | lanceur |
| tools/forge_ui_sweep.py:23 | forge_ui_sweep.txt | ILLISIBLE | livrable |
| tools/forge_ui_vitals_cover.py:95 | vitals_panels.py (repli) | bac | livrable |
| tools/forge_vec_coverage.py:29 | vec_coverage.md | ILLISIBLE | livrable |
| tools/forge_veille_backlog_github.py:292 | (scratch) | ILLISIBLE | brouillon |
| tools/forge_veille_clone_ingest.py:42 | (scratch de clone) | Trusted | cache |
| tools/forge_wake_llama_native.py:42 | llama_native_8091.log | ILLISIBLE | journal |
| tools/nomad/bios_wol_probe.py:54 | bios_setup_nvram.bin | ILLISIBLE | sauvegarde |
| tools/nomad/wol_props_reapply.ps1:56 | wol_props_reapply.log | ILLISIBLE | journal |
| tools/veille_juicedata_docker.py:16-18 | veille_juicedata_repos, dockercfg_clean | ILLISIBLE | cache, configuration |

**75 écrivains cartographiés**, dans 69 fichiers : les 77 lignes du tableau moins `cleanup_stale_jobs` (supprime) et `deploy_hub_bundle` (lit). Une ligne peut regrouper plusieurs sites d'un même fichier.

À part :
- **`gettempdir`** (cible = TEMP du compte, pas forcément `C:/tmp` ; non compté) : `app/_internal/_purge_pyc.py:26`, `app/forge_code.py:589`, `app/forge_mcp_safe.py:44`, `app/forge_quality_gate.py:166`, `app/forge_sandbox.py:80`, `app/forge_tool_forger.py:422`, `app/legacy/codesandbox.py:159`, `app/web_hub/wired_routes.py:1003`, `tools/ci_local.py:5249`, `tools/forge_deno_check.py:71`, `tools/forge_npu_bench.py:152`, `tools/forge_privileged_bridge.py:198`, `tools/forge_wasm_selftest.py:34`, `tools/forge_worktree.py:64`.
- **Écrivains sans code versionné** : la racine (3 730 `.py`) et `drafts`, `p0s`, `miroirs`, `r4b_*`, `rejeu` n'ont aucun écrivain dans le dépôt. L'hypothèse la plus probable est le travail de sessions d'agents, mais elle n'est pas prouvée : ILLISIBLE.
- `app/forge_job_runner.py` et `tools/nokido_hub.py` **acceptent** des scripts sous `C:/tmp` : c'est la porte d'entrée de ces brouillons.

## 3. Les 20 plus gros sous-dossiers

« Vivant » : une référence lue dans le code ou la configuration. RÉGÉNÉRABLE ne veut pas dire supprimable sans décision.

| # | Dossier | Mo | Âge dernière écriture (j) | Classe | Preuve | Vivant |
|---|---|---|---|---|---|---|
| 1 | laforge_jobs | 2 185 | 7 | mixte : `out` 1 007 SAUVEGARDE ; `ext` 1 117 + reste 61 INCONNU | `out` : 408 entrées, rapports `.md`/`.json`, cité par 3 fichiers de `docs/rapports/`, écrivains ILLISIBLE (scripts de jobs non versionnés) ; `ext` : 2 venv et 2 téléchargements datés | oui : `forge_soif_instruments_prives.py:1684` (`ext/venv_d14_synth`), `bancs_amelioration.json:50` |
| 2 | gemini_home | 1 578 (`.gemini` 1 576) | 44 | mixte : `config` 20 SAUVEGARDE ; reste 1 558 INCONNU | `antigravity-cli` 1 457, `bin` 67, `antigravity*` 29 : contenu non qualifié ; identité posée par `forge_cli_clean_setup.py:70` | oui : `forge_gemini_keeper.py:46` |
| 3 | claude_clean | 813 | 0 | mixte : 812 SAUVEGARDE ; `cache` 1 RÉGÉNÉRABLE | `projects` 786 (historique de sessions, par son nom), `skills` et sa copie 20 ; CLI pointé là par `forge_agent_proxy.py:2195` | oui : même ligne |
| 4 | kaggle_embed | 657 | 18 | INCONNU | export par `forge_kaggle_embed_export.py:21`, mais contient aussi `importes/` et `froid_non_importe_*` | lecteur `forge_kaggle_embed_import.py:30` |
| 5 | drafts | ≥ 628 | 0 | mixte : `nod` + `rsi` 65 SAUVEGARDE ; `archi_lint` 367 + reste 196 INCONNU | `nod` et `rsi` cités comme preuves dans `docs/` ; `archi_lint` : venv semgrep, écrivain ILLISIBLE | oui (citations) |
| 6 | miroirs | 344 | 26 | INCONNU | scripts et `.json` ; écrivain ILLISIBLE | non vu |
| 7 | r4b_sha_v2 | 294 | 8 | INCONNU | arbre sans `.git` ; écrivain ILLISIBLE | non vu |
| 8 | r4b_base_v2 | 294 | 8 | INCONNU | idem | non vu |
| 9 | p0s | ≥ 277 | 7 | SAUVEGARDE | cité par des fiches `docs/veilles/` ; écrivain ILLISIBLE | oui (citations) |
| 10 | veille_mirrors | 241 | 72 | INCONNU (probablement re-clonable) | 10 miroirs nus nommés d'après des dépôts publics ; écrivain ILLISIBLE | non vu |
| 11 | xbox_env | 225 | 169 | INCONNU | ne contient que `AppData/` ; lien avec `_attic/xbox` supposé, non prouvé | non vu |
| 12 | r4b_sha_3477f3c71 | 225 | 8 | INCONNU | arbre sans `.git` | non vu |
| 13 | wt_verif_securite | 194 | 27 | INCONNU | worktree encore enregistré ; travail non commité non vérifié | git |
| 14 | kaggle_embed_tranche1 | 175 | 18 | INCONNU | scripts, état, sorties ; écrivain ILLISIBLE | non vu |
| 15 | nokido_build_src | 175 | 87 | RÉGÉNÉRABLE | source de construction, `forge_pypi_wheel.py:54` | lecteur `forge_pypi_freshvenv.py:168` |
| 16 | nokido-dist-reecriture | 166 | 78 | INCONNU | dépôt git propre ; commits non poussés non vérifiés | non vu |
| 17 | jprime-dist-0202 | 166 | 78 | INCONNU | idem | non vu |
| 18 | laforge-dist | 155 | 154 | INCONNU | idem | non vu |
| 19 | spin | 146 | 92 | INCONNU | binaire tiers avec son archive ; installateur ILLISIBLE | oui : `forge_wasm_cervelet.py:180` |
| 20 | alpha_head_contrat | 142 | 8 | INCONNU | arbre sans `.git` | non vu |

**Total des 20 : 9 080 Mo. RÉGÉNÉRABLE 176 ; SAUVEGARDE 2 181 ; INCONNU 6 723.** Le reste (4 478 Mo, racine comprise) n'est pas classé.

Autres points à connaître avant tout nettoyage :
- `qdrant_bin` (113 Mo) est vivant : `proxy_deno/core/services.toml:85`.
- `rev_lot2_wt`, `nokido_deep_wt`, `wt_essaim_muets` sont des worktrees enregistrés. `lf-beta-sync` a un `.git` dont la métadonnée n'existe plus.
- `claude_clean`, `gemini_home`, `kaggle_cfg`, `nokido_ssh` relèvent de secrets ou d'identités posés dans une zone partagée.

## 4. Proposition (rien n'est codé)

### Règle de placement

| Nature | Destination | Durée |
|---|---|---|
| Livrable | cible réelle dans le dépôt, par `governed_edit` ou `trusted_script` | permanente |
| Brouillon, copie d'arbre, venv d'essai | `sandbox/workspace` (via `chemin_tmp_sandbox()`) ou bac wasm | TTL |
| Cache, binaire | dossier stable déclaré par une variable, hors zone temporaire | tant qu'utilisé |
| Journal | `logs/` ou `sandbox/` | rétention existante |
| Secret, identité | coffre ou profil du compte, jamais une zone partagée | — |

Contrainte : le TTL de `_purge_workspace_tmp` (7 j) supprime des fichiers. Un brouillon cité comme preuve doit être versé dans `docs/` avant.

### Extension minimale : `tools/forge_audit_copies_hors_depot.py`

Dans `scanner_references`, au lieu d'incrémenter `n_donnees`, rendre la liste `{fichier, ligne, sous_dossier}`. La carte du §2 devient alors reproductible. Ajouter `{python}` à `_CONTEXTE_EXEC` (le cas du §1 deviendra « LANCE » et fera sortir l'outil en code 1 : à traiter dans le même lot).

### NR anti-retour

Étendre `tests/nr/test_aucun_executable_hors_depot_nr.py` avec un cliquet :
- socle versionné des couples `(fichier, sous_dossier)` écrivant en dur sous une racine temporaire dans `app/` et `tools/` ;
- le test échoue sur tout couple **nouveau**, et affiche la règle de placement ;
- le socle ne peut que diminuer ; le nombre de fichiers lus est vérifié, comme dans le test existant.

Limite : ce cliquet ne voit pas les brouillons déposés à la main par des sessions d'agents (racine, `drafts`, `r4b_*`). Pour eux, seul un contrôle à l'écriture agirait, par exemple dans `tools/forge_tool_gate.py` ; il n'a pas été étudié ici.

### Décisions owner

1. Sort de `laforge_jobs/ext` et `out`, hors de la rotation actuelle.
2. Vérification de perte (non commité, non poussé) avant tout retrait de worktree ou de dépôt.
3. Déplacement des secrets et identités hors de `C:/tmp`.
