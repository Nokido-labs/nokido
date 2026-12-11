# Audit de couverture de la provenance (18/11/2026)

> **Périmètre** : Audit en lecture seule des 4 chemins de commit/intégration hors correction `a488f9fd5`.  
> **Critère owner** : Tout chemin réellement utilisé a une identité attribuable, ou une absence d'identité explicitement signalée ; aucun `UNKNOWN` transformé en identité supposée.

## Tableau de synthèse

| Chemin | Identité disponible au point de commit | Origine | Variables d'env transmises | Hook déclenché | Note git observée (`refs/notes/laforge-agent`) | Statut |
|---|---|---|---|---|---|---|
| 1. `run_job` (hub) | `GIT:user` (repli `git user.name`, **INCONNU** côté agent) | Inconnue (absence de `LAFORGE_AGENT` ; jeton de job `NOKIDO_JOB_ID` seul) | `NOKIDO_JOB_ID` (via `jeton_factory`), **aucune** `LAFORGE_AGENT` / `LAFORGE_AGENT_CHANNEL` | `post-commit` | `GIT:user\|UNKNOWN` (OBSERVE sur `4935c436572bd938b377dd2de7eaed6d481e961c`) | **PARTIEL / PERTE** |
| 2. `forge_merge_gate` (`reconcilier`) | `GIT:user` (repli `git user.name`) | Inconnue (environnement du processus appelant, non renseigné par `reconcilier`/`_achever`) | Aucune variable `LAFORGE_*` posée par `reconcilier` ou `_achever` | `post-commit` | `GIT:user\|UNKNOWN` (OBSERVE sur `7f3c772cb`, `b1db1c5b2`, `d78063a15`) | **PARTIEL / PERTE** |
| 3. `cherry-pick` | Identité de la session intégratrice (`OAUTH_NKC_NB_...`) | Authentifiée (jeton OAuth hub via `HUB_SHELL`) | `LAFORGE_AGENT`, `LAFORGE_AGENT_CHANNEL=HUB_SHELL` | `post-commit` | `OAUTH_NKC_NB_CVTQRBW29X1NETSQLR_-O\|HUB_SHELL` (OBSERVE sur `27df4bed1`) | **PASS (intégrateur seul)** |
| 4. Voie Codex (`_committer_pour_codex`) | `codex` (via `_committer_pour_agent(..., "codex")`) | Déclarative (`_env_git("codex")`) | `LAFORGE_AGENT`, `LAFORGE_AGENT_CHANNEL=EXECUTOR` (DEDUIT du code) | `post-commit` (non vérifié en exécution) | *NON TESTE* (quota Codex épuisé le 18/11) | **NON TESTE** |

---

## Détail par chemin

### 1. `run_job` du hub (`app/forge_mcp_registry.py`)
- **OBSERVE** : Dans `app/forge_mcp_registry.py` (L4849–4897), le verbe `run_job` appelle `launch_job(...)` en passant `jeton_factory=_emettre_pour_job`, mais **ne transmet pas** `LAFORGE_AGENT` ni `LAFORGE_AGENT_CHANNEL`.
- **Comparaison** : À la différence de `spawn_as_sandbox` (L4656, utilisé pour `shell`) qui pose explicitement `_prov = {"LAFORGE_AGENT": _ag, "LAFORGE_AGENT_CHANNEL": "HUB_SHELL"}`, `launch_job` ne reçoit aucune identité d'agent appelant.
- **Preuve** : Commit `4935c436572bd938b377dd2de7eaed6d481e961c` (`fix(executor): un livrable cite en absolu reste un livrable`), note observée : `GIT:user|UNKNOWN`.
- **Premier point de perte** : `app/forge_mcp_registry.py` L4889 (`launch_job(...)` appelé sans `LAFORGE_AGENT` ni `LAFORGE_AGENT_CHANNEL`).

### 2. `forge_merge_gate` chemin `reconcilier` (`tools/forge_merge_gate.py`)
- **OBSERVE** : `reconcilier` (L267–313) extrait les fichiers nommés par `git checkout <sha> -- <files>` puis appelle `_achever` (L316–340), qui exécute `git commit -q -m <message> -- <files>` sans modifier l'environnement.
- **Identité** : Aucune variable `LAFORGE_AGENT` / `LAFORGE_AGENT_CHANNEL` n'est posée par `reconcilier` ou `_achever`. Le hook `post-commit` (`forge_git_gate.py`) retombe sur `git user.name` (`GIT:user`) et `UNKNOWN`.
- **Preuves** :
  - `7f3c772cb36bc3ba5a7b3c4cd2b3322717c4c9f4` (`integre(OPENCODE_DEFAUT3): ...`) -> note `GIT:user|UNKNOWN`
  - `b1db1c5b23a1e346d25a5162a3b9e6d07c42eaf2` (`integre(OPENCODE_GPTOSS): ...`) -> note `GIT:user|UNKNOWN`
  - `d78063a159dab50b65b068b10b5514c53ac1cfc9` (`integre(OPENCODE_GPTOSS): ...`) -> note `GIT:user|UNKNOWN`
- **Premier point de perte** : `_achever` (`tools/forge_merge_gate.py` L332), qui lance `git commit` sans propager d'identité d'intégrateur ni de canal (`RECONCILE`).

### 3. `cherry-pick`
- **OBSERVE** : Un `git cherry-pick` (sans `--no-commit`) déclenche `post-commit`.
- **Preuve** : Commit `27df4bed1` (`fix(docker): profil MCP propre au compte du hub, cible d'ecriture = --name`), note observée : `OAUTH_NKC_NB_CVTQRBW29X1NETSQLR_-O|HUB_SHELL`.
- **Distinction** : La note enregistre l'identité de l'intégrateur (la session hub qui exécute le `cherry-pick`), et non l'auteur du commit d'origine.

### 4. Voie Codex (`tools/forge_task_executor.py`)
- **NON TESTE** : Quota Codex épuisé le 18/11 ; aucun commit réel Codex post-`a488f9fd5` n'a pu être observé.
- **DEDUIT du code** : `_committer_pour_codex` (L5347–5348) délègue directement à `_committer_pour_agent(wt, task_id, detail, "codex", exclus=exclus)` (L5647–5741), qui passe `env=_env_git(agent)` à `git commit` (identique au chemin AGY prouvé sur `36d60e893` -> `AGY|EXECUTOR`).

---

## Proposition minimale de correction (texte seulement)

1. **`run_job` (`app/forge_mcp_registry.py`)** : Propager `LAFORGE_AGENT` (identité authentifiée de l'appelant) et `LAFORGE_AGENT_CHANNEL="HUB_JOB"` dans l'environnement passé à `launch_job`, sur le modèle de `spawn_as_sandbox`.
2. **`reconcilier` (`tools/forge_merge_gate.py`)** : Dans `_achever`, passer un environnement explicite à `git commit` avec `LAFORGE_AGENT_CHANNEL="RECONCILE"` (et l'identité de l'intégrateur si disponible, sans écraser une `LAFORGE_AGENT` déjà posée).

## Verdict

**PARTIEL** — Les chemins `cherry-pick` (via `HUB_SHELL`) et `executor` (prouvé sur AGY, garanti par le code pour Codex) attribuent une identité, mais `run_job` et `forge_merge_gate.reconcilier` perdent l'identité et retombent sur `GIT:user|UNKNOWN`.
