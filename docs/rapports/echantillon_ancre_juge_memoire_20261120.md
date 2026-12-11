# Échantillon P0-L3 : vérification des verdicts `ANCRE` et `PRESENT` du juge d'ancrage mémoire

- **Date** : 2026-11-20
- **SHA d'alpha** : `3275db8a2` (base réelle du worktree `antigravity_adafff0cafe7` ; le rendu annonçait `7d54fe83d`)
- **Sources lues** :
  - `%NOKIDO_ROOT%/sandbox/workspace/ancrage_memoire.json` (généré le `2026-11-20 22:26`, 1 049 règles, 7 475 fichiers distribués : `ANCRE 79 / PRESENT 49 / PARTIEL 921 / ABSENT 0`)
  - `tools/forge_intent_verifier.py` (`_verdicts` L658–L696, `ancrage_memoire` L765–L786)
  - `docs/rapports/diagnostic_juge_ancrage_memoire_20261120.md` (`etag=8b30704fe0f675af`)
  - Fichiers ancrants sous `C:/tmp/nokido-dist/` : `tools/forge_archaeology.py`, `tools/forge_ci_lock.py`, `app/forge_remediation.py`, `tools/forge_task_executor.py`, `app/forge_resource_manager.py`, `tools/ci_local.py`, `tools/forge_card_summaries.json`, `docs/wiki/20-Modules-Reference.md`

---

## 1. Échantillon de 10 verdicts `ANCRE`

Échantillon déterministe extrait de `sandbox/workspace/ancrage_memoire.json` (tranches de lecture L1–800, L8000–8400, L15000–15400, graine logique `20261120`).

| # | Règle (`source`) | Fichier ancrant cité | Identifiant porteur (`termes_rares`) | Verdict | Preuve (`fichier:ligne` sous `C:/tmp/nokido-dist/`) |
|---|---|---|---|---|---|
| 1 | `memory:agy_delegation_execution_working_2026-07-23` | `tools/forge_task_executor.py` | `worker_code`, `ok_done` | **VRAI** | `tools/forge_task_executor.py:7-11` (exécuteur `tasks.db` qui poll `pending` et marque `completed`) |
| 2 | `memory:arbitrage_adaptatif_selecteur_introspectif_2026-08-19` | `app/forge_resource_manager.py` | `b_hyperemie`, `c_consolidation` | **VRAI** | `app/forge_resource_manager.py:6-8,36-39` (`request_resources()`, `attribuer_pression`, `decider_demande_deleguee`) |
| 3 | `memory:archeologie_fonctionnelle_et_ecosysteme_2026-08-15` | `tools/forge_archaeology.py` | `forge_archaeology` | **VRAI** | `tools/forge_archaeology.py:3,12-16` (`tools/forge_archaeology.py — archeologie fonctionnelle`, `DELETED`, `MOVED`, `REPLACED`) |
| 4 | `memory:audit_analyses_externes_zai_chatgpt_2026-08-18` | `tools/ci_local.py`, `tools/forge_card_summaries.json` | *(aucun identifiant technique fort ; mots génériques)* | **FAUX** | `tools/ci_local.py:1-6` est le miroir local des GitHub Actions, sans lien avec l'audit des analyses externes Z.ai/ChatGPT |
| 5 | `memory:autoregulation_ram_orphan_reaper_evict_2026-07-25` | `app/forge_resource_manager.py` | `orphan`, `reaper` | **INCERTAIN** | `app/forge_resource_manager.py:6-8,24` porte l'éviction/allocation dynamique, mais pas `orphan_reaper` directement en tête de fichier |
| 6 | `memory:biomimetic_debt_remediation_2026-06-09` | `app/forge_remediation.py`, `app/forge_autonomous_loops.py` | `forge_remediation`, `pat_remediation` | **VRAI** | `app/forge_remediation.py:4-7` (`ORGANE de remédiation autonomique`, `8 DETTES PHYSIQUES`, `pat_remediation`) |
| 7 | `memory:gotcha_gros_commit_gates_6s_par_fichier_2026-10-19` | `docs/wiki/20-Modules-Reference.md`, `.fr.md` | `forge_governed_commit` | **FAUX** | `docs/wiki/20-Modules-Reference.md:18-23` est un catalogue généré des docstrings de modules, pas l'implémentation ni la règle des gates de commit |
| 8 | `memory:gotcha_integrer_sauvegarde_executeur_2026-10-19` | `docs/wiki/20-Modules-Reference.md`, `tools/forge_card_summaries.json` | `forge_merge_gate` | **FAUX** | `docs/wiki/20-Modules-Reference.md:18-23` et `tools/forge_card_summaries.json:1-15` sont des index/catalogues, pas le code de `forge_merge_gate` |
| 9 | `memory:gotcha_lock_runtime_perime_et_doublons_dist_info_2026-10-13` | `tools/forge_ci_lock.py` | `laforge_py314`, `nokido_py314` | **VRAI** | `tools/forge_ci_lock.py:9-11` (`laforge_py314 PERMANENT — partage avec le hub vivant`) |
| 10 | `memory:token_leak_recon_breaker_2026-06-20` | `docs/wiki/20-Modules-Reference.md`, `tools/forge_card_summaries.json` | `forge_recon_breaker` | **FAUX** | `docs/wiki/20-Modules-Reference.md:18-23` et `tools/forge_card_summaries.json:1-15` ne font que lister le module ; la règle elle-même n'y est pas appliquée |

