# Audit OpenSSF Best Practices — niveau Passing (lecture seule), 2026-12-09

Périmètre : dépôt de développement `alpha` (matrice R9.1) et dépôt public https://github.com/Nokido-labs/nokido (branche `main`).
Aucun fichier modifié hors ce rapport, aucun badge, aucun push. Aucun badge n'est revendiqué.

## 0. Limites de cet audit (à lire d'abord)
- Limites levées : compte 67 = 43 MUST + 10 SHOULD + 14 SUGGESTED confirmé sur l'extrait compact de `criteria.yml` (drapeaux na_allowed / met_url_required inclus) ; copie publique anonyme (09/12 ~17 h) lue : `resume.json` (25 commits, 12 releases, 13 tags, longueur des corps de Releases), `arbre.txt` (8 070 chemins), README, CONTRIBUTING, CHANGELOG, SECURITY, CODE_OF_CONDUCT, LICENSE, CODEOWNERS et 5 workflows.
- Lot 3 (copie publique du 09/12, lue en lecture seule) : corps des 12 Releases, Makefile, `.pre-commit-config.yaml`, règles semgrep, `.gitleaks.toml`, `release.yml`, `suite-pure.yml`, pages wiki 01/02/06/07, ainsi que les 4 modules de cryptographie (début des fichiers). Résultat : 24 → 37 MET, 3 UNMET, 1 N/A, 26 UNKNOWN restants.
- Limites restantes : les 4 modules de cryptographie ne sont lus que sur leur début (aucun balayage complet du dépôt) ; `README_part*` sont des extraits, `CHANGELOG.md` n'a pas été relu ; l'historique public des commits n'a pas été scanné pour les secrets ; `pyproject.toml` n'a pas été relu. Le N/A de crypto_password_storage reste à confirmer à l'auto-déclaration.
- Réglages non visibles publiquement (signalement privé de vulnérabilité, 2FA, protection de branche) : UNKNOWN, non devinés. Critères d'auto-déclaration (know_*, crypto_*) : UNKNOWN jusqu'à décision owner.
- Les « Met » de la matrice R9.1 étaient des preuves alpha ; seules celles confirmées sur la copie publique sont passées MET.

## 1. Table des 67 critères
Légende : MET, UNMET, UNKNOWN, N/A (un seul retenu : crypto_password_storage). Preuve alpha = fichier cité en matrice R9.1 (sha alpha non épinglé ici). URL publique = https://github.com/Nokido-labs/nokido.

