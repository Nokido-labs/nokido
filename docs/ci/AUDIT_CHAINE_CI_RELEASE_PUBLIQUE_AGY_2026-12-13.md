# Audit indépendant : chaîne CI de référence → release publique (2026-12-13)

Objectif : vérifier, maillon par maillon, que le SHA certifié par la CI de référence locale arrive jusqu'à une release publique GitHub, et identifier chaque point où la chaîne casse, se tait ou dépend d'un geste manuel.

> **Méthodologie** : lecture par pointeur (`get_file_skeleton`, `read_function_body`, et en-têtes `< 60` lignes des workflows). Aucune exécution locale (`pytest`, `git`, `run_command`) ; l'état réel sur GitHub (runs, releases, environnements) est marqué `INCONNU`.

---

## 1. Tableau des maillons

| # | Maillon | Entrée → Sortie | `fichier:ligne` | Déclencheur | Artefact qui PROUVE le passage | État |
|---|---|---|---|---|---|---|
| 1 | **CI de référence locale** | `sha` + `deux_etages` → `rc` (0/3/4/5/6/7/8) via `audit`, `garde_pure`, `forge_changelog.py --check`, `preflight`, `ci_local.py --env-lock --reference <sha>` | `tools/forge_ci_reference.py:516-612` (`_derouler`), `:475-483`, `:486-495` | Humain / orchestrateur | `ci_proof.json` (écrit par `ci_local.py`, non signé d'après `CONTRAT_PROVENANCE_CONTINUE_2026-12-10.md`) + témoin `[preuve-reprise] sha=<12>` | **NON PROUVÉ** (CI du 13/12 rouge sur `job_f37c05ff1a2f.log` ; `ci_proof.json` non signé) |
| 2a | **Porte pre-push (branches/force-push)** | `stdin` (`local_ref local_sha remote_ref remote_sha`) → `rc` 0/1 | `tools/forge_pre_push_gate.py:40-51` (`verdict`), `:93-125` (`main`) | Hook git `pre-push` | Aucun artefact produit ; bloque uniquement `wip/` et force-push sur `PROTEGEES` | **NON PROUVÉ** (ne vérifie ni `ci_proof.json` ni `forge_ci_reference`) |
| 2b | **Porte pre-push (cliquets)** | `stdin` → `ci_local.py --only golden-rules --only duplication --reference <sha>` → `rc` 0/1 | `tools/forge_prepush_cliquets.py:168-196` (`main`) | Hook git `pre-push` | Sortie stdout/stderr ; si `etat` ni `OK` ni `ROMPU`, **n'est pas bloquant** (`push NON bloque`) | **NON PROUVÉ** (fail-open sur erreur/indéterminé) |
| 2c | **Gate de release** | `public: bool` → `{verdict: GO/NO-GO/INDETERMINE, code: 0/1/2, controles}` | `tools/forge_release_gate.py:578-590` (`gate`) | Humain / CLI | Rapport JSON en mémoire / stdout | **NON PROUVÉ** (exécution manuelle, non couplée au push) |
| 2d | **Verrou de composition** | `gate`, `note` → `RELEASE_LOCK.json` signé (`_sign_provenance`) | `tools/forge_release_lock.py:324-371` (`emettre`), `:374-446` (`verifier`) | Humain / CLI | `RELEASE_LOCK.json` (signé TPM/HMAC sur `workspace, components, emis_le, gate`) | **NON PROUVÉ** (`gate` est un paramètre déclaratif non lié à `ci_proof.json`) |
| 3a | **Miroir public (construction)** | `source="alpha"`, `apply` → commit orphelin `REF_SNAPSHOT` | `tools/forge_public_mirror.py:417-465` (`construire`) | Humain / CLI (`--apply`) | `REF_SNAPSHOT` + message de commit contenant `Source interne : <sha_src[:12]>` | **NON PROUVÉ** (le push vers `<remote-public>` reste un **geste OWNER** manuel) |
| 3b | **Miroir public (lancement)** | `esoleau_confirmed`, `STAGING` → `git push origin main` + `v<VERSION>` | `tools/launch_public_mirror.py:567-631` (`phase_push`) | Humain (`--push --i-have-esoleau-receipt`) | Sortie `git push` + `forge_publication_gate.porte_publique()` | **NON PROUVÉ** |
| 4a | **Workflow `suite-pure.yml`** | `push` (`main`, `essai/**`) ou `workflow_dispatch` → `forge_suite_pure_portable.py` | `.github/workflows/suite-pure.yml:15-60` | Workflow GitHub | Artefact `suite-pure-${{ matrix.os }}` (`_suite_pure/*.xml`) ; bloquant sur `main`, `--observation` ailleurs | **INCONNU** (état réel sur GitHub non observable ici) |
| 4b | **Workflow `ci.yml`** | `workflow_dispatch` uniquement → `lint` (flake8) + tests purs | `.github/workflows/ci.yml:9-60` | Humain (`workflow_dispatch`) | Runs GitHub Actions | **INCONNU** (fallback manuel uniquement) |
| 4c | **Workflow `release.yml`** | Tag `v*` (ou `workflow_dispatch`) → `TestPyPI` → `verify` → `PyPI` (OIDC) → `create-release` | `.github/workflows/release.yml:1-60` | Tag `v*` sur le dépôt `dist` (`NOKIDO_EDITEUR == 'true'`) | Release GitHub + `SHA256SUMS.txt` + PyPI | **INCONNU** (état réel sur GitHub non observable ici) |
| 4d | **Workflow `miroirs-publics.yml`** | `workflow_run` (`Release to PyPI` completed/success) → push `main` + tags vers Codeberg/GitLab/HF/SF | `.github/workflows/miroirs-publics.yml:27-60` | Workflow GitHub (`workflow_run`) | Logs du job `miroirs` | **INCONNU** |
| 5a | **Chaîne de release** | `version` + `DIST` → `git push HEAD:main refs/tags/<version>` + API Release GitHub | `tools/forge_release_chaine.py:73-91` (`pousser_dist`), `:215-229` (`decideur_release`) | Décision owner au tray (`oui=True`) | Retour `{"ok": rc == 0, "sha": tete}` (note explicite : `REQUESTED != ACHIEVED : verifier le distant par ls-remote`) | **NON PROUVÉ** |
| 5b | **Assets de release** | `out_dir`, `version`, `branch`, `assets` → `RELEASE_MANIFEST.json` + `SHA256SUMS.txt` | `tools/forge_release_assets.py:725-738` (`write_manifest`) | Humain / CLI | `RELEASE_MANIFEST.json` (`version`, `branch`, `assets[].sha256`) | **NON PROUVÉ** (aucun `source_sha` interne ni `ci_proof` référencé) |

---

## 2. Continuité du SHA : local → poussé → miroir → CI GitHub → release

1. **Local (`alpha`) → Push privé** : `forge_ci_reference.py` certifie un `sha` local, mais `forge_pre_push_gate.py` ne vérifie pas l'existence d'un `ci_proof.json` valide pour ce `sha`. Un push peut donc partir sans certification CI de référence.
2. **Push privé → Miroir public** : `forge_public_mirror.py:construire` crée un **commit orphelin** (`git commit-tree`) sur `REF_SNAPSHOT`. Le SHA Git change complètement ; le seul lien avec le SHA local certifié est une chaîne de 12 caractères (`Source interne : <sha_src[:12]>`) dans le message de commit, non vérifiée cryptographiquement.
3. **Miroir public → CI GitHub (`suite-pure.yml`)** : `suite-pure.yml` se déclenche sur `push` vers `main` du dépôt public (le commit orphelin). Il ne vérifie ni `RELEASE_LOCK.json` ni `ci_proof.json` du dépôt privé.
4. **CI GitHub → Release (`release.yml` / `forge_release_chaine.py`)** : `release.yml` se déclenche sur un tag `v*` poussé sur le dépôt `dist` (`forge_release_chaine.py:pousser_dist`). Ni `pousser_dist` ni `release.yml` n'exigent que le SHA du tag corresponde au `Source interne` d'un `ci_proof.json` vert, et `RELEASE_MANIFEST.json` (`forge_release_assets.py:725-738`) ne consigne pas le SHA source interne.

---

## 3. Points de rupture et correctifs (NR positif et négatif)

### A. Bloquants

1. **Worktree de preuve sans `.sandbox_creds` (`job_f37c05ff1a2f.log`, 13 échecs)**
   - **Constat** : ni `forge_ci_reference.py` (`_derouler` / `jouer`), ni `forge_pre_push_gate.py`, ni `forge_release_gate.py` ne provisionnent `.sandbox_creds` dans le worktree de preuve avant de lancer `ci_local.py`. Aucun maillon de la chaîne ne le fait aujourd'hui.
   - **Correctif proposé** : dans `tools/forge_ci_reference.py` (ou dans le préparateur de worktree appelé par `ci_local.py`), vérifier la présence de `.sandbox_creds` avant l'étage `complete` et échouer explicitement (refus précoce) s'il manque.
   - **NR positif** : un worktree de preuve disposant de `.sandbox_creds` passe le pré-contrôle et exécute l'étage `complete`.
   - **NR négatif** : un worktree de preuve sans `.sandbox_creds` est refusé avant l'exécution de la suite complète avec un code d'erreur explicite (jamais 13 échecs tardifs).

2. **Push autorisé sans `ci_proof.json` valide (`forge_pre_push_gate.py`)**
   - **Constat** : `forge_pre_push_gate.py:verdict` ne contrôle pas que `local_sha` possède un `ci_proof.json` conforme.
   - **Correctif proposé** : vérifier dans `verdict` (pour `refs/heads/alpha` et `main`) la présence d'un `ci_proof.json` correspondant à `local_sha`.
   - **NR positif** : push accepté lorsque `ci_proof.json` existe et porte `observed_head == local_sha`.
   - **NR négatif** : push refusé (`ok=False`) lorsque `ci_proof.json` est absent ou porte un autre SHA.

### B. Silencieux

3. **Cliquets pre-push fail-open (`forge_prepush_cliquets.py:193-195`)**
   - **Constat** : si `classer(sortie)` ne vaut ni `OK` ni `ROMPU`, le script affiche `push NON bloque` et retourne `0`.
   - **Correctif proposé** : retourner `code = 1` sur tout état indéterminé (`else`) pour `main`.
   - **NR positif** : `classer(sortie) == OK` retourne `0`.
   - **NR négatif** : une sortie vide ou un crash de `ci_local.py` retourne `1` (fail-closed).

4. **`RELEASE_LOCK.json` et `RELEASE_MANIFEST.json` déconnectés du SHA certifié (`forge_release_lock.py:324`, `forge_release_assets.py:725`)**
   - **Constat** : `emettre(gate=...)` accepte une chaîne libre sans vérifier `ci_proof.json`, et `write_manifest` n'enregistre pas le SHA source interne.
   - **Correctif proposé** : exiger un `ci_proof_sha` dans `emettre` et `write_manifest`.
   - **NR positif** : émission réussie avec `ci_proof_sha` présent et non vide.
   - **NR négatif** : `emettre` / `write_manifest` lève une erreur si `ci_proof_sha` est absent ou vide.

### C. Manuels

5. **Publication du miroir public (`forge_public_mirror.py:461-462`, `launch_public_mirror.py:567`)**
   - **Constat** : `construire(..., apply=True)` met à jour `REF_SNAPSHOT` localement mais délègue le `git push` à un geste manuel de l'owner, sans vérification automatique que `REF_SNAPSHOT` pointe vers le dernier SHA certifié.
   - **Correctif proposé** : encapsuler le push miroir dans une commande dédiée qui vérifie `Source interne : <sha>` contre `ci_proof.json` avant `git push`.
   - **NR positif** : push miroir autorisé si le `Source interne` du commit orphelin correspond au `ci_proof.json` vert.
   - **NR négatif** : push miroir refusé si le commit orphelin ne référence aucun SHA certifié.

---

## 4. Vue d'ensemble du pipeline

La chaîne complète relie le dépôt interne (`alpha`) au dépôt public (`dist`) puis aux artefacts distribués :
1. **CI de référence locale** (`tools/forge_ci_reference.py`) : exécute `audit`, `garde_pure`, `forge_changelog.py --check`, `preflight` et `ci_local.py --env-lock --reference <sha>`, et produit `ci_proof.json`.
2. **Portes avant push** (`tools/forge_pre_push_gate.py`, `tools/forge_prepush_cliquets.py`, `tools/forge_release_gate.py`, `tools/forge_release_lock.py`) : filtrent les branches protégées, les cliquets qualité et émettent `RELEASE_LOCK.json`.
3. **Miroir public** (`tools/forge_public_mirror.py`, `tools/launch_public_mirror.py`) : génère un commit orphelin `REF_SNAPSHOT` annoté `Source interne : <sha_src[:12]>` et pousse vers le dépôt public.
4. **Workflows GitHub** (`.github/workflows/suite-pure.yml`, `ci.yml`, `release.yml`, `miroirs-publics.yml`) : exécutent la suite pure, construisent et publient sur PyPI/Release GitHub, puis répliquent vers les miroirs secondaires.

## 5. Étapes de build

- **Verrouillage d'environnement local** : `--env-lock` utilise `LOCK_ENV_DEFAUT = "requirements.nokido_py314.lock"` (`tools/ci_local.py:8212`, 281 paquets avec `--hash=sha256` ; `tools/forge_ci_lock.py:529` passe `--require-hashes`).
- **Build de distribution** (`.github/workflows/release.yml:157-206`) : job `build` via `uv build` produisant `wheel` et `sdist`, avec calcul du `sha256` de la wheel en sortie de job (`:191-202`). La `sdist` n'a pas d'empreinte dédiée à cette étape et aucune attestation SLSA de build n'est produite.
- **Manifeste d'assets** (`tools/forge_release_assets.py:725-738`) : génère `RELEASE_MANIFEST.json` et `SHA256SUMS.txt` sans consigner le `source_sha` interne.

## 6. Tests automatisés

- **CI de référence locale** : `ci_local.py --env-lock --reference <sha>` (deux étages dans `forge_ci_reference.py:516-612`). Sur le run du 13/12 (`sandbox\jobs\job_f37c05ff1a2f.log`), la CI est rouge, dont 13 échecs dus à l'absence de `.sandbox_creds` dans le worktree de preuve.
- **Cliquets pre-push** (`tools/forge_prepush_cliquets.py:168-196`) : exécute `ci_local.py --only golden-rules --only duplication --reference <sha>` (fail-open si l'état retourné n'est ni `OK` ni `ROMPU`).
- **Suite pure GitHub** (`.github/workflows/suite-pure.yml:15-60`) : exécute `forge_suite_pure_portable.py` sur `push` (`main`, `essai/**`) ; bloquant sur `main`, mode `--observation` ailleurs. `ci.yml` fournit un fallback manuel (`workflow_dispatch`) avec `lint` (flake8) et tests purs.

## 7. Analyse de sécurité

- **Provenance et signature** (`docs/ci/CONTRAT_PROVENANCE_CONTINUE_2026-12-10.md`) : `ci_proof.json` est un JSON **non signé** (`tools/forge_ci_proof.py:419-432`). `RELEASE_LOCK.json` est signé TPM ou HMAC (`tools/forge_release_lock.py:215-235`), mais son champ `gate` est déclaratif et non lié à un `ci_proof.json`.
- **Conformité SLSA** (`docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md`) : objectif cible SLSA Build L3 (aucun niveau SLSA revendiqué actuellement). Les frontières de confiance exigent que la signature soit isolée dans le plan de contrôle hors du code utilisateur.
- **Ruptures de sécurité identifiées** : `forge_pre_push_gate.py` ne vérifie pas `ci_proof.json` avant push ; `forge_prepush_cliquets.py` est fail-open sur erreur ; le commit orphelin `REF_SNAPSHOT` rompt la filiation cryptographique Git.

## 8. Publication & signature

- **Miroir public** : `forge_public_mirror.py:417-465` crée `REF_SNAPSHOT` localement ; le push vers `<remote-public>` reste un geste manuel de l'owner (ou via `launch_public_mirror.py:567-631` avec `--push --i-have-esoleau-receipt`).
- **Release & PyPI** (`.github/workflows/release.yml:700-775`, `tools/forge_release_chaine.py:73-91`, `:215-229`) : déclenchement sur tag `v*` poussé sur `dist` (après décision owner). `release.yml` publie sur `TestPyPI`, vérifie, publie sur `PyPI` (OIDC Trusted Publisher), crée la Release GitHub avec `SHA256SUMS.txt` et vérifie l'égalité `wheel PyPI == wheel Release`. `miroirs-publics.yml` réplique ensuite vers Codeberg/GitLab/HF/SF.
- **Chaîne de signature** : `RELEASE_LOCK.json` est signé (`_sign_provenance`), mais ni `ci_proof.json`, ni `REF_SNAPSHOT`, ni `RELEASE_MANIFEST.json` ne portent de signature liant le SHA interne certifié aux artefacts publiés.

## 9. Résultats & preuves (logs, artefacts)

- **CI locale du 13/12** (`sandbox\jobs\job_f37c05ff1a2f.log`) : **ROUGE** (13 échecs liés à `.sandbox_creds missing` dans le worktree de preuve).
- **Artefacts locaux inspectés par lecture** : `ci_proof.json` (non signé), `RELEASE_LOCK.json` (signé TPM/HMAC), `REF_SNAPSHOT` (message `Source interne : <sha_src[:12]>`), `RELEASE_MANIFEST.json` et `SHA256SUMS.txt` (sans `source_sha`).
- **Artefacts et runs GitHub** (`suite-pure-${{ matrix.os }}`, runs `ci.yml`, `release.yml`, `miroirs-publics.yml`, attestation PEP 740) : **INCONNU** (non observables depuis le bac à sable hors réseau).
