# Spécification — provenance de bout en bout, CI de référence → release publique (2026-12-13)

État : SPÉCIFIÉ, NON CODÉ. Code après une CI de référence verte. Modules de sécurité en Rust de préférence (owner 13/12).
Sources : audits indépendants `AUDIT_CHAINE_CI_RELEASE_PUBLIQUE_COPILOT_2026-12-13.md` et
`AUDIT_CHAINE_CI_RELEASE_PUBLIQUE_AGY_2026-12-13.md` (convergents) ; contrats `CONTRAT_PROVENANCE_CONTINUE_2026-12-10.md`,
`MATRICE_CONFORMITE_CICD_2026-12-09.md`. Demande owner : « la CI se fasse de bout en bout jusqu'à la release publique ».

## 1. Constat (mesuré)

La release `v0.22.0` existe, mais rien ne relie le SHA certifié localement (`784db6d…`) au snapshot publié (`6329f…`) :
`ci_proof.json` non signé, `release.yml` ne consomme aucune preuve, le pre-push ne la vérifie pas, le snapshot ne
porte le SHA source qu'en texte, `suite-pure --observation` rend 0 même rouge, deux voies miroir aux cibles divergentes.

## 2. Exigences

| ID | Exigence | Critère d'acceptation observable | Menace couverte |
|---|---|---|---|
| PRV-001 | La CI de référence émet une preuve SIGNÉE (`ci_proof`) liant SHA source, verdict, empreinte du plan, verrou d'environnement | preuve modifiée d'un octet ⇒ vérification refusée ; signature d'une autre clé ⇒ refusée | preuve forgée ou altérée |
| PRV-002 | Le pre-push vers `alpha`/`main` refuse un SHA sans preuve PRV-001 verte de ce SHA exact | push d'un SHA non certifié ⇒ refus ; preuve d'un autre SHA ⇒ refus ; preuve verte du SHA ⇒ passe | push non certifié |
| PRV-003 | Un cliquet `NON_MESURE` ou d'état inconnu bloque le push certifiant (jamais « push NON bloqué ») | cliquet injecté en `NON_MESURE` ⇒ refus | faux vert par silence |
| PRV-004 | Le snapshot public porte une ATTESTATION (pas un texte) : SHA source, SHA snapshot, empreinte de la preuve, signature | snapshot sans attestation ou attestation d'un autre SHA ⇒ release refusée | filiation rompue |
| PRV-005 | `release.yml` : jobs `verify-source-proof` et `verify-snapshot-lineage` prérequis de `publish` | preuve absente, non signée, autre SHA, lien non attesté ⇒ `publish` ne tourne pas | publication non certifiée |
| PRV-006 | La suite pure de la chaîne de release est BLOQUANTE (`--observation` réservé au calibrage, hors graphe release) | un test rouge ⇒ release refusée | faux vert d'observation |
| PRV-007 | Une seule voie miroir/release, cible unique `Nokido-labs/nokido` ; l'autre voie retirée ou refusant | toute cible divergente ⇒ refus explicite | publication au mauvais endroit |
| PRV-008 | Le manifeste de release publie séparément « SHA source certifié » et « SHA snapshot testé », et le digest de l'attestation | consommateur : digest recalculé ≠ publié ⇒ refus | substitution d'asset |
| PRV-009 | Le worktree de preuve dispose de ce que ses tests exigent ou les tests le DISENT (skip motivé) ; jamais 13 échecs tardifs | bac non joignable ⇒ skip motivé compté ; aucun `.sandbox_creds missing` en échec | rouge d'environnement lu comme défaut |

## 3. Correspondance avec le code vivant

| Garantie | Organe | Fichier:ligne | État |
|---|---|---|---|
| Émission de la preuve | `forge_ci_proof` | `tools/forge_ci_proof.py:419-432` (JSON non signé) | EXISTE, NON SIGNÉ |
| Signature disponible | `forge_release_lock._sign_provenance` (TPM/HMAC) | `tools/forge_release_lock.py:215-235` | EXISTE, NON LIÉ à la preuve |
| Pre-push | `forge_pre_push_gate.verdict` | `tools/forge_pre_push_gate.py:57-90` | NE VÉRIFIE PAS la preuve |
| Cliquets | `forge_prepush_cliquets.main` | `tools/forge_prepush_cliquets.py:168-196` | FAIL-OPEN sur inconnu |
| Snapshot | `forge_public_mirror` | `tools/forge_public_mirror.py:417-465` | TEXTE, pas d'attestation |
| Publication | `release.yml` `publish` | `.github/workflows/release.yml:700-775` | SANS prérequis de preuve |
| Suite pure | `forge_suite_pure_portable` | `tools/forge_suite_pure_portable.py:94,123` | `--observation` rc 0 |
| Voies miroir | `forge_release_chaine` / `launch_public_mirror` | `tools/forge_release_chaine.py:30` ; `tools/launch_public_mirror.py:17,61` | DIVERGENTES |
| Vérification côté GitHub de la signature | — | — | INCONNU (clé publique à publier, format à choisir) |
| Lien preuve ↔ SHA (instantané T0/T_fin) | `forge_ci_reference.instantane_arbre` | `tools/forge_ci_reference.py:269` | CORRIGÉ 13/12 `1ddb1f028` (NON_MESURE sous LaForgeSbxOffline avant) |
| Enveloppe de signature | `forge_signature_hub.emettre_jws` / `verifier_jws` | `app/forge_signature_hub.py:181-226` | EXISTE (ES256, `typ` figé à `at+jwt`) |

