# Audit : provenance des délégués (`GIT:user|UNKNOWN`)

**Date** : 2026-11-18  
**Objet** : Identifier le point exact de perte d'identité lors d'un commit généré par l'exécuteur de tâches pour un agent délégué, et vérifier le statut de la tâche corrective `job_4afd8406_1794739045...`.  
**Périmètre** : Lecture seule (aucune modification de code, aucun commit, aucune écriture en base ou dans les notes git).

---

## 1. Statut de la tâche corrective `job_4afd8406_1794739045...`

- **ID exact** (`OBSERVE`, `sandbox/tasks.db` en mode `ro`) : `job_4afd8406_1794739045_oauth_nkc_nb_cvt_handoff_next`
- **Statut** (`OBSERVE`) : `failed` (créée le `2026-11-15T11:37:25.051101`, mise à jour le `2026-11-15T11:57:14`, agent cible `ANTIGRAVITY`).
- **Résultat consigné** (`OBSERVE`) :
  `{"intent": "NEED_HUMAN_APPROVAL", "status_code": "RESERVEE_NON_REAFFECTABLE", "detail": "workdir agy deja tenu: tenu par AGY_M2M — holder VIVANT (pid 14912 vivant, create_time concordant)"}`
- **Branche / Commit dans `alpha`** (`OBSERVE`, `git log --all --grep=4afd8406` et `--grep=provenance`) : aucun commit ni branche associés.
- **Verdict sur la tâche corrective** : **DORMANTE / ÉCHOUÉE** (non exécutée, non intégrée dans `alpha`).

---

## 2. Chaîne complète et point exact de perte d'identité

1. **Agent délégué -> Tâche** (`OBSERVE`) : la tâche est attribuée à un agent (ex. `ANTIGRAVITY`, `codex`) dans `tasks.db`.
2. **Exécuteur -> Création du commit** (`OBSERVE`, `tools/forge_task_executor.py`) :
   - `_preserver_livraison` (`L5376-L5403`) appelle `_committer_pour_agent(wt, task_id, detail, agent, exclus=...)` (`L5634-L5728`), tout comme `_committer_pour_codex` (`L5334-L5335`).
   - `_committer_pour_agent` connaît `agent` (ex. `"ANTIGRAVITY"`, `"codex"`), l'inscrit dans le corps du message de commit, mais exécute `git commit` avec `env=_env_git()` (`L2734-L2747`).
   - **POINT EXACT DE PERTE** (`OBSERVE`) : ni `_env_git()` ni `_committer_pour_agent` (ni `_committer_deux_temps` `L5534-L5567`) n'injectent `LAFORGE_AGENT` ni `LAFORGE_AGENT_CHANNEL` dans l'environnement passé à `subprocess.run(g + ["commit", ...])`. De plus, `.nokido.agent` est absent des worktrees de tâche (et explicitement exclu des livraisons par `_jamais_livre`).
3. **Hook `post-commit` -> Note `refs/notes/laforge-agent`** (`OBSERVE`, `.githooks/post-commit:67-80` et `tools/forge_git_gate.py:77-103`) :
   - `.githooks/post-commit` appelle `forge_git_gate._agent()`.
   - `_agent()` cherche successivement :
     1. `LAFORGE_AGENT`, `FORGE_AGENT_NAME`, `LAFORGE_AGENT_NAME` dans `os.environ` -> **absents**.
     2. `ANTIGRAVITY_AGENT == "1"` ou `GEMINI_CLI == "1"` -> **absents**.
     3. `ROOT / ".nokido.agent"` -> **absent**.
     4. Repli sur `git config user.name` -> `"user"`, préfixé en **`GIT:user`**.
   - `_ch` est ensuite résolu via `LAFORGE_AGENT_CHANNEL` (absent) puis `_CHANNEL.get("GIT:user", "UNKNOWN")` -> **`UNKNOWN`**.
   - Le hook écrit donc `git notes --ref laforge-agent add -f -m "GIT:user|UNKNOWN" HEAD`.

### Preuves sur commits réels (`OBSERVE`)
- `ecc4c918770d0e9de9a55e93c63e398313145df7` (livraison AGY `job_af97e4df`, présent dans `alpha` et `tache/antigravity/af97e4dfae57`) :
  - `git notes --ref=laforge-agent show ecc4c9187` -> `GIT:user|UNKNOWN`
