# MATRICE DE CONFORMITÉ CI/CD — Référentiel d'exigences traçables (2026-12-09)

Ce document est un référentiel d'exigences (doc seule, aucun code, aucun pytest, aucun réseau). Les parties
« Annexes » (§A à §8, ci-dessous) conservent l'audit antérieur ; les exigences vivent dans les parties R0 à R7.
**Aucun niveau SLSA n'est revendiqué.** Objectif de conformité : **SLSA Build L3** (plus haut niveau défini en v1.2 :
L0-L3). Objectif d'ingénierie distinct : profil « Nokido Build L4-ready ».

## R0. Conventions (RFC 2119 + RFC 8174)

- Seuls les mots-clés en MAJUSCULES **MUST, MUST NOT, SHOULD, SHOULD NOT, MAY** ont un sens normatif (RFC 8174) ; en
  minuscules ils sont du langage courant.
- Chaque exigence porte UNE modalité explicite. Une phrase vague (« devrait protéger ») n'est pas une exigence.
- Statuts : PASS / FAIL / UNKNOWN / NOT_APPLICABLE. Un MUST non vérifié n'est JAMAIS PASS ; UNKNOWN reste UNKNOWN ; un
  SHOULD dérogé garde sa justification (colonne `exception_policy`) ; un niveau n'est revendiqué que si TOUS ses MUST
  sont PASS.
- Sources (copies locales, section citée ; non lisible = UNKNOWN) : SLSA v1.2 (`build-requirements.md`,
  `build-provenance.md`, `source-requirements.md`), RFC 2119, RFC 8174, SLSA v0.1 Requirements, SLSA v1.2
  future-directions.

## R1. Quatre catégories DISTINCTES

1. **Normatif actuel — SLSA v1.2 Build L1-L3 et Source L1-L3** : seules exigences officielles, seules à fonder un
   niveau revendiqué (préfixe `SLSA-`).
2. **Objectif d'ingénierie « Build L4-ready »** (préfixe `L4R-`) : dépendances intégralement verrouillées,
   herméticité, reproductibilité, provenance complète. **AUCUN niveau officiel Build L4 n'existe en v1.2** : il n'est
   jamais revendiqué ni présenté comme une certification SLSA.
3. **Sécurité de la plateforme** (préfixe `SEC-`) : inspirée des Common Requirements de SLSA v0.1 (Security, Access,
   Superusers), ex-niveau 4 de v0.1 ; base POSSIBLE d'un futur Platform Operations Track (future-directions), PAS une
   obligation actuelle de Build L3 ni L4. Inapplicable aujourd'hui : l'approbation multipartite (un seul mainteneur) ⇒
   exception documentée, statut honnête (NOT_APPLICABLE ou UNKNOWN, jamais PASS par défaut).
4. **Règles de rédaction** : section R0.

Trois propriétés SÉPARÉES : (a) Build L3 démontré ; (b) L4-ready ; (c) proprioception (Nokido vérifie, conserve, refuse
la promotion si la preuve manque, préfixe `PROOF-`). Une provenance signée ne prouve pas la reproductibilité ; deux
builds identiques ne prouvent pas la confiance du constructeur. `ci_proof.json` décrit les TESTS : ce n'est pas une
provenance SLSA de la wheel ni de la sdist.

## R2. Trajectoire (condition de sortie par étape)

| Étape | Contenu | Condition de sortie |
|---|---|---|
| 0 | Contrat de build (R3) | section R3 complète, `buildType` pointe vers elle |
| 1 | Assainissement CI (P0) : isolement et verrouillage des preuves | PROOF-ISOL-001 et PROOF-LOCK-001 PASS avec evidence |
| 2 | Build L1 : provenance distribuée | tous les MUST L1 PASS |
| 3 | Build L2 : provenance authentique, plateforme hébergée | tous les MUST L2 PASS |
| 4 | Build L3 : infalsifiable, isolation démontrée | tous les MUST L3 PASS ; évaluation de la plateforme (« Assessing build platforms ») faite |
| 5 | Profil L4-ready | exigences `L4R-` A à D PASS (sans revendication de niveau) |

## R3. Contrat de build (étape 0)

Cible du futur `buildType` de la provenance ; vit ici tant que la provenance n'existe pas.

- **Entrées** : dépôt + SHA de commit ; fichiers de verrou de dépendances ; workflow de release ; actions GitHub ;
  toolchain Python et outils de build.
- **Paramètres externes** (`externalParameters`, EXHAUSTIFS à L3) : référence/tag déclencheur, SHA, nom du workflow,
  entrées `workflow_dispatch` éventuelles. Tout autre paramètre contrôlable de l'extérieur est interdit ou déclaré.
- **Paramètres internes** : version de runner/image, `SOURCE_DATE_EPOCH`, options de l'outil de build.
- **Frontières de confiance** : le code du dépôt (y compris tests et scripts de build) est NON fiable pour la
  signature ; le plan de contrôle de la plateforme génère et signe ; les secrets de signature restent dans le plan de
  contrôle.
- **Instructions** : récupérer le SHA, installer les dépendances verrouillées, construire wheel et sdist, calculer leurs
  sha256, produire la provenance hors des étapes exécutant du code utilisateur, la joindre à la Release.
- **Exemple** : tag `vX.Y.Z` au SHA S ⇒ wheel W et sdist D ; provenance : sujet = {W, D} par sha256,
  `externalParameters` = {ref, sha, workflow}, `resolvedDependencies` = verrou + SHA des actions.
  Statut de la section : à valider contre la provenance réelle (UNKNOWN tant qu'elle n'existe pas).

## R4. Modèle commun d'une exigence

Champs obligatoires : `requirement_id` | `source` | `modality` | `scope` | `threat` | `acceptance_criteria` |
`verification` | `evidence` | `exception_policy` | `status`, plus deux colonnes séparées : `exigence SLSA normative`
(section v1.2 ou « — ») et `objectif futur Nokido` (propriété L4-ready/plateforme ou « — »).
Pointeurs `fichier:ligne` vérifiés contre alpha à l'écriture : `tools/ci_local.py` — `_PROOF_DIR` l. 5672 ; lecture de
`NOKIDO_PROOF_DIR` l. 10102 ; écriture `ci_proof.json` l. 10181 ; export d'env l. 8409-8411 ; `verdict_bloc` l. 7367
(`delai_depasse` l. 7400). Les autres pointeurs de cette matrice (annexes) ne sont PAS revérifiés : UNKNOWN.

## R5. Exigences

### R5.1 Build L3 (SLSA v1.2, `build-requirements.md`) — catégorie 1

