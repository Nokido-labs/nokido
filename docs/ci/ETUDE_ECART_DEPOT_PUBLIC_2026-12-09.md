# Étude d'écart du dépôt public : contribution, provenance SLSA, multiplateforme (2026-12-09)

Lecture seule, aucune implémentation, aucun `pytest` lancé, aucun accès réseau. Sources : fichiers de ce dépôt
(qui alimente `Nokido-labs/nokido`), copies locales hors dépôt de la spécification SLSA v1.2 (Approved) :
`build-requirements.md`, `source-requirements.md`, et de `pypa/gh-action-pypi-publish` (`README.md`, `action.yml`).
Verdicts : `CONFIRMÉ` / `INFIRMÉ` / `INCONNU`. Une plateforme non testée est `UNKNOWN`, jamais « compatible ».
Exigences SLSA : voir la matrice (`docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md` §4), seule référence ; les premières
copies tronquées de la spécification sont écartées. Le contenu exact du prédicat PEP 740 reste INCONNU.

Pointeurs de forme : `RELEASE` = `.github/workflows/release.yml`, `SP` = `.github/workflows/suite-pure.yml`,
`ACC` = `tools/forge_install_acceptance.py`, `PUB` = copies de gh-action-pypi-publish.

---

## 1. Les 8 constats vérifiés

