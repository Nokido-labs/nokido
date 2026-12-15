# Matrice réglementaire de commercialisation de Nokido — digestion (13/12)

Source : analyse ChatGPT collée par l'owner le 13/12 (périmètre France + UE, état du droit déclaré au 13/12/2026).
Statut : **ENTRÉE DE TRAVAIL, NON VÉRIFIÉE.** Dates et qualifications à confirmer sur les textes (EUR-Lex,
Légifrance, CNIL) puis par un avocat du numérique et un spécialiste RGPD avant tout contrat ; l'analyse le demande
elle-même. Existant à raccorder : fiche `roadmap_compliance_hipaa_rgpd_hds` (santé), `roadmap_multi_platform_publish`
(AGPLv3), `tools/forge_readme_conformite.py`, `docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md`,
`docs/ci/SPEC_PROVENANCE_BOUT_EN_BOUT_2026-12-13.md` (PRV-001, PRV-TSA).

## Périmètre retenu par l'owner (à confirmer)

Application locale + SaaS ; clients professionnels ET particuliers (hybride B2B/B2C) ; orchestration de modèles et
d'agents ; France puis UE. Deux dossiers liés : **NOKIDO-PRODUCT** (logiciel installé) et **NOKIDO-SERVICE** (SaaS),
mêmes preuves de provenance, obligations distinctes.

## Qualifications probables

Éditeur d'un produit numérique (CRA, application distribuée) ; fournisseur d'un SYSTÈME d'IA en aval (AI Act, pas
des modèles tiers) ; sous-traitant RGPD pour les données clients du SaaS, responsable pour comptes, facturation,
sécurité propre ; hébergeur au sens du DSA si le SaaS stocke des contenus d'utilisateurs.

## Échéances déclarées (À VÉRIFIER chacune)

| Texte | Portée pour Nokido | Date déclarée |
|---|---|---|
| RGPD, art. 82 LIL (traceurs) | dès traitement / télémétrie non essentielle | en vigueur |
| AI Act art. 4 (maîtrise de l'IA), art. 50 (transparence, marquage machine des contenus) | fournisseur du système | 02/2025 ; 02/08/2026 |
| AI Act haut risque | NON automatique ; dépend de la finalité | annexe III 02/12/2027 ; annexe I 02/08/2028 |
| CRA art. 14 (signalement 24 h / 72 h / rapport) | produit distribué | 11/09/2026 |
| CRA exigences principales (SBOM, vulnérabilités, mises à jour, support ≥ 5 ans, dossier, CE) | produit distribué | 11/12/2027 |
| Code de la consommation (info précontractuelle, rétractation 14 j, fonction de rétractation en ligne, garantie numérique, médiateur) | B2C | en vigueur ; fonction en ligne 19/06/2026 |
| Directive 2024/2853 (responsabilité produits, logiciels inclus) | produit mis sur le marché | après 09/12/2026, transposition FR en cours |
| Facturation électronique | entreprise | réception 09/2026 ; émission PME 09/2027 |
| NIS2, DSA, accessibilité (exemption micro-entreprise) | CONDITIONNELS | selon taille, activité, désignation |

## Raccord à PRV-001 (cohérent avec la doctrine : pas de système parallèle)

L'analyse propose PRV-001 comme SUPPORT de l'attestation de conformité d'une release, sans prétendre qu'une signature
CI certifie le droit. Deux dimensions indépendantes — elles prolongent la constitution sémantique (`UNKNOWN` ≠ `NO`) :

- **applicabilité** : `APPLICABLE` | `CONDITIONAL` | `NOT_APPLICABLE` (exclusion motivée et validée) ;
- **maturité de la preuve** : `DECLARED` | `OBSERVED` | `TEST_VERIFIED` | `UNKNOWN`.

Invariant proposé : aucune release « commercialement conforme » si le périmètre n'est pas défini, si une obligation
BLOQUANTE pour son profil (local/SaaS × B2B/B2C) est sans preuve, ou si une exclusion n'est pas validée. Ne pas
bloquer la CI pour une obligation future ou non applicable. Identifiants de travail : COM-IP-001, COM-LIC-001,
COM-PRV-001, COM-DPA-001, COM-SEC-001, COM-CRA-001/002, COM-AI-001, COM-CONSO-001, COM-FISC-001, COM-SUP-001.

Automatisable en CI : SHA-256 et SBOM, licences, provenance, tests d'isolation et de permissions, suppression et
rétention, transparence et marquage IA, version des documents contractuels, signature + horodatage. Décision HUMAINE :
qualifications (CRA, AI Act, rôle RGPD), conditions commerciales, exceptions.

## Feuille de route proposée

P0 fixer le périmètre (fiche de destination, profils, flux de données, rôles RGPD, classification CRA préliminaire —
fonctions de contrôle d'accès/réseau à qualifier, elles peuvent changer la procédure) ; P1 premières ventes (mentions,
CGV B2B et B2C distinctes, rétractation, médiateur, confidentialité, facturation, droits) ; P2 SaaS (DPA,
sous-traitants dont fournisseurs LLM, transferts, isolation, suppression, télémétrie, incidents) ; P3 CRA complet ;
P4 échéances 2027-2028.

NON obligatoire pour vendre (selon l'analyse) : autorisation préalable, dépôt INPI de chaque release, horodatage
qualifié de chaque commit, ISO 27001, SOC 2. L'horodatage qualifié (PRV-TSA) RENFORCE la preuve, ne remplace pas le
dossier.

## À vérifier en priorité (affirmations les plus coûteuses si fausses)

1. Classification CRA de Nokido (annexe III classe I : gestion des accès privilégiés, réseau ?).
2. Dates AI Act consolidées (report de l'annexe III au 02/12/2027, pratiques interdites « 02/12/2026 »).
3. Statut NIS2 français (accord en CMP annoncé le 10/12/2026, loi non promulguée).
4. Exigences du marquage machine des contenus (art. 50 §2) pour un orchestrateur de texte.
5. Licence : AGPLv3 art. 13 (source offerte aux utilisateurs réseau) compatible avec l'offre SaaS ; double licence =
   droits sur TOUTES les contributions.