Évaluation de la plateforme (« Assessing build platforms ») : UNKNOWN. Un « runner GitHub hébergé » ne prouve pas L3.

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | SLSA normative | objectif futur |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SLSA-BUILD-PROV-001 | build-requirements.md › Provenance Exists | MUST | pipeline release / sortie | artefact sans traçabilité | provenance listant les digests wheel ET sdist et comment produits | NR `test_provenance_contient_digest_wheel_nr` (à écrire) | aucune (ABSENT : pas d'attestation dans les workflows) | aucune | FAIL | oui (L1-L3) | L4R-DEPS-001 |
| SLSA-BUILD-DIST-001 | build-requirements.md › Distribute provenance | MUST | job de release | consommateur sans provenance | provenance jointe à la Release | NR `test_release_joint_une_provenance_nr` (à écrire) | aucune | aucune | FAIL | oui (L1-L3) | — |
| SLSA-BUILD-AUTH-001 | build-requirements.md › Provenance is Authentic | MUST | plan de contrôle ; signature liée au constructeur | provenance falsifiée / usurpation | signature vérifiable contre l'identité du constructeur attendue | NR `test_provenance_signee_par_plateforme_nr` (à écrire) | aucune (l'attestation PEP 740 authentifie l'éditeur, pas la fabrication) | aucune | FAIL | oui (L2-L3) | L4R-CORROB-001 |
| SLSA-BUILD-UNFORGE-001 | build-requirements.md › Provenance is Unforgeable | MUST | générateur de provenance hors étapes exécutant le code utilisateur | build qui forge sa provenance | provenance générée dans le plan de contrôle, hors du code utilisateur | NR `test_build_ne_peut_pas_ecrire_la_preuve_nr` (à écrire) + inspection de plateforme | aucune | aucune | UNKNOWN | oui (L3) | — |
| SLSA-BUILD-SECRET-001 | build-requirements.md › Unforgeable (secrets de signature) | MUST NOT | secrets de signature / étapes de build | vol de la clé de signature | aucun accès du build aux secrets de signature | inspection de plateforme + NR à écrire | aucune | aucune | UNKNOWN | oui (L3) | SEC-SECRET-001 |
| SLSA-BUILD-ISOL-001 | build-requirements.md › Isolation strength › Isolated | MUST | builds simultanés | influence entre builds | un build ne peut influencer un autre ; cache non empoisonnable | évaluation de plateforme + NR `test_runner_selfhosted_non_reutilise_pour_publier_nr` (à écrire) | aucune | aucune | UNKNOWN | oui (L3) | L4R-HERM-001 |
| SLSA-BUILD-EPHEM-001 | build-requirements.md › Isolated (environnement éphémère) | MUST | environnement de build | persistance entre builds | environnement fourni propre, jamais réutilisé | évaluation de plateforme | aucune | aucune | UNKNOWN | oui (L3) | — |
| SLSA-BUILD-CACHE-001 | build-requirements.md › Isolated (cache) | MUST NOT | caches de build | empoisonnement de cache | sortie d'un build indépendante de tout cache modifiable par un autre build | évaluation de plateforme | aucune | aucune | UNKNOWN | oui (L3) | — |
| SLSA-BUILD-EXTPARAM-001 | build-requirements.md / build-provenance.md › externalParameters | MUST (exhaustifs à L3) | provenance | paramètre externe non déclaré | `externalParameters` listent TOUS les paramètres externes | inspection de la provenance (inexistante) | aucune | aucune | FAIL | oui (L3) | L4R-INPUT-001 |
| SLSA-BUILD-DEPS-001 | build-provenance.md › resolvedDependencies | SHOULD | provenance | dépendance compromise | liste complète des dépendances résolues (recommandation de complétude) | inspection | aucune | dérogation écrite si liste partielle | UNKNOWN | recommandation | L4R-INPUT-001 |
| SLSA-BUILD-PLAT-001 | build-requirements.md › Choose an appropriate build platform | MUST | choix de plateforme | plateforme inadaptée | plateforme et niveau visé déclarés | `test_plateforme_build_declaree_nr` (à écrire) | aucune | aucune | UNKNOWN | oui (L1-L3) | — |
| SLSA-BUILD-PROC-001 | build-requirements.md › Follow a consistent build process | MUST | workflow de release | build non cohérent | processus décrit (R3) et suivi | inspection + `test_actions_epinglees_par_sha_nr` (à écrire) | R3 (description) | aucune | UNKNOWN | oui (L1-L3) | L4R-INPUT-001 |

### R5.2 Source L1-L3 (`source-requirements.md`) — catégorie 1

Reprise du registre §4.2 : exigences SLSA-SRC-* en MUST, statuts hérités (verdicts SATISFAITE → PASS pour « Revisions
are immutable and uniquely identifiable » ; MANQUANTE → FAIL ; INCONNU → UNKNOWN). Aucun niveau Source revendiqué.
Détail conservé en §4.2 (annexe), converti ligne à ligne lors du lot suivant ; en attendant, chaque ligne §4.2 reste
la source de vérité de son statut.

### R5.3 Build L4-ready (objectif d'ingénierie, aucun niveau L4 SLSA) — catégorie 2

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | SLSA normative | objectif futur |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L4R-INPUT-001 | future-directions (pinned dependencies) | SHOULD | entrées : dépendances transitives, outils de build, actions GitHub par SHA, toolchains et paquets système, scripts téléchargés, images d'environnement | dépendance ou outil substitué | toutes les entrées verrouillées par digest/SHA | NR à écrire (verrou + `--require-hashes`) | aucune | exception listée et datée | FAIL | — | A. verrouillage intégral des entrées |
| L4R-HERM-001 | future-directions (hermetic builds) | SHOULD | build | téléchargement pendant le build | entrées préparées et vérifiées avant ; aucun téléchargement pendant ; exceptions explicites et auditées | inspection + test réseau coupé (à écrire) | aucune | exceptions auditées | UNKNOWN | — | B. build hermétique |
| L4R-REPRO-001 | future-directions (reproducible builds) | SHOULD | wheel, sdist | build non vérifiable | deux environnements isolés, même SHA, digests wheel/sdist comparés égaux (`SOURCE_DATE_EPOCH` aide, ne prouve pas) | reproduction indépendante (à écrire) | aucune | écart expliqué | UNKNOWN | — | C. reproduction indépendante |
| L4R-CORROB-001 | future-directions (complete dependency provenance) | MAY | provenance | constructeur compromis | provenance corroborée par un second constructeur | comparaison de deux provenances | aucune | — | UNKNOWN | — | D. corroboration |

### R5.4 Sécurité de la plateforme (inspiration SLSA v0.1) — catégorie 3

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | SLSA normative | objectif futur |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SEC-SECRET-001 | v0.1 Common Requirements › Security (secrets) | MUST NOT | processus exécutant du code de build non fiable | vol de la clé de signature | un tel processus ne peut jamais lire les secrets qui signent une provenance | inspection plateforme + NR à écrire | aucune | aucune | UNKNOWN | — (lié à SLSA-BUILD-SECRET-001) | protection des secrets |
| SEC-ADMIN-001 | v0.1 › Access / Superusers | SHOULD | accès privilégiés, administration | abus de privilège | accès privilégiés minimaux, journalisés | inspection des réglages GitHub (non consultés) | aucune | justification écrite | UNKNOWN | — | administration |
| SEC-AUDIT-001 | v0.1 › Security (audit) | SHOULD | journaux d'actions privilégiées | action non traçable | journal d'audit conservé | inspection | aucune | justification écrite | UNKNOWN | — | audit |
| SEC-MULTI-001 | v0.1 › Superusers (approbation multipartite) | MAY | changements privilégiés | action unilatérale | deux approbateurs | inspection | — | exception documentée : un seul mainteneur | NOT_APPLICABLE | — | approbation multipartite |

### R5.5 Preuve et proprioception (PROOF-*) — catégorie 3 (propriété c)

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | SLSA normative | objectif futur |
|---|---|---|---|---|---|---|---|---|---|---|---|
| PROOF-TIMEOUT-001 | P0-A | MUST | `verdict_bloc` | TIMEOUT fabriqué par le texte d'un test | TIMEOUT vient du délai mesuré par le lanceur, jamais du texte | NR `tests/nr/test_verdict_bloc_isole_du_texte_nr.py` ; `ci_local.py:7367,7400` | commit `42916ff53` ; NR rejoué sur `9fb6f58c1` : 3 verts (job_ef9940a8cab6, JUnit `sandbox/preuves_proof/PROOF-TIMEOUT-001_9fb6f58c1.xml`) | aucune | PASS | — | — |
| PROOF-TEST-ABSENT-001 | P0-B | MUST NOT | verdict par bloc | test absent compté vert | un test attendu sans cas JUnit n'est jamais vert ; arbre modifié ou illisible = non certifiant | NR `tests/nr/test_ci_proof_test_absent_arbre_nr.py` | commit `aecbf29cf` ; NR rejoué sur `9fb6f58c1` : 7 verts (job_ef9940a8cab6) | aucune | PASS | — | — |
| PROOF-LOCK-001 | P0-C | MUST | `forge_ci_proof.certifie` | preuve sans verrou | sans `dependency_lock_hash` ou si `dependency_match != "CONFORME"` : non certifiant | NR `tests/nr/test_ci_proof_manifeste_nr.py` (cas lock absent ou divergent) | commit `3fff92ff8` ; NR rejoué sur `9fb6f58c1` : 25 verts (job_ef9940a8cab6) | aucune | PASS | — | L4R-INPUT-001 |
| PROOF-PRT-001 | P0-D | MUST | workflows `pull_request_target` | exécution de code non fiable avec secrets | tout job `pull_request_target` reste sûr | NR `tests/nr/test_workflows_pull_request_target_nr.py` | commit `48d15ba02` ; NR rejoué sur `9fb6f58c1` : 2 verts (job_ef9940a8cab6) | aucune | PASS | — | — |
| PROOF-ISOL-001 | P0-A3 | MUST | écriture de `ci_proof.json` (`ci_local.py:10102,10181`) | un test écrit la vraie preuve via `NOKIDO_PROOF_DIR` | aucun code de test ne peut écrire le répertoire de preuve | NR `tests/nr/test_ci_proof_dir_isole_pytest_nr.py` (conftest force un répertoire temporaire de session ; l'écrivain refuse le répertoire du lanceur et `_PROOF_DIR` sous pytest) | commits `8ee8a8fc8` + `b8dfc13a2` ; 3 verts (job_ef9940a8cab6) | aucune | PASS pour le code de TEST ; un build arbitraire (non pytest) n'est pas couvert : SLSA-BUILD-UNFORGE-001 reste FAIL | — | SLSA-BUILD-UNFORGE-001 |
| PROOF-PROMO-001 | §8 | MUST | promotion de release | publication sans preuve | refus de promouvoir sans preuve valide du même SHA et digest | NR `test_publication_sans_preuve_valide_refusee_nr` (à écrire) | `ci_proof.json` non consommé par un workflow (ABSENT). Réévalué 15/12 (job_d3353e51f889, 41 NR verts) : le juge canonique `forge_ci_proof.certifie()` refuse bien une preuve absente, incomplète, ambiguë ou d'un autre sha, mais SEULEMENT dans `tools/dist_promotion.py:73-98` (NR `test_dist_promotion_gardes_nr`, `test_promotion_certifie_canonique_nr`) ; la chaîne réellement utilisée pour publier (`tools/forge_dist_publish.py:2262` → `_lire_certification` `:881`) n'appelle pas ce juge : sans `--certification` elle rend `ABSENTE` et CONTINUE (`:903`), et avec un dossier elle rend `LUE` sans juger le statut du registre (v0.23.0 à blanc : GEN-00128 `CANDIDATE`, rendu `LUE`) ni les échecs JUnit. Seuls l'identité du sha (refus « AUCUN ne porte sur » de `_lire_certification`) et l'héritage restreint (NR `test_certification_heritee_diff_restreint_nr`, 10 verts) sont refusés | aucune | FAIL | — | — |

### R5.6 Indicateurs (DORA, SRE, Twelve-Factor)

Les grilles §2, §3, §5 sont des INDICATEURS, pas des MUST. Classement : DORA (lead time, fréquence, taux d'échec,
MTTR, retravail, P50/P95) = **SHOULD** pour ceux déjà calculables depuis la preuve (justification : mesure d'amélioration
sans lien avec un niveau SLSA), **MAY** pour les autres. SRE (budget d'erreur, canari, rollback) = **MAY**. Twelve-Factor =
**SHOULD**. Statuts hérités des colonnes « Verdict » des annexes (ABSENT → FAIL, INCONNU → UNKNOWN). Une dérogation
SHOULD exige `exception_policy` remplie.

## R6. Règles de revendication

Build L3 revendiqué uniquement si tous les MUST de R5.1 sont PASS ET l'évaluation de plateforme est faite. L4-ready :
jamais une revendication de niveau. Niveaux revendiqués aujourd'hui : aucun.

## R7. Lecture des annexes

Les annexes ci-dessous (§A à §8) sont l'audit historique. Leurs pointeurs `fichier:ligne` hors R4 ne sont pas
revérifiés : UNKNOWN. En particulier les renvois `ci_local.py:10059,10133` (écriture de la preuve) sont périmés ;
valeurs actuelles : l. 10102 (répertoire) et l. 10181 (écriture).

## R8. Référentiel croisé

Extension de R0-R7 (rien n'est écrasé). Sources lisibles citées par section ; ce qui n'y est pas retrouvé = UNKNOWN
et n'est pas écrit. SSDF = v1.1 FINAL (SP 800-218, Table 1) ; la 1.2 est un draft, non citée comme norme. Les textes
ISO 27001, 27034, 20243-1, 42001 et ISO/IEC 5962 ne sont PAS disponibles (payants). Mise à jour (lot in-toto/TUF/OpenSSF) : les copies complètes des spécifications
in-toto (v1.0.0, 2 juin 2023) et TUF (spec v1.0.37), du badge OpenSSF Best Practices (`criteria.yml`) et de l'OSPS Baseline
(fichiers `OSPS-*.yaml`) ont été lues ; leurs sections sont citées en R8.4 et R9. Ce qui n'y est pas retrouvé = UNKNOWN.

### R8.1 Trois qualifications (définies et appliquées)

| Qualification | Définition | Condition |
|---|---|---|
| CONFORMITÉ NORMATIVE | exigence officielle d'un texte lisible satisfaite | preuve liée à un SHA ; jamais sur un texte ISO non lu |
| ALIGNEMENT | méthode inspirée d'un référentiel ; conformité complète non démontrée | plafond de toute ligne rattachée à un texte non disponible |
| CERTIFICATION INDÉPENDANTE | audit par un organisme, périmètre défini | **aucune aujourd'hui** |

Une certification d'entreprise (ex. ISO 27001) ne vaut jamais certification d'un build ou d'un artefact.
Application aujourd'hui : CONFORMITÉ NORMATIVE = aucune revendiquée au niveau SLSA ; seules les lignes PROOF-* PASS
sont des vérifications internes liées à un SHA (non un niveau). SSDF, CSF 2.0, SP 800-161r1 = ALIGNEMENT (le SSDF
« ne prescrit pas comment », SP 800-218 Executive Summary : aucun niveau ni preuve de conformité n'en découle). ISO
27001, 27034, 20243-1, 42001, 5962 = ALIGNEMENT au plus. in-toto, TUF = ALIGNEMENT au plus (spécifications lues, aucune exigence satisfaite aujourd'hui : voir R8.4).

### R8.2 Six domaines

| Domaine | Référentiels | Ce qu'il encadre | Ce qu'il NE prouve PAS |
|---|---|---|---|
| Gouvernance | ISO 27001 (texte indisponible) + CSF 2.0 (Table 1 : GV.PO, GV.OV, ID.AM) | système de management, politique, risque, inventaire des actifs | un build infalsifiable ; ISO 27001 ≠ intégrité d'un artefact ; CSF est un cadre de résultats, pas une certification |
| Développement sécurisé | SSDF 1.1 (PO, PS, PW, RV) + ISO 27034 (texte indisponible) | pratiques de cycle de vie, environnements, toolchain | le niveau de fabrication ; le SSDF décrit des résultats, sans niveau (Executive Summary) |
| Chaîne d'approvisionnement | SP 800-161r1 + ISO 20243-1 (texte indisponible) | gestion du risque fournisseur et composants tiers (CSF GV.SC) | la provenance cryptographique d'un artefact précis |
| Fabrication et preuves | SLSA v1.2 + in-toto + SPDX 3.0 / ISO/IEC 5962 (texte indisponible) | provenance du build, attestations, inventaire des composants | la sécurité du code ; SPDX décrit le contenu, ne prouve ni build ni distribution |
| Distribution | TUF (spec v1.0.37, lue) | intégrité et fraîcheur de la distribution (rôles, rollback, freeze) | la fabrication ; les lignes TUF-* (R8.4) restent UNKNOWN : Nokido n'opère aucun dépôt TUF |
| Gouvernance IA | ISO 42001 (texte indisponible) | système de management de l'IA | la provenance d'artefact ; 42001 ≠ build ni code livré |

Limite : le SSDF (note 2, p. 1) précise que ses pratiques ne se mappent pas aux sous-catégories CSF ; les liens CSF
ci-dessous sont des rapprochements de thème, ALIGNEMENT, non des équivalences. Le SSDF liste des références
SP 800-161 (colonne « References » de la Table 1) : reprises comme correspondances indirectes, le texte de SP 800-161r1
n'ayant pas été relu pour ce lot.

### R8.3 Colonne `sources_croisees` (par `requirement_id`)

Colonne ajoutée par clé d'identifiant aux tables R5 (les tables d'origine sont inchangées). « — » = aucune
correspondance retrouvée. Qualification de toute la colonne : ALIGNEMENT.

| requirement_id | sources_croisees |
|---|---|
| SLSA-BUILD-PROV-001 | SSDF PS.3.2 (provenance, SBOM), PS.3.1 ; CSF GV.SC ; 800-161 (via SSDF) SR-4 ; in-toto §1.5.4 (traçabilité et attestation), §4.4 (link : materials/products) |
| SLSA-BUILD-DIST-001 | SSDF PS.2.1 (information de vérification d'intégrité mise à disposition) ; CSF PR.DS (rapprochement) ; in-toto §3 (produit final = layout + links + fichiers cibles) |
| SLSA-BUILD-AUTH-001 | SSDF PS.2.1 (signature de code, ex. 1-3) ; 800-161 (via SSDF) SA-8 ; in-toto §1.5.4 (authentification d'étape), §2.1.2 (fonctionnaire identifié par sa clé) |
| SLSA-BUILD-UNFORGE-001 | SSDF PO.5.1, PO.3.2 ; CSF PR.PS ; in-toto §1.5.3 (recommande de séparer la génération des métadonnées de l'exécution des étapes) = INTOTO-SEP-001 |
| SLSA-BUILD-SECRET-001 | SSDF PO.5.1 ; CSF PR.PS ; 800-161 (via SSDF) SA-15 |
| SLSA-BUILD-ISOL-001 | SSDF PO.5.1 (séparer et protéger chaque environnement), PW.6.2 (build dans un environnement dédié et contrôlé) |
| SLSA-BUILD-EPHEM-001 | SSDF PO.5.1 ; PW.6.2 |
| SLSA-BUILD-CACHE-001 | — |
| SLSA-BUILD-EXTPARAM-001 | SSDF PO.3.3 (artefacts d'audit des outils) ; in-toto §4.4 (link : `command`, `environment`) rapprochement seulement |
| SLSA-BUILD-DEPS-001 | SSDF PS.3.2, PW.4.4 ; CSF ID.AM (inventaire des logiciels, ID.AM-02) ; 800-161 (via SSDF) SR-3 |
| SLSA-BUILD-PLAT-001 | SSDF PO.3.1 (outils de la chaîne), PO.3.2 |
| SLSA-BUILD-PROC-001 | SSDF PO.3.2 (ex. 3 pipelines-as-code, ex. 4 builds reproductibles), PW.6.1, PW.6.2 |
| L4R-INPUT-001 | SSDF PW.4.4 (intégrité des composants tiers, ex. 6), PO.3.2 ex. 7 ; 800-161 (via SSDF) SR-3, SR-4 |
| L4R-HERM-001 | SSDF PO.5.1 ex. 3 (minimiser l'accès internet), PW.6.2 |
| L4R-REPRO-001 | SSDF PO.3.2 ex. 4 (builds reproductibles) |
| L4R-CORROB-001 | in-toto §4.3.1 (`threshold` : plusieurs fonctionnaires doivent rapporter le même résultat), rapprochement seulement |
| SEC-SECRET-001 | SSDF PO.5.1, PS.1.1 ; CSF PR.AA (rapprochement) |
| SEC-ADMIN-001 | SSDF PO.5.1 ex. 4 (accès privilégiés surveillés) ; CSF PR.AA |
| SEC-AUDIT-001 | SSDF PO.3.3, PO.5.1 ex. 6-7 ; CSF DE.CM (rapprochement) |
| SEC-MULTI-001 | SSDF PS.1.1 ex. 4 (revue par le propriétaire du code) |
| PROOF-TIMEOUT-001 | SSDF PO.4.2 (informations de décision protégées contre l'altération) |
| PROOF-TEST-ABSENT-001 | SSDF PO.4.1, PO.4.2 |
| PROOF-LOCK-001 | SSDF PW.4.4 ; CSF ID.AM-02 ; 800-161 (via SSDF) SR-3 |
| PROOF-PRT-001 | SSDF PO.5.1 |
| PROOF-ISOL-001 | SSDF PO.4.2 ex. 4, PO.5.1 |
| PROOF-PROMO-001 | SSDF PS.2.1, PS.3.1 ; in-toto §5.2 (vérification finale par le client) rapprochement ; TUF « Detailed client workflow » (freeze/rollback) |
| INTOTO-* | voir R8.4a (colonne `sources_croisees` de chaque ligne) |
| TUF-* | voir R8.4b (colonne `sources_croisees` de chaque ligne) |

### R8.4 Exigences nouvelles

Seule une source lisible fonde une ligne. SBOM : SSDF PS.3.2 cite explicitement le SBOM (« e.g., in a software bill of
materials »). in-toto (layout signé, links par étape) et TUF (rôles root/targets/snapshot/timestamp, rollback/freeze) :
spécifications lues dans ce lot ⇒ lignes INTOTO-* (R8.4a) et TUF-* (R8.4b) créées, SEULEMENT celles que le texte fonde,
section citée. Un SBOM SPDX relève d'ISO/IEC 5962 (texte indisponible) : ALIGNEMENT au plus.

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | SLSA normative | objectif futur | sources_croisees |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SBOM-INV-001 | SSDF 1.1 PS.3.2 | SHOULD | wheel et sdist de chaque release | composant non inventorié | inventaire des composants de la wheel ET de la sdist, au format standard (SPDX), joint à la Release | NR `test_release_joint_un_sbom_nr` (à écrire) | aucune (ABSENT : aucun SBOM dans les workflows, non recherché ce jour : UNKNOWN) | justification écrite | UNKNOWN | — | inventaire des composants | SSDF PS.3.2 ; CSF ID.AM-02 ; 800-161 (via SSDF) SR-3, SR-4 |

### R8.4a INTOTO-* (in-toto Specification v1.0.0, 2 juin 2023)

Lecture : §1.5, §2, §3, §4.3-4.5 et §5.2 étapes 1 à 5 (la suite de §5.2 n'a pas été relue : UNKNOWN). Le texte appelle
« project owner » l'autorité qui signe le layout, « functionary » celui qui signe un link, « client » celui qui vérifie
(§2.1). Aucun layout, aucun link, aucun outil de vérification n'existe dans Nokido : statut FAIL. Mots-clés RFC 2119 repris
tels qu'écrits dans le texte ; sans mot-clé, la modality dit « décrit ». Qualification : ALIGNEMENT (R8.1).

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | SLSA normative | objectif futur | sources_croisees |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| INTOTO-LAYOUT-001 | in-toto §2.1.1, §3.1.1, §5.2 (1) | décrit (§3.1 : le produit final « must contain » layout, link, fichier cible) | release (wheel, sdist) | étapes non prescrites ; layout forgé | un layout signé par le propriétaire du projet liste étapes, clés des fonctionnaires, inspections | NR `test_layout_intoto_signe_par_le_proprietaire_nr` (à écrire) | aucune (ABSENT) | aucune | FAIL | — (hors SLSA) | A. chaîne de preuves | SSDF PS.3.1 ; SLSA-BUILD-PROV-001 (rapprochement) |
| INTOTO-LAYOUT-EXP-001 | in-toto §4.3 (« Clients MUST NOT trust an expired file ») ; §5.2 (2) | MUST NOT | champ `expires` du layout | layout périmé réutilisé | `expires` présent ; layout périmé rejeté à la vérification | NR `test_layout_intoto_expire_rejete_nr` (à écrire) | aucune (ABSENT) | aucune | FAIL | — | A | TUF-EXPIRE-001 (même principe de fraîcheur) |
| INTOTO-LAYOUT-FIELDS-001 | in-toto §4.3 | décrit | structure du layout : `_type`, `expires`, `readme` (optionnel), `keys`, `steps`, `inspect` | layout ambigu | les six champs présents (`readme` optionnel) ; `keys` couvre toutes les clés citées dans `steps` | NR de schéma (à écrire) | aucune (ABSENT) | aucune | FAIL | — | A | — |
| INTOTO-STEP-001 | in-toto §4.3.1 (« NAME … MUST not repeat ») | MUST (noms uniques) ; décrit (le reste) | chaque étape : `name`, `threshold`, `expected_materials`, `expected_products`, `pubkeys`, `expected_command` | étape non attribuée ou dupliquée | noms uniques ; `threshold` entier (1 si un seul fonctionnaire) ; `pubkeys` = clés autorisées à signer le link | NR (à écrire) | aucune (ABSENT) | aucune | FAIL | — | A | L4R-CORROB-001 (threshold, rapprochement) |
| INTOTO-STEP-CMD-001 | in-toto §4.3.1 (`expected_command`) | décrit : ne doit PAS être une vérification de sécurité (champ forgeable) ; écart = avertissement seulement | `expected_command` | confiance indue dans la commande | un écart de commande avertit sans faire échouer la vérification | NR (à écrire) | aucune (ABSENT) | aucune | FAIL | — | A | — |
| INTOTO-LINK-001 | in-toto §2.1.2, §3.1.2, §4.4 | décrit | une étape de build/release (checkout, build, publication) | étape sans trace ; usurpation d'étape | un fichier `[name].[KEYID-PREFIX].link` par étape et par fonctionnaire, signé par sa clé ; `name` = nom de l'étape du layout | NR `test_link_intoto_signe_par_etape_nr` (à écrire) | aucune (ABSENT : aucune attestation dans les workflows) | aucune | FAIL | — | A | SLSA-BUILD-AUTH-001 (rapprochement) |
| INTOTO-LINK-CONTENT-001 | in-toto §4.4, §4.4.1 | SHOULD (« should at least » : stdout, stderr, return-value ; variables, filesystem, workdir) ; décrit pour `command`, `materials`, `products` | contenu du link | trace incomplète | `command`, `materials`, `products` (nom → hash) présents ; `byproducts` et `environment` avec leurs clés minimales | NR (à écrire) | aucune (ABSENT) | justification écrite pour toute clé laissée vide | FAIL | — | A | SLSA-BUILD-EXTPARAM-001 (rapprochement) |
| INTOTO-RULES-001 | in-toto §4.3.3, §4.3.3.1 | décrit (règles MATCH, ALLOW, DISALLOW, REQUIRE, CREATE, DELETE, MODIFY) ; « generally recommended » = SHOULD pour `DISALLOW *` en fin de liste | `expected_materials` / `expected_products` | artefact altéré ou ajouté entre deux étapes | règles appliquées en séquence ; produits d'une étape reliés aux matériaux de la suivante par MATCH ; `DISALLOW *` final | NR (à écrire) | aucune (ABSENT) | aucune | FAIL | — | A | SLSA-BUILD-PROV-001 (rapprochement) |
| INTOTO-INSPECT-001 | in-toto §4.3.2, §4.3.2.1 | décrit | inspections exécutées côté client | contenu du produit final non conforme | chaque inspection porte `run` ; retour 0 = succès, non nul = arrêt de la vérification | NR (à écrire) | aucune (ABSENT) | aucune | FAIL | — | A | — |
| INTOTO-VERIFY-001 | in-toto §2.1.3, §5.2 (1-5 relues) | décrit (§5.2 : « verification should fail » si layout périmé) | vérification finale par le client | produit final altéré ou hors chaîne | layout trouvé et signature vérifiée par la clé du propriétaire ; expiration contrôlée ; clés des fonctionnaires chargées ; links chargés ; règles d'artefacts appliquées | NR `test_verification_finale_intoto_nr` (à écrire) ; suite de §5.2 : UNKNOWN | aucune (ABSENT : aucun client vérificateur) | aucune | FAIL | — | A | PROOF-PROMO-001 (rapprochement) |
| INTOTO-SEP-001 | in-toto §1.5.3 (« we recommend separating the mechanisms responsible for in-toto metadata generation from those executing the steps ») | SHOULD | génération des links | un build forge son propre link | générateur de métadonnées distinct de l'exécutant de l'étape | inspection de plateforme | aucune (ABSENT) | justification écrite | FAIL | — (lié à SLSA-BUILD-UNFORGE-001) | A | SLSA-BUILD-UNFORGE-001 |

### R8.4b TUF-* (The Update Framework Specification, v1.0.37)

Lecture : Goals, System overview › Roles and PKI, The repository › Metadata files, Document formats (timestamp, targets,
mirrors), Detailed client workflow (mise à jour des rôles root, timestamp, snapshot ; la partie targets n'a pas été
relue : UNKNOWN). Ces exigences portent d'abord sur un dépôt TUF et son client de mise à jour. Nokido n'opère aucun dépôt
TUF et n'a pas de client TUF. Si la distribution passe uniquement par PyPI, l'opérateur du dépôt est l'index, pas Nokido :
ce que PyPI implémente ou non de TUF n'est dans AUCUNE source lue pour ce lot ⇒ non affirmé, UNKNOWN (pas NOT_APPLICABLE tant
que ce point n'est pas mesuré à la source). Qualification : ALIGNEMENT (R8.1).

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | SLSA normative | objectif futur | sources_croisees |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TUF-ROLES-001 | TUF › Roles and PKI | décrit (quatre rôles de premier niveau : root, targets, snapshot, timestamp ; mirrors optionnel) ; chaque rôle : une ou plusieurs clés et un seuil | distribution des artefacts | clé unique tout-puissante | rôles distincts ; seuil de signatures par rôle (une clé unique est jugée « insecure » par le texte) | inspection du dépôt de distribution | aucune : Nokido n'opère pas de dépôt TUF ; couverture PyPI non lue | aucune | UNKNOWN | — | B. distribution | SSDF PS.2.1 ; ISO 20243-1 (texte indisponible) |
| TUF-ROOT-001 | TUF › Root role | MUST (le client embarque les clés racines de confiance) ; MUST (clés privées racine très protégées, hors ligne conseillé) | racine de confiance | substitution de la racine | clés racines livrées hors bande avec le client ; clés privées racine gardées hors ligne | inspection | aucune | aucune | UNKNOWN | — | B | SEC-SECRET-001 (rapprochement) |
| TUF-ONLINEKEY-001 | TUF › Goals (« online keys … must not be used for any role that clients ultimately trust for files they may install ») | must not (minuscule dans le texte) | clés de rôles | compromission d'une clé en ligne | aucune clé en ligne pour un rôle dont dépend l'installation ; le texte admet la clé timestamp en ligne (risque minimal) | inspection | aucune | aucune | UNKNOWN | — | B | SLSA-BUILD-SECRET-001 (rapprochement) |
| TUF-THRESHOLD-001 | TUF › Detailed client workflow › Update the root role (4) ; Update the timestamp role (2) ; Update the snapshot role (3) | MUST | comptage des signatures | une clé comptée plusieurs fois | chaque clé compte une seule signature (keyid unique) ; la racine N+1 est signée par un seuil de clés de la racine N ET de la racine N+1 | test du client | aucune | aucune | UNKNOWN | — | B | INTOTO-STEP-001 (threshold) |
| TUF-EXPIRE-001 | TUF › Update the root role (10) ; Update the timestamp role (4) ; Update the snapshot role (6) | MUST (freeze) | fraîcheur des métadonnées | attaque de gel indéfini | l'expiration de root, timestamp, snapshot dépasse l'heure de début de mise à jour fixée ; sinon abandon et signalement | test du client | aucune | aucune | UNKNOWN | — | B | INTOTO-LAYOUT-EXP-001 |
| TUF-ROLLBACK-001 | TUF › Update the root role (5) ; Update the timestamp role (3) ; Update the snapshot role (5) | MUST | versions des métadonnées | retour à une version antérieure | racine exactement N+1 ; version du timestamp strictement croissante ; versions des targets du snapshot non décroissantes et fichiers listés toujours listés | test du client | aucune | aucune | UNKNOWN | — | B | PROOF-PROMO-001 (rapprochement) |
| TUF-MIXMATCH-001 | TUF › Snapshot role ; Update the snapshot role (2, 4) | MUST | cohérence timestamp ↔ snapshot | combinaison de métadonnées n'ayant jamais coexisté | hash et version du snapshot conformes à ceux du timestamp de confiance ; sinon abandon | test du client | aucune | aucune | UNKNOWN | — | B | — |
| TUF-FASTFWD-001 | TUF › Update the root role (11) ; Goals (attaque fast-forward) | MUST | reprise après compromission | versions gonflées par un attaquant | clés timestamp ou snapshot renouvelées ⇒ timestamp et snapshot de confiance supprimés | test du client | aucune | aucune | UNKNOWN | — | B | — |
| TUF-COMPROMISE-001 | TUF › Goals (vulnérabilité aux compromissions de clés) ; Root role | décrit (« must » minuscule dans Goals) ; Root role : sous le seuil, révoquer par rotation ; au seuil, mise à jour hors bande | compromission du dépôt ou de clés | compromission d'une clé ou d'un seuil | une clé, ou moins qu'un seuil, compromise ne compromet pas les clients ; rotation documentée | revue de procédure | aucune | aucune | UNKNOWN | — | B | SEC-ADMIN-001 (rapprochement) |

### R8.5 Priorités croisées (complètent R2)

1. SSDF + ISO 27001 : base reconnue (ALIGNEMENT).
2. SLSA + in-toto + SPDX : chaîne de preuves.
3. TUF + ISO 20243 : distribution et cycle de vie.
4. ISO 42001 : complément.

Aucune certification n'est visée maintenant ; aucun niveau ni aucune conformité n'est revendiqué sans preuve.

## R9. Auto-évaluation OpenSSF

Décision owner (09/12) : premier objectif concret gratuit = badge OpenSSF Best Practices niveau Passing, puis Silver et
Gold ; OSPS Baseline sert à mesurer les écarts ; aucune certification payante maintenant. Cette section est une
AUTO-ÉVALUATION documentaire : **aucun badge, aucun niveau, aucune conformité n'est revendiqué** (R6). Preuves relevées
dans l'arbre de développement alpha (lecture, aucun test lancé, aucune mesure). Le dépôt public est un miroir aplati
(`MIRROR.md`) : toute preuve qui dépend de lui ou des réglages GitHub = Unknown, « à vérifier sur le dépôt public ».
Statuts : Met / Unmet / N/A / Unknown. Un Met signifie « preuve présente dans l'arbre », pas « critère validé par le
formulaire du badge ».

> **Portée des statuts R9 (revue d'intégration 09/12).** « Met » signifie : preuve présente dans la branche de
> développement `alpha`. Le badge juge le projet PUBLIC, dont la branche `main` (11/11) ne contient pas les travaux des
> 8-9/12 : chaque « Met » est à reconfirmer sur le dépôt public après la promotion privé → public, et un « Met » assorti
> de « à vérifier / à confirmer sur le dépôt public » vaut UNKNOWN pour l'inscription. Aucun badge n'est revendiqué.

### R9.1 Badge Best Practices, niveau Passing (`criteria.yml`, niveau '0' : 67 critères)

> **Supersédé pour les statuts par `docs/ci/AUDIT_OPENSSF_PASSING_2026-12-09.md`** (alpha `720c3e163`, lot 3 :
> **37 MET / 3 UNMET / 25 UNKNOWN / 2 N/A** après correction owner de `release_notes_vulns` (N/A : dépendances hors
> périmètre, 0 vulnérabilité publique du projet) ; UNMET MUST = `repo_interim`, `release_notes`), audit initial `17b98f499`,
> réconcilié sur les 67 identifiants officiels (recompte `criteria.yml` : 43 MUST / 10 SHOULD / 14 SUGGESTED ; Silver 55,
> Gold 23) et jugé sur la COPIE PUBLIQUE du dépôt : **24 MET / 1 UNMET (`repo_interim`) / 42 UNKNOWN / 0 N/A**. La table
> ci-dessous reste la preuve côté alpha ; elle ne vaut pas statut public (réserve a3ad3232f).

Niveau d'obligation = clé `category` du texte. Les critères des niveaux Silver ('1') et Gold ne sont pas évalués ici.

| Critère | Niveau | Statut | Preuve ou motif |
|---|---|---|---|
| description_good | MUST | Met | `README.md` (bloc d'amorce et « In one minute ») décrit ce que fait le logiciel |
| interact | MUST | Met | `CONTRIBUTING.md` (« Quick start », « Reporting bugs ») ; publication sur le dépôt public à vérifier |
| contribution | MUST | Met | `CONTRIBUTING.md` ; URL publique à fournir à l'inscription |
| contribution_requirements | SHOULD | Met | `CONTRIBUTING.md` (« The 11 rules », « Code style ») |
| floss_license | MUST | Met | `LICENSE` : GNU AGPL v3 |
| floss_license_osi | SUGGESTED | Unknown | la liste OSI n'est pas dans le texte lu ; à confronter à la licence AGPL-3.0 |
| license_location | MUST | Met | `LICENSE` à la racine |
| documentation_basics | MUST | Met | `docs/wiki/01-Installation.md`, `README.md`, `docs/README_complet.md` |
| documentation_interface | MUST | Unknown | `docs/wiki/20-Modules-Reference.md` existe ; adéquation à « interface externe » non relue |
| sites_https | MUST | Unknown | liens `https` vus dans `README.md` ; URLs du site et du dépôt publics à vérifier |
| discussion | MUST | Unknown | dépend de l'activation d'Issues/Discussions sur le dépôt public |
| english | SHOULD | Met | `README.md`, `CONTRIBUTING.md`, `SECURITY.md` en anglais |
| maintained | MUST | Met | `CHANGELOG.md` (entrée du 2026-12-08) ; activité du dépôt public à vérifier |
| repo_public | MUST | Unknown | dépôt public cité dans `CONTRIBUTING.md` ; visibilité à vérifier sur le dépôt public |
| repo_track | MUST | Met | dépôt git |
| repo_interim | MUST | Unknown | `CHANGELOG.md` cite des SHA du dépôt privé ; historique du miroir public (aplati ?) à vérifier |
| repo_distributed | SUGGESTED | Met | git |
| version_unique | MUST | Met | `pyproject.toml` : version `0.21.0` ; `release.yml` déclenché sur les tags `v*` |
| version_semver | SUGGESTED | Unknown | format x.y.z, adhésion à SemVer non déclarée |
| version_tags | SUGGESTED | Unknown | `release.yml` suppose des tags `v*` ; tags présents sur le dépôt public à vérifier |
| release_notes | MUST | Unknown | `CHANGELOG.md` est généré par push, pas par release ; corps des Releases GitHub à vérifier |
| release_notes_vulns | MUST | Unknown | aucune liste de vulnérabilités corrigées par release relevée |
| report_process | MUST | Met | `CONTRIBUTING.md` (« Reporting bugs ») |
| report_tracker | SHOULD | Unknown | suivi d'incidents GitHub cité ; `CONTRIBUTING.md` mentionne des modèles de tickets, aucun `.github/ISSUE_TEMPLATE` dans l'arbre alpha |
| report_responses | MUST | Unknown | historique du suivi public à examiner |
| enhancement_responses | SHOULD | Unknown | historique du suivi public à examiner |
| report_archive | MUST | Unknown | archive publique du suivi à vérifier sur GitHub |
| vulnerability_report_process | MUST | Met | `SECURITY.md` (« Reporting a Vulnerability ») |
| vulnerability_report_private | MUST | Unknown | `SECURITY.md` désigne le signalement privé GitHub ; activation du réglage à vérifier sur le dépôt public |
| vulnerability_report_response | MUST | Unknown | `SECURITY.md` promet 72 h (accusé) ; délais réels à mesurer sur 6 mois |
| build | MUST | Met | `pyproject.toml`, `Makefile`, `release.yml` (construction wheel et sdist, R3) |
| build_common_tools | SUGGESTED | Met | `Makefile`, `pyproject.toml` |
| build_floss_tools | SHOULD | Unknown | chaîne d'outils (Python, Rust, Go) non inventoriée |
| test | MUST | Met | `tests/` ; pytest invoqué dans `.github/workflows/ci.yml` (déclenchement manuel) et `ci-selfhosted.yml` |
| test_invocation | SHOULD | Met | `CONTRIBUTING.md` (`pytest -m unit`) |
| test_most | SUGGESTED | Unknown | couverture non mesurée ; `tests/nr/test_nr_coverage_ratchet_nr.py` présent, valeur non relue |
| test_continuous_integration | SUGGESTED | Met | `ci-selfhosted.yml` (sur push et pull_request) ; `ci.yml` est manuel (`workflow_dispatch`) |
| test_policy | MUST | Met | `CONTRIBUTING.md` (règle 4 « Add tests ») |
| tests_are_added | MUST | Met | commits récents avec tests NR (ex. `b8dfc13a2`) ; à confirmer sur l'historique public |
| tests_documented_added | SUGGESTED | Met | `CONTRIBUTING.md` (règle 4) |
| warnings | MUST | Met | `ruff.toml`, `.pre-commit-config.yaml` (ruff, ruff-format) |
| warnings_fixed | MUST | Unknown | état des avertissements non mesuré (aucun lint lancé) |
| warnings_strict | SUGGESTED | Unknown | sévérité de `ruff.toml` non auditée |
| know_secure_design | MUST | Unknown | auto-déclaration de l'owner requise ; indices : `SECURITY.md` (« Threat model »), `docs/SECURITY_AUDIT.md` |
| know_common_errors | MUST | Unknown | auto-déclaration de l'owner requise ; indices : `docs/SECURITY_AUDIT.md` |
| crypto_published | MUST | Unknown | usages cryptographiques déclarés (jetons HMAC, coffre : `SECURITY.md`) ; audit cryptographique non fait |
| crypto_call | SHOULD | Unknown | idem : appels à des bibliothèques à vérifier |
| crypto_floss | MUST | Unknown | idem |
| crypto_keylength | MUST | Unknown | idem |
| crypto_working | MUST | Unknown | idem |
| crypto_weaknesses | SHOULD | Unknown | idem |
| crypto_pfs | SHOULD | Unknown | idem |
| crypto_password_storage | MUST | Unknown | stockage de mots de passe d'utilisateurs non établi (N/A possible s'il n'y en a pas) |
| crypto_random | MUST | Unknown | idem : aléa cryptographique à vérifier |
| delivery_mitm | MUST | Unknown | distribution via PyPI (OIDC, `release.yml`) et GHCR (`docker-publish.yml`) ; URLs de téléchargement publiques à vérifier |
| delivery_unsigned | MUST | Unknown | idem ; aucune signature d'artefact ni attestation dans `.github/workflows` |
| vulnerabilities_fixed_60_days | MUST | Unknown | base de vulnérabilités non consultée ; `.github/dependabot.yml` signale 221 alertes de dépendances ouvertes au 2026-09-06 (alertes de dépendances, pas des vulnérabilités de Nokido) |
| vulnerabilities_critical_fixed | SHOULD | Unknown | idem |
| no_leaked_credentials | MUST | Unknown | contrôles présents (`.gitleaks.toml`, `.github/workflows/gitleaks.yml`, hook pre-commit) ; absence de fuite dans l'historique non démontrée |
| static_analysis | MUST | Met | Semgrep et zizmor dans `ci.yml`, ruff en pre-commit ; justification requise par le texte |
| static_analysis_common_vulnerabilities | SUGGESTED | Unknown | règles Semgrep maison (`.semgrep/`) ; couverture des vulnérabilités courantes non évaluée |
| static_analysis_fixed | MUST | Unknown | résultats non relus |
| static_analysis_often | SUGGESTED | Unknown | déclencheurs réguliers non relevés (`ci.yml` manuel) |
| dynamic_analysis | SUGGESTED | Unknown | aucune preuve relevée |
| dynamic_analysis_unsafe | SUGGESTED | Unknown | code Rust présent (`rust_ext`) ; N/A non établi |
| dynamic_analysis_enable_assertions | SUGGESTED | Unknown | aucune preuve relevée |
| dynamic_analysis_fixed | MUST | Unknown | dépend de dynamic_analysis (N/A possible si aucune analyse dynamique) |

Synthèse : Met = 24 ; Unmet = 0 (aucun critère n'est établi non satisfait faute de mesure, voir R9.3) ; N/A = 0 ;
Unknown = 43. Le critère « release_notes » est Unknown et non Unmet tant que les corps des Releases ne sont pas lus.

### R9.2 OSPS Baseline (fichiers `OSPS-AC`, `BR`, `DO`, `GV`, `LE`, `QA`, `SA`, `VM`)

Niveau 1 (« maturity-1 », 24 contrôles ; `OSPS-BR-01.02` est retiré dans le texte et exclu). Chaque contrôle est un MUST
(texte de l'exigence).

| Contrôle | Niveau d'obligation | Statut | Preuve ou motif |
|---|---|---|---|
| OSPS-AC-01.01 | MUST | Unknown | authentification multifacteur sur le dépôt public : réglage GitHub, à vérifier |
| OSPS-AC-02.01 | MUST | Unknown | permissions par défaut des collaborateurs : réglage GitHub, à vérifier |
| OSPS-AC-03.01 | MUST | Unknown | protection de branche : réglage GitHub, à vérifier ; `.github/CODEOWNERS` seul ne l'établit pas |
| OSPS-AC-03.02 | MUST | Unknown | suppression de la branche principale : réglage GitHub, à vérifier |
| OSPS-BR-01.01 | MUST | Unknown | assainissement des métadonnées non fiables : `zizmor` dans `ci.yml` et NR `PROOF-PRT-001` (R5.5) y contribuent ; revue des workflows non faite |
| OSPS-BR-01.03 | MUST | Unknown | PROOF-PRT-001 (PASS, `pull_request_target` sûr) couvre une partie ; revue complète des 18 workflows non faite |
| OSPS-BR-03.01 | MUST | Unknown | URLs officielles en `https` dans `README.md` ; liste des canaux officiels à vérifier |
| OSPS-BR-03.02 | MUST | Unknown | PyPI et GHCR en `https` ; aucune signature ni attestation (R5.1) ; à vérifier avec la liste des canaux officiels |
| OSPS-BR-07.01 | MUST | Met | `.gitleaks.toml`, `.pre-commit-config.yaml` (gitleaks), `.github/workflows/gitleaks.yml` ; efficacité sur l'historique non mesurée |
| OSPS-DO-01.01 | MUST | Met | `README.md`, `docs/wiki/01-Installation.md` (guides d'installation et d'usage) |
| OSPS-DO-02.01 | MUST | Met | `CONTRIBUTING.md` (« Reporting bugs »), `SECURITY.md` |
| OSPS-GV-02.01 | MUST | Unknown | Issues/Discussions du dépôt public : à vérifier |
| OSPS-GV-03.01 | MUST | Met | `CONTRIBUTING.md` (processus de contribution) |
| OSPS-LE-02.01 | MUST | Unknown | AGPL v3 ; le texte cite MIT, BSD, Apache 2.0, LGPL, GPL comme exemples, pas l'AGPL : à confronter à la définition OSI/FSF |
| OSPS-LE-02.02 | MUST | Unknown | licence des artefacts publiés (wheel, sdist, image) non relue |
| OSPS-LE-03.01 | MUST | Met | `LICENSE` à la racine |
| OSPS-LE-03.02 | MUST | Unknown | `MANIFEST.in` et métadonnées de la wheel non relus ; `LICENSE` présent à la racine de la source |
| OSPS-QA-01.01 | MUST | Unknown | lisibilité publique à une URL statique : dépôt public à vérifier |
| OSPS-QA-01.02 | MUST | Unknown | historique public (miroir aplati ?) : à vérifier |
| OSPS-QA-02.01 | MUST | Met | `pyproject.toml`, `requirements.txt`, verrous `requirements-ci.lock` |
| OSPS-QA-04.01 | MUST | Unknown | projet multi-composants (Python, Rust, Go) : liste documentée des bases de code non relevée |
| OSPS-QA-05.01 | MUST | Unknown | recherche d'exécutables générés versionnés non faite |
| OSPS-QA-05.02 | MUST | Unknown | recherche de binaires non relisibles versionnés non faite |
| OSPS-VM-02.01 | MUST | Met | `SECURITY.md` (canal et mainteneur) |

Synthèse niveau 1 : Met = 7 ; Unknown = 17 ; Unmet = 0 ; N/A = 0.

Niveau 2 (« maturity-2 ») : 43 contrôles au total, dont 19 nouveaux par rapport au niveau 1 (`OSPS-AC-04.01`, `BR-02.01`,
`BR-04.01`, `BR-05.01`, `BR-06.01`, `DO-06.01`, `DO-07.01`, `GV-01.01`, `GV-01.02`, `GV-03.02`, `LE-01.01`, `QA-03.01`,
`QA-06.01`, `SA-01.01`, `SA-02.01`, `SA-03.01`, `VM-01.01`, `VM-03.01`, `VM-04.01`). Principaux écarts : `BR-06.01` (signature
ou manifeste signé des artefacts : aucune signature, R5.1) ; `QA-03.01` et `AC-04.01` (réglages GitHub : Unknown) ; `LE-01.01`
(la CLA du dépôt, `CONTRIBUTING.md`, est à confronter au texte : « A CLA also satisfies this requirement ») ; `GV-01.01` et
`GV-01.02` (liste et rôles des membres : à confronter à `OWNERS.toml` et `.github/CODEOWNERS`) ; `SA-03.01` (évaluation de sécurité :
`docs/SECURITY_AUDIT.md` à confronter).

Niveau 3 (« maturity-3 ») : 65 contrôles au total, dont 22 nouveaux (`AC-04.02`, `BR-01.04`, `BR-02.02`, `BR-07.02`, `DO-03.01`,
`DO-03.02`, `DO-04.01`, `DO-05.01`, `GV-04.01`, `QA-02.02`, `QA-04.02`, `QA-06.02`, `QA-06.03`, `QA-07.01`, `SA-03.02`, `VM-04.02`,
`VM-05.02` à `VM-05.05`, `VM-06.01`, `VM-06.02` ; `VM-05.01` est retiré). Principaux écarts : aucune instruction de vérification
des artefacts (`DO-03.01`, `DO-03.02`), aucun SBOM livré (`QA-02.02` ; voir SBOM-INV-001), aucune approbation non-auteur exigée
(`QA-07.01` ; mainteneur unique, voir SEC-MULTI-001), aucune politique de seuil de remédiation SAST/SCA (`VM-05.x`, `VM-06.x`).

### R9.3 Écarts prioritaires vers Passing

**Correction 09/12 (audit public 17b98f499) : `repo_interim` (MUST) est UNMET** — le miroir public ne porte que des
instantanés de version aplatis (MIRROR.md), aucune version intermédiaire relisable. Les écarts exacts par critère, avec
leur geste (code, doc, réglage GitHub = owner), sont au §5 de l'audit. Table historique ci-dessous, ordre de priorité :

| # | Écart (critère) | Organe existant qui peut le porter | Geste requis |
|---|---|---|---|
| 1 | Inscription au programme (tous les critères, saisie du formulaire) | — | OWNER : créer le projet sur bestpractices.dev, avec l'URL du dépôt public |
| 2 | Réglages GitHub (`vulnerability_report_private`, `discussion`, `report_tracker`, `report_archive`, `repo_public`, MFA et protection de branche OSPS-AC) | `SECURITY.md`, `CONTRIBUTING.md` | OWNER : activer et vérifier sur le dépôt public ; consigner la preuve dans R9.1 |
| 3 | `release_notes`, `release_notes_vulns` | `CHANGELOG.md`, `release.yml` (création de Release) | joindre à chaque Release un texte par version et citer les identifiants de vulnérabilités corrigées |
| 4 | `vulnerabilities_fixed_60_days`, `vulnerabilities_critical_fixed` | `.github/dependabot.yml`, `pip-audit` dans `release.yml` | mesurer les alertes ouvertes sur le dépôt public et leur âge ; les traiter |
| 5 | `static_analysis_fixed`, `warnings_fixed` | `ci.yml` (Semgrep, zizmor), `ruff.toml` | lancer, relever le résultat, corriger ou justifier |
| 6 | `delivery_unsigned`, `delivery_mitm` | `release.yml` (publication OIDC) | décrire la distribution publique en `https` ; signature et attestations : voir SLSA-BUILD-PROV-001 |
| 7 | `crypto_*` | `SECURITY.md` (« Threat model »), coffre | inventorier les usages cryptographiques ; trancher N/A ou Met critère par critère |
| 8 | `know_secure_design`, `know_common_errors` | `docs/SECURITY_AUDIT.md` | déclaration de l'owner, avec les preuves de connaissance requises par le texte |
| 9 | `test_most`, `dynamic_analysis*` | `pytest-cov` (extra dev), `tests/nr/` | mesurer la couverture ; décider d'une analyse dynamique ou du motif N/A |

### R9.4 Scorecard

Aucun workflow OpenSSF Scorecard n'existe dans `.github/workflows` (18 workflows listés : aucun n'appelle l'action Scorecard ;
les occurrences du mot « scorecard » dans `ci.yml` désignent les tests internes `test_forge_scorecard*`, sans rapport).
Aucun score n'est donc connu et aucun n'est inventé. Geste OWNER : ajouter le workflow Scorecard sur le dépôt public, puis
reporter le résultat ici ; ce lot n'écrit pas ce workflow.

## R10. Exigences issues des audits Passing et documentaire (décisions owner 09/12 soir)

Décisions owner (choix multiple, 09/12 ~18 h 30) : (1) principe d'une voie publique intermédiaire FILTRÉE, sans
restaurer l'historique privé, spécification d'abord ; (2) longueur minimale des clés HMAC : spécification + NR + garde,
rotation planifiée seulement si une clé en place est trop courte ; (3) coffre Obsidian : P0 inventaire puis P1 évolution
de `tools/forge_coffre_obsidian.py`, spécification d'abord, aucun nouveau système ; (4) brouillons des notes de release,
publication = geste owner. Mesures de départ : `sandbox/consignes/verifs_reponse_owner_0912.md` (job_fbcfd5f37078) et
`sandbox/consignes/mesure_docsets_coffre.md` (job_ca8c147bf754). Organe porteur : chemin réel ; ligne non relevée =
INCONNU.

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | organe porteur |
|---|---|---|---|---|---|---|---|---|---|---|
| PUB-INTERIM-001 | OpenSSF `repo_interim` | MUST | dépôt public, voie de promotion privé → public | changements publics non relisables entre deux releases | entre deux releases, une branche publique intermédiaire porte des commits SUCCESSIFS, chacun avec un diff réel, une date et un auteur ; jamais un instantané intégral par commit | NR `test_promotion_intermediaire_incrementale_nr` (à écrire) : deux promotions → deux commits dont le second ne contient que le delta | AVANT 09/12 (FAIL) : une promotion exigeait `--version` SemVer et ne poussait que `HEAD:main` + tag → granularité = une release. APRÈS `8b920cdca` (relu, NR rejoués verts) : voie `--interim` : `promouvoir_interim` (`tools/forge_dist_publish.py:1621`), `commit_version(..., interim=True)` (`:1534`, message `<sha> interim`), départ de `next` (`:1566`), push limité à `refs/heads/next`, sans tag (`:1587-1604`), `--version` refusé avec `--interim` et exigé sans (`:2235-2239`) ; auteur unique (`AUTHOR_NAME`) conservé. NR positif `tests/nr/test_promotion_intermediaire_incrementale_nr.py:61` (deux promotions → deux commits successifs sur `next`), `:99` (release repart de `main`, laisse `next`) ; NR négatif `:88` (sans interim ni version → refus), `:94` (interim + version → refus). 7/7 verts. LIMITE : le critère vise une branche PUBLIQUE ; aucune promotion `--interim` n'a été observée sur le dépôt public (non mesuré, aucun accès réseau) | omissions pour raison de sécurité ou légale, listées par promotion (autorisé par le critère) | UNKNOWN (voie codée + NR verts ; branche publique `next` non observée ; devient PASS à la 1re promotion `--interim` poussée et relue sur la copie publique) | `tools/forge_dist_publish.py:1534,1566,1587,1621,2235` |
| PUB-INTERIM-002 | décision owner 09/12 | MUST NOT | même voie | fuite de l'historique ou de chemins privés | aucun commit d'alpha n'est poussé tel quel ; un fichier hors liste blanche de publication, un secret ou un chemin privé fait REFUSER la promotion (fail-closed) | NR négatif `test_promotion_refuse_chemin_prive_ou_secret_nr` (à écrire) | relu 09/12 : `git archive` (aucun objet d'alpha poussé) ; dans `sync_snapshot` (`:795-801`) : politique publique (chemins bloqués), généricisation des chemins owner, identité civile, sujets privés caviardés puis vérifiés, `_scanner_secrets` (`:720`) fail-closed (ROUGE → `RuntimeError`, même juge que le gate egress, profil `public` absent → refus). Trou : un fichier non décodable en UTF-8 est sauté sans être compté (`:752`) | aucune | UNKNOWN (AVANT : NR à écrire). APRÈS `8b920cdca` : NR `tests/nr/test_promotion_refuse_chemin_prive_ou_secret_nr.py` positif `:51` (source propre promue), négatifs `:57` (secret factice → refus) et `:65` (fichier latin-1 : le trou « non décodable sauté » est couvert), 3/3 verts. Reste UNKNOWN : le NR ne couvre pas le chemin privé ni le fichier hors liste blanche, que le critère nomme | `tools/forge_dist_publish.py:720,766-801` |
| CRYPTO-HMAC-KEYLEN-001 | RFC 7518 §3.2 (HS256 : clé ≥ taille de sortie, 256 bits) ; OpenSSF `crypto_keylength` | MUST | toute clé HMAC lue : `LAFORGE_JWT_SECRET` (JWT HS256), clé persona (coffre `FORGE_PERSONA_HMAC_KEY` puis fichier) | forge d'un jeton par recherche exhaustive d'une clé courte | clé < 32 octets REFUSÉE par une exception typée, sans repli silencieux ; clé ≥ 32 octets acceptée | NR `tests/nr/test_cle_hmac_longueur_minimale_nr.py` positif ET négatif, par le chemin réel (`_hmac_key`, lecture du secret JWT) | garde posée 09/12 (`forge_auth_jwt._get_secret`, `forge_persona_tpm._cle_assez_longue`, même minimum que `web_hub/auth.py::_MIN_CLE_HMAC`) ; NR 7 cas, 4 rouges sur HEAD puis verts, 158 verts sur 12 fichiers JWT/persona (job_8914ac9ccffb) ; mesure (longueurs seules) : JWT 64 octets, fichier persona 32 octets, coffre persona ILLISIBLE pour le compte bac à sable | aucune | PASS (code) — effet en service au prochain redémarrage, après CRYPTO-HMAC-ROT-001 | `app/forge_auth_jwt.py`, `app/forge_persona_tpm.py::_hmac_key` (L721) |
| CRYPTO-HMAC-ROT-001 | décision owner 09/12 | MUST | clés en place | garde activée sur une clé courte = authentification coupée | avant activation de la garde, chaque clé en place est mesurée (longueur seule) sous le compte qui la lit ; une clé < 32 octets fait l'objet d'une rotation soumise à l'owner AVANT activation | mesure consignée sous le compte qui LIT la clé (SYSTEM pour le coffre réservé) | 09/12 : `LAFORGE_JWT_SECRET` 64 octets ; fichier persona 32 octets ; `FORGE_PERSONA_HMAC_KEY` NON SERVIE au compte owner (tray cmd-a8fd216b8513) — le coffre réservé s'écrit sous SYSTEM : non servie ≠ absente, valeur SYSTEM ILLISIBLE ici. Risque borné : le seul écrivain connu (`forge_coffre_reserve_provision.py:92`, `secrets.token_urlsafe(48)`) produit 64 octets | aucune | UNKNOWN (mesure sous SYSTEM à faire avant restart) | `tools/forge_coffre_reserve_provision.py --rotation-persona` |
| CRYPTO-HMAC-GEN-001 | OpenSSF `crypto_random` | SHOULD | provisionnement des clés HMAC | clé prévisible | génération par CSPRNG (`secrets.token_bytes(32)` ou équivalent) | relecture de l'outil de provisionnement + NR | `forge_videur._hmac_key` : `os.urandom(32)` (relu 09/12) ; outil de provisionnement persona non relu. Défaut connexe relevé (blob DPAPI indéchiffrable pris pour clé) CORRIGÉ par `7933850c3` : voir CRYPTO-HMAC-VIDEUR-001 | justification écrite | UNKNOWN (inchangé : outil de provisionnement toujours non relu) | `tools/forge_coffre_reserve_provision.py` |
| CRYPTO-HMAC-VIDEUR-001 | OpenSSF `crypto_keylength`, `crypto_working` ; fail-closed | MUST | clé HMAC de la chaîne d'audit du videur (`app/forge_videur.py::_hmac_key`) | clé illisible (DPAPI indéchiffrable, fichier illisible) prise pour valeur, ou clé en clair trop courte | clé illisible → `CleVideurIllisible`, jamais de repli ; clé en clair < minimum refusée ; chemin nominal DPAPI inchangé | NR `tests/nr/test_videur_cle_dpapi_illisible_nr.py` négatifs `:37` (blob indéchiffrable), `:45` (course + échec), `:59` (clé courte en clair) ; positif `:65` (nominal DPAPI) | `7933850c3` ; 4/4 verts rejoués ; `CleVideurIllisible` levée `app/forge_videur.py:899,904` (fichier : `:892`), `_hmac_key` `:908` | aucune | PASS (code) — effet en service au prochain redémarrage du hub ; valeur de la clé non lue | `app/forge_videur.py:875-935` |
| GATE-PREPUSH-001 | garde de branche (wip/*, force-push alpha/beta/main) ; hook pre-push | MUST | `.githooks/pre-push` (hook réel) | branche `wip/*` poussée au distant ; réécriture d'historique de `alpha`/`beta`/`main` | le hook réel sort en code 1 pour `wip/*` et pour un force-push d'une branche protégée, 0 pour un fast-forward et pour la suppression d'une branche non protégée | NR `tests/nr/test_prepush_gate_cable_nr.py` : négatifs `:50` (wip), `:56` (force-push alpha) ; positifs `:62` (fast-forward), `:68` (suppression non protégée) ; hook exécuté sur dépôt temporaire, sans réseau | `92fafd2fa` (garde câblée, `.githooks/pre-push:49-52`, `tools/forge_pre_push_gate.py:45,49`) ; 4/4 verts rejoués. Force-push alpha : double garde (egress `_protection_branche`) | aucune | PASS (hook) — l'activation du hook dans chaque clone (`core.hooksPath`) n'est pas mesurée ici | `.githooks/pre-push`, `tools/forge_pre_push_gate.py` |
| DOC-COFFRE-FRAIS-001 | audit documentaire §6.2 ; analyse owner 09/12 | MUST | coffre Obsidian généré | vue périmée prise pour l'état réel | chaque fiche générée porte `source_sha` et `generated_at` ; la régénération est portée par un déclencheur EXISTANT, ou l'âge du coffre au-delà d'un seuil est signalé | NR sur la projection + contrôle d'âge | mesure 09/12 : aucun déclencheur (0 tâche planifiée sur 397, 0 appelant dans le dépôt), dernière génération 2026-11-19. APRÈS `b5be53e48`/`4bb4e6078` : `source_sha` et `generated_at` portés (`tools/forge_coffre_obsidian.py:85-98`), NR `tests/nr/test_coffre_obsidian_p1_nr.py:64` ; MAIS aucun déclencheur ni contrôle d'âge ajouté (la vue `fraicheur.base`, `:300`, n'est pas un signalement) | aucune | FAIL (inchangé : critère « déclencheur OU âge signalé » non satisfait) | `tools/forge_coffre_obsidian.py` |
| DOC-COFFRE-PREUVE-001 | doctrine de preuve (RULES_SHARED, CONSTITUTION) | MUST NOT | propriétés des fiches générées | une explication lue comme une preuve | `verified_at` et `evidence_status` distincts de `generated_at` ; `evidence_status: verified` seulement avec un pointeur de preuve (commit, NR, job) ; sinon `declared` ou `unknown` | NR : fiche sans pointeur jamais `verified` | AVANT : propriétés absentes. APRÈS `b5be53e48`/`4bb4e6078` : `verified_at` posé seulement si VERIFIED (`tools/forge_coffre_obsidian.py:97`), VERIFIED sans SHA réel refusé (`:90`), états `NON_SUIVI`/`SOURCE_ABSENTE`/`UNKNOWN` jamais confondus avec un SHA (`:70-81`). NR négatif `tests/nr/test_coffre_obsidian_nr.py:42` (verified sans sha → unknown), `:50` (trois états) ; positif `tests/nr/test_coffre_obsidian_p1_nr.py:41` (propriétés). Verts rejoués (19/19 sur les deux fichiers) | aucune | FAIL (corrigé 09/12 ~18 h 50, PASS précédent FAUX) : `tools/forge_coffre_obsidian.py:260,271` pose `VERIFIED` dès qu'un fichier NR MENTIONNE le module (`stem in jet`) ; aucune exécution ni réussite de test n'est lue. Les 1 754 fiches VERIFIED (job_5ee8ad1d0d28) prouvent seulement « test présent + SHA connu ». Exigence : VERIFIED = test lié RÉUSSI dans un résultat d'exécution identifié (junit + sha), sur un blob du module identique au blob courant ; sinon DECLARED/UNKNOWN | `tools/forge_coffre_obsidian.py` |
| DOC-COFFRE-LIENS-001 | audit documentaire §6.2 | MUST | fiches générées | graphe incohérent | 0 lien mort dans les fiches générées après génération (contrôle post-génération) | contrôle post-génération + NR | inventaire P0 09/12 (job_432f661b3584, `sandbox/consignes/inventaire_coffre_obsidian.md`) : 143 occurrences de liens morts vers 102 cibles distinctes ; 146 fiches sans lien sortant, 1 sans lien entrant ; aucun `.obsidian` (donc aucun plugin, Dataview compris) | liens vers notes owner absentes : signalés, pas comptés comme échec du générateur | FAIL (inchangé). APRÈS : liens classés en trois catégories et morts comptés (`tools/forge_coffre_obsidian.py:309-355`, NR `tests/nr/test_coffre_obsidian_nr.py:68`, `tests/nr/test_coffre_obsidian_p1_nr.py:73`) = le contrôle existe ; mais le critère est « 0 lien mort » et aucune régénération n'a été mesurée depuis | `tools/forge_coffre_obsidian.py` |
| DOC-COFFRE-OWNER-001 | gouvernance du coffre (owner 17/11) | MUST NOT | notes du coffre | écrasement d'une connaissance humaine | une note sans `provenance: generated` n'est jamais réécrite | NR à retrouver ou écrire | protection dans le code (`decider_ecriture`, `tools/forge_coffre_obsidian.py:197`). NR retrouvés : positif/négatif `tests/nr/test_coffre_obsidian_nr.py:34` (owner protégé, inchangé sauté), `:90` (bout en bout, idempotent), `tests/nr/test_coffre_obsidian_p1_nr.py:107` (note owner intacte) ; verts | aucune | PASS (code) | `tools/forge_coffre_obsidian.py` |
| DOC-COFFRE-ORGANE-001 | analyse owner 09/12 (structure cible) | SHOULD | fiches d'organe | contributeur incapable de comprendre un organe | sections Mission, Responsabilités, Fonctionnement, Relations, Modules, Contrats, Défaillances connues, Preuves ; une section sans source vérifiable est marquée `unknown`, jamais inventée | NR sur une fiche d'organe générée | AVANT : médiane 421 car. (index, pas fiche). APRÈS : fiche d'organe générée, NR `tests/nr/test_coffre_obsidian_p1_nr.py:41` vert ; les huit sections et le marquage `unknown` n'ont pas été relus ligne à ligne ici | justification écrite par organe | UNKNOWN (NR vert, contenu des sections non vérifié) | `tools/forge_coffre_obsidian.py` |
| DOC-COFFRE-VUES-001 | analyse owner 09/12 | SHOULD | vues du coffre | vues dépendant d'un plugin communautaire | vues essentielles en Bases natives (`.base`) ; relations typées (`appelle`, `utilise`, `teste`, `spécifie`, `implémente`, `surveille`) issues d'une source vérifiable | NR : `.base` généré et lisible | AVANT : aucun `.base`. APRÈS : `.base` générés (`tools/forge_coffre_obsidian.py:297-301`), NR positif `tests/nr/test_coffre_obsidian_p1_nr.py:84` (parsables), négatif `:53` (relations vérifiables seulement) ; verts. Rendu dans Obsidian non observé | justification écrite | PASS (code + effet : 3 vues `.base` présentes dans le coffre régénéré, job_5ee8ad1d0d28) | `tools/forge_coffre_obsidian.py` |
| REL-NOTES-001 | OpenSSF `release_notes` | MUST | releases publiques | utilisateur incapable de juger une mise à jour | chaque release porte un résumé lisible des changements majeurs (Nouveautés, Corrections, Sécurité dont dépendances nommées comme telles, Compatibilité, Traçabilité), pas une liste de commits | relecture des 12 corps publics | 7 releases sans résumé : v0.20.10, v0.20.11, v0.20.14, v0.20.15, v0.20.16, v0.20.17, v0.21.0 ; brouillons relus et intégrés 09/12 (`docs/ci/BROUILLONS_NOTES_RELEASES_2026-12-09.md`, 030ff6cb1 ; sources publiques seules, aucun identifiant CVE, liens compare vérifiés). Réévalué 15/12 (job_740e8d1d484b, API publique `Nokido-labs/nokido`, 13 releases) : les 7 mêmes corps font toujours 571-572 car. (v0.21.0 568) sans aucune des 5 rubriques, brouillons NON publiés ; v0.22.0 (4 456 car.) porte Nouveautés, Corrections, Sécurité mais ni Compatibilité ni Traçabilité ; v0.20.12, v0.20.9, v0.20.8 : 0 rubrique sur 5 | aucune | FAIL tant que non publiés | édition des releases GitHub = geste owner (ordre tray `release-chaine` `release-notes@vX.Y.Z`) |

Mise à jour du 09/12 soir (réévaluation après intégrations) : `repo_interim` (critère Passing) est jugé sur le dépôt PUBLIC ;
alpha seul ne le satisfait pas (le miroir public reste un instantané par release, audit §2). État : UNMET, voie prête
côté alpha (PUB-INTERIM-001) ; il passera MET seulement après une promotion `--interim` poussée et relue publiquement.

## R11 — Réaffectation d'une tâche déléguée : un acte du corps (décision owner 09/12 ~17 h)

Constat 09/12 : trois lots confiés à des exécuteurs gratuits ont été réaffectés à CLAUDE_HEADLESS par trois `task assign`
neufs (job_1b0981b6, job_52ea9a0f, job_4c63da7c). Rien ne relie l'ancienne tâche à la nouvelle hormis le sha de consigne,
les anciennes restent `running` et peuvent livrer une branche `tache/*` concurrente, aucune trace n'est signée ni chaînée
(`app/forge_message_frame.py` : ni HMAC ni chaînage), et la voie GOAP prévue n'est pas codée
(`tools/forge_goap_cycle_vie.py:371`, `reaffecter` → `return False`). Question owner : « ça vit dans le corps, ça se
trace, se signe, se reconstruit ? » — réponse mesurée : partiellement tracé, ni lié, ni signé, ni reconstructible.

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | organe porteur |
|---|---|---|---|---|---|---|---|---|---|---|
| DELEG-REAFF-001 | décision owner 09/12 | MUST | `task assign` d'une tâche qui en remplace une autre | travail en double, livraison concurrente intégrée par erreur, historique perdu | réaffecter = acte EXPLICITE : `task assign remplace=<task_id> motif=<texte>` crée la nouvelle tâche ET passe l'ancienne à `superseded` (jamais supprimée) avec `remplacee_par`, motif, auteur, horodatage et sha de consigne des deux ; `task status` de chacune montre le lien dans les deux sens | NR positif (lien bidirectionnel lu par `task status`) ET négatif (id inconnu, tâche déjà terminale, motif absent → refus dit) | 09/12 : CODE intégré 73c9b966f (livraison 925541cb9, RED f61953aaa, 12 verts ; dérogation CRITICAL_FILE accordée par l'owner au tray) — `task assign remplace= motif=`, 7 colonnes par migration idempotente, refus dits avant écriture. EFFET non actif avant le prochain restart du hub | aucune | PASS (code) — effet à constater après restart | `app/forge_mcp_registry.py:7871-8012` (task assign) |
| DELEG-REAFF-002 | décision owner 09/12 | MUST NOT | tâche `superseded` | livraison d'une tâche abandonnée intégrée dans alpha | l'exécuteur de la tâche remplacée cesse (aucun commit après supersession, constaté par son journal) ; `forge_merge_gate` REFUSE d'intégrer un sha issu d'une tâche `superseded` et le dit | NR : intégration d'un sha de tâche `superseded` → refus ; NR : exécuteur qui lit `superseded` s'arrête | AVANT : exécuteur non relu, merge gate sans notion de supersession. APRÈS `16a87d8e2` (relu, 6/6 NR verts rejoués) : exécuteur `_remplacante_de` (`tools/forge_task_executor.py:8664`), ne committe pas ni ne rend done (`:2815`) ; merge gate `_tache_remplacee_de` (`tools/forge_merge_gate.py:448`) refuse le sha d'une tâche superseded et le dit. NR négatifs `tests/nr/test_tache_remplacee_ne_livre_pas_nr.py:39,45,72` ; positifs (tâche normale inchangée) `:53,78`, `:84` (introuvable, dit). Non mesuré : arrêt d'un exécuteur DÉJÀ en cours (le NR teste la sonde en entrée de livraison) | aucune | UNKNOWN (refus à l'intégration et à la livraison prouvés ; arrêt en cours d'exécution non démontré) | `tools/forge_task_executor.py:2815,8664`, `tools/forge_merge_gate.py:448` |
| DELEG-REAFF-003 | question owner 09/12 (tracer, signer, reconstruire) | MUST | événements de cycle de vie des tâches (assign, superseded, done) | historique falsifiable ou irreconstructible | chaque événement entre dans un journal append-only CHAÎNÉ (empreinte de l'entrée précédente) ; la chaîne A → B → C d'une tâche se reconstruit depuis ce seul journal ; une ligne altérée est détectée. On ÉTEND un journal chaîné/signé existant du corps s'il y en a un ; sinon on le dit avant d'en créer un | NR : reconstruction d'une chaîne de 3 réaffectations ; NR : altération détectée | 09/12 (73c9b966f) : journal JSONL append-only sous `sandbox/`, `prev_hash` = sha256 de la ligne précédente, `verifier_journal_taches` détecte la rupture, reconstruction A → B → C testée. Aucun journal chaîné existant réutilisable trouvé par l'exécuteur (journal d'audit du hub non relu). CHAÎNÉ mais NON SIGNÉ : une réécriture COMPLÈTE de la chaîne n'est pas détectée | aucune | PARTIEL (signature HMAC sur clé du coffre à ajouter) | `app/forge_mcp_registry.py` (`verifier_journal_taches`, `reaffecter_tache`) |
| DELEG-REAFF-004 | anti-duplication (RULES_SHARED) | SHOULD | GOAP du cycle de vie | deux voies de réaffectation divergentes | `forge_goap_cycle_vie._Reel.reaffecter` passe par la voie DELEG-REAFF-001 (plus de `return False`) | NR : le cycle GOAP qui réaffecte produit le lien et l'événement chaîné | 09/12 (73c9b966f) : `_Reel.reaffecter` appelle `reaffecter_tache` (même voie, motif, auteur `goap_cycle_vie`) | justification écrite | PASS (code) | `tools/forge_goap_cycle_vie.py:371` |

## R12 — La CI ne se bat plus contre le corps pour la RAM (décision owner 09/12 ~22 h 30, lot CI-1)

Départ : `docs/audits/MESURE_AUTOREGULATION_RAM_2026-12-09.md` (avec son erratum). NR : `tests/nr/test_ci_ram_reservation_nr.py`
(hermétique ; premier rouge constaté avant code : 8 échecs et 5 erreurs ; final dans le lot de non-régression : 583 verts,
1 xfail strict, 1 rouge hors diff, `test_demander_bail_…`, fonction non modifiée). Les NR de la voie hub, ajoutés à la
relecture, n'ont pas été vus rouges. **Mesure réelle (bloc sous réservation, pic RAM, verdict) : NON MESURÉE** —
`run_job` refusé (appelant `claude_headless_oauth` ≠ worktree). Rien n'est actif avant redémarrage du hub.

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | organe porteur |
|---|---|---|---|---|---|---|---|---|---|---|
| CI-RAM-RESERVE-001 | décision owner 09/12 | MUST | `ci_local`, suite pure en blocs | CI tuée ou gelée, corps vivant affamé | la place (`shards × pic + marge`) est demandée AVANT le lancement ; sous réservation seulement, embed et rerank vivants peuvent dormir ; leur intention n'est pas reposée et le refus DIT « dense indisponible » ; ce qui est pris est rendu | NR : obtenue / refusée ; endormi puis rendu ; intention non reposée ; service déjà endormi non réveillé | La réservation s'exécute DANS LE HUB (`POST /api/resource/request`, corps `reservation_ci`, ring ≤ 3) : droit d'endormir et fichiers d'intention vivants. NR verts avec corps factice. Effet sur un service réel NON MESURÉ | marqueur valable 2 h ; processus tué avant de rendre : rendu seulement à la réservation CI suivante qui manque de place (aucun balayage périodique) | UNKNOWN (codé et testé, jamais observé en service) | `tools/ci_local.py:6693,6709`, `app/forge_resource_manager.py:5608,7630,7696,7748`, `app/forge_embed_router.py:475` |
| CI-RAM-SHARD-002 | mesure 09/12 (~2,5 Go/shard) | MUST | idem | RAM saturée par des shards | réservation refusée → 1 shard ; 1 shard refusé → `NON_MESURE`, bloquant, aucun lancement | NR `_reserver_ram_suite` (2, 1, 0), hub injoignable | NR verts sur la décision ; la branche `NON_MESURE` de `_main_impl` n'est pas jouée par un NR. Le pic est le budget déclaré `_SHARD_BUDGET_GO` = 2,6 Go, pas une mesure du run | hub injoignable → mesure de la RAM libre sans levier, dit ; illisible → `NON_MESURE` | PARTIEL | `tools/ci_local.py:6693,9298-9303` |
| CI-RAM-REPRISE-003 | décision owner 09/12 | MUST | blocs de la suite pure | un OOM perd tout le run, ou une reprise blanchit un échec | un bloc tué est relancé SEUL, une fois, si un shard tient ; le premier verdict reste celui du gate ; un rouge ordinaire n'est jamais relancé | NR positif, négatif et budget absent | NR verts avec lanceur factice ; aucun kill réel observé | aucune | PASS (code) | `tools/ci_local.py:6384,6755` |
| CI-RAM-ADMISSION-004 | refus du 09/12 (job de 200 Mo) | MUST | `run_job`, `POST /admin/run_job` | job léger refusé à la seule pression | `rss_cap_mb + marge <= dispo` (plafond 92 %) → admis ; sinon garde lourd | NR : 200 Mo admis à 87 %, 6 000 Mo refusé | NR verts sur `admettre_lancement`. **Les deux appelants ne transmettent PAS `rss_cap_mb`** (CRITICAL_FILES) : sans effet en service ; NR xfail strict | dérogation owner à obtenir | FAIL (non câblé) | `app/forge_job_runner.py:122,170` ; à câbler : `app/forge_mcp_registry.py:6234`, `tools/nokido_hub.py:6405` |

## R13 — Un push non certifié ne rejoue plus la suite pure sur le poste (décision owner 12/12 ~00 h 45)

Départ : run privé `48894712487` (push de `e02658084`, 4 fichiers, non certifié avant push) : `pytest-pur` a lancé la
suite complète (~1 h, run `48821622405` : 59 min 28) sur le runner self-hosted = le poste de l'owner ; l'admission a
refusé tout `run_job` pendant ce temps. Choix owner « annuler + déclencheur ». Le déclencheur `push: alpha` des `gates`
reste (NR `test_workflow_refs_nr.py`) ; seule la suite pure change de règle.

| requirement_id | source | modality | scope | threat | acceptance_criteria | verification | evidence | exception_policy | status | organe porteur |
|---|---|---|---|---|---|---|---|---|---|---|
| CI-PUBLIC-MAIN-001 | décision owner 12/12 (« chaîner la chaîne de confiance ») | MUST | `suite-pure.yml` du dépôt PUBLIC, runner hébergé | une release publique sans aucune vérification visible ; ou une coche verte qui ne prouve rien (mode observation, rc forcé à 0) | chaque push de `main` du dépôt public lance la suite pure sur runner hébergé ; sur `main`, le job est BLOQUANT (rc réel, jamais `--observation`) ; `essai/**` reste en observation ; un échec connu du runner hébergé n'est exempté que nommément (liste déclarée, NR) | NR workflow : déclencheur push main présent ; `--observation` absent du chemin main ; présent pour `essai/**` ; mesure : run 48904588555 (main 0.22.0) | à mesurer : rapport du run 48904588555 puis premier push main | dispatch manuel pour un rejeu | UNKNOWN (spécifié) | `.github/workflows/suite-pure.yml`, `tools/forge_suite_pure_portable.py` |
| CI-PUSH-SUITE-001 | décision owner 12/12 | MUST | job `pytest-pur` de `ci-selfhosted.yml` sur `push` | une heure de suite non certifiée sur la machine de l'owner ; ou, en la sautant, un run VERT sans suite (faux vert) | sur `push` : preuve reprenable du sha → reprise, vert ; AUCUNE preuve → la suite n'est PAS lancée, `ci_local` rend 3 avec `SUITE_NON_REJOUEE`, le job émet `::error title=SUITE_NON_REJOUEE` et le run est ROUGE (jamais vert, jamais sauté) ; `workflow_dispatch` (`rejouer_suite_pure`) et la CI de référence locale rejouent la suite complète | NR positif (preuve → 0, rien rejoué) ; NR négatif (pas de preuve + `--reprise-ou-arret` → 3, suite non lancée) ; NR sans le drapeau → la suite est jouée comme avant ; NR workflow : drapeau posé sur `push` seulement | à mesurer : NR + prochain push non certifié. Réévalué 15/12 (job_d3353e51f889) : les NR existent et sont verts — `test_suite_non_rejouee_nr` (sans preuve + drapeau → 3 et `SUITE_NON_REJOUEE` ; workflow en erreur), `test_reprise_preuve_suite_pure_nr` (9), `test_reprise_preuve_par_arbre_nr` (7) ; implémentation `tools/ci_local.py:9248` `_issue_reprise`. Mesure réelle manquante : le push du 15/12 (23c70e225) était CERTIFIÉ, donc la branche négative n'a pas été exercée en conditions réelles, et le run GitHub de ce push est ILLISIBLE depuis le bac (dépôt privé non déduit de `origin`, job_740e8d1d484b) | dispatch `rejouer_suite_pure=true` ; CI de référence avant push | UNKNOWN (NR verts, mesure réelle absente) | `tools/ci_local.py` (`--reprise-ou-arret`), `.github/workflows/ci-selfhosted.yml` (`pytest-pur`) |

---

# Annexes — audit antérieur (conservé)

# Matrice de conformité CI/CD — 2026-12-09 (lecture seule, aucun pytest)

Lot « Convergence CI/CD » 1/2. Aucune implémentation ici : chaque « modification minimale » étend un organe existant.
Méthode : Read/grep/`git`. Une cellule « Preuve » cite `fichier:ligne` ou `ABSENT (recherche : <motif>)`.
Une exigence non vérifiée vaut `INCONNU`. Aucun niveau SLSA n'est déclaré (règle owner). Mise à jour 09/12 :
registre SLSA v1.2 exigence par exigence (§4), priorités réordonnées (§7), état des commits P0-A/C/D intégrés.

Limites de cet audit (dites, pas cachées) : `forge_ci_github_log.py`, `forge_ci_selection.py` et
`forge_ci_profil.py` n'ont été lus que par leurs signatures. Les journaux `sandbox/jobs/job_b2cd4fae9c5a.log` et la
configuration GitHub (branches protégées, rulesets, environnements) n'ont pas été consultés : tout ce qui en dépend
est `INCONNU`.

## A. Les trois responsabilités de cette matrice (séparées)

1. **Contrat cible** (§B) : ce qui DOIT être vrai, indépendamment de l'état du dépôt.
2. **État réel** (§C et §0-§8) : ce qui existe, avec `fichier:ligne`, preuve, lacune ; `INCONNU` si non vérifié.
3. **Vérification** (§D) : pour chaque garantie, un NR POSITIF (la propriété tenue passe) et un NR NÉGATIF (sa
   violation échoue), nommés ; « existe » (pointeur) ou « à écrire ».

Source normative : spécification SLSA v1.2 finale (balise v1.2, commit 19e4e2f005f8) ; sections citées par fichier
(`build-requirements.md`, `build-provenance.md`, `source-requirements.md`, `threats`). Aucun niveau SLSA n'est déclaré ;
le contrat cible fixe des exigences, pas un niveau atteint. Les numéros de section ci-dessous suivent les titres de
la spec ; une section non relue ce jour est notée « à confirmer ».

## B. Contrat cible

| Domaine | Exigence (non négociable) | Critère d'acceptation observable | Menace couverte (vocabulaire SLSA) | Section v1.2 |
|---|---|---|---|---|
| Source | Chaque artefact est lié à un dépôt, un sha de révision et une référence identifiables et immuables | Pour tout artefact publié, un tiers retrouve dépôt + sha dans la provenance et `git show <sha>` correspond | Threat A (soumettre un changement non voulu), B (compromettre le contrôle de source) — à confirmer | source-requirements.md › Revisions are immutable and uniquely identifiable |
| Build | Le processus est cohérent et ses paramètres sont déclarés ; aucun paramètre externe non déclaré | Deux builds au même sha avec les mêmes paramètres déclarés donnent les mêmes empreintes ; un paramètre non déclaré est refusé | Threat E (compromettre le processus de build), C (build depuis une source modifiée) | build-requirements.md › Follow a consistent build process |
| Dépendances | Origine et version de chaque dépendance sont déclarées et vérifiées avant build | Le verrou de dépendances est lu et réconcilié ; absent ou divergent ⇒ preuve non certifiante, build refusé | Threat F (utiliser une dépendance compromise) | build-provenance.md (resolvedDependencies) ; à confirmer |
| Artefacts | Empreinte sha256 de la wheel ET de la sdist, publiée avec l'artefact | Chaque fichier distribué a un digest présent dans la provenance et égal au digest recalculé | Threat G (compromettre l'artefact après build), H (distribuer un artefact différent) | build-requirements.md › Provenance Exists |
| Provenance | Description vérifiable de la fabrication ; `buildType` renvoie à une spécification lisible du processus, de son schéma et de ses paramètres | La provenance existe, est jointe à la Release, `buildType` résout vers un document public, `externalParameters` listés | Threat E, I (falsifier la provenance) — à confirmer | build-provenance.md ; build-requirements.md › Distribute provenance |
| Authenticité | L'identité du constructeur/signataire est vérifiable par le consommateur | Signature de la provenance par la plateforme de build vérifiée contre une identité attendue ; sans signature valide ⇒ rejet | Forged provenance, usurpation du constructeur | build-requirements.md › Provenance is Authentic |
| Isolation | Aucun build ne peut falsifier la preuve ou la provenance d'un autre ni du générateur | Un test/build qui tente d'écrire le dossier de preuve ou d'imiter le lanceur échoue ou est ignoré du verdict | Threat E, « Unforgeable » | build-requirements.md › Provenance is Unforgeable, Isolation strength |
| Publication | Seuls les artefacts aux preuves valides (tests certifiés + provenance authentique + digest égal) sont promus | La promotion refuse tout artefact sans preuve valide, avec preuve d'un autre sha, ou au digest différent | Threat H, G | build-requirements.md › Distribute provenance ; consommateur : vérification |

## C. État réel par garantie (renvoi aux grilles §1 à §8)

Pointeurs d'état : P0-A `42916ff53`, P0-B `aecbf29cf`, P0-C `3fff92ff8`, P0-D `48d15ba02` INTÉGRÉS. P0-A2 (`942f53fbe`)
REJETÉ (garde sur le mauvais chemin) ; reprise P0-A3 EN COURS. Priorités déjà corrigées : P2 = Build L2 ; P1 + P2 forment L2.

| Garantie | Organe existant | Implémentation (fichier:ligne) | Preuve | Lacune | Grille |
|---|---|---|---|---|---|
| Source identifiable | git, `forge_release_gate` | `tools/forge_release_gate.py:69,116,145` ; sha git | `git log` | dépôt/refs protégées INCONNU ; aucune attestation de source | §4.2 |
| Build cohérent | `release.yml` | `release.yml:87,147` ; actions épinglées `suite-pure.yml:30` | lecture | plage build non relue ; plateforme visée non déclarée : INCONNU | §4.1 |
| Dépendances verrouillées et vérifiées | `forge_ci_lock`, `forge_ci_proof.certifie` | `forge_ci_lock.py:156` ; `forge_ci_proof.py:272-281` (P0-C) | NR P0-C (173 verts) | pas de hashes de distribution ; lock py314 = photographie Windows | §5, §6 |
| Empreintes wheel/sdist | `release.yml` | sha256 wheel `release.yml:191-201` | calcul en job | non portées par une provenance ; sdist non cherchée : MANQUANTE | §4.1 |
| Provenance | — | ABSENT (`attest|slsa|provenance` dans workflows) | — | MANQUANTE (P1) | §0, §4.1 |
| Authenticité | attestation PEP 740 | `release.yml:711,717-718` | publication | authentifie l'éditeur, pas la fabrication ; MANQUANTE (P2) | §4.1 |
| Isolation de la preuve | `ci_local`, P0-A | `ci_local.py:7333,7366` (TIMEOUT par délai mesuré) ; écriture `:10059,10133` | NR P0-A | écriture de `ci_proof.json` pilotable par l'environnement ; P0-A3 en cours | §1 |
| Publication gardée | `forge_dist_publish`, `forge_release_gate` | `forge_dist_publish.py:867` ; `forge_release_gate.py:69,116,145` | garde de promotion | `ci_proof.json` non consommé par un workflow : ABSENT | §8 |
| Test absent jamais vert | `ci_local`, P0-B | `ci_local.py:7380-7387` ; recalcul JUnit par bloc | NR P0-B | granularité par événement absente | §6 |

## D. Vérification : NR positif et négatif par garantie

| Garantie | NR POSITIF (propriété tenue passe) | NR NÉGATIF (violation échoue) | Statut |
|---|---|---|---|
| Source | `test_release_lie_au_sha_identifie_nr` | `test_release_sha_inconnu_refusee_nr` | à écrire |
| Build | `test_actions_epinglees_par_sha_nr` (positif) | `test_action_non_epinglee_refusee_nr` | à écrire |
| Dépendances | `test_lock_present_et_conforme_certifie_nr` | `test_lock_absent_ou_illisible_est_non_certifiant_nr` | négatif EXISTE (P0-C) ; positif à vérifier |
| Artefacts | `test_provenance_contient_digest_wheel_nr` | `test_digest_sdist_different_refuse_nr` | à écrire |
| Provenance | `test_release_joint_une_provenance_nr` | `test_buildtype_non_resolvable_refuse_nr` | à écrire |
| Authenticité | `test_provenance_signee_par_plateforme_nr` | `test_provenance_signature_invalide_refusee_nr` | à écrire |
| Isolation | `test_timeout_vient_du_delai_lanceur_nr` (P0-A, à confirmer le nom) | `test_build_ne_peut_pas_ecrire_la_preuve_nr` | positif EXISTE (P0-A) ; négatif à écrire (P0-A3) |
| Publication | `test_pypi_derriere_la_preuve_testpypi_nr` | `test_publication_sans_preuve_valide_refusee_nr` | à écrire / à vérifier |
| Test absent jamais vert | cas JUnit présent ⇒ vert (P0-B) | `test_test_absent_jamais_vert_nr` | EXISTENT (P0-B), noms à confirmer |

### Table de correspondance : garantie → organe → implémentation → preuve → NR

| Garantie | Organe | Implémentation | Preuve | NR (+ / −) |
|---|---|---|---|---|
| Source | `forge_release_gate` | `forge_release_gate.py:69,116,145` | `git log` | `test_release_lie_au_sha_identifie_nr` / `test_release_sha_inconnu_refusee_nr` (à écrire) |
| Build | `release.yml` | `release.yml:87,147` | lecture | `test_actions_epinglees_par_sha_nr` / `test_action_non_epinglee_refusee_nr` (à écrire) |
| Dépendances | `forge_ci_lock`, `forge_ci_proof` | `forge_ci_lock.py:156` ; `forge_ci_proof.py:272-281` | NR P0-C | positif à vérifier / `test_lock_absent_ou_illisible_est_non_certifiant_nr` (existe) |
| Artefacts | `release.yml` | `release.yml:191-201` (wheel seule) | calcul en job | `test_provenance_contient_digest_wheel_nr` / `test_digest_sdist_different_refuse_nr` (à écrire) |
| Provenance | ABSENT | — | — | `test_release_joint_une_provenance_nr` / `test_buildtype_non_resolvable_refuse_nr` (à écrire) |
| Authenticité | PEP 740 | `release.yml:711,717-718` | publication | `test_provenance_signee_par_plateforme_nr` / `test_provenance_signature_invalide_refusee_nr` (à écrire) |
| Isolation | `ci_local` (P0-A) | `ci_local.py:7333,7366,10059,10133` | NR P0-A | positif existe (nom à confirmer) / `test_build_ne_peut_pas_ecrire_la_preuve_nr` (à écrire, P0-A3 en cours) |
| Publication | `forge_dist_publish` | `forge_dist_publish.py:867` | garde de promotion | `test_pypi_derriere_la_preuve_testpypi_nr` / `test_publication_sans_preuve_valide_refusee_nr` (à écrire / à vérifier) |

Non relu ce jour : numéros de ligne et noms de tests (état « à confirmer » tant qu'aucun grep ne les valide).

## 0. Inventaire des organes (existants / ABSENT)

| Organe | État | Pointeur |
|---|---|---|
| `tools/ci_local.py` | existe (~10 200 lignes), organe central | `tools/ci_local.py:6266` (blocs), `:7331` (verdict_bloc), `:10027` (écriture preuve) |
| `tools/forge_ci_proof.py` | existe, manifeste + `certifie()` | `tools/forge_ci_proof.py:173,245,297` |
| `tools/forge_ci_lock.py` | existe (hors liste, nécessaire) | `tools/forge_ci_lock.py:156` (reconcilier) |
| `tools/forge_ci_profil.py` | existe | `tools/forge_ci_profil.py:47,83,106` |
| `tools/forge_ci_selection.py` | existe | `tools/forge_ci_selection.py:140,214` |
| `tools/forge_ci_github_log.py` | existe | `tools/forge_ci_github_log.py:33` |
| `tools/forge_dist_publish.py` | existe | `tools/forge_dist_publish.py:867` (`_lire_certification`) |
| `tools/forge_vol_worker.py` | existe (boîte noire des workers) | `tools/forge_vol_worker.py:61,84` |
| `tools/forge_release_gate.py` | existe | `tools/forge_release_gate.py:69,116,145` |
| `tools/forge_install_acceptance.py` | existe | `tools/forge_install_acceptance.py:58` |
| `.github/workflows/` | suite-pure, release, installation-complete, ci-selfhosted, ci, ci-hosted-essai, docker-publish… | `ls .github/workflows` |
| `docs/ci/` | n'existait pas avant ce livrable | `ls docs/ci` : introuvable |
| Provenance de build / attestation signée | `ABSENT (recherche : attest|provenance|slsa|sigstore|cosign dans .github/workflows/*.yml)` — seul `grep provenance` touche `forge_dist_publish.py:81,1060,1068`, des notes de dépôt, pas une attestation | — |
| Consommation de `ci_proof.json` par un workflow | `ABSENT (recherche : ci_proof|CI_PROOF dans .github/workflows/*.yml)` | — |

## 1. Constat P0 — un test peut-il écrire le vrai `ci_proof.json` ou le vrai journal ?

Établi par lecture. Conclusion : **fuite d'isolement ATTEIGNABLE, non empêchée par construction. Classée P0.**

1. **Le journal du lanceur n'est pas filtré.** Chaque bloc tourne avec `--capture=no` (`tools/ci_local.py:6301`) : tout
   `print` d'un test va sur le même flux que le lanceur, lu par `_run` (`tools/ci_local.py:6991`, `stdout=PIPE`,
   `stderr=STDOUT`). Un test qui imite « ❌ SUITE : … ont tué leur worker » (émise par le lanceur en
   `tools/ci_local.py:6496`), « [ci-proof] … » (`tools/ci_local.py:10139`) ou « [EXE] chaîne … terminée » produit des
   lignes indiscernables dans le texte. Cela explique les lignes parasites du journal `job_b2cd4fae9c5a.log` (journal
   non relu ici : hypothèse cohérente avec le code, pas constat).
2. **Le texte ne décide pas des verdicts de bloc, c'est voulu.** `verdict_bloc` ne lit `sortie` que pour chercher
   `_MARQUEURS_TIMEOUT` quand AUCUN JUnit n'existe (`tools/ci_local.py:7351-7364`) : une ligne imprimée par un test
   peut donc fabriquer un `TIMEOUT` (faux rouge/incomplet) mais pas un `PASS`. **Mis à jour : vecteur fermé par
   P0-A `42916ff53`** : le TIMEOUT vient du délai mesuré par le lanceur (`verdict_bloc(..., delai_depasse)`,
   `tools/ci_local.py:7333,7366`), plus d'un texte de test. `_MARQUEURS_TIMEOUT` (`:7221`) reste défini : usage
   résiduel non relu → INCONNU.
3. **Le chemin d'écriture de la vraie preuve est piloté par l'environnement.** `_ecrire_ci_proof` écrit dans
   `NOKIDO_PROOF_DIR` s'il est défini, qui PRIME sur `_PROOF_DIR` (`tools/ci_local.py:10059`), sous le nom fixe
   `ci_proof.json` (`:10133`). La CI de référence exporte `NOKIDO_PROOF_DIR`, `NOKIDO_TARGET_SHA` et
   `NOKIDO_EXECUTION_ID` dans l'environnement du sous-processus `ci_local` (`tools/ci_local.py:8369-8373`). Les
   sous-processus pytest de bloc reçoivent `env_base` + `env_liste` (`tools/ci_local.py:6306`) : l'héritage de ces
   variables par les tests n'a PAS été prouvé nul (`env_base` non lu → INCONNU).
4. **Aucune garde globale.** `tests/conftest.py` n'a aucun fixture `autouse` qui retire `NOKIDO_PROOF_DIR`
   (`grep NOKIDO_PROOF tests/conftest.py` : vide). L'isolation est par convention, test par test : `delenv` +
   `setattr(_PROOF_DIR)` dans `tests/nr/test_ci_proof_cable_nr.py:32-33,109-110` et
   `tests/nr/test_ci_proof_reachability_nr.py:211,248-249`, `setenv` vers `tmp_path` en
   `tests/nr/test_ci_proof_reachability_nr.py:208` et `tests/nr/test_capture_sur_worktree_de_preuve_nr.py:197`.
   Tout test futur qui appelle `_ecrire_ci_proof` ou `_inscrire_generation` sans ce rituel, sous une CI de
   référence, écrit dans le vrai dossier d'artefacts. Les tests existants relus isolent bien ; la propriété
   « aucun test ne peut » n'est pas garantie.
5. **Le contenu d'un test est aussi la preuve de la preuve.** `tests/nr/test_ci_emet_rel_sur_echec_nr.py:46,54,64`
   règle `_PROOF_DIR` mais pas `NOKIDO_PROOF_DIR` : sans effet ici (`_emettre_rel` lit `_PROOF_DIR`,
   `tools/ci_local.py:7667`), mais montre que le contrat d'isolement n'est pas uniforme.

Correctif minimal proposé : fixture `autouse` de session dans `tests/conftest.py` qui supprime
`NOKIDO_PROOF_DIR`/`NOKIDO_PROOF_WORKTREE`/`NOKIDO_TARGET_SHA`/`NOKIDO_EXECUTION_ID` de l'environnement des tests, et
un jeton d'écriture (nonce) que seul le processus lanceur connaît ; le lanceur certifie à partir des JUnit par bloc,
pas du texte.

## 2. DORA + indicateurs CI internes

| Exigence | Organe existant | Preuve actuelle | Verdict | Lacune | Modification minimale | NR proposé |
|---|---|---|---|---|---|---|
| Délai de mise en production (lead time commit→release) | `forge_dist_publish.py`, `release.yml` | `release.yml:97` (sorties de build), `ci_local.py:8369` (identité d'exécution). Aucun calcul de durée trouvé : `ABSENT (recherche : lead_time\|DORA dans tools/*.py)` | ABSENT | pas d'horodatage commit/tag/publication rapproché | `forge_ci_proof.manifeste(extra=)` : ajouter `t_debut/t_fin` ; `forge_dist_publish` lit le tag | `test_dora_delai_calculable_depuis_la_preuve_nr` : échoue si un manifeste certifiant n'a pas de `t_fin` |
| Fréquence de déploiement | `release.yml` | une publication = un tag `v*` (`release.yml:11-13`) ; aucun comptage | PARTIEL | comptable à la main via tags, non calculé | script de lecture des tags dans `forge_release_gate` | `test_dora_frequence_compte_les_tags_nr` : échoue si 2 tags donnent 1 |
| Taux d'échec des changements | `ci_local.verdict_suite` | `ci_local.py:7367-7388` (rouges/sans_preuve par run) ; pas d'agrégat inter-runs | PARTIEL | verdict par run seulement | agrégateur sur les `ci_proof.json` archivés | `test_dora_taux_echec_ne_compte_pas_un_run_incomplet_comme_vert_nr` |
| Temps de récupération (MTTR) | — | `ABSENT (recherche : mttr\|rouge_vert\|temps_de_retablissement)` | ABSENT | | `forge_ci_github_log` (déjà lecteur de runs) étendu | `test_mttr_rouge_vers_vert_nr` |
| Taux de retravail | — | `ABSENT (recherche : retravail\|rework)` | ABSENT | | idem, via reverts/hotfix dans `git log` | `test_taux_retravail_nr` |
| P50/P95 de durée de run | `ci_local._telemetrie` | `ci_local.py:7235-7239` (`_TELEMETRIE` embarquée dans la preuve, `ci_local.py:10131`) | PARTIEL | télémétrie par run, aucun centile | calcul sur la télémétrie des preuves | `test_p95_duree_lu_des_preuves_nr` |
| Runs incomplets / tests non exécutés | `verdict_suite`, `verdict_bloc` | `ci_local.py:7380-7387` (`SUITE_INCOMPLETE`), `7357-7361` (JUnit sans cas = UNKNOWN) | PARTIEL | taux non agrégé ; `skipped` retirés du compte (`:7360`) sans total dans la preuve | publier `attendus/sélectionnés/exécutés/ignorés` dans le manifeste | `test_tests_non_executes_comptes_nr` |
| Flaky rate | `_suite_avec_reprise` | `ci-selfhosted.yml:245` (mention de la reprise auto) ; calcul : INCONNU | INCONNU | une relance verte ne doit pas effacer le 1er échec (cf. §3) | tracer chaque tentative dans la preuve | `test_relance_verte_garde_le_premier_echec_nr` |
| RAM P95/pic | `_echantillonner_pic_shard` | `ci_local.py:6359` (pic mémoire privée par shard), `6323-6324` | PARTIEL | pic imprimé et gardé en mémoire, pas dans `ci_proof.json` | passer `memoire_pics` dans `extra` | `test_pic_memoire_dans_la_preuve_nr` |
| Faux verts détectés | `forge_ci_proof.certifie` | `forge_ci_proof.py:245-280`, `ci_local.py:10194-10208` (TESTS_HORS_PROOF) | PARTIEL | détection interne, pas de compteur | `extra["faux_verts"]` | `test_faux_vert_compte_nr` |

## 3. Google SRE — release engineering

| Exigence | Organe existant | Preuve actuelle | Verdict | Lacune | Modification minimale | NR proposé |
|---|---|---|---|---|---|---|
| Build hermétique | `suite-pure.yml` | `suite-pure.yml:37` (`pip install --no-deps -r requirements.nokido_py314.lock`) ; pas de `--require-hashes` (présence de hash dans le lock : INCONNU) | PARTIEL | hermétique côté dépendances Python seulement ; réseau, OS du runner (`runs-on` matrice, `:23`) non figés | `--require-hashes` + image figée | `test_suite_pure_installe_avec_hashes_nr` : échoue si le workflow n'a pas `--require-hashes` |
| Artefact unique promu | `release.yml`, `forge_dist_publish` | `release.yml:191-201` (sha256 de la wheel construite), `release.yml:754-770` (PyPI sert les mêmes octets que la Release), `release.yml:388-393` (TestPyPI) | CONFORME (côté publication) | la promotion publie, mais l'artefact n'est pas lié à `ci_proof.json` (`ABSENT`, §0) | `forge_dist_publish._lire_certification` : exiger le sha de wheel dans la preuve | `test_release_lie_wheel_et_preuve_nr` |
| Budget d'erreur | — | `ABSENT (recherche : error_budget\|budget_erreur)` | ABSENT | | P2 : seuil sur le taux d'échec DORA | `test_budget_erreur_gele_la_promotion_nr` |
| Canari | — | `ABSENT (recherche : canari\|canary dans .github/workflows)` ; `sonde-*.yml` sondent des plateformes, non un canari | ABSENT | | P2 | `test_canari_avant_pypi_nr` |
| Rollback | — | `release.yml:13` : une version PyPI ne se re-uploade jamais ; aucun chemin de retrait | ABSENT | | P2 : procédure `yank` dans `forge_dist_publish` | `test_rollback_documente_et_outille_nr` |
| Distinguer blocage / crash / timeout / échec / environnement | `verdict_bloc`, `forge_vol_worker` | `ci_local.py:7331-7364` (PASS/FAIL/ERROR/TIMEOUT/UNKNOWN), `forge_vol_worker.py:117-125` (os._exit vs arrêt sans os._exit), `forge_ci_lock.py:156-185` (environnement DIVERGENT) | PARTIEL | `crash worker` et `défaut d'environnement` n'ont pas d'état de verdict propre : le premier passe par le texte (`ci_local.py:6496`), le second par `certification_state` | ajouter `CRASH` et `ENV` aux états de `verdict_bloc` | `test_verdict_bloc_distingue_crash_et_env_nr` |
| Une relance verte n'efface pas le 1er échec | `_suite_avec_reprise` | `ci_local.py:8321-8327` (reprise n'accepte que CAPTURED/SUITE_COMPLETE même contrat, même machine) | PARTIEL | trace des tentatives successives non vérifiée (`_suite_avec_reprise` non lue) → INCONNU | historique `tentatives[]` dans le manifeste | `test_relance_verte_garde_le_premier_echec_nr` |

## 4. SLSA v1.2 — registre exigence par exigence

Source normative unique : markdown source de la spec v1.2 (balise v1.2, commit 19e4e2f005f8), `build-requirements.md`
(tableau « Build levels », l. 31-65 ; descriptions l. 94-336) et `source-requirements.md` (tableaux « Requirements »,
l. 183-493). L'ancienne fiche de veille V13 (SLSA v1.0, LEGACY_UNVERIFIED) n'est pas une référence.
`build-track-basics.md` et `build-provenance.md` : le contenu du prédicat n'est pas utilisé ici (aucune ligne ne s'y
appuie).

**Règle owner : aucun niveau n'est déclaré tant que CHAQUE exigence du niveau n'est pas SATISFAITE et vérifiable.**
**Niveaux déclarés aujourd'hui : Build L0 (aucun), Source L0 (aucun).** Source L4 : reporté (un seul mainteneur).

Constats transverses : `grep -rniE "attest|slsa|provenance" .github/workflows` = 0 résultat (relevé à ce commit).
L'attestation PEP 740 de `pypa/gh-action-pypi-publish` (`release.yml:717-718`, OIDC `:711`) authentifie l'éditeur, non la
fabrication ; elle n'est pas comptée comme provenance de build. `ci_proof.json` est une preuve de TEST, pas de BUILD.

### 4.1 Build (build-requirements.md)

| Exigence (section v1.2) | Niveau | Preuve actuelle ou ABSENT (motif) | Verdict | Modification minimale (organe existant) | NR |
|---|---|---|---|---|---|
| Producer › Choose an appropriate build platform | L1 L2 L3 | build sur runner GitHub hébergé (`release.yml:87`) ; capacité de cette plateforme à produire de la provenance L2/L3 : non démontrée depuis le dépôt | INCONNU | `release.yml` : déclarer la plateforme visée et le niveau visé (doc de release) | `test_plateforme_build_declaree_nr` |
| Producer › Follow a consistent build process | L1 L2 L3 | workflow versionné, `SOURCE_DATE_EPOCH` (`release.yml:147`), actions épinglées par sha (`suite-pure.yml:30`) ; plages build `release.yml:87-203` non relues ligne à ligne | INCONNU | relire la plage ; outil existant `forge_ci_pin_actions.py` | `test_actions_epinglees_par_sha_nr` |
| Producer › Distribute provenance | L1 L2 L3 | ABSENT (motif : `attest\|slsa\|provenance` dans `.github/workflows`) | MANQUANTE | `release.yml` : joindre la provenance à la Release (job `create-release`) | `test_release_joint_une_provenance_nr` |
| Provenance generation › Provenance Exists (digest du paquet + comment produit) | L1 L2 L3 | ABSENT (motif : provenance de build) ; `forge_ci_proof.py:56-58` décrit les tests ; sha256 de la wheel calculé seulement dans `release.yml:191-201`, non porté par une provenance ; sdist : non cherché | MANQUANTE | `forge_ci_proof.manifeste` / `release.yml` : provenance avec digest wheel + sdist, source, entrées | `test_provenance_contient_digest_wheel_nr` |
| Provenance generation › Provenance is Authentic | L2 L3 | ABSENT (motif : signature, `id-token` hors publication) ; `ci_proof.json` écrit par le processus qui juge, sans signature (`ci_local.py:10027+`) ; l'attestation PEP 740 est produite dans le job de publication, hors build | MANQUANTE | `release.yml` : job d'attestation hébergé, vérifié côté consommateur | `test_provenance_signee_par_plateforme_nr` |
| Provenance generation › Provenance is Unforgeable | L3 | le build peut écrire le dossier de preuve (§1.3) ; P0-A2 (isolement de l'écriture) non fait | MANQUANTE | séparer le générateur du build ; P0-A2 | `test_build_ne_peut_pas_ecrire_la_preuve_nr` |
| Isolation strength › Hosted | L2 L3 | build hébergé `release.yml:87` ; gate principal `self-hosted` (`ci-selfhosted.yml:131`) ; publication depuis runner hébergé : non vérifiée pour toutes les étapes | INCONNU | publier seulement depuis le job hébergé | `test_publication_depuis_runner_heberge_nr` |
| Isolation strength › Isolated | L3 | INCONNU (garanties GitHub non démontrées ici ; éphémérité du runner `self-hosted` non vérifiée) | INCONNU | évaluation SÉPARÉE (§7, P3) | `test_runner_selfhosted_non_reutilise_pour_publier_nr` |

Verdict de niveau : **Build L1 non atteint** (Distribute provenance et Provenance Exists MANQUANTES) ; L2 et L3 non
atteints a fortiori.

### 4.2 Source (source-requirements.md)

| Exigence (section v1.2) | Niveau | Preuve actuelle ou ABSENT (motif) | Verdict | Modification minimale (organe existant) | NR |
|---|---|---|---|---|---|
| Organization › Choose an appropriate Source Control System | L1-L3 | GitHub ; capacité à émettre des attestations de source du niveau visé : non démontrée | INCONNU | documenter le niveau visé | — |
| SCS › Repositories are uniquely identifiable | L1-L3 | URL GitHub stable du dépôt (réglage hors dépôt, non lu ce jour) | INCONNU | — | — |
| SCS › Revisions are immutable and uniquely identifiable | L1-L3 | identifiant = sha git (digest du contenu : « nothing more is needed », l. 302) ; vérifiable par `git log` | SATISFAITE | — | — |
| SCS › Human readable changes | L1-L3 | diffs git/GitHub ; aucun pointeur dans le dépôt | INCONNU | — | — |
| SCS › Source Verification Summary Attestations | L1-L3 | ABSENT (motif : `verifiedLevels\|SLSA_SOURCE_LEVEL` dans le dépôt, non cherché hors workflows) ; sans VSA la révision est Source Level 0 (l. 327-328) | MANQUANTE | dépend de l'SCS ; à documenter | — |
| Organization › Configure the SCS to control access and enforce history (accès, tags non déplaçables) | L2 L3 | rulesets/branches protégées/tags : réglage GitHub non consulté ; `.github/CODEOWNERS` seul ne suffit pas | INCONNU | `forge_release_gate` : lecture des rulesets, consignée en doc datée | `test_ref_protegee_exigee_pour_release_nr` |
| Organization › Safe Expunging Process | L2 L3 | ABSENT (motif : `expung` dans `docs/`, non cherché) | INCONNU | documenter le processus | — |
| SCS › History (pas de force-push, journal des changements de refs) | L2 L3 | `forge_release_gate.py:153` lit `origin/<branche>` ; interdiction du force-push : non lisible | INCONNU | idem rulesets | — |
| SCS › Continuity | L2 L3 | ABSENT (motif : trace de date de début de contrôle) | MANQUANTE | doc datée des contrôles | — |
| SCS › Identity Management | L2 L3 | identités GitHub ; documentation de l'attribution : ABSENTE du dépôt | INCONNU | doc | — |
| SCS › Source Provenance | L2 L3 | ABSENT (aucune attestation de source dans le dépôt) | MANQUANTE | dépend de l'SCS | — |
| Organization › Continuous technical controls | L3 L4 | ABSENT (aucune doc des contrôles) ; P0-D `48d15ba02` (`pull_request_target` sûr) est un contrôle de workflow, non documenté comme tel | MANQUANTE | doc des contrôles dans la doc de release | — |
| SCS › Protected Named References | L3 L4 | réglage GitHub non lu | INCONNU | idem rulesets | — |
| SCS › Two-party review | L4 | reporté (un seul mainteneur) ; L4 hors cible | MANQUANTE (hors cible, L4 reporté) | — | — |

Verdict de niveau : **Source L1 non déclaré** (VSA MANQUANTE, dépôt/lisibilité INCONNUS) ; L2, L3 non atteints.

## 5. Twelve-Factor

| Exigence | Organe existant | Preuve actuelle | Verdict | Lacune | Modification minimale | NR proposé |
|---|---|---|---|---|---|---|
| Build / release / run séparés | `release.yml` | jobs `build` → `verify-testpypi` → `publish` → release (`release.yml:244,706,728`) | CONFORME | le run (installation) est rejoué après publication (`release.yml:874-898`) | — | `test_pypi_derriere_la_preuve_testpypi_nr` (propriété déjà dite en `release.yml:703-706`) |
| Dépendances déclarées | `requirements*.lock`, `pyproject` | `requirements-ci.lock`, `requirements.nokido_py314.lock` (présents à la racine) | CONFORME (déclaration) | | — | — |
| Dépendances verrouillées ET vérifiées | `forge_ci_lock`, `forge_ci_proof.certifie` | `ci_local.py:10076-10087` (réconciliation) ; depuis P0-C (`3fff92ff8`), `certifie()` refuse sans `dependency_lock_hash` (`forge_ci_proof.py:272-274`) et si `dependency_match != "CONFORME"` (`:278-281`), liste blanche | PARTIEL | la CERTIFICATION exige le lock (acquis) ; mais les locks n'ont pas de hashes de distribution (`--require-hashes` impossible) et le lock py314 est une photographie Windows : l'installation n'est pas vérifiée | hashes par OS et version de Python (décision owner) | `test_lock_absent_ou_illisible_est_non_certifiant_nr` (P0-C, 173 verts à l'intégration) |
| Config hors code | — | INCONNU (non audité) | INCONNU | | | — |
| Parité des environnements | `forge_ci_proof` (`environment_fingerprint`), `forge_ci_lock` | `forge_ci_proof.py:56-58` (empreinte exigée), `forge_ci_lock.py:156` (réconciliation) | PARTIEL | parité CI/publication non prouvée : suite-pure sur matrice d'OS, gate principal `self-hosted`, publication sur runner GitHub | comparer l'empreinte de la preuve à celle du job de publication | `test_empreinte_preuve_egale_empreinte_publication_nr` : échoue si elles diffèrent sans motif déclaré |
| Processus jetables / sans état | — | INCONNU (non audité) | INCONNU | | | — |
| Journaux comme flux | `ci_local._run` | `ci_local.py:6991` (PIPE + STDOUT) ; mais le flux est aussi la source des faux verdicts (§1.1) | PARTIEL | le flux n'est pas séparé du canal de preuve | canal de preuve distinct (fichier JUnit/événements) | `test_flux_texte_ne_decide_pas_du_verdict_nr` |

## 6. Contrat de preuve (exigence owner P0)

Source principale : `tools/forge_ci_proof.py` (SCHEMA 2, `:38`) et son écriture `tools/ci_local.py:10027+`.

| Exigence | Organe existant | Preuve actuelle | Verdict | Lacune | Modification minimale | NR proposé |
|---|---|---|---|---|---|---|
| SHA + état exact de l'arbre | `forge_ci_proof` | `CHAMPS_REQUIS` : `target_sha`, `observed_head` (`forge_ci_proof.py:56-58`) ; état de l'arbre sale/propre : INCONNU (non relu) | PARTIEL | le sha est exigé, l'arbre modifié non vérifié | champ `tree_state` exigé | `test_preuve_refuse_arbre_sale_nr` |
| Plan attendu / sélectionné / exécuté | `forge_ci_proof`, `forge_ci_selection` | `test_plan_hash` exigé (`forge_ci_proof.py:56`) ; hash du plan, pas les trois listes | PARTIEL | pas de comparaison attendu vs exécuté dans la preuve | publier les trois ensembles et leur différence | `test_plan_execute_inferieur_a_attendu_non_certifiant_nr` |
| Environnement (Python, OS, dépendances) | `forge_ci_proof`, `forge_ci_lock` | `environment_fingerprint` exigé (`forge_ci_proof.py:57`) | PARTIEL | versions détaillées : INCONNU | détailler dans `manifeste` | `test_empreinte_environnement_detaillee_nr` |
| `dependency_lock_hash` ABSENT = NON certifiant | `forge_ci_proof.certifie` | absent de `CHAMPS_REQUIS` (`:52-58`), non bloquant sauf `exiger=` (`:259`, `:272`) | CONFORME (P0-C `3fff92ff8`) | refus de certifier sans lock : `forge_ci_proof.py:272-281` (hors `CHAMPS_REQUIS`, mais bloquant dans `certifie()`) | — | `test_lock_absent_non_certifiant_nr` |
| Début/fin/état terminal par test | `ci_local`, JUnit | JUnit par bloc (`ci_local.py:7351-7364`) ; événements par test : `ABSENT (recherche : evenement par test dans la preuve)` | PARTIEL | granularité du bloc, non du test | journal d'événements par test (plugin pytest) | `test_evenement_par_test_present_nr` |
| Ressources par shard | `_echantillonner_pic_shard` | `ci_local.py:6359` ; hors `ci_proof.json` | PARTIEL | pic non porté par la preuve | `extra["memoire_pics"]` | `test_ressources_shard_dans_la_preuve_nr` |
| Résultat RECALCULABLE depuis les événements | — | `ABSENT` : la preuve porte un verdict de lanceur | ABSENT | le verdict n'est pas rejouable | fonction de recalcul dans `forge_ci_proof` | `test_verdict_recalcule_egal_verdict_stocke_nr` |
| Test absent jamais vert | `verdict_suite` | `ci_local.py:7380-7387` (`SUITE_INCOMPLETE`), `:10194-10208` (TESTS_HORS_PROOF) | PARTIEL | vérifié par bloc, pas par test | comparer au plan | `test_test_absent_jamais_vert_nr` |
| Shard disparu non compensé par le JUnit fusionné | `verdict_bloc` | INCONNU (fusion non relue) | INCONNU | | | `test_shard_disparu_non_compense_nr` |
| Statuts CAPTURED / NO_CAPTURE / TESTS_HORS_PROOF | `forge_ci_proof` | `forge_ci_proof.py:41` (`NO_CAPTURE`, `CAPTURE_REFUSED`, `CAPTURED`) ; `TESTS_HORS_PROOF` : `ci_local.py:10194-10208` | CONFORME | | — | — |

## 7. Priorités

Ordre corrigé (décision owner 09/12) : si la cible est Build L2, l'authenticité de la provenance générée par une
plateforme hébergée fait partie de L2 et n'est plus en P2.

**P0 — intégrité de la preuve CI** (état réel)
- P0-A `42916ff53` INTÉGRÉ : le TIMEOUT vient du délai du lanceur, jamais d'un texte de test.
- P0-C `3fff92ff8` INTÉGRÉ : sans verrou de dépendances la preuve n'est pas certifiante.
- P0-D `48d15ba02` INTÉGRÉ : tout job `pull_request_target` reste sûr (NR).
- P0-B `aecbf29cf` INTÉGRÉ : test attendu sans cas JUnit = jamais vert (par test), skip = exécuté-ignoré, verdict recalculé depuis les JUnit par bloc, arbre modifié ou illisible = non certifiant (coût : une collecte `--collect-only` par bloc).
- P0-A2 (`942f53fbe`) REJETÉ (garde sur le mauvais chemin) ; reprise P0-A3 EN COURS : isolement de l'écriture de la preuve (§1 : fixture de session, nonce du lanceur) ; condition de
  *Unforgeable* (Build L3) et de toute confiance en `ci_proof.json`.
- Ensuite dans P0 : verdict recalculable depuis des événements par test ; plan attendu/sélectionné/exécuté ; états
  `CRASH` et `ENV` distincts (§3, §6).

**P1 — provenance réelle des artefacts** : empreintes (sha256) et origine de la wheel et de la sdist portées par une
provenance (*Provenance Exists*, *Follow a consistent build process*) ; liaison wheel ↔ `ci_proof.json` (§3).

**P2 — Build L2 : authentification, distribution, vérification consommateur** : *Provenance is Authentic* (attestation
signée par la plateforme hébergée), *Distribute provenance* (jointe à la Release), vérification côté consommateur,
*Hosted*. Prérequis : P0 et P1. Source L2/L3 (rulesets, tags, VSA) : lecture des réglages GitHub, parallèle.

**P3 — évaluation SÉPARÉE de l'isolation (Build L3)** : *Isolated*, *Unforgeable* ; ne bloque pas L2.

**P4** — profil mémoire historique → parallélisme (`forge_ci_profil`) ; métriques CI et DORA agrégées (§2) ;
préproduction, canari, rollback, budget d'erreur (§3).

## 8. Ce que la proprioception peut prouver aujourd'hui

Question : « qu'est-ce qui prouve que cette version est vérifiée et publiable ? »

Preuves existantes :
- Identité du sujet et plan : `ci_proof.json` (`forge_ci_proof.py:56-58`), écrit par `ci_local.py:10027+`.
- Verdict de suite qui ne ment pas par omission : `ci_local.py:7380-7387`.
- Réconciliation du lock : `forge_ci_lock.py:156`.
- Garde de promotion : `forge_dist_publish.py:867` (`_lire_certification`), `forge_release_gate.py:69,116,145`.
- Même octets Release/PyPI : `release.yml:191-201`, `:754-770`.

Preuves manquantes :
- Événements par test ; résultat recalculable (lock obligatoire : acquis, P0-C).
- Isolement garanti de la preuve (§1) ; consommation de `ci_proof.json` par un workflow (ABSENT).
- Provenance de build signée, refs protégées (INCONNU, config GitHub non consultée), canari et rollback (ABSENT).

Aucun niveau SLSA n'est déclaré.

## R12. Exigences de distribution manquantes (décisions owner 09/12 ; SPEC seule, aucun code)

Décisions : build de RELEASE seul sur runner hébergé GitHub (CI reste self-hosted) ; dépôt TUF OPÉRÉ par Nokido (TUF-* de
R8.4b : le « NOT_APPLICABLE » n'est pas retenu) ; in-toto après SLSA, clé propriétaire scellée TPM ; ordre : réconciliation
→ rejeu → push → SLSA L3 → in-toto → politique + TUF. Circuits existants couverts, non remplacés : dépôt public
(`MIRROR.md`), PyPI `nokido-agent` (`.github/workflows/release.yml`, publish l. 711), GitHub Releases + SHA-256
(`tools/forge_release_assets.py` `verifier_lot` l. 420 ; `docs/RELEASE.md`), Track B propriétaire
(`tools/build_dist.py`), promotion (`tools/forge_dist_publish.py` `_lire_certification` l. 867).
Toute ligne naît UNKNOWN ou FAIL ; aucun PASS sans NR positif ET négatif cité. Les NR nommés sont « à écrire ».
Colonnes : requirement_id | source | modality | scope | threat | acceptance_criteria | evidence (preuve attendue) | organe | status.

| requirement_id | source | modality | scope | threat | acceptance_criteria | evidence | organe | status |
|---|---|---|---|---|---|---|---|---|
| UPD-POLICY-CANAUX-001 | décision owner 09/12 ; TUF › Goals | MUST | politique de MAJ | canal ambigu, version de test servie en stable | trois canaux nommés (stable public, préversion, propriétaire) ; chaque version appartient à un seul canal ; le client ne traverse jamais de canal sans demande explicite | NR positif `test_canal_stable_sert_stable_nr` + négatif `test_prerelease_absente_du_canal_stable_nr` (à écrire) | INCONNU (canaux implicites : PyPI/Release `release.yml`, Track B `docs/RELEASE.md`) | FAIL |
| UPD-POLICY-SELECT-001 | décision owner 09/12 | MUST | sélection côté client | installation d'un artefact incompatible | sélection déterministe par (produit, version, OS, architecture, canal, compatibilité) ; aucune correspondance ⇒ refus explicite, jamais de repli silencieux | NR positif + négatif `test_selection_os_arch_incompatible_refusee_nr` (à écrire) | INCONNU | FAIL |
| UPD-POLICY-CLIENT-001 | décision owner 09/12 ; TUF › client workflow | MUST | comportement client | contournement par échec réseau, gel | fréquence de contrôle bornée ; cache borné par l'expiration des métadonnées ; hors ligne : aucune installation nouvelle, état conservé ; échec de vérification ⇒ REFUS (fail-closed), jamais installation « malgré » | NR positif + négatif `test_echec_verification_refuse_installation_nr` (à écrire) | INCONNU (aucun client) | FAIL |
| UPD-POLICY-CLES-001 | TUF › Root role, Goals ; TUF-COMPROMISE-001 | MUST | gouvernance des clés | clé perdue, compromise, cérémonie opaque | rotation planifiée, révocation, procédure d'urgence (seuil atteint = mise à jour hors bande), récupération après perte, cérémonie de clés journalisée et à témoins | revue de procédure + journal de cérémonie (inexistants) | INCONNU | UNKNOWN |
| UPD-ROLLBACK-SOFT-001 | décision owner 09/12 ; TUF-ROLLBACK-001 | MUST | retour logiciel | downgrade accepté comme « retour arrière » | un retour à une version antérieure est publié comme NOUVELLE révision de distribution (numéro supérieur) ; les versions des métadonnées TUF ne décroissent jamais | NR positif `test_retour_arriere_publie_en_revision_superieure_nr` + négatif `test_version_metadonnee_decroissante_refusee_nr` (à écrire) | INCONNU (PyPI interdit la ré-upload, `docs/RELEASE.md` ; aucune règle de révision) | FAIL |
| TUF-CLIENT-001 | TUF › Detailed client workflow | MUST | client de MAJ Nokido | installation d'un artefact non authentique | vérifie rôles, signatures, seuils, versions, expirations ET empreintes AVANT installation | NR positif + négatif `test_client_refuse_signature_sous_seuil_nr` (à écrire) | INCONNU (aucun client ; lecture seule de sommes : `forge_release_assets.py:420`) | FAIL |
| TUF-CLIENT-002 | TUF › client workflow (état de confiance) | MUST | état local du client | rejeu d'anciennes métadonnées après redémarrage | l'état de confiance (root, versions timestamp/snapshot) est conservé entre deux mises à jour et sert de plancher | NR positif + négatif `test_etat_confiance_persiste_refuse_ancien_timestamp_nr` (à écrire) | INCONNU | FAIL |
| TUF-ORIGIN-001 | décision owner 09/12 ; TUF-ROLES-001, TUF-ROOT-001, TUF-ONLINEKEY-001 | MUST | dépôt TUF opéré | un seul point de compromission | origine HTTPS distincte du dépôt de code ; root hors ligne à seuil multipartite ; targets = autorité de publication distincte du constructeur ; timestamp en ligne, expiration courte | inspection d'origine + NR `test_origine_tuf_distincte_du_depot_code_nr` (à écrire) | INCONNU (`MIRROR.md` : dépôt de code seul) | FAIL |
| TUF-PRIVE-001 | décision owner 09/12 ; Track B | MUST | canal propriétaire | croire que TUF contrôle l'accès | TUF ne fournit ni contrôle d'accès ni confidentialité ; l'authentification du canal est conservée ; métadonnées sensibles jamais publiques | NR positif + négatif `test_metadonnees_proprietaires_non_publiques_nr` (à écrire) | INCONNU (distribution privée décrite dans `docs/RELEASE.md`, aucun organe constaté) | UNKNOWN |
| SLSA-ARTEFACTS-001 | décision owner 09/12 ; SLSA-BUILD-PROV-001 | MUST | tout artefact distribué (wheel, sdist, archives, installateurs, Knowledge Pack, docsets) | revendiquer L3 pour un artefact construit sur poste | chaque artefact est produit par le builder attesté OU porte une chaîne de preuve distincte nommée ; un artefact construit localement ne revendique jamais la provenance L3 de la wheel | NR positif + négatif `test_artefact_local_sans_revendication_l3_nr` (à écrire) | `tools/forge_release_assets.py:420` (liste, sans provenance) ; `release.yml:734` | FAIL |
| PYPI-PEP740-001 | décision owner 09/12 ; PEP 740 ; SLSA-BUILD-AUTH-001 | MUST | wheel et sdist | confondre publication et fabrication | l'attestation de PUBLICATION (Trusted Publishing) est conservée ET distincte de la provenance de BUILD SLSA ; les deux sont jointes pour wheel et sdist | NR positif + négatif `test_deux_attestations_distinctes_jointes_nr` (à écrire) | `release.yml:711` (OIDC présent ; conservation de l'attestation non constatée) | UNKNOWN |
| SIGN-MATRICE-001 | décision owner 09/12 | MUST | politique de signature | mécanisme appliqué au mauvais objet | tableau « quel mécanisme signe quoi » : Sigstore/provenance pour les artefacts de build ; signatures de rôles TUF pour les métadonnées (jamais Sigstore) ; clés in-toto pour layout/links ; `SHA256SUMS` sans signature directe si TUF en authentifie les empreintes | revue + NR `test_sha256sums_authentifie_par_tuf_nr` (à écrire) | INCONNU (`SHA256SUMS` non signé aujourd'hui : `docs/RELEASE.md`) | FAIL |
| INTOTO-KEYAUTHZ-001 | décision owner 09/12 ; INTOTO-LAYOUT ; `tests/nr/test_tpm_isolation_nest_pas_non_exportabilite_nr.py` | MUST | clé propriétaire scellée TPM | tout processus local fait signer un layout | la clé ne signe un layout que sur demande d'un signataire AUTORISÉ, prouvé par un contrôle d'autorisation ; non-exportabilité ≠ isolation d'usage | NR positif (autorisé) + négatif (non autorisé refusé) `test_layout_signe_seulement_si_autorise_nr` (à écrire) | `tests/nr/test_tpm_isolation_nest_pas_non_exportabilite_nr.py` (principe) ; `tests/nr/test_dpop_tpm_autorisation_nr.py` (autorisation TPM, à évaluer) ; signature de layout INCONNU | FAIL |
| DIST-GATE-001 | décision owner 09/12 ; PROOF-PROMO-001 | MUST | passage d'une version à « installable » par canal | publication avec une preuve manquante | aucune version installable sur un canal tant que les preuves SLSA, in-toto et TUF requises pour ce canal ne sont pas TOUTES vérifiées | NR positif + négatif `test_une_preuve_manquante_bloque_le_canal_nr` (à écrire) | `tools/forge_dist_publish.py:867` (certification seule) ; `forge_release_gate.py:69,116,145` | FAIL |

### R12.1 Note de décision technique SLSA-GEN-CHOIX-001 (pas une exigence)

Choix du générateur à trancher AU CHANTIER SLSA (après rejeu et push), pas avant. Trois candidats ; maintenance
CONSTATÉE le 09/12 par `gh api repos/<dépôt>` (champs `archived`, `pushed_at`), le reste à constater au chantier :

| critère | A. `slsa-framework/slsa-github-generator` v2.1.0 | B. `slsa-framework/actions` (`attest_actions.yml`) + `slsa-attester` (watcher/v1) + `slsa-framework/verifier` | C. attestations natives GitHub (`actions/attest-build-provenance`) |
|---|---|---|---|
| maintenance | ARCHIVÉ (`archived: true`, dernier push 2026-12-02) : référence de comparaison, jamais retenu | ACTIF (dernier push 2026-12-09) : successeur désigné | maintenu par GitHub (à constater au chantier) |
| version SLSA du prédicat | v1.0 | à constater (v1.x attendu) | v1.0 selon la documentation GitHub ; aucun transfert de niveau vers v1.2 |
| paramètres externes (SLSA-BUILD-EXTPARAM-001) | enregistre `vars` et les entrées du workflow | n'enregistre PAS `vars` ; seules les entrées réelles du workflow observé | à constater |
| forme imposée | workflow réutilisable | release publiée, `build-from-source: false`, action épinglée par SHA de commit | étape dans `release.yml` |
| séparation build / provenance (SLSA-BUILD-UNFORGE-001) | workflow réutilisable isolé | watcher distinct du build | à vérifier (étape dans le même job) |

Test décisif EXTPARAM, commun aux trois : chaque paramètre qui change les octets de l'artefact figure dans
`externalParameters`, ou est EXCLU du build et l'exclusion est dite (exemple : `NOKIDO_EDITEUR`). Un candidat qui laisse
un tel paramètre hors des deux cas est écarté. Avant le chantier : ingérer la documentation de B
(`tools/forge_ingest_github_repo.py --url`), jamais la deviner. Décision et motif à consigner par l'owner au chantier SLSA L3.

## R12b. Environnement de test construit depuis le lock (lot CI-2, owner 09/12 ~22 h 30)

**Diagnostic (mesuré 10/12, `forge_ci_lock.reconcilier` sous `laforge_py314`)** : DIVERGENT, 2 entrées sur 43 : `pip` lock 26.2.2 / installé 26.3 ; `rich` lock 15.0.0 / installé 14.3.3 ; 0 manquant. Lequel est périmé (lock ou env) : NON TRANCHÉ — rich installé est PLUS ANCIEN que le lock (dérive de l'env, ou lock relevé ailleurs), pip installé est plus récent. Le lock n'a pas été régénéré ; décision owner. Un env construit depuis le lock donne les versions du lock, quelle que soit la réponse.

| ID | Exigence | Contrôle | État |
|---|---|---|---|
| CI-ENV-LOCK-001 | MUST : environnement isolé construit depuis le lock (`venv` + `pip install --no-deps -r`), une fois par hash de lock, réutilisé s'il reconcilie ; l'env vivant n'est jamais touché | `forge_ci_lock.assurer_env`, `ci_local --env-lock` ; NR `test_ci_env_lock_nr.py` | PASS (code, NR) |
| CI-ENV-IDEM-002 | MUST : même environnement en local et sur le runner (même clé = hash du lock + version de Python) | clé `env-<hash12>-py<ver>` ; NR | PARTIEL (le workflow GitHub n'est pas touché : câblage runner non fait) |
| CI-ENV-PREUVE-003 | MUST : `dependency_lock_hash` et empreinte de l'env réellement utilisé dans la preuve ; env divergent → NON CERTIFIANT nommé | `extra.env_lock` du manifeste, reconciliation de l'env construit ; NR positif et négatif | PASS (code, NR) |

Mise à jour P0-3a (10/12) : construction mesurée (426,8 s, `job_0c6b4b3323cd`, réserve CI-LOCK-HASH-001), réutilisation NON mesurée. Constat antérieur — mesure réelle construction / réutilisation : NON MESURÉE (le bac réseau n'a pas accès au worktree ; les NR prouvent le comportement avec lanceur factice : 1 venv, 1 install, 2e appel REUTILISE). À lancer : `ci_local --env-lock`, deux fois, durées lues dans `[env-lock]`.

**Limite** : `requirements-ci.lock` ne couvre que la fermeture des outils de CI (43 paquets), pas les dépendances de l'application. Une suite pure qui importe l'app ne tournera pas dans cet env seul : il faudra étendre le lock (décision owner) avant d'utiliser `--env-lock` pour la suite complète. Option opt-in, jamais par défaut.

## R13. Tests hermétiques : cliquet contre les faux rouges (lot CI-3, décision owner 09/12 ~22 h 30)

Constat 09/12 : des faux rouges venaient de tests couplés à l'état vivant, de NR affirmant une sous-chaîne du source et de
doublures sans le contrat fournisseur.

| ID | Niveau | Exigence | Contrôle | Existants |
|---|---|---|---|---|
| CI-HERM-ETAT-001 | MUST NOT | un test lit l'état machine vivant (fichiers `sandbox/` du dépôt, profils CLI, variables de profil, registre, ports) sans fixture d'isolation ni monkeypatch | `tests/nr/test_hermetisme_tests_cliquet_nr.py` (AST) | figés dans `tests/nr/_socle_hermetisme.json` |
| CI-HERM-SOURCE-002 | MUST NOT (NOUVEAU test) | un test affirme une sous-chaîne présente ou absente du code source ; il observe un comportement | idem | idem |
| CI-HERM-DOUBLURE-003 | MUST | toute doublure de fournisseur (classe sans base définissant `api_key_env`) porte `name` et `model` | `tests/nr/test_proxy_journalise_echec_fournisseur_nr.py::test_les_doublures_respectent_le_contrat_fournisseur` (étendu à `tests/`) | aucun toléré |

Règle du cliquet : la liste est clée `fichier::fonction` (jamais par numéro de ligne) et ne peut que décroître. Un fautif
absent de la liste est refusé ; une entrée qui ne faute plus est refusée aussi (à retirer). Aucun refus rétroactif.
Resserrer la liste : `python -m pytest tests/nr/test_hermetisme_tests_cliquet_nr.py -o python_functions=figer_*` (retire les
entrées soldées, n'en ajoute jamais ; ne crée la liste complète que si elle n'existe pas).

Portée et LIMITES de l'heuristique (détecteur statique : « non signalé » ne veut pas dire hermétique) :
- ETAT-001 voit, dans une fonction `test_*` : `Path.home`, `expanduser`, `winreg`, `os.environ`/`getenv` sur
  `APPDATA`, `LOCALAPPDATA`, `USERPROFILE`, `HOMEPATH`, `TEMP`, `connect`/`connect_ex`/`create_connection` d'un socket, et
  un chemin `ROOT|RACINE|REPO / "sandbox..."`. Un test qui demande `monkeypatch`, `tmp_path` ou `tmp_path_factory` est
  exempté même s'il lit ailleurs. Les lectures faites par le code appelé ou par une fixture ne sont pas vues.
- SOURCE-002 voit `"..." in/not in x` où `x` vient de `inspect.getsource` ou d'un `read_text`/`read` visant un `.py`,
  y compris dérivé (tranche, `split`) ou rendu par un helper du module. Les expressions régulières, `.count`, `.find` et
  les sources non Python (workflows YAML) ne sont pas vus.
- Les gardes de structure par AST (`ast.parse`) ne sont pas des sous-chaînes et ne sont pas refusés.

## R14. Préflight de certification et preuves partagées (délibération `pair_381f483e566826e8`, owner 10/12)

Constat payé le 10/12 : un rejeu `--reference` complet (`job_d3834c91b341`, ~23 min) est sorti `NON_CERTIFIANT` pour
`dependency_match DIVERGENT` (pip 26.3 / lock 26.2.2, rich 14.3.3 / lock 15.0.0) : le refus était CONNAISSABLE avant de
lancer un seul test. Aucune exigence de `forge_ci_proof` n'est assouplie ici.

| requirement_id | Exigence | Critère d'acceptation observable | Menace couverte | Organe (`fichier::fonction`) | Preuve |
|---|---|---|---|---|---|
| CI-PREFLIGHT-001 | `ci_local --preflight [--reference SHA] [--env-lock]` MUST dire, SANS lancer de test, sans construire d'env ni de worktree : sha, arbre, plan, contrat, substrat, lock, conformité env/lock avec écarts NOMMÉS, reprise possible ou motifs de refus de `chercher_reprise`, et un verdict `REPRISE_POSSIBLE` \| `REJEU_CERTIFIABLE` \| `REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME` \| `REJEU_NON_CERTIFIABLE` \| `ILLISIBLE` | NR : tout `subprocess` ou `_poser_env_lock` appelé fait échouer le test ; mesure réelle sur le dépôt (écarts pip/rich imprimés) | rejeu complet consommé pour un refus prévisible | `tools/ci_local.py::_preflight_certification` | `tests/nr/test_ci_preflight_nr.py` (RED 6 / GREEN), `job_653c698cad17` ; appelé par la voie officielle `tools/forge_ci_reference.py:90` (`tests/nr/test_ci_reference_preflight_nr.py`) ; organe `tools/ci_local.py:8264`. **P0-3a (10/12) : préflight MESURÉ** sur le checkout principal à `928892388` (`run trusted_script tools/ci_local.py --preflight --reference 928892388 --env-lock`, exit 0 ; journal `job_21163590f62b`, rc 0, même verdict) : `PREFLIGHT_VERDICT=REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME` ; arbre `194cb7b88e23`, plan `9849025e5344`, contrat `6e6df3453b13`, substrat `4875afbdf18a`, lock `8ec5d6788ac4` ; motif de non-reprise : `NOKIDO_PREUVES_PARTAGEES` absent ; interpréteur courant `DIVERGENT` (non jugé sous `--env-lock`). Réserve : `config/agent_identities.json` modifié non commité dans ce checkout. Le câblage de NR du lot dans `PURE_TESTS` changera le plan après intégration |
| CI-PREFLIGHT-002 | Sous `--env-lock`, le préflight MUST NOT conclure sur l'env vivant : la conformité de l'env isolé est `INCONNUE` tant qu'il n'est pas construit (CI-ENV-PREUVE-003) | verdict `REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME` + ligne « INCONNUE » | affirmation sans mesure (UNKNOWN ≠ NO) | idem | `test_env_lock_demande_non_construit_conformite_inconnue` |
| CI-REPRISE-ENV-001 | La reprise (`--reprendre-preuve`) MUST juger l'env QUI SERVIRA : `_ENV_LOCK` s'il a abouti, sinon l'interpréteur courant (avant le 10/12 : toujours l'orchestrateur) | `_attendu_reprise` rend `match` de `_ENV_LOCK` ; `ECHEC` retombe sur l'interpréteur | reprise refusée ou accordée sur le mauvais env | `tools/ci_local.py::_attendu_reprise` (source unique reprise + préflight) | `test_env_lock_pose_juge_l_env_qui_servira`, `test_env_lock_echoue_retombe_sur_l_interpreteur` |
| CI-PREFLIGHT-003 | Codes de sortie de `ci_local --preflight` MUST être : 0 = `REPRISE_POSSIBLE`/`REJEU_CERTIFIABLE`/`REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME`, 2 = `REJEU_NON_CERTIFIABLE`, 3 = `ILLISIBLE`, avec UNE ligne machine `PREFLIGHT_VERDICT=<verdict>` lue par les appelants (jamais le rc seul) | NR : `_rc_preflight` ; ligne absente, inconnue ou rc contredisant le verdict = `ILLISIBLE` côté appelant | un appelant qui lit rc=0 sur un rejeu non certifiable | `tools/ci_local.py:8332` (`_rc_preflight`), `tools/ci_local.py:8652` (ligne machine), `tools/forge_ci_reference.py:72` (`lire_verdict_preflight`) | `test_codes_de_sortie_du_preflight`, `test_rc_contredit_le_verdict_refus`, `test_ligne_machine_absente_refus` (`tests/nr/test_ci_reference_preflight_nr.py`) |
| CI-PREUVES-PARTAGEES-001 | La voie officielle `forge_ci_reference --sha` MUST jouer en premier étage `ci_local --preflight --reference SHA --env-lock` (après audit et changelog, avant témoin et bail) ; `REJEU_NON_CERTIFIABLE`/`ILLISIBLE` = refus rc≠0 sans aucun autre étage ; `REPRISE_POSSIBLE` = étage `--no-tests --reprendre-preuve` (forme de la garde de `ci_local`), rejeu complet si l'exécution ne dit pas « CERTIFIES » ; l'étage complet reçoit `--env-lock` et `NOKIDO_PREUVES_PARTAGEES` = racine LUE dans le workflow (`ci-selfhosted.yml:180`/`:266`, doivent concorder), sans `NOKIDO_CI_TURBO_XDIST` ni `--impacte` | NR par `forge_ci_reference.main` + `ci_local` factice : positif (certifiable, reprise) et négatif (non certifiable, illisible, ligne absente, rc contradictoire) | rejeu d'un arbre déjà certifié ; env non verrouillé ; racine inventée | `tools/forge_ci_reference.py:52` (`racine_preuves_workflow`), `:90` (`preflight`), `:196` (`main`, forme des étages l.225-245) | `tests/nr/test_ci_reference_preflight_nr.py`. P0-3a (10/12) : seul le premier étage (préflight) est mesuré en réel, voir CI-PREFLIGHT-001 ; l'enchaînement par `forge_ci_reference` n'est pas mesuré (la voie n'a pas de mode préflight seul). Reprise sur `928892388` : INCONNUE, non cherchée (`NOKIDO_PREUVES_PARTAGEES` absent hors de la voie officielle, `job_21163590f62b`) ; après intégration de P0-3a le plan change, un rejeu complet est attendu |

| CI-LOCK-HASH-001 | L'env isolé MUST être installé depuis des distributions vérifiées par empreinte (`--require-hashes`, hashes au lock) | lock porteur de `--hash=sha256:` ; installation refusée sur empreinte divergente | distribution substituée de même version (chaîne d'approvisionnement) | `tools/forge_ci_lock.py::assurer_env` (`pip install --no-deps -r`, sans hash) | **PARTIEL — mesure P0-3a (10/12)** : locks régénérés avec empreintes (`273c87046` : py314 281 paquets / 690, CI 43 / 98), `certifiant=True` transmis (`be3f16ed2`). Lock py314 sous `--require-hashes` : `CONSTRUIT` / `CONFORME` 281/281, pip 417,2 s, total 426,8 s, imports fastapi, starlette, uvicorn, pydantic, torch 2.13.0+cpu, pytest OK (`job_0c6b4b3323cd`) — **mesuré avec l'ancien code du checkout principal et les deux réglages du correctif reproduits dans le script, PAS avec le code commité** (à rejouer après intégration). Échecs antérieurs lus : git « dubious ownership » pendant le build de scalene (`job_a4771269495f`), cache pip refusé (`job_e06a5fcae709`) ; que `job_6229068922a5` ait eu la même cause est probable, non prouvé. Correctif : `GIT_CEILING_DIRECTORIES`, `--no-cache-dir`, `details.etape` + `details.sortie` bornée et masquée, imprimés au journal par `_poser_env_lock` (NR `test_ci_lock_hashes_nr.py`, `test_env_lock_lock_runtime_nr.py`). Réserves : env du lock CI NON mesuré ; grpcio 1.82.0 « yanked » signalé par pip. Historique : génération `forge_ci_lock.py:234` (`ajouter_hashes`, `--hashes --sortie`), filtre plateformes `:190`, `--require-hashes` `:529`, ECHEC certifiant (lock sans hash/partiel) `:513` via `assurer_env(certifiant=True)`, clé d'env distincte avec hashes (`cle_env`). NR : `tests/nr/test_ci_lock_hashes_nr.py` (10 tests verts, réseau factice). Ancien état : `requirements-ci.lock` = versions seules (relevé ChatGPT 10/12, confirmé). Mesure P0-2 : empreintes PyPI lisibles pour 43/43 paquets (43 requêtes, 3,3 s, 434 artefacts ; pyyaml 73, pip 2, pytest 2) — voir `CONTRAT_LOCKS_ENV_CERTIFICATION_2026-12-10.md` §3 |
| CI-LOCK-ROLE-001 | Chaque lock MUST déclarer son rôle ; `dependency_match` du rejeu certifiant MUST référencer le lock de l'env réellement utilisé | en-tête `# role:` ; `lock_hash` de l'env jugé | certifier avec le mauvais lock | `tools/ci_local.py:8217,8254,8286,8438,10468` ; `tools/forge_ci_lock.py:42,139` | **OK (10/12, C2)** : `# role:` dans les deux locks, lu par `lire_lock`, le même lock est jugé et construit ; NR `tests/nr/test_env_lock_lock_runtime_nr.py`. Effet : les preuves antérieures portent le hash du lock CI, non reprises sous `--env-lock`. Mesure P0-3a (10/12) : env construit depuis le lock py314 `role=certification-suite`, `CONFORME` 281/281 (`job_0c6b4b3323cd`, réserve : voir CI-LOCK-HASH-001) |
| CI-ENV-SUITE-001 | L'env sous `--env-lock` MUST permettre l'import de l'app | `import fastapi` rc=0 dans l'env isolé | suite non collectable / faux vert | `tools/ci_local.py:8438,8655` | **OK par construction (NR factice) ; `import fastapi` mesuré le 10/12 en P0-3a (0.165.0, torch 2.13.0+cpu, `job_0c6b4b3323cd` ; ancien code + réglages reproduits). État antérieur : INCONNU jusqu'au premier rejeu GO owner (10/12, C2)** : `--env-lock` nu = `requirements.nokido_py314.lock` (fastapi 0.165.0, rôle `certification-suite`) ; lock CI en `--reference` → `ENV_INSUFFISANT`, sortie 2 ; NR `test_env_lock_lock_runtime_nr.py` (lanceur factice, env de 281 paquets NON construit). torch `+cpu` : `--extra-index-url https://download.pytorch.org/whl/cpu` déclaré dans le lock (source `tools/forge_install_acceptance.py:329`), non mesuré en réel |
| CI-ENV-ISOLE-001 | L'env isolé MUST ignorer les paquets système | `include-system-site-packages = false` | dérive silencieuse | `tools/forge_ci_lock.py:525` (`venv` sans paquets système) | **PASS** : mesuré 10/12 (construction 37,56 s, réutilisation 0,15 s) |
| CI-LOCK-REF-001 | La voie officielle du rejeu MUST transmettre `--env-lock` | argv de `forge_ci_reference` contient le drapeau | rejeu certifié sur env vivant | `tools/forge_ci_reference.py:93,239` (commit 0cfb6cbe6) | **OK (10/12, C2)** : le drapeau nu est transmis et vise désormais le lock py314 ; refus de rôle à `tools/ci_local.py:8286` (préflight) et `:8438` (rejeu) ; NR `test_env_lock_lock_runtime_nr.py` |
| CI-AUDIT-PREREQ-001 | Le rejeu de référence MUST NOT démarrer sur un audit des manifestes périmé ou bloquant | `forge_ci_reference` rc=3 avec motif | certification d'un livrable vulnérable | `tools/forge_ci_reference.py::main` (`_audit_manifestes`) | **PASS du garde** ; état 10/12 : exit 0 en P0-3a sur `928892388` (`run trusted_script tools/dist_promotion.py --sha 928892388 --audit-manifestes`) : diskcache 5.6.3 PYSEC-2026-2447 seul. `torch 2.13.0+cpu` NON audité = INCONNU (`skip_reason` pip-audit « Dependency not found on PyPI » : étiquette locale `+cpu` ; détail dans `sandbox/audit_manifestes_history/audit_manifestes_2026-12-10.json`, qui porte aussi `torch 2.13.0` sans vulnérabilité pour un autre manifeste, ce qui n'audite pas la roue `+cpu`). Défaut nommé, non corrigé (hors lot) : `tools/dist_promotion.py:141` (`verdict_audit`) ignore `skip_reason`, un paquet sauté n'est ni illisible ni bloquant et le verdict reste vert. Second passage avec journal : `job_1ece452177e0`. **Correctif (lot « trous avant GO »)** : un paquet sauté est désormais ILLISIBLE (bloquant), sauf étiquette locale réellement auditée sous sa version publique (`audite_comme`, persisté dans le rapport) ; NR `test_audit_paquet_saute_nr.py` (faux exécuteur). Mesure AVANT correctif `job_fba1aebe5190` (`ee90f60d4`, code de l'arbre partagé) : rc=0, vert, torch `+cpu` sauté. **Mesure APRÈS correctif en réel : NON FAITE** (`run_job` refuse le code du worktree) ; à jouer après intégration ; l'audit stocké avec torch sauté sera refusé jusque-là. Écart restant (hors lot) : le script de verdict de `release.yml` (job `audit-deps`, ~L687) ne lit pas `skip_reason` ; au tag, un paquet sauté reste vert. État antérieur : BLOQUANT (filelock 4.2.1, soupsieve 2.9, lxml-html-clean 0.4.5, opentelemetry-api 1.45.1 ; installés aux mêmes versions), `job_299f5b6230e1` |

Garde de la reprise : `_reprendre_preuve_suite_pure(ref)` juge désormais le sha demandé (`--reference`, `tools/ci_local.py:8339`), comme le préflight ; `forge_ci_reference` n'accepte la reprise que si la sortie porte `[reprise] gates CERTIFIES` ET `[preuve-reprise] sha=<sha demandé>` (NR `test_reprise_d_un_autre_sha_ou_non_nommee_n_est_pas_une_certification`), sinon rejeu complet. Limite dite : plan et contrat restent hachés sur l'arbre de travail (`_attendu_reprise`), pas sur le ref.

## R15. Provenance continue PROV-* (spec seule, owner 10/12)

Contrat normatif : `docs/ci/CONTRAT_PROVENANCE_CONTINUE_2026-12-10.md`. Statuts mesurés **par lecture du code** à
`273c87046` : FAIL = comportement exigé non trouvé dans l'organe lu ; PASS (code) = garde lue, avec NR existant ;
UNKNOWN = non vérifiable ici. Aucun code écrit par ce lot. Exécuté : `tests/nr/test_ci_proof_manifeste_nr.py`, 25 verts
(Python 3.12.12, worktree) ; les autres statuts viennent de la lecture seule.

| requirement_id | exigence | critère observable | menace | organe → `fichier:ligne` | statut |
|---|---|---|---|---|---|
| PROV-SUJET-001 | MUST : sujet par sha256 (sha512 en plus) | `subject[].digest` | substitution d'artefact | `tools/forge_ci_proof.py:187-195` (sha/arbre git) ; `release.yml:191-202` (wheel seule) | FAIL |
| PROV-GIT-001 | MUST : arbre git et parents | `gitTree` + `parents` signés | filiation inventée | `forge_ci_proof.py:195` ; parents non émis | FAIL |
| PROV-REGLE-001 | MUST : version de toute règle qui juge | digest couvrant chaque organe juge | juge changé, preuve reprise | `tools/ci_local.py:7405-7406` (3 fichiers, sans `forge_ci_lock.py`) | FAIL |
| PROV-ENV-001 | MUST : empreinte d'environnement | champ requis | preuve d'un autre env | `forge_ci_proof.py:213-214`, requis `:56-58` | PASS (code) |
| PROV-EXEC-001 | MUST : identifiant d'exécution non nul | refus si nul | preuve non rattachable | `forge_ci_proof.py:202` ; `ci_local.py:10406` ; non requis | FAIL |
| PROV-TEMPS-001 | MUST : horodatage UTC dans le contenu signé | champ présent | rejeu d'une vieille preuve | `forge_ci_proof.py:499` (tri par `mtime`) | FAIL |
| PROV-FILI-001 | MUST : chaque étape cite les attestations amont | `materials[]` | maillon sauté | `forge_release_lock.py:324` (`gate` déclaré) ; `forge_merge_gate.py:262-263` (texte de commit) | FAIL |
| PROV-REPRISE-001 | MUST : réutilisation par clé de contenu recalculée, liste blanche | champ différent → refus | preuve réutilisée à tort | E3 : `forge_ci_proof.py:456-477` ; autres étapes : aucune | FAIL (E3 : PASS code, sauf PROV-LOCKH-001) |
| PROV-LOCKH-001 | MUST : un `--hash=` ou index modifié invalide la preuve | `dependency_lock_hash` change | substitution de distribution | `tools/forge_ci_lock.py:115-124` | FAIL (portée : la reprise exige aussi le même sha ou arbre, qui couvre un lock suivi ; l'écart touche l'identité du lock hors de l'arbre) |
| PROV-ETAT-001 | MUST : promotion par liste blanche rejugée par `certifie()` | preuve DIVERGENT écartée | faux vert promu | `tools/dist_promotion.py:83-87` (`dependency_match` non vérifié) | FAIL |
| PROV-SIGN-001 | MUST : preuve signée, vérifiable par un tiers (DSSE) ; HMAC jamais VERIFIED | vérification avec la clé publique seule | preuve forgée ou retouchée | `forge_ci_proof.py:419-432` (non signée) ; repli HMAC `forge_release_lock.py:227-235` | FAIL |
| PROV-CRYPTO-001 | SHOULD : `signatures[]` multiples, ML-DSA ajoutable | deux entrées acceptées, algorithme dicté par la politique | rupture d'un algorithme | `app/forge_signature_hub.py:189` (JWS ES256 seul, jetons) | FAIL |
| PROV-NAISS-001 | MUST : écriture gouvernée attestée par empreinte ; sinon `INCONNU` | journal `{avant, après, agent}` | code d'origine inconnue | `tools/forge_governed_edit.py:493,504` (sans empreinte) | FAIL |
| PROV-LIVR-001 | MUST : livraison liée par empreintes, signée par un autre que l'exécutant | attestation `delivery` | auto-validation, fichier altéré | `tools/forge_merge_gate.py:476` ; `app/forge_delivery_integrity.py:308` | FAIL |
| PROV-VERIF-001 | MUST : vérificateur à la consommation, politique en liste blanche | artefact non attesté refusé | consommateur trompé | INCONNU | UNKNOWN |