## 3 bis. PRV-001 — conception retenue (13/12, owner « conforme à ce qui est tranché »)

Contraintes déjà tranchées : matrice `docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md` SLSA-BUILD-UNFORGE-001 (preuve
signée dans le plan de contrôle, hors du code exécuté), SLSA-BUILD-SECRET-001 / SEC-SECRET-001 (le build ne lit
jamais la clé), INTOTO-SEP-001 (générateur distinct de l'exécutant) ; §5 ci-dessous et règle owner 13/12 : nouveau
module de sécurité en Rust.

| Id | Exigence | Critère d'acceptation observable |
|---|---|---|
| PRV-001-SIG | Le HUB (plan de contrôle) signe ; jamais le compte de la CI (`LaForgeSbx*`). Clé = identité `HUB` de `forge_signature_hub` (TPM, sinon coffre réservé, origine DITE) ; aucune clé nouvelle lisible du bac | une tentative de signature depuis le compte de la CI ⇒ refus ; la clé n'est lisible par aucun compte `LaForgeSbx*` |
| PRV-001-PRE | Avant de signer, le hub REVÉRIFIE : `certifie(m)` vrai ; `target_sha` = HEAD de l'instantané T_fin ; arbre `INCHANGE` ; verdict recalculé des JUnit (`verdict_recalcule`) = verdict déclaré | une seule de ces conditions fausse ou `NON_MESURE` ⇒ aucune signature, motif nommé |
| PRV-001-TYP | JWS compact ES256, `typ` = `nokido-ci-proof+jwt` (RFC 8725 §3.11), exigé à la vérification | un `at+jwt` (jeton d'accès) présenté comme preuve ⇒ refus ; une preuve présentée comme jeton d'accès ⇒ refus |
| PRV-001-LIEN | Charge : `sha`, `verdict`, `test_plan_hash`, `ci_contract_hash`, `environment_fingerprint`, `dependency_lock_hash`, `arbre`, `execution_id`, `proof_sha256` = SHA-256 des OCTETS de `ci_proof.json`, `iat` | `ci_proof.json` modifié d'un octet ⇒ vérification refusée ; preuve d'un autre SHA ⇒ refusée |
| PRV-001-VER | Vérificateur = module Rust (modèle `rust_ext/forge_bm25`), clé publique seule (JWK, `kid` RFC 7638), multi-OS ; repli Python `verifier_jws` DIT, jamais silencieux | signature d'une autre clé ⇒ refus ; `alg` ≠ ES256 ⇒ refus ; résultat identique Rust/Python sur le même jeu de vecteurs |
| PRV-001-PUB | La JWK publique `HUB` est versionnée dans le dépôt (pour pre-push et GitHub) | `kid` du jeton absent du fichier versionné ⇒ refus |

### Revue vérifiée + tour d'experts (13/12 ~13 h 30)

Avis AGY `800793efd` (« GO sans condition ») VÉRIFIÉ par relecture et par attaque (`job_47ed27c40b0b`) : 16/22 renvois
exacts (6 décalés de 1-3 lignes, contenu juste) ; `search_recent` tient 13 entrées hostiles ; **TOCTOU manqué** (sha
4444… vérifié, 9999… signé) -> corrigé `7f369d335` ; « journal canonique = sûr » **incomplet** (voir S2). Une revue
déléguée est un SIGNAL : la vérification par attaque fait partie de la revue.

| Angle | Constat | Action | Statut |
|---|---|---|---|
| Sécurité S1 | double lecture de `ci_proof.json` (vérifié ≠ signé) | une seule lecture, `signer(octets=)` | CORRIGÉ `7f369d335` |
| Sécurité S2 | `ci_proof.json`, JUnit et `ci_reference_runs.jsonl` sont écrits par le compte de la CI ; le hub vérifie l'IDENTITÉ (sha, arbre git recalculé) et la COHÉRENCE (`certifie`), pas l'exécution | niveau atteint = SLSA Build **L2** (provenance signée par le plan de contrôle) ; **L3 non revendiqué** (exécuteur isolé et infalsifiable) | DIT |
| Sécurité S3 | `signer_preuve_ci` accepte un `ci_proof.json` n'importe où | restreindre à `racine_preuves_workflow()` | À FAIRE (avec F2) |
| Sécurité S4 | rotation de la clé HUB : JWKS versionné périmé ⇒ preuves refusées (fail-closed) | procédure : ajouter la nouvelle clé, garder l'ancienne pour les preuves passées | À ÉCRIRE |
| Sécurité S5 | une même clé HUB signe jetons OAuth et preuves (séparées par `typ`) | identité dédiée `CI` envisageable ; gardée HUB (spec) | NOTÉ |
| Sécurité S6 | `signer_run` : `ci_proof.json` JSON valide mais NON-objet (liste, chaîne) levait `AttributeError` (rattrapé par le registre : non signé, motif opaque) | refus nommé « n'est pas un objet JSON » ; NR `test_preuve_json_non_objet_refusee_sans_exception` | CORRIGÉ (revue Copilot web 13/12) |
| SRE F1 | les refus de `_derouler` (audit pip rc=3, garde-pure rc=6/7, CHANGELOG rc=8) tombent AU LANCEMENT | `--pre-vol` : pré-CI (docs, spec, changelog `--ecrire`) + ces gardes, sans lancer la suite, AVANT le GO | FAIT `bfe961498` |
| SRE F2 | signature manuelle (retrouver `run_id` et chemin) | TERMINAL porte le chemin de `ci_proof.json` ; le hub signe à la réconciliation du job `ci` (plan de contrôle) ; un seul geste = GO | À FAIRE (restart-hub) |
| SRE F3 | plusieurs veilleurs/étapes | un veilleur `--job` dont le bilan dit verdict `certifie` + chemin du `.jws` | avec F2 |
| Audit A1 | vérification seulement en Python appelé à la main | CLI `forge_ci_proof.py --verifier <ci_proof.json>` (JWKS versionné) pour pre-push et tiers ; Rust ensuite | À FAIRE |
| Juriste | horodater le JWS (sha + empreinte de la preuve), jamais le code | PRV-TSA inchangé ; SHA du dépôt INPI à fournir | OUVERT owner |
| DX | schéma de l'outil `hub` en cache côté client | `preuve`/`run_id` visibles à la prochaine session | NOTÉ |

### PRV-TSA — date certaine de chaque SHA certifié (owner 13/12 : « invariant certifiant », codé APRÈS PRV-001)

Menace couverte : contestation de l'antériorité d'une version postérieure au dépôt INPI de l'owner. Le dépôt INPI date
ce qui a été déposé ; la chaîne des parents git relie toute version à ce commit ; il manque une date CERTAINE et
OPPOSABLE pour chaque version ultérieure.

| Id | Exigence | Critère d'acceptation observable |
|---|---|---|
| PRV-TSA-001 | Chaque `ci_proof.jws` signé reçoit un jeton d'horodatage RFC 3161 d'un prestataire QUALIFIÉ eIDAS (art. 41-42) sur le SHA-256 du JWS ; seule l'empreinte sort, jamais le code | jeton `.tsr` vérifié (chaîne du prestataire, empreinte = SHA-256 du JWS) ; prestataire non qualifié ou empreinte différente ⇒ refus |
| PRV-TSA-002 | Le lien d'ascendance au commit déposé à l'INPI est PROUVÉ (`git merge-base --is-ancestor <sha_inpi> <sha>`) et porté par la preuve | SHA hors de la descendance ⇒ marqué `HORS_LIGNEE`, jamais rattaché |
| PRV-TSA-003 | Empreinte SHA-256 de l'arbre en plus du SHA-1 git (collisions SHA-1) | arbre modifié à SHA-1 égal ⇒ détecté par l'empreinte SHA-256 |

INCONNU à trancher avant codage : SHA du dépôt INPI (le dépôt contient-il un SHA ou seulement des fichiers ?),
prestataire d'horodatage qualifié (liste de confiance UE), conservation des jetons. Valeur juridique : avis d'un
conseil en propriété intellectuelle, hors de cette spécification.

Hors PRV-001 (suite) : déclenchement automatique de la signature à la fin d'un job `ci` (plan de contrôle =
`forge_job_runner`), PRV-002 (pre-push), PRV-005 (GitHub).

## 4. Preuve d'effet attendue

NR positif ET négatif par exigence (colonne critère) ; puis mesure réelle : une release d'essai sur un tag de test
où (a) une preuve valide passe jusqu'à `publish`, (b) une preuve d'un autre SHA est refusée avant `publish`.

## 5. Ordre de réalisation (après CI verte)

1. PRV-009 (fait en partie le 13/12 : skip motivé des tests du bac réel).
2. PRV-001 (signature de la preuve, module Rust) puis PRV-002/003 (pre-push).
3. PRV-004/008 (attestation du snapshot et manifeste), puis PRV-005/006 (workflow) sur un tag d'essai.
4. PRV-007 (voie unique) ; geste owner pour retirer l'ancienne cible.
