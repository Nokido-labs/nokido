# Contrat des locks et de l'env de certification — enquête P0-2 (10/12/2026)

Enquête mesurée, aucun code ni lock modifié. Correction préalable (apportée par le conseiller) : le « plan conseillé »
collé dans la consigne est **faux** sur trois points : `--env-lock` n'utilise PAS `requirements.nokido_py314.lock`
(il lit `requirements-ci.lock`, `tools/ci_local.py:8392,8396`) ; `forge_ci_lock.py:108` est `hash_lock`, pas un
`pip install` (l'installation est à `:328`) ; les « 12 s » n'ont jamais été mesurés (mesure réelle : 37,6 s).

> **Mise à jour du 10/12/2026 — contrat livré.** Les sections 1, 3, 4 et 5 décrivent l'état **avant** correction et sont
> gardées comme relevé d'enquête. Le lock de l'env isolé n'est plus `requirements-ci.lock` : `--env-lock` nu prend
> `LOCK_ENV_DEFAUT = "requirements.nokido_py314.lock"` (`tools/ci_local.py:8212`), rôle `certification-suite`
> (en-tête du lock), 281 paquets avec empreintes (690 lignes `--hash=sha256`), et `PY` est rebindé sur l'env construit
> (`tools/ci_local.py:8473`). `forge_ci_lock.py:529` passe `--require-hashes` quand le lock porte des empreintes.
> `requirements-ci.lock` reste l'outillage de qualité. Aucune installation réelle de l'env py314 n'a été mesurée ici.

## 1. Lock utilisé par `--env-lock`, visibilité des paquets système (relevé avant correction)

| Élément | Preuve | Verdict |
|---|---|---|
| Lock lu | `tools/ci_local.py:8392` `lire_lock(ROOT/"requirements-ci.lock")`, `:8396` même fichier passé à `assurer_env` | **requirements-ci.lock** (43 paquets) |
| Création de l'env | `tools/forge_ci_lock.py:327` `python -m venv <dossier>` sans `--system-site-packages` | isolé |
| Installation | `forge_ci_lock.py:328` `pip install --no-deps --disable-pip-version-check -r <lock>` (pas de `--require-hashes`) | versions seules |
| Rebind | `ci_local.py:8400-8401` `PY = r["python"]` si état ≠ ECHEC | la suite tourne dans l'env isolé |

Exécution réelle (interpréteur `laforge_py314` 3.14.4, lu seulement : `venv` n'y installe rien ; `network=true`).
Le bac d'exécution n'a pas accès au worktree : code et locks lus depuis le dépôt principal (mêmes 43 paquets).
Racine `sandbox/workspace/tmp/env_lock_p02` du dépôt principal.

| Appel | état | durée | match | clé |
|---|---|---|---|---|
| 1 (construction) | CONSTRUIT | **37,56 s** | CONFORME (43 attendus, 0 manquant, 0 écart, 0 hors lock) | `env-7831dabf497e-py3.14.4` |
| 2 (réutilisation) | REUTILISE | **0,15 s** | CONFORME | idem |

Isolation prouvée : `pyvenv.cfg` = `include-system-site-packages = false` ; `import fastapi` → `ModuleNotFoundError` ;
`sys.prefix != sys.base_prefix` → True ; `import pytest` → 9.0.3.

**Une suite qui importe l'application peut-elle y tourner ? NON.** Ni fastapi ni uvicorn ne sont dans le lock CI
(présents seulement dans `requirements.nokido_py314.lock:66,284`) et 64 fichiers de `tests/` importent
fastapi/uvicorn/starlette (ex. `tests/nr/test_acp_views_csrf_nr.py`). Sous `--env-lock`, ces tests échoueraient à la
collecte : **l'option ne peut pas, en l'état, certifier la suite complète** (FAIL mesuré). Écart déjà noté :
`tools/forge_ci_reference.py` ne transmet pas `--env-lock`.

Nettoyage NON exécuté : l'effacement de l'env jetable a été bloqué par la garde du hub (motif lexical), puis refusé
hors du périmètre de session. **À effacer par l'owner** : `<Nokido>/sandbox/workspace/tmp/env_lock_p02`.

## 2. Rôle des locks — contrat proposé (UN seul)

| Lock | Rôle | Fait foi pour |
|---|---|---|
| `requirements.nokido_py314.lock` (281) | **Env de certification de la suite** : doit contenir l'union de ce que la suite importe (app incluse) ; c'est aussi l'env du hub et le rollback (`forge_ci_lock.py:257`) ; déjà la voie de `suite-pure.yml:37` | `dependency_match` du rejeu certifiant |
| `requirements-ci.lock` (43) | **Outillage de qualité** (bandit, flake8, pip-audit, pytest…) : fermeture des RACINES de `forge_ci_lock.py:38`. Ne certifie pas la suite | env d'audit/lint, pas de `dependency_match` du rejeu |
| Distribution publique | **INCONNU** : aucun lock ni organe identifié ; hors périmètre | — |

Règle : `dependency_match` se juge contre le lock qui a construit l'interpréteur où pytest tourne (déjà le principe
de CI-REPRISE-ENV-001). Donc `--env-lock` doit accepter un lock en paramètre (défaut py314 pour le rejeu certifiant)
au lieu du codage en dur. On NE fusionne PAS les 281 dans le lock CI. Réserve : le lock py314 est gelé sur l'env du
hub, qui peut contenir des paquets de service non requis par la suite ; le réduire à la fermeture des imports de la
suite est une option ultérieure, à mesurer.

## 3. Hashes `--hash=sha256:` multi-plateforme

Source : `https://pypi.org/pypi/<nom>/<version>/json` (`urls[].digests.sha256`), 1 requête par paquet.

| Paquet | Artefacts | sha256 |
|---|---|---|
| pip 26.2.2 | 2 (wheel `py3-none-any`, sdist) | whl `fd7f4dfa8190e014013b9f08f3e973f4e4c26ffd179a204895533a7254813a70` ; tar `3a8e5c800492787f33a4114ef54444546c340df428974ebba17e0fd47e11af2f` |
| pytest 9.0.3 | 2 | whl `2c5efc453d45394fdd706ade797c0a81091eccd1d6e4bccfcd476e2b8e0ab5d9` ; tar `b86ada508af81d19edeb213c681b1d48246c1a91d304c6c81a427674c17eb91c` |
| pyyaml 6.0.3 (compilé) | **73** (42 wheels Windows/any, 39 Linux/any, macOS, s390x…) | cp314 win_amd64 `4a2e8cebe2ff6ab7d1050ecd59c25d4c8bd7e6f400f5f82b96557ac0abafd0ac` ; cp314 manylinux x86_64 `c458b6d084f9b935061bc36216e8a69a7e293a2f1e68bf956dcd9e6cbcd143f5` ; cp314 musllinux x86_64 `5190d403f121660ce8d1d2c1bb2ef1bd05b5f68533fc5c2ea899bd15f4399b35` |

Forme du lock :
```
pyyaml==6.0.3 \
    --hash=sha256:4a2e8cebe2ff6ab7d1050ecd59c25d4c8bd7e6f400f5f82b96557ac0abafd0ac \
    --hash=sha256:c458b6d084f9b935061bc36216e8a69a7e293a2f1e68bf956dcd9e6cbcd143f5
```
Installation : `pip install --no-deps --require-hashes -r <lock>` (pip refuse toute ligne sans hash).

Coût mesuré sur les 43 paquets du lock CI : **43 requêtes, 3,3 s**, **434 artefacts** (max : charset-normalizer 129,
msgpack 91, pyyaml 73), 305 MiB d'artefacts référencés (seules les empreintes sont stockées). Hasher TOUS les
artefacts gonfle le lock (~434 lignes) : recommandé = wheels `cp314`/`py3-none-any` + sdist pour les plateformes
cibles (win_amd64, manylinux/musllinux x86_64), ensemble déclaré en en-tête. Réserves : le pip d'amorçage
`ensurepip` n'est pas vérifié par hash ; `--require-hashes` impose un hash à CHAQUE ligne (lock fermé, `--no-deps`).

## 4. Spécification normative

| id | Exigence | Critère observable | Menace | Organe |
|---|---|---|---|---|
| CI-LOCK-ROLE-001 | Chaque lock MUST déclarer son rôle ; `dependency_match` du rejeu certifiant MUST référencer le lock de l'env réellement utilisé | en-tête `# role:` ; preuve portant `lock_hash` de l'env jugé | certifier avec le mauvais lock | `ci_local.py:8392` (codé en dur) ; en-tête : INCONNU |
| CI-ENV-SUITE-001 | L'env sous `--env-lock` MUST permettre l'import de l'app | `import fastapi` rc=0 dans `_ENV_LOCK["python"]` | suite non collectable / faux vert | `ci_local.py:8388` (FAIL mesuré) |
| CI-ENV-ISOLE-001 | L'env MUST ne pas voir les paquets du système | `include-system-site-packages = false` | dérive silencieuse | `forge_ci_lock.py:327` (OK mesuré) |
| CI-ENV-CACHE-001 | Réutilisation MUST être conditionnée à la conformité | REUTILISE (0,15 s) si CONFORME, sinon reconstruit | env dérivé réutilisé | `forge_ci_lock.py:319-324` (OK) |
| CI-LOCK-HASH-001 | cf. matrice R14 | `--require-hashes` | substitution de distribution | `forge_ci_lock.py:328` (FAIL) |
| CI-LOCK-REF-001 | La voie officielle MUST utiliser l'env lock | `forge_ci_reference` transmet `--env-lock` | rejeu certifié sur env vivant | `tools/forge_ci_reference.py` : INCONNU (aucune occurrence mesurée) |

## 5bis. État après C2 (10/12) : modifications 1, 2 et 5 faites

- 1 : `--env-lock[=FICHIER]`, défaut `requirements.nokido_py314.lock` (`tools/ci_local.py:8617`) ; le préflight, l'env et la preuve lisent le même lock (`_lock_juge`, `:8209,8246,8434,10456`). CI-ENV-SUITE-001 : OK (NR avec lanceur factice).
- 2 : `# role:` dans les deux locks ; `lire_lock` le lit (`forge_ci_lock.py:139`), `rendu_runtime` le ré-émet ; lock sans rôle ou `outillage-qualite` en `--reference` → `ENV_INSUFFISANT` (`ci_local.py:8213,8282,8434`). CI-LOCK-ROLE-001 : OK.
- 5 : `forge_ci_reference.py:93,239` transmet `--env-lock`. CI-LOCK-REF-001 : OK.
- torch `+cpu` : ligne `--extra-index-url https://download.pytorch.org/whl/cpu` dans le lock, relayée à pip (`forge_ci_lock.py:348`). Aucune installation réelle mesurée.
- Les preuves déjà capturées portent le hash du lock CI : elles ne sont pas reprises sous `--env-lock`.
- L'étage `reprise` de `forge_ci_reference` passe `--env-lock` sans `--preflight` : son premier run réel construira l'env (~281 paquets, torch inclus) avant de juger ; durée non mesurée.
- Les locks changent d'octets (`dist_promotion.py:61-62`, `release.yml:662` les listent comme manifestes) : tout scellement par hash du texte est à refaire ; non vérifié ici.
- Modifications 3 et 4 (hashes) : non faites.
- **Complément du 10/12 (remplace la ligne précédente et le numéro de ligne `:8617`)** : 3 et 4 sont présentes dans le code (`forge_ci_lock.py:575` `--hashes`, `:529` `--require-hashes`) ; les 281 lignes de paquet du lock py314 portent des empreintes. `LOCK_ENV_DEFAUT` est à `ci_local.py:8212`.

## 5. Modifications ordonnées (aucune faite ici)

1. `--env-lock[=FICHIER]`, défaut py314 pour le rejeu certifiant (`ci_local.py:8388`). NR+ : lock py314 → `import fastapi` rc=0 ; NR− : lock CI sous suite app → refus `ENV_INSUFFISANT`.
2. En-tête `# role:` dans les deux locks, lu par `lire_lock`. NR+ : rôle présent accepté ; NR− : lock sans rôle refusé.
3. `forge_ci_lock --hashes` : génération depuis PyPI (portée bornée). NR+ : 3 paquets avec empreintes exactes ; NR− : empreinte altérée → pip refuse (lanceur factice).
4. `assurer_env` : `--require-hashes` si le lock porte des hashes (`:328`), refus en mode certifiant sinon. NR+ : drapeau présent ; NR− : lock sans hash en mode certifiant → ECHEC.
5. `forge_ci_reference` transmet `--env-lock` (décision owner). NR+ : argv contient le drapeau ; NR− : absent → verdict non certifiant.