---

## 2. Échantillon de 5 verdicts `PRESENT` : l'ancrage manqué est-il un vrai manque ?

1. **`memory:active_inference_routing_2026-06-13`** (`app/forge_orchestration_gate.py`, `docs/roadmap_ameliorations_veille.md`) : **Vrai manque d'identifiant** — la fiche décrit une piste de routage par inférence active (Friston) sans identifiant technique spécifique porté dans `forge_orchestration_gate.py` ; le classement `PRESENT` (plutôt qu'`ANCRE`) est justifié.
2. **`memory:anti_embolie_sentinel_2026-06-13`** (`app/forge_organ_agents.py`, `tools/forge_organ_pulse.py`) : **Faux manque (quasi-ancré)** — les deux fichiers cités portent bien la sentinelle et le pouls des organes, mais les `termes_rares` retenus (`sentinelle`, `embolie`, `blocages`, `wedge`) ne contiennent pas d'identifiant `_RE_IDENT` (ex. nom de fonction snake_case).
3. **`memory:audit_docs_vs_code_2026-08-21`** (`tools/forge_card_summaries.json`) : **Vrai manque** — `forge_card_summaries.json` est un index généré, pas un code exécutable ; ne pas le promouvoir `ANCRE` est sain.
4. **`memory:biblio_autopoiesis_homogenesis_2026-05-24`** (`MANIFESTO.md`) : **Vrai manque** — fiche bibliographique conceptuelle présente dans `MANIFESTO.md`, sans identifiant technique de code.
5. **`memory:feedback_delegation_preflight_omniroute_2026-11-03`** (`tools/forge_card_summaries.json`, `tools/forge_task_executor.py`) : **Faux manque partiel** — `tools/forge_task_executor.py` est bien le fichier cible, et `_reaffecter` figure dans `termes_rares`, mais `ident_ancre` a échoué parce que `_reaffecter` n'était pas dans l'index de ce fichier ou a été filtré.

---

## 3. Pourquoi `ABSENT = 0` ? (analyse par le code)

Dans `tools/forge_intent_verifier.py:683-684` :

```python
        v = ("ANCRE" if ident_ancre else "PRESENT" if ancrage
             else "PARTIEL" if rares else "ABSENT")
```

Une règle n'est classée `ABSENT` que si la liste `rares` est **vide** (`not rares`). Or, à `tools/forge_intent_verifier.py:665-672` :

- `termes` extrait jusqu'à 25 jetons distincts (hors `_BANNIS`) puis les élargit via `_elargis(...)` ;
- chaque terme `t` est ajouté à `rares` dès qu'il apparaît dans **au moins 1 et au plus `df_max` fichiers** (`df_max = max(8, int(7475 * 0.02)) = 149` fichiers).

Comme les fiches mémoire contiennent presque toutes au moins un mot français/anglais ou un radical suffisamment spécifique pour apparaître dans `1..149` fichiers sur 7 475, `rares` n'est jamais vide et `PARTIEL` absorbe 100 % des règles non ancrées (`921/1049`).

**Est-ce un défaut ?** Oui, mineur : `ABSENT` devient un état mort (0/1 049), car un seul mot rare isolé dans un fichier quelconque suffit à classer la règle `PARTIEL` au lieu d'`ABSENT`.

---

## 4. Taux de faux `ANCRE` estimé sur l'échantillon

Sur les **10** verdicts `ANCRE` vérifiés :
- **5 VRAI** (`#1, #2, #3, #6, #9`)
- **4 FAUX** (`#4, #7, #8, #10` — dont 3 dus à des catalogues générés `20-Modules-Reference.md` / `forge_card_summaries.json`)
- **1 INCERTAIN** (`#5`)

Estimation du taux de faux positifs `ANCRE` :
- **40 %** (4/10) en ne comptant que les `FAUX` avérés, à **50 %** (5/10) si l'incertain est faux.
- **Incertitude** : sur un tirage de $n = 10$ parmi $N = 79$, l'erreur standard est d'environ $\pm 15\,\%$ (intervalle de confiance à 95 % large, ~17 % à ~69 %). Le principal levier d'amélioration reste l'exclusion des catalogues générés (`docs/wiki/20-Modules-Reference*.md`, `tools/forge_card_summaries.json`) de `non_preuve`.
