# Audit des écritures GitHub (2026-11-06)

## 1. Stockage des jetons et accès
- **Coffre DPAPI / keyring (`forge_secrets.py:34-37`)** : Clés `GITHUB_TOKEN`, `GH_TOKEN`, `FORGE_GITHUB_TOKEN`. Chiffrement DPAPI machine (`CRYPTPROTECT_LOCAL_MACHINE`) et WCM. Non versionnés.
- **CLI `gh` & Git Credential Manager** : Stockage Windows Credential Manager (`%LOCALAPPDATA%\GitHub CLI\hosts.yml` et GCM WCM target `git:https://github.com`).
- **Fichiers locaux & services** : `.git/config` (remote HTTPS sans token inlined, `bash_guard:98-100` bloque URL avec PAT) ; `proxy_deno/core/services.toml` (résolution env pure, aucun token en clair).
- **Attribution des droits récents** : ILLISIBLE sans interroger l'API GitHub `/user` (réseau hors bac refusé).
- **Accessibilité comptes** :
  - `owner` : VOIT (accès direct DPAPI, WCM, console interactive).
  - `LaForgeSbxOffline` / `LaForgeSbxOnline` : NE VOIT PAS le DPAPI user owner (DPAPI LOCAL_MACHINE lisible si non lié user, mais process sandboxed sans réseau pour offline).
  - `Sandbox exécuteurs / AGY / OpenCode / Codex` : NE VOIT PAS (variables masquées / non héritées, accès secrets via hub gouverné uniquement).

## 2. Matrice des chemins d'écriture GitHub par client

| Chemin / Outil | Client | Jeton source | Ring / Videur / Audit | Verrou `sujets_prives` | Contournable ? |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `hub: github` & `run action=github` | Tout agent hub | DPAPI (`forge_secrets`) | Ring check / Videur / MCP audit (`forge_mcp_registry.py:28`) | NON (aucun check `sujets_prives` dans hub github) | OUI (API REST directe) |
| Sidecar :9200 (github proxy) | Agents locaux | Env / DPAPI | Ring partiel / logs HTTP | NON | OUI (requête curl directe) |
| CLI `gh` direct (bash/pwsh) | Clients shell (Claude/OpenCode) | WCM / `GH_TOKEN` | `bash_guard.py:233` (passthrough total sans filtre verbe) | NON (aucun check de privacy) | OUI (`gh repo create --public`, `gh api -X POST`) |
| `git push` direct (bash/pwsh) | Clients shell | GCM / PAT local | `bash_guard.py:231` (passthrough sans filtre remote/branche) | PARTIEL (si hook local pre-push actif) | OUI (`--no-verify`, clone tiers) |
| Hook git `pre-push` local | Git local | N/A | Local hook (`forge_git_egress.py:46-49`) | OUI (`sujets_prives.txt` et membrane) | OUI (`git push --no-verify`, push autre worktree sans hooks) |
| Workflows GitHub Actions | GitHub Runner | `GITHUB_TOKEN` runner | Hors hub (cloud GitHub) | NON | OUI (CI exécute sans garde Nokido) |

## 3. Gardes existants et failles de contournement
- **`forge_git_egress.py:46-70`** : Seul point qui charge et applique `config/sujets_prives.txt`. Actif principalement via hook `pre-push` ou script explicite.
- **Contournement `git push`** : `git push --no-verify` saute `pre-push` ; les worktrees ou clones additionnels sans `.git/hooks` synchronisés n'exécutent aucun garde.
- **Contournement `gh` CLI** : `bash_guard.py:233-234` autorise inconditionnellement tout segment débutant par `gh`. Aucun filtre sur `gh repo create --public`, `gh api -X POST/PUT/DELETE`, ni `gh workflow run`.
- **Contournement hub `github`** : Les handlers MCP du hub appellent l'API GitHub sans inspecter le contenu ni vérifier la table `sujets_prives.txt`.
- **Règles serveur GitHub (rulesets, branches)** : ILLISIBLE (connexion réseau sortante vers `api.github.com` non autorisée dans le bac).

## 4. Trous classés par gravité & briques existantes à étendre
1. **CRITIQUE — Passthrough aveugle de `gh` et `git push` dans `tools/bash_guard.py`** :
   - *Faille* : `bash_guard.py:231-234` laisse passer toute commande `gh` ou `git push`. Permet la création de repos publics (`gh repo create`) ou fuite directe.
   - *Brique à étendre* : `tools/bash_guard.py` (interdire `gh repo create --public`, forcer inspection de `git push` ou déléguer au hub).
2. **MAJEUR — Contournement trivial de `pre-push` (`--no-verify` et worktrees)** :
   - *Faille* : L'application de `sujets_prives.txt` repose sur le hook git client qui peut être sauté via `--no-verify`.
   - *Brique à étendre* : `app/forge_git_egress.py` couplé au verrou WinDivert v2 (`ALLOW_PIDFILE:98-100`) pour bloquer le réseau sortant hors passerelle validée.
3. **MAJEUR — Absence de contrôle `sujets_prives` dans les outils MCP hub (`github`)** :
   - *Faille* : `handle_github` dans `app/forge_mcp_registry.py` ne passe pas le payload dans `forge_git_egress.sujets_prives()`.
   - *Brique à étendre* : Intercepteur central dans `app/forge_mcp_registry.py` appelant le scanneur `forge_git_egress.py` avant tout appel API mutateur.
4. **MOYEN — Exposition du jeton GitHub aux commandes non filtrées** :
   - *Faille* : `gh` utilise le WCM global ; n'importe quel script shell non bloqué peut invoquer l'API GitHub sans traçabilité centralisée Nokido.
   - *Brique à étendre* : Centraliser l'authentification GitHub exclusivement via le hub (:8766) / sidecar (:9200) et retirer le PAT du WCM global de l'utilisateur.