- `96ee65ff754c40ccb216d3124a67bc240f5e8305` (merge dans `alpha`) :
  - `git notes --ref=laforge-agent show 96ee65ff7` -> `error: no note found for object 96ee65ff754c40ccb216d3124a67bc240f5e8305.`

---

## 3. Comparaison des 4 chemins

| Chemin | Identité disponible au `git commit` | Note `laforge-agent` écrite | Statut |
|---|---|---|---|
| **1. Commit direct de l'owner** | `git config user.name` (`user`) ou `LAFORGE_AGENT` si défini | `GIT:user|UNKNOWN` (ou `<AGENT>|<CHANNEL>`) | Dégradé si `LAFORGE_AGENT` absent |
| **2. Commit créé par l'exécuteur pour un délégué** (`_committer_pour_agent`) | `agent` connu en Python, **non transmis** dans `env=_env_git()` | `GIT:user|UNKNOWN` | **FAIL** (perte d'identité) |
| **3. Commit de merge** (ex. `96ee65ff7`) | Aucune note posée si `post-commit` non déclenché / absent | Aucune note (`no note found`) | **FAIL** (note absente) |
| **4. Délégation refusée / interrompue** (`_preserver_livraison` avec `ok=False`) | Passe par `_committer_pour_agent` avec `env=_env_git()` | `GIT:user|UNKNOWN` | **FAIL** (perte d'identité) |

---

## 4. Chemins alternatifs et nature de l'identité

- **Chemins alternatifs** (`OBSERVE`) : `app/forge_mcp_registry.py:4656` pose `{"LAFORGE_AGENT": _ag, "LAFORGE_AGENT_CHANNEL": "HUB_SHELL"}` lors d'un `spawn_as_sandbox`. Ce mécanisme n'est pas utilisé par `forge_task_executor._committer_pour_agent`.
- **Nature de l'identité** (`DEDUIT`) : l'identité lue par `.githooks/post-commit` et `forge_git_gate._agent()` est **purement déclarative** (variables d'environnement `LAFORGE_AGENT` / `LAFORGE_AGENT_CHANNEL`, fichier `.nokido.agent`, ou `git config user.name`), sans vérification cryptographique ni jeton du hub au moment du hook git.

---

## 5. Proposition MINIMALE de correction (texte seulement)

Dans `tools/forge_task_executor.py`, transmettre l'identité de l'agent (et un canal dédié, ex. `EXECUTOR`) dans l'environnement du `subprocess.run` lors des commits de `_committer_pour_agent` et `_committer_deux_temps` :
- Ajouter un paramètre optionnel `agent: str = ""` à `_env_git(agent: str = "")` (ou construire `env = {**_env_git(), "LAFORGE_AGENT": agent.upper(), "LAFORGE_AGENT_CHANNEL": "EXECUTOR"}` au moment du `git commit` dans `_committer_pour_agent` et `_committer_deux_temps`).

---

## 6. Test NR proposé (texte seulement, non écrit dans `tests/`)

- **Nom** : `test_committer_pour_agent_propage_laforge_agent_nr`
- **Principe** :
  1. Créer un dépôt git temporaire avec un hook `post-commit` minimal (ou mocker `subprocess.run` appelé par `_committer_pour_agent`).
  2. Appeler `_committer_pour_agent(wt, "job_test", '{"commit_message": "feat: test"}', "ANTIGRAVITY")` dans un environnement sans `LAFORGE_AGENT` ni `.nokido.agent`.
  3. **Avant correction (ROUGE)** : `env` passé à `git commit` ne contient pas `LAFORGE_AGENT="ANTIGRAVITY"` (le hook produit `GIT:user|UNKNOWN`).
  4. **Après correction (VERT)** : `env["LAFORGE_AGENT"] == "ANTIGRAVITY"` et `env["LAFORGE_AGENT_CHANNEL"] == "EXECUTOR"`.

---

## 7. Verdict final

**FAIL** — L'identifiabilité de bout en bout des commits issus d'agents délégués via l'exécuteur est rompue : `_committer_pour_agent` ne transmet pas `LAFORGE_AGENT` à `git commit`, ce qui force `.githooks/post-commit` et `forge_git_gate._agent()` à se replier sur `GIT:user|UNKNOWN`.