| Critère | Niveau | Statut | Preuve / écart |
|---|---|---|---|
| description_good | MUST | MET | copie publique `README.md`, en-tête : « A local-first runtime that lets local models, cloud providers and coding agents work as one organism » |
| interact | MUST | MET | `CONTRIBUTING.md` public, « Pull request workflow » ; Issues et Discussions actifs (`resume.json` : has_issues, has_discussions) |
| contribution | MUST | MET | https://github.com/Nokido-labs/nokido/blob/main/CONTRIBUTING.md (« Quick start », « Pull request workflow ») |
| contribution_requirements | SHOULD | MET | https://github.com/Nokido-labs/nokido/blob/main/CONTRIBUTING.md : « The 11 rules », « Commit message conventions », « Code style » |
| floss_license | MUST | MET | API GitHub : licence AGPL-3.0 détectée |
| floss_license_osi | SUGGESTED | MET | AGPL-3.0 approuvée OSI (connaissance générale ; liste OSI non relue dans la norme servie) |
| license_location | MUST | MET | licence détectée par GitHub à partir du fichier LICENSE du dépôt public |
| documentation_basics | MUST | MET | https://github.com/Nokido-labs/nokido/blob/main/README.md (« In one minute », « Project status », lien vers `docs/README_complet.md`) ; https://github.com/Nokido-labs/nokido/blob/main/docs/wiki/01-Installation.md (prérequis, trois chemins d'installation) ; https://github.com/Nokido-labs/nokido/blob/main/docs/wiki/02-Quick-Start.md (premier appel). Réserve : les pages wiki portent `status: draft` |
| documentation_interface | MUST | MET | https://github.com/Nokido-labs/nokido/blob/main/docs/wiki/06-Hub-API-Reference.md (outils MCP JSON-RPC 2.0 sur `/mcp`, paramètres par outil, points REST sur :8766) ; https://github.com/Nokido-labs/nokido/blob/main/docs/wiki/20-Modules-Reference.md (référence générée des modules). N/A non retenu |
| sites_https | MUST | MET | dépôt GitHub et page d'accueil https://pypi.org/project/nokido-agent/ en HTTPS |
| discussion | MUST | MET | Issues et Discussions actifs sur le dépôt public (API) |
| english | SHOULD | MET | `SECURITY.md` public et description du dépôt en anglais |
| maintained | MUST | MET | `resume.json` : 25 commits de 2026-09-30 à 2026-11-11, 12 releases, 0 ticket ouvert ; dernière activité 28 jours avant l'audit, projet non déclaré abandonné |
| repo_public | MUST | MET | `private:false` (API) |
| repo_track | MUST | MET | dépôt git public |
| repo_interim | MUST | UNMET | voir §2 |
| repo_distributed | SUGGESTED | MET | git |
| version_unique | MUST | MET | tags uniques `v0.20.x`, `v0.21.0` (API tags) |
| version_semver | SUGGESTED | MET | 13 tags publics au format x.y.z (`resume.json` : `v0.21.0`, `v0.20.17`…) ; le critère accepte le format sans déclaration |
| version_tags | SUGGESTED | MET | tags publics `v0.21.0`, `v0.20.17`… (API tags) |
| release_notes | MUST | UNMET | corps des 12 Releases lus. Résumé lisible des changements majeurs : v0.20.4, v0.20.5, v0.20.8, v0.20.9 (https://github.com/Nokido-labs/nokido/releases/tag/v0.20.9) et note de remplacement d'asset en v0.20.12. Sans résumé : v0.20.10, v0.20.11, v0.20.14, v0.20.15, v0.20.16, v0.20.17, v0.21.0 (https://github.com/Nokido-labs/nokido/releases/tag/v0.21.0) : seulement « Tracabilite » et lien « Full Changelog » (comparaison de tags). Le critère vise chaque release |
| release_notes_vulns | MUST | N/A | Correction owner 09/12 : le critère « applies only to the project results, not to its dependencies » et prescrit « If there have been no publicly known vulnerabilities, choose N/A ». Les correctifs de v0.20.4 (PyJWT) et v0.20.9 (pypdf, GitPython) sont des DÉPENDANCES. Vulnérabilités publiées visant Nokido lui-même, mesurées le 09/12 15 h 33 : 0 advisory publié du dépôt `Nokido-labs/nokido`, 0 avis OSV PyPI (`nokido`, `nokido-agent`), 0 avis dans la base mondiale GitHub (pip). Justification N/A : aucune vulnérabilité d'exécution publiquement connue du projet. À réévaluer à chaque release. |
| report_process | MUST | MET | https://github.com/Nokido-labs/nokido/blob/main/CONTRIBUTING.md, « Reporting bugs » (gabarits Issues, bug / feature / security) |
| report_tracker | SHOULD | MET | GitHub Issues actif (`resume.json` : has_issues) |
| report_responses | MUST | UNKNOWN | 0 ticket ouvert ; délais de réponse non copiés |
| enhancement_responses | SHOULD | UNKNOWN | idem |
| report_archive | MUST | MET | https://github.com/Nokido-labs/nokido/issues : Issues publics, consultables et recherchables par nature de la plateforme |
| vulnerability_report_process | MUST | MET | `SECURITY.md` public, « Reporting a Vulnerability » |
| vulnerability_report_private | MUST | UNKNOWN | https://github.com/Nokido-labs/nokido/blob/main/SECURITY.md désigne le signalement privé GitHub ; l'activation du réglage n'est pas publique |
| vulnerability_report_response | MUST | UNKNOWN | `SECURITY.md` promet 72 h ; aucun signalement mesurable publiquement ; N/A non établi |
| build | MUST | MET | https://github.com/Nokido-labs/nokido/blob/main/.github/workflows/release.yml (job `build` : `uv build`, `twine check`, horodatage reproductible `SOURCE_DATE_EPOCH`) ; https://github.com/Nokido-labs/nokido/blob/main/Makefile (`install`, `hub`, `test`, `lint`) |
| build_common_tools | SUGGESTED | MET | `release.yml` : uv, `twine`, `pip` ; `Makefile` : make, pip (outils usuels de l'écosystème Python) |
| build_floss_tools | SHOULD | MET | uv, setuptools (cité dans `release.yml`), twine, pip, make, ruff, mypy : tous FLOSS |
| test | MUST | MET | suite publique sous `tests/` (`arbre.txt` : plus de 3 000 fichiers `tests/nr/test_*.py`), licence AGPL ; appel standard https://github.com/Nokido-labs/nokido/blob/main/Makefile (`make test` : `pytest tests/`) ; le critère n'exige pas l'intégration continue |
| test_invocation | SHOULD | MET | `CONTRIBUTING.md` public, « Pull request workflow » étape 7 : `pytest -m unit` |
| test_most | SUGGESTED | UNKNOWN | couverture non mesurée |
| test_continuous_integration | SUGGESTED | UNKNOWN | `suite-pure.yml` : déclenché sur `essai/**` et à la demande, pas sur les PR ; rc forcé à 0 : non tranché |
| test_policy | MUST | MET | `CONTRIBUTING.md` public, étape 4 « Add tests » : tout nouveau module `app/forge_*.py` exige un test unitaire |
| tests_are_added | MUST | UNKNOWN | historique public aplati en instantanés (§2) : non démontrable ; nécessite l'historique alpha |
| tests_documented_added | SUGGESTED | MET | `CONTRIBUTING.md` public, étape 4 « Add tests » |
| warnings | MUST | MET | https://github.com/Nokido-labs/nokido/blob/main/Makefile (`make lint` : `ruff check app/ tools/ --select=E,F,W` + `mypy app/`) ; https://github.com/Nokido-labs/nokido/blob/main/.pre-commit-config.yaml (hooks `ruff`, `ruff-format`). Aucun workflow public ne les lance |
| warnings_fixed | MUST | UNKNOWN | outils présents, mais aucun rapport de lint ni exécution publique ; le pre-commit tourne sur le poste des contributeurs (non observable) ; N/A non retenu |
| warnings_strict | SUGGESTED | UNMET | lint limité à `E,F,W` ; `mypy --ignore-missing-imports --no-strict-optional` : configuration volontairement non stricte (Makefile) |
| know_secure_design | MUST | UNKNOWN | auto-déclaration owner requise |
| know_common_errors | MUST | UNKNOWN | auto-déclaration owner requise |
| crypto_published | MUST | MET | algorithmes publiés : EdDSA/Ed25519 (RFC 8037) et HS256 dans https://github.com/Nokido-labs/nokido/blob/main/app/forge_auth_jwt.py ; ES256 (ECDSA P-256, JWS RFC 7515, empreinte RFC 7638) dans https://github.com/Nokido-labs/nokido/blob/main/app/forge_signature_hub.py ; HMAC-SHA256 et `secrets` dans https://github.com/Nokido-labs/nokido/blob/main/app/forge_auth_tokens.py ; coffre DPAPI/Keychain/libsecret : https://github.com/Nokido-labs/nokido/blob/main/app/forge_secrets.py. Les 4 modules sont dans `arbre.txt` |
| crypto_call | SHOULD | MET | primitives appelées dans la bibliothèque `cryptography` (Ed25519, ECDSA) et la stdlib `hmac`/`hashlib`/`secrets` ; aucune primitive réimplémentée (seule l'enveloppe JWT est écrite à la main) |
| crypto_floss | MUST | MET | `cryptography` et la stdlib Python sont FLOSS ; coffre : DPAPI (Windows) mais Keychain/libsecret sur macOS/Linux (wiki 02, 07) ; ES256 a un repli logiciel sans TPM (`forge_signature_hub.py`) |
| crypto_keylength | MUST | UNKNOWN | Ed25519 (256 bits) et P-256 conformes ; longueur du secret HMAC `LAFORGE_JWT_SECRET` et de la clé persona non imposée ni lue dans les 4 modules (valeur au coffre, jamais affichée) ; minimum « clé de hachage 224 bits » non prouvé |
| crypto_working | MUST | UNKNOWN | début des 4 modules lu : SHA-256, HMAC-SHA256, Ed25519, ECDSA P-256, aucun MD5/SHA-1/DES vu ; l'absence sur tout le dépôt n'est pas prouvée (pas de balayage complet) |
| crypto_weaknesses | SHOULD | UNKNOWN | idem ; HS256 reste accepté « en transition » (`LAFORGE_JWT_HS256_ACCEPTE`, défaut 1) : algorithme sain, mais clé symétrique partagée |
| crypto_pfs | SHOULD | UNKNOWN | aucun accord de clés dans les 4 modules ; transports réseau (TLS, tunnels) hors des sources fournies |
| crypto_password_storage | MUST | N/A | N/A autorisé : le hub authentifie des identités d'agent par jeton (`FORGE_TOKEN_<AGENT>` au coffre, comparaison `hmac.compare_digest`) ou signature TPM, et refuse les appels anonymes (wiki 02) ; aucun mot de passe d'utilisateur stocké ni haché dans les sources lues. À confirmer à l'auto-déclaration |
| crypto_random | MUST | MET | `secrets.token_hex` pour les `jti` (`forge_auth_tokens.py`) ; clé P-256 générée par `cryptography` (`ec.generate_private_key`, CSPRNG système) dans `forge_signature_hub.py`. Aucun `random` non cryptographique relevé dans les passages lus |
| delivery_mitm | MUST | MET | livraison en HTTPS : https://pypi.org/project/nokido-agent/, https://github.com/Nokido-labs/nokido/releases/tag/v0.21.0, publication PyPI par Trusted Publishing OIDC (`release.yml`) |
| delivery_unsigned | MUST | MET | empreintes `SHA256SUMS.txt` jointes à chaque Release, servies en HTTPS (https://github.com/Nokido-labs/nokido/releases/tag/v0.21.0) ; octets de la wheel comparés à PyPI dans le run. Aucune signature d'artefact (non exigée ici) |
| vulnerabilities_fixed_60_days | MUST | UNKNOWN | `release.yml` (job `audit-deps`, pip-audit) bloque le tag si un correctif existe ; v0.20.9 : 38 → 2 failles connues, les 2 restantes sans correctif publié ; état courant de la base de vulnérabilités non consulté (aucun réseau) |
| vulnerabilities_critical_fixed | SHOULD | UNKNOWN | idem |
| no_leaked_credentials | MUST | UNKNOWN | https://github.com/Nokido-labs/nokido/blob/main/.gitleaks.toml (règles par défaut étendues, allowlists templates/`docs/*.md`/JS minifié) et hook gitleaks du pre-commit ; `.gitleaksignore` : 177 empreintes de l'historique privé alpha (rotées) ; historique public (instantanés) jamais prouvé scanné ; la v0.20.4 annonce un scan de secrets fail-closed du promoteur, sans rapport public |
| static_analysis | MUST | UNKNOWN | outils disponibles (ruff, mypy, règles semgrep, gitleaks), mais aucun workflow public ne les lance avant release : `release.yml` n'exécute que `twine check` et pip-audit (analyse de dépendances), `suite-pure.yml` des tests. « Disponible » n'est pas « appliqué avant release » |
| static_analysis_common_vulnerabilities | SUGGESTED | UNKNOWN | règles semgrep ciblent `os.system`, `shell=True`, `eval/exec`, clés codées en dur (`.semgrep/rules.yaml`), mais non appliquées publiquement |
| static_analysis_fixed | MUST | UNKNOWN | aucun résultat d'analyse publié ; N/A non retenu |
| static_analysis_often | SUGGESTED | UNKNOWN | aucun workflow public d'analyse statique |
| dynamic_analysis | SUGGESTED | UNKNOWN | aucune preuve |
| dynamic_analysis_unsafe | SUGGESTED | UNKNOWN | code Rust : N/A non établi |
| dynamic_analysis_enable_assertions | SUGGESTED | UNKNOWN | aucune preuve |
| dynamic_analysis_fixed | MUST | UNKNOWN | N/A autorisé si aucune analyse dynamique ; non établi |

## 2. repo_interim (traité à part)
Texte du critère : le dépôt source DOIT inclure des versions intermédiaires pour relecture entre les publications, et NE DOIT PAS ne contenir que des versions finales.
Faits :
- `MIRROR.md` (alpha) : « Each release is one curated snapshot commit; history is flattened on purpose ».
- Public : le tag `v0.21.0` pointe sur d3f6130 (« v0.21.0 — Nokido distribution snapshot », « Curated snapshot of source 15439d4… ») ; `main` est 1 commit devant (be4c487, bot, 2026-11-11, changement de README). Chaque tag correspond à un commit distinct (ex. 804fe90 pour v0.20.17).
- Les SHA cités dans `CHANGELOG.md` appartiennent au dépôt privé et ne se résolvent pas publiquement (MIRROR.md §4).
Conclusion : UNMET. Le dépôt public ne contient que des instantanés de version et un commit de bot, aucune version intermédiaire relisable. Confirmation sur les 25 commits de `resume.json` (2026-09-30 → 2026-11-11) : 13 commits de `user` intitulés « vX.Y.Z — Nokido distribution snapshot / Curated snapshot of source <sha> » (dont deux pour v0.20.13 le même jour, toujours des instantanés) et 12 commits de `github-actions[bot]` « docs(readme): pip install nokido-agent==X.Y.Z ». Intervalles de 2 h à 11 jours, un instantané par version : aucun commit intermédiaire entre publications. UNMET confirmé, sans réserve de pagination (commits_total = 25). Écart : exposer un historique intermédiaire public — décision owner, pas du code seul.

## 3. Décompte
| Niveau | MET | UNMET | UNKNOWN | N/A |
|---|---|---|---|---|
| MUST (43) | 25 | 2 | 14 | 2 |
| SHOULD (10) | 6 | 0 | 4 | 0 |
| SUGGESTED (14) | 6 | 1 | 7 | 0 |
| Total (67) | 37 | 3 | 25 | 2 |

Bloquant Passing : tous les MUST doivent être MET (ou N/A autorisé et justifié). Écarts détaillés au §5. Aucun niveau ni badge n'est revendiqué.

## 5. Écarts exacts vers Passing
MUST UNMET (2) :
- repo_interim : exposer publiquement un historique intermédiaire relisable entre publications (décision owner sur la politique de miroir ; pas du code seul).
- release_notes : rédiger un résumé lisible des changements majeurs dans le corps de v0.20.10, .11, .14, .15, .16, .17 et v0.21.0 (geste : éditer les Releases ou faire écrire ce résumé par le workflow `create-release`, qui n'ajoute aujourd'hui que « Tracabilite » et les notes auto-générées).

MUST UNKNOWN (15), par geste requis :
- Réglage GitHub (geste owner) : vulnerability_report_private (activer « Private vulnerability reporting ») ; vulnerability_report_response (aucun signalement public mesurable, justifier N/A ou répondre dans les délais) ; report_responses (preuve de réponses aux tickets).
- Notes de sécurité : release_notes_vulns est N/A justifié (aucune vulnérabilité publique du projet ; les correctifs cités sont des dépendances, hors périmètre du critère). Bonne pratique conservée : nommer les mises à jour de dépendances de sécurité comme telles dans les notes.
- Preuves publiques à produire : warnings_fixed (lancer ruff/mypy dans un workflow public et publier le résultat) ; static_analysis, static_analysis_fixed (workflow public appliquant Semgrep et/ou ruff avant le tag, puis correction des résultats) ; tests_are_added (historique alpha) ; no_leaked_credentials (scan gitleaks de l'historique public et rapport) ; vulnerabilities_fixed_60_days (audit des dépendances à date, consultation du suivi de vulnérabilités).
- Cryptographie : crypto_keylength (documenter ou imposer la longueur minimale des secrets HMAC, 224 bits ou plus) ; crypto_working (balayage complet du dépôt : MD5, SHA-1, DES, RC4).
- Auto-déclaration owner sur bestpractices.dev (jamais devinés) : know_secure_design, know_common_errors ; dynamic_analysis_fixed (N/A possible sans analyse dynamique).
- Confirmer à l'auto-déclaration : crypto_password_storage, passé N/A (aucun mot de passe d'utilisateur dans les sources lues).

SHOULD UNKNOWN (4) : enhancement_responses, crypto_weaknesses, crypto_pfs, vulnerabilities_critical_fixed. SUGGESTED UNMET (1) : warnings_strict (lint non strict, choix). SUGGESTED UNKNOWN (7) : test_most, test_continuous_integration (`suite-pure.yml` ne tourne que sur `essai/**` et à la demande, rc forcé à 0), static_analysis_common_vulnerabilities, static_analysis_often, dynamic_analysis, dynamic_analysis_unsafe, dynamic_analysis_enable_assertions.

## 6. Transitions du lot 3 (24 MET / 1 UNMET / 42 UNKNOWN → 37 / 3 / 26, 1 N/A)
Les 42 UNKNOWN de départ sont tous tranchés ou motivés. 16 sont sortis d'UNKNOWN ; 26 restent UNKNOWN pour un motif précis, car la preuve publique n'existe pas ou n'est pas lisible hors ligne.

| Critère | Avant | Après | Justification (source lue) |
|---|---|---|---|
| documentation_basics | UNKNOWN | MET | README (3 parties), wiki 01 Installation et 02 Quick-Start |
| documentation_interface | UNKNOWN | MET | wiki 06 Hub API, wiki 20 Modules Reference |
| release_notes | UNKNOWN | UNMET | corps des 12 Releases : 7 sans résumé (v0.20.10, .11, .14, .15, .16, .17, v0.21.0) |
| build, build_common_tools, build_floss_tools | UNKNOWN | MET | `release.yml` (`uv build`, `twine check`), Makefile |
| test, test_invocation | UNKNOWN | MET | Makefile `make test`, CONTRIBUTING étape 7 |
| warnings | UNKNOWN | MET | Makefile `make lint` (ruff, mypy), `.pre-commit-config.yaml` |
| warnings_strict | UNKNOWN | UNMET | lint limité à `E,F,W`, mypy non strict |
| crypto_published, crypto_call, crypto_floss, crypto_random | UNKNOWN | MET | lecture des 4 modules : Ed25519, ES256, HMAC-SHA256, `secrets`, bibliothèque `cryptography` |
| crypto_password_storage | UNKNOWN | N/A | aucun mot de passe d'utilisateur stocké (jetons d'agent et signatures) ; à confirmer par l'owner |
| delivery_mitm, delivery_unsigned | UNKNOWN | MET | HTTPS, `SHA256SUMS.txt`, Trusted Publishing |

Les 26 UNKNOWN restants relèvent de trois causes : réglage GitHub non public (vulnerability_report_private, vulnerability_report_response, report_responses, enhancement_responses) ; absence de workflow public d'analyse (static_analysis*, warnings_fixed, dynamic_analysis*, test_continuous_integration, no_leaked_credentials, vulnerabilities_*) ; auto-déclaration owner (know_secure_design, know_common_errors) ou balayage complet non fait (crypto_working, crypto_keylength, crypto_weaknesses, crypto_pfs). Aucun n'est deviné.

## 4. Silver et Gold (évaluation séparée, non auditée critère par critère)
Structurellement bloquants (ni code ni documentation) : facteur bus ≥ 2 et deux contributeurs significatifs non associés (un seul mainteneur) ; revue humaine par une autre personne d'au moins 50 % des modifications ; authentification à deux facteurs des contributeurs (Gold), non visible publiquement.
Résolubles par code ou documentation : en-têtes de licence/copyright par fichier, couverture de tests, build reproductible, documents de conception et de gouvernance. Une procédure de succession documentée ne remplace pas un second mainteneur.
Faisabilité : Silver improbable tant que le contributeur unique subsiste ; Gold exclu pour la même raison. Les critères Silver/Gold n'ont pas été relus dans `criteria.yml` : liste indicative.