| # | Constat de l'owner | Verdict | Preuve / pointeur |
|---|---|---|---|
| 1 | release.yml : build unique Ubuntu, SOURCE_DATE_EPOCH, TestPyPI puis 3 OS, PyPI OIDC, Release | **CONFIRMÉ** pour : build `ubuntu-24.04` (RELEASE:87), `SOURCE_DATE_EPOCH` exporté (RELEASE:147), TestPyPI avant (RELEASE:218-229), preuve sur linux-x64 / windows-x64 / macos-arm64 en matrice `fail-fast: false` (RELEASE:245-259), PyPI avec `environment: pypi` + `id-token: write` (RELEASE:709-718), Release après PyPI (RELEASE:727-739). **INCONNU** pour « version tag = pyproject = wheel = sdist », « SHA-256 transmis » et « octets identiques » : le build occupe RELEASE:87-203 et la preuve RELEASE:242-610, non relus ligne à ligne ici ; à trancher par lecture de ces plages (aucune autre source requise). Attestations PEP 740 non désactivées : **CONFIRMÉ**, aucun `with: attestations` dans RELEASE (le défaut de l'action reste `'true'`, PUB action.yml:83-88). |
| 2 | Aucune étape SLSA Build Provenance ; `forge_release_lock.py` = sceau local | **CONFIRMÉ** pour l'absence : `grep attest|slsa|provenance` sur RELEASE = 0 résultat. Réserve : l'attestation PEP 740 générée par l'action PyPI existe pour wheel et sdist (voir §1 bis) ; elle n'est pas la provenance de build SLSA. Aucune couverture du Knowledge Pack (aucun `attest` dans RELEASE). `forge_release_lock.py` « sceau TPM/HMAC » : **INCONNU** (fichier non relu dans ce lot ; à lire avant d'écrire le §3a). |
| 3 | `forge_install_acceptance.py` accepte NON_TESTE et MESURE sans faire échouer | **CONFIRMÉ** : ACC:1058-1059 `return 0 if all(etat in ("PASS","NON_TESTE","MESURE") ...) else 1`; docstring « MESURE n'échoue jamais le job », FAIL et ILLISIBLE seuls échouent. Conception délibérée (ACC:12-13, « observer avant d'enforcer »), donc un écart de politique, pas un bug. Étapes NON_TESTE structurelles : macOS sans Docker (ACC:526-531), Windows sans daemon (ACC:523), LM Studio (ACC:594), LUKS hors Linux (ACC:170). |
| 4 | CONTRIBUTING part de `alpha` et vise `alpha` ; public = `main` seul ; CODEOWNERS à 1 responsable | **CONFIRMÉ** : CONTRIBUTING « Quick start » `git checkout -b feat/my-thing alpha`, tableau « Branch policy », « Always branch from `alpha`. Target your PR back to `alpha` » ; le même fichier admet que les miroirs ne portent que `main` (encart en tête). `.github/CODEOWNERS` : une seule règle `* @user`. Le parcours fork → PR vers `main` n'est pas décrit. **INCONNU** : ruleset « aucune autre branche » du public (réglage GitHub non lisible depuis le dépôt) ; à lire via `gh api repos/Nokido-labs/nokido/rulesets`. |
| 5 | devcontainer non autonome | **CONFIRMÉ** : `.devcontainer/devcontainer.json` : `LAFORGE_HUB_URL` = `http://host.docker.internal:8766/mcp` (remoteEnv et serveur MCP), `forwardPorts` 8766/8767/11434, extensions `saoudrizwan.claude-dev` et `GitHub.copilot`, `postCreateCommand` = `pip install -r /workspace/requirements.txt --quiet 2>/dev/null \|\| true` : échec d'installation masqué ET sortie muette. |
| 6 | Locks sans hashes, lock py314 = photo Windows | **CONFIRMÉ** : `requirements-ci.lock` en-tête « ne porte pas de hash de distribution… `--require-hashes` » ; aucune ligne `--hash`. `requirements.nokido_py314.lock` : « Relevé… env laforge_py314 », 247 paquets, `pywin32==311` (ligne 194), `colorama` ; installation `--no-deps` ; exclut `forge-bm25` et `numpy` (archives locales). Aucun marqueur `sys_platform` : installer ce lock sous Linux/macOS échouera sur pywin32 (hypothèse déduite de l'absence de marqueur ; **non testée**). |
| 7 | suite-pure.yml : Windows seulement | **CONFIRMÉ** : SP:27-28 `os: [windows-latest]` (« ubuntu-latest après calibrage ») ; déclenchement `push: essai/**` + `workflow_dispatch` (SP:12-15), donc ni PR ni main ; `--observation` (SP:42) : rc forcé à 0 (SP:9). Observation : la suite pure n'est pas une porte de PR aujourd'hui. |
| 8 | Actions épinglées SHA, permissions minimales, secrets non exposés aux forks | **Épinglage : CONFIRMÉ pour RELEASE et SP** (toutes les lignes `uses:` lues portent un SHA de 40 hex + commentaire de version, y compris `pypa/gh-action-pypi-publish@dc37677b…` RELEASE:229 et 718). Les 18 workflows : seul `grep -rnE "uses: [^.]+@v?[0-9]"` hors SHA a été lancé et n'a rien rendu ; **INFIRMÉ** pour « actions non épinglées » dans l'état du dépôt, sous réserve que les `uses:` multiligne ne soient pas ratés par ce motif. **Permissions** : `contents: read` au niveau racine de RELEASE (RELEASE:68-69) et SP (SP:17-18), `id-token: write` limité aux deux jobs de publication (RELEASE:221-222, 710-711), `contents: write` limité à 3 jobs, `persist-credentials: false` aux checkouts lus (RELEASE:105, 654 ; ci.yml à plusieurs endroits). **Forks** : `cla.yml:24` utilise `pull_request_target` : **point à auditer** (ce déclencheur s'exécute avec le contexte de base et peut exposer secrets/écriture ; sûr seulement s'il ne fait jamais `checkout` du code de la PR). Contenu de `cla.yml` non relu : INCONNU. Les autres workflows ne contiennent pas `pull_request_target` (grep). Réglage « Require approval for fork PRs » / « Send secrets to fork PRs » : INCONNU (réglage GitHub). |

### 1 bis. Ce que l'action de publication couvre (PUB)

| Point | Constat | Pointeur |
|---|---|---|
| Entrée `attestations` | Existe ; **défaut `'true'`** ; « Only works with PyPI and TestPyPI via Trusted Publishing » | PUB action.yml:83-88 |
| Condition Trusted Publishing | job avec `id-token: write` **sans** `user`/`password` explicites ; l'éditeur doit être configuré côté PyPI ; l'attestation exige aussi un trusted publisher | PUB README:57-58, 108-116 |
| Ce que l'attestation PEP 740 couvre | Un objet signé par Sigstore par fichier de distribution, **avec l'identité OIDC du workflow courant** : lien « ce fichier a été publié par ce dépôt/workflow/environnement » (l'éditeur) | PUB README:127-131 |
| Ce qu'elle ne couvre pas | La **fabrication** : le README ne dit pas qu'elle prouve comment ni à partir de quelle source le fichier a été construit ; l'action « n'a rien à voir avec la construction » et recommande un job de build séparé et peu privilégié. Elle n'atteste donc pas la provenance de build au sens SLSA Build (INCONNU : le contenu exact du prédicat PEP 740 n'est pas dans les copies lues ; ne pas l'affirmer équivalent à SLSA Provenance) | PUB README:133-141 |
| Épinglage | SHA complet `dc37677b2e1c63e2034f94d8a5b11f265b73ba33` avec commentaire `# release/v1` (pas un tag mobile nu) | RELEASE:229, 718 |
| Séparation build/publish | Respectée : job `publish` distinct de `build`, `id-token` non global (recommandation README:94-99) | RELEASE:68, 709-711 |
| Restrictions | Linux seulement ; pas de job `container:` ; pas dans un workflow réutilisable | PUB README:143-149, 171-178, 204-209 |

---

## 2. Inventaire Windows-spécifique du code testé par la suite pure

Périmètre : liste « pure » lue par `tools/ci_local.py` (≈ ligne 76, whitelist) et exécutée par
`tools/forge_suite_pure_portable.py`. Lecture partielle : seuls les modules ci-dessous ont été ouverts ; la
colonne « tests portables » est une **hypothèse** tant que la suite n'a pas tourné sous Linux/macOS (UNKNOWN).

| Module | Dépendance Windows | Garde plateforme | Tests portables |
|---|---|---|---|
| `app/forge_machine_vault.py` | DPAPI `CRYPTPROTECT_LOCAL_MACHINE` via ctypes (L8) | `_IS_WIN/_IS_MAC/_IS_LINUX` (L58-60) ; branches Windows L259, 294, 332, 347, 424, 471, 483, 559, 670 ; secours POSIX : dossier fermé (L653), `RESERVE_DIR` macOS/Linux (L377-378), trousseau `keyring` mac/Linux (L13) | **Oui en partie** : branche POSIX testable ; branche DPAPI = `skipif` Windows. Test dédié : `tests/nr/test_coffre_reserve_nr.py` (utilise `sys.platform`). |
| `app/forge_secrets.py` | DPAPI machine, WCM via `keyring`, `ctypes.windll.advapi32.GetUserNameW` | garde `sys.platform == "win32"` L368 ; `keyring` importé en `try` (L624, 1399) → absent = repli sur coffre utilisateur (L619-628) | **Oui** pour repli ; chaîne DPAPI→WCM non portable. `tests/nr/test_secrets_reserves_recensement_nr.py` utilise `sys.platform`. |
| `app/forge_sandbox_exec.py` | commandes `tasklist`, `ipconfig`, `dir`… (L176) ; chemins de lecteur Windows (L1910) | `os.name != "nt"` seulement pour un cas (L1910) ; liste de commandes **non** gardée | **Non vérifié** ; `tests/nr/test_run_python_bac_reel_nr.py` utilise `sys.platform` (bac réel = non portable présumé). |
| `app/forge_portable_supervisor.py` | gestion de services/processus | lit `sys.platform` (L79, 322) | INCONNU (module non lu au-delà des gardes). |
| `app/forge_python_runtime.py` | chemin d'interpréteur du runtime py314 | `sys.platform` enregistré (L41), pas de garde dure | INCONNU. |
| Job Objects, NSSM, ACL (`icacls`) | présents dans `app/` : `forge_autonomous_loops`, `forge_coagulation_cascade`, `forge_hippocampus`, `forge_ingest_pipeline`, `forge_inspector`, `forge_install_prerequis`, `forge_lane_admission`, `forge_lifecycle_tool`, `forge_llm_router_dt`, `forge_persona_engine`… (grep `JobObject|CreateJobObject|nssm|icacls`, liste tronquée à 10) | non relevé fichier par fichier | INCONNU : relever par `grep -n` module par module au §3d (étape 1). |
| ~30 modules `app/*.py` importent `win32*/winreg/msvcrt/windll` (`brain_worker`, `forge_env_crypt`, `forge_ghost_router`, `forge_hub_worker`, `forge_memory`, `forge_secrets`, `forge_settings`, `forge_videur`, `forge_web_service`, `forge_workspace_guard`, `hardware/*`, `Nokido.py`…) | import Windows | garde par module non vérifiée ; test de contrôle existant : `tests/nr/test_imports_garde_plateforme_nr.py` (93 lignes) | La garde d'import est **testée** (NR) ; couverture sous Linux/macOS **INCONNU**. |
| Tests marqués plateforme | `tests/conftest.py`, `test_comptes_installeur_nr`, `test_distribution_macos_nr`, `test_hooks_sortie_utf8_nr`, `test_lanceur_runas_environnement_nr`, `test_maintenance_arret_nr`, `test_qdrant_meurt_avec_son_lanceur_nr`, `test_ram_zones_ombre_windows_nr`, `test_ci_suite_pure_ligne_de_commande_nr` | `sys.platform`/`skipif` | `test_distribution_macos_nr` : candidat macOS ; `*_windows_*`, `runas`, `comptes_installeur` : non portables. |

Conclusion de l'inventaire : il existe une séparation de plateforme **déclarée** (coffre, secrets, imports) mais
**jamais mesurée** hors Windows pour la suite pure. Le premier livrable utile est un rapport Linux/macOS en
observation (§3d), pas une promesse de compatibilité.

---

## 3. Plan minimal fichier par fichier

Légende : « NR » = test de non-régression à écrire ou étendre sous `tests/nr/`. « Organe étendu » = l'existant
qu'on prolonge (aucune création de `release.yml`, `installation-complete.yml`, ni de 2e gestionnaire de
certification).

### (a) Provenance SLSA Build L2 sur le build existant

Exigences citées (build-requirements.md) : *Provenance Exists* (L1+), *Provenance is Authentic* (L2+), *Hosted*
(L2+), *Distribute provenance* (producteur), *Follow a consistent build process* (producteur).

| Fichier | Changement | Organe étendu | NR |
|---|---|---|---|
| `.github/workflows/release.yml`, job `build` (RELEASE:87-203) | Après la génération de `dist/*` et l'upload d'artefact : ajouter une étape d'attestation de provenance de build sur `dist/*.whl`, `dist/*.tar.gz` et l'archive du Knowledge Pack, via une action officielle (candidate : `actions/attest-build-provenance`, à choisir à son SHA complet). Cette étape exige `id-token: write` + `attestations: write` : **ne PAS les mettre au niveau racine** (RELEASE:68) ni dans le job de build qui exécute du code de dépendances ; préférer un job `attest` dédié, `needs: build`, qui télécharge l'artefact `dist` et atteste ses digests. Aligné avec PUB README:94-99 (séparer build/privilèges). | `release.yml` existant (job ajouté, pas de nouveau workflow) | NR : parse YAML, assertions : aucun `id-token` à la racine ; le job d'attestation `needs` build ; l'action est à SHA 40 hex ; l'attestation vise les 3 familles de fichiers. |
| `.github/workflows/release.yml`, job `verify-testpypi` (RELEASE:242-610) | Étape consommateur : `gh attestation verify <fichier> --repo Nokido-labs/nokido` (ou équivalent) sur les octets effectivement installés, sur les 3 OS, avant de déclarer la preuve verte ; échec = job rouge. Les octets vérifiés sont ceux dont le SHA-256 est déjà transmis. | preuve de 3 OS existante | NR : le job ne peut pas être vert si `verify` est absent (assert AST/YAML). |
| `.github/workflows/release.yml`, job `create-release` (RELEASE:727-) | Joindre à la Release le fichier de provenance (bundle Sigstore/in-toto) pour la distribution (exigence *Distribute provenance*) ; ne pas détruire le gabarit « brouillon puis publier » déjà garanti (RELEASE:611-650). | Release existante | NR : la Release contient le bundle ; test de nommage. |
| `tools/forge_release_lock.py` (non relu : INCONNU) | N'y rien retirer : le sceau local reste un contrôle interne de composition. Ajouter, si lisible, un champ « digest de l'attestation externe » **à titre d'index**, jamais de substitut. Document de doctrine : le sceau TPM/HMAC n'est pas vérifiable par un tiers, l'attestation l'est. | gestionnaire de certification existant (pas de 2e) | NR : le sceau ne déclare aucun niveau SLSA (règle owner). |
| `tools/forge_install_acceptance.py` (ACC:1058-1059) | Ajouter un mode strict `--strict` (ou variable) : en strict, `NON_TESTE` non structurel et `MESURE` d'une étape marquée « porte » deviennent FAIL. Liste explicite des NON_TESTE structurels admis (macOS sans Docker ACC:526-531 ; Windows sans daemon ACC:523). Défaut inchangé tant que le bruit n'est pas mesuré. | `forge_install_acceptance.py` | `tests/nr/test_install_acceptance_nr.py` : un NON_TESTE hors liste échoue en strict, passe sinon. |
| `docs/` (nouveau paragraphe dans la doc de release existante) | Documenter la vérification consommateur (commande, identité attendue : dépôt, workflow `release.yml`, tag `v*`) et **dire explicitement le niveau non déclaré** tant que la grille §4bis n'est pas verte. | doc de release existante | NR : un lint interdit « SLSA L2/L3 » dans les docs sans lien vers la grille. |

### (b) Contribution externe : fork → PR vers `main`

Exigences citées (source-requirements.md) : *Access and history* / *Protected refs* (L2-L3), *Identity management*,
*Two-party review* (L4, reporté), *Technical controls* (continuité, doc).

| Fichier | Changement | Organe étendu | NR |
|---|---|---|---|
| `CONTRIBUTING.md` | Réécrire « Quick start » et « Branch policy » pour le dépôt public : `fork` → branche `feat/*` depuis `main` → PR vers `main`. Garder `alpha`/`beta` seulement comme vocabulaire **privé du mainteneur** (ou section « mainteneurs »). Retirer « Always branch from alpha ». Dire que les miroirs ne reçoivent pas de PR (déjà en tête). Lister les vérifications qui tourneront sur une PR de fork, sans secret (voir (d)). | `CONTRIBUTING.md` existant (étendu, pas de 2e guide) | NR : un test lit CONTRIBUTING et refuse « branch from alpha » / « target … alpha » dans la partie contributeur ; présence des mots `fork` et `main`. |
| `.github/CODEOWNERS` | Inchangé maintenant (`* @user`, un seul responsable : constat 4 confirmé, pas un défaut tant qu'il n'y a qu'un mainteneur). Préparer seulement un commentaire listant les domaines futurs (sécurité, vault, hub, docs). Pas de règle multiple tant qu'il n'y a pas un 2e humain : une règle à un seul nom ne crée aucune double revue. | CODEOWNERS existant | NR : fichier parsable, chaque motif a ≥ 1 propriétaire. |
| Rulesets GitHub du dépôt public (**hors dépôt, INCONNU**) | À régler par l'owner dans l'interface, puis à consigner en doc : (1) autoriser les branches de fork (elles vivent dans le fork, pas dans le dépôt) ; le ruleset « aucune autre branche » ne gêne donc pas les PR de fork, mais bloque les branches `feat/*` poussées dans le dépôt : à vérifier ; (2) protéger `main` : pas de force-push, pas de suppression (Source *History*, SOURCE-REQ « Access and history », « MUST be prevented from … moving or deleted » pour les tags) ; (3) protéger les tags `v*` contre déplacement/suppression (Source, section Tags) ; (4) exiger les checks de statut (Source L3 *Technical controls*) ; (5) « Approval for fork PRs » = tous les contributeurs externes. Lecture : `gh api repos/Nokido-labs/nokido/rulesets` (réseau, non fait ici). | réglage GitHub | Aucun NR possible depuis le dépôt ; un document `docs/ci/` consigne l'état lu et sa date. |
| `.github/workflows/cla.yml` (l. 24, `pull_request_target`) | Relire : garantir qu'aucun `checkout` du code de la PR n'a lieu et que les permissions sont minimales. Si OK, ne rien changer. | `cla.yml` existant | NR : parse YAML ; interdit `actions/checkout` avec `ref: ${{ github.event.pull_request.head… }}` dans un job `pull_request_target`. |

### (c) Dev container autonome, sans hub privé ni secret

Exigence SLSA : aucune directe (hors périmètre Build/Source) ; objectif de reproductibilité du contributeur.

| Fichier | Changement | Organe étendu | NR |
|---|---|---|---|
| `.devcontainer/devcontainer.json` | Retirer `LAFORGE_HUB_URL=host.docker.internal:8766`, le serveur MCP `Nokido` pointant le hub hôte, `forwardPorts` 8766/8767/11434 et les extensions propriétaires (`saoudrizwan.claude-dev`, `GitHub.copilot`) du défaut. Remplacer `postCreateCommand` par un script versionné qui **échoue visiblement** (plus de `2>/dev/null \|\| true`, plus de `--quiet`). | devcontainer existant | NR : le JSON ne contient ni `host.docker.internal` ni `\|\| true` ; `postCreateCommand` pointe un script existant. |
| `tools/devcontainer_setup.sh` (script d'amorçage, nouveau fichier minimal) | `pip install -r requirements-ci.lock` (ou `-e ".[dev]"`), puis une vérification imprimant la version Python et les imports clés ; `set -euo pipefail`. | `install.sh` existant (réutiliser sa logique, pas un 2e installeur) | NR : script présent, `set -e`, aucune URL privée. |
| Services simulés | Variable `NOKIDO_DEV_SIMULATED=1` : hub/LLM/Ollama remplacés par fixtures déterministes (réponses figées). **Ne rien inventer** : relever d'abord s'il existe déjà un mode de test sans hub (INCONNU, non relu ici) avant d'en écrire un. | tests existants / fixtures `tests/` | NR : démarrage en mode simulé sans réseau ni variable d'identité. |
| Variante agent hors défaut | Déplacer la config MCP/hub dans `.devcontainer/maintainer/devcontainer.json` pour le mainteneur. | devcontainer | NR : le défaut n'a pas de secret. |

### (d) Suite pure portable Linux et macOS

Exigence SLSA : aucune ; vise la preuve de portabilité (une plateforme non testée = UNKNOWN).

| Fichier | Changement | Organe étendu | NR |
|---|---|---|---|
| `.github/workflows/suite-pure.yml` (SP:27-28) | Étendre la matrice : `os: [windows-latest, ubuntu-24.04, macos-latest]`, `fail-fast: false`, **toujours en `--observation`** (SP:42) dans un premier temps pour mesurer ; ne PAS imposer la suite complète. | `suite-pure.yml` existant | NR : la matrice contient les 3 OS ; `--observation` présent tant que le rapport n'est pas calibré. |
| Sous-ensemble de PR (`ci.yml` existant, ou déclencheur `pull_request` de `suite-pure.yml`) | Ajouter un déclencheur `pull_request` vers `main` avec un **sous-ensemble** (ex. marqueur `portable` ou liste dérivée de l'inventaire §2), jamais les ~25 000 tests ; permissions `contents: read`, `persist-credentials: false`, aucun secret. | `forge_suite_pure_portable.py` + `ci_local.py` (liste) | NR : le job PR n'a ni `secrets.` ni `id-token`. |
| `tools/forge_suite_pure_portable.py` | Produire par OS un rapport (passés / échoués / skippés par raison plateforme) en artefact : sortie = tableau « OS → état » avec `NON_TESTE` pour tout ce qui n'a pas tourné. | script existant | `test_ci_suite_pure_ligne_de_commande_nr` étendu. |
| `tests/` marqueurs | Normaliser `skipif(sys.platform != "win32")` pour les tests DPAPI/NSSM/Job Objects/ACL ; marquer les portables. | `tests/conftest.py` existant | NR : chaque test important Windows porte un marqueur. |
| Verrou multiplateforme | Si un lock est exigé : le produire par `uv pip compile --generate-hashes` avec marqueurs `sys_platform` ; le lock py314 reste une photo Windows, étiquetée comme telle. | `requirements-ci.lock` (constat 6) | NR : le lock CI a des `--hash` ; aucun `pywin32` sans marqueur. |

---

## 4. Séquencement

### IMMÉDIAT (sans dépendre de la promotion)
- Doc/lint sans effet de comportement : réécriture de `CONTRIBUTING.md` (b), CODEOWNERS commenté.
- Audit de `cla.yml` (`pull_request_target`) : lecture et NR.
- Relevé des réglages GitHub (rulesets, approbation des PR de forks, secrets pour forks) par l'owner : INCONNUS à lever.
- Matrice observation de `suite-pure.yml` sur Linux/macOS (effet nul sur la sécurité, produit de la mesure).
- `.devcontainer` : retrait du hub privé et des `|| true`.
- Relecture des plages RELEASE:87-203 et 242-610 et de `forge_release_lock.py` pour lever les INCONNU du §1.

### APRÈS PROMOTION privé→public
Le `main` public (be4c4875 du 11/11) ne contient pas les correctifs des 8-9/12 : tout changement de `release.yml`
(job `attest`, vérification consommateur, bundle joint à la Release), de `forge_install_acceptance.py --strict` et
la correction de `CONTRIBUTING` ne prennent effet publiquement qu'à la promotion. Ne PAS tester la provenance sur un
tag réel avant : essayer sur la voie TestPyPI/essai existante. Les verdicts du §1 portent sur CE dépôt, pas sur le
public tel qu'il est : à re-vérifier après promotion.

### REPORTÉ AU 2e MAINTENEUR
- Source L4 (deux personnes de confiance à relire toute modification des branches protégées).
- Double revue obligatoire, CODEOWNERS multiples par domaine.
- Process d'expunging avec Administrateur + 2e personne (Source, Safe Expunging, SHOULD).

---

## 4 bis. Grille SLSA : renvoi

La grille exigence par exigence (Build L1-L3, Source L1-L3, L4 reporté) vit UNIQUEMENT dans
`docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md`, §4 (registre sur la spec v1.2 source). Elle n'est pas dupliquée ici.
Les lectures de ce document sur les copies tronquées de `build-requirements.md` sont caduques : la matrice s'appuie
sur le markdown source de la balise v1.2. Aucun niveau n'est déclaré (règle owner).

---

## 5. Priorités (alignées sur la matrice §7)

1. **P0 : intégrité de la preuve CI** : P0-A `42916ff53`, P0-C `3fff92ff8`, P0-D `48d15ba02` intégrés ; P0-B câblage en
   cours ; P0-A2 isolement de l'écriture de la preuve à faire.
2. **P1 : provenance réelle des artefacts** (wheel, sdist : empreintes, origine) : le job `build` de RELEASE (§3a).
3. **P2 : Build L2** = authentification de la provenance par la plateforme hébergée, distribution, vérification
   consommateur (§3a : job `attest`, `verify-testpypi`, `create-release`). L'authenticité n'est plus reportée.
4. **P3 : évaluation séparée de l'isolation (Build L3)**.
5. Réserve PEP 740 : couvre l'éditeur, pas la fabrication ; jamais présentée comme provenance de build. Le runner
   auto-hébergé n'est pas une racine de confiance SLSA et ne produit aucun artefact attesté.
6. Contribution, devcontainer, suite pure portable (§3b-d) : indépendants, voir §4.