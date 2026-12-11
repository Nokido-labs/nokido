# Plan post-quantique TPM / VeraCrypt — L4 synthèse (2026-12-08)

Sources : L1 (version d'alpha, commit bc6fe6083, « Mesure locale par le hub »), L2, L3. Rien n'a été re-mesuré ; un ILLISIBLE reste ILLISIBLE.
Le squelette du « plan conseillé » est une trame, pas une mesure : seule la ligne étayée par L1 est retenue.

## 1. Verdict matériel

**Ligne appliquée : « TPM sans PQC → PQC logiciel, clés protégées au repos », puis « transition hybride ECDSA + ML-DSA » (Composite natif).**
Ni « TPM natif ML-DSA », ni « TPM natif ML-KEM ».

Preuve L1 (commit bc6fe6083, job_09b31537c769) :
- fTPM AMD 6.26.0.7, TPM 2.0, Windows 11 build 26300 : VRAI.
- TPM_CAP_ALGS : 28 algorithmes, tous classiques ; PQC dans le TPM : **FAUX**.
- Software KSP et BCrypt : ML-DSA, ML-KEM, Composite-ML-DSA, Composite-ML-KEM : VRAI (logiciel).
- Platform Crypto Provider (CNG) : **ILLISIBLE** (énumération vide, sonde suspecte, alors que Nokido y signe en ECDSA_P256). Non conclu.
- La version « tout ILLISIBLE » de la branche L1 est périmée ; celle d'alpha fait foi.

## 2. Ce qui est garanti à chaque niveau

| Niveau | Garantie réelle | Ce qui n'est PAS garanti |
|---|---|---|
| Clé ECDSA P-256 dans le TPM (état actuel) | Privée non exportable par construction du fournisseur ; jamais posée ni vérifiée par le code (L3 : Export/UI Policy absentes) | Isolation inter-processus (DACL + `FORGE_TOKEN_<AGENT>`, pas le TPM) ; liaison à l'état de boot (aucune PCR) ; résistance quantique (P-256 brisable, publiques exposées) |
| Clé ML-DSA logicielle protégée au repos (coffre / scellée TPM) | Confidentialité au repos ; résistance quantique de la signature | Non exportable dans le TPM : FAUX. Présente en mémoire à l'usage, lisible par du code du même contexte ou un dump mémoire |
| Isolation inter-processus | Seulement DACL, comptes et coffre | Le TPM ne la fournit pas (le code le reconnaît) |
| VeraCrypt | Keyfile seul + mot de passe vide : qui lit le keyfile ouvre le volume (L2) ; AES déclaré, taille 256 et XTS = défauts, **ILLISIBLES** sur le volume réel | ACL du coffre réservé, de `%NOKIDO_DATA%\`, du temp, keyfile résiduel en production : ILLISIBLES |

Un hybride ne protège que si la vérification exige les deux signatures.

## 3. Plan par lots (1 livrable + 1 NR chacun ; extension des organes existants, aucun système parallèle)

**P0 — correctifs constatés**
- P0-a : `tools/forge_at_rest_veracrypt.py::_keyfile()` : le repli disque (l.153) devient un refus franc (`sys.exit(2)`) sauf `LAFORGE_VC_ALLOW_DISK_KEYFILE=1` explicite et daté ; ne plus avaler l'exception de `_vault_get` (distinguer absent / erreur d'accès, motif journalisé sans valeur). L2 confirme le repli. NR : coffre vide + fichier + pas de flag ⇒ exit 2 sans `yield` ; flag=1 ⇒ WARN + yield ; coffre OK ⇒ aucune lecture disque ; exception `get_secret` ⇒ pas de repli silencieux. Risque : V: non monté au boot si le coffre ne répond pas à la tâche SYSTEM → vérifier `--status` avant déploiement.
- P0-b : temp du keyfile : écraser avant `os.remove`, dossier à ACL restreinte. NR : contenu écrasé après usage et après exception.
- P0-c (L3) : poser Export Policy et UI Policy à la création des clés TPM, les relire dans `etat_cle_tpm` / `descripteur_cle_tpm` ; sonde de capacité qui signe un défi. NR : propriétés relues.
- P0-d : mesures manquantes à demander au hub (run_job, lecture seule), jamais inventées : `icacls` du coffre réservé et de `%NOKIDO_DATA%\`, keyfile en production, en-tête du volume, re-sonde du Platform Crypto Provider.

**P1 — signatures hybrides** (organe Immunitaire : `app/forge_signature_hub.py`)
- `SignataireHub` / `emettre_jws` : second signataire ML-DSA logiciel (clé au coffre `forge_secrets`, comme `_signataire_logiciel`) ou Composite-ML-DSA CNG ; `verifier_jws` exige les deux en mode hybride, alg strict. NR : une signature absente/invalide ⇒ refus ; classique seul accepté uniquement en transition déclarée.
- Lots suivants, un chacun : empreinte ML-DSA à côté de `tpm_jkt` (`forge_dpop` + `agent_identities.json`) ; segment `CapabilityToken` ; second algo épinglé dans `forge_acp_hub`.
- Prérequis L3 : `[ANCHOR_SIG]` consommé par un vérificateur ; `decision_admin_tpm` contraignant.

**P1 — libération conditionnelle du fichier-clé (mesures de démarrage)** : NON engagé. L1 ne montre pas que les PCR soient lisibles sans accès BIOS/UEFI (non mesuré ; L3 : aucune liaison PCR). Condition : mesure du hub (lecture seule des PCR via TBS) prouvant la lisibilité sans BIOS/UEFI ; sinon lot abandonné. Si oui : scellement du keyfile à une politique PCR avec repli (risque de verrouillage après mise à jour firmware). NR : état PCR modifié ⇒ refus.

**P2 — attestations** (identités d'agents, handoffs, livraisons) : L3 n'a pas lu passeports, livraisons, handoffs (ILLISIBLE). Lot 0 : lire `forge_delivery_integrity.py` et `forge_handoff.py`, puis greffer sur P1 (et sur « clé par agent » de `forge_m2m_protocol`). NR : livraison altérée ⇒ rejet.

## 4. Décisions owner (recommandation en premier)

1. Repli keyfile disque : (a) refus franc + flag de transition daté **[recommandé]** ; (b) refus immédiat sans flag ; (c) statu quo. *Touche le conteneur.*
2. Forme hybride : (a) ML-DSA logiciel au coffre + ECDSA TPM, double signature **[recommandé]** ; (b) Composite-ML-DSA CNG natif ; (c) attendre un TPM PQC.
3. Libération du keyfile par PCR : (a) d'abord mesure de lisibilité par le hub **[recommandé]** ; (b) abandon ; (c) engagement direct (déconseillé). *Touche secrets et TPM ; irréversible si mal scellé.*
4. Export/UI Policy : (a) nouvelles clés seulement **[recommandé]** ; (b) recréer les clés existantes (**irréversible** : `tpm_jkt` changent, ré-enrôlement des agents) ; (c) rien.
5. Mesures P0-d par le hub : (a) oui **[recommandé]** ; (b) l'owner les lance ; (c) non.
6. Rotation du keyfile VeraCrypt : (a) différée après P0-a **[recommandé]** ; (b) immédiate ; (c) jamais. *Irréversible sur le conteneur et les secrets.*

## 5. AES-256-XTS de VeraCrypt

Conservé : la marge post-quantique du symétrique (Grover) reste suffisante à 256 bits. Aucun remplacement proposé. Seule la réalité de l'en-tête (taille de clé, XTS) reste à confirmer (ILLISIBLE).

## Réponse à l'avis du conseiller (A_CORRIGER)

1. « Absence de re-mesure » : la consigne L4 interdit de re-mesurer ; le plan part des verdicts L1-L3. Les mesures utiles sont des lots du hub (P0-d, lecture seule, `run_job`), pas inventées ici.
2. « Platform Crypto Provider illisible » : déjà traité, ILLISIBLE conservé (§1). La correction de la sonde CNG (énumération vide alors que Nokido y signe en ECDSA_P256) est ajoutée à P0-d : la re-sonde doit signer un défi (lien P0-c). Elle ne change pas le verdict : le TPM annonce 28 algorithmes classiques, PQC matériel FAUX.

## Interdits respectés

Aucune modification de code, de secret, du TPM ou du conteneur ; aucun accès BIOS/UEFI ; aucun balayage RAG.
