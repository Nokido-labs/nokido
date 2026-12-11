# PQ L3 — chaîne de confiance TPM/ES256 dans le code (lecture seule, 2026-12-08)

Méthode : lecture directe de `app/forge_persona_tpm.py` (intégral), `app/forge_signature_hub.py` (intégral),
`app/forge_dpop.py` L200-349, `app/forge_integrity.py` L300-379, `tools/forge_acp_router.py` L170-258,
`tools/forge_acp_hub.py` L125-174, `app/forge_m2m_protocol.py` L295-365, `app/forge_oauth_clients.py` L671-693,
`tools/nokido_hub.py` L7185-7225 + recon `forge_deep_explore`. Aucune clé TPM créée/utilisée, aucun secret lu.
**Limites** : `introspect` et `tools/forge_retrieval_sweep.py` non lancés ; l'anti-dup du §5 repose sur la recon locale seule.
`forge_delivery_integrity.py`, `forge_handoff.py`, passeports : non lus en détail → ILLISIBLE.

## 1. Clés créées dans le TPM

| Constat | Verdict | Preuve |
|---|---|---|
| Fournisseur « Microsoft Platform Crypto Provider », alg `ECDSA_P256` (SHA-256 côté Python) | VRAI | persona_tpm:34,36 ; sign:632 |
| Clés créées : `laforge-persona-sign` (`ensure_persona_key`), `laforge-agent-<canon>-sign` (`ensure_agent_key`), clés libres `nom_cle` (`_signataire_tpm`, créée à la volée par `sign(creer=True)`) | VRAI | persona_tpm:131-143, 486-506 ; signature_hub:139-150 |
| Création = `NCryptCreatePersistedKey` + `NCryptFinalizeKey(SILENT)` seulement ; flags = SILENT, + MACHINE si `FORGE_TPM_MACHINE=1` ou `machine=True` | VRAI | persona_tpm:45-53, 108-128 |
| Aucune propriété NCrypt posée à la création : pas d'Export Policy, pas d'UI Policy, seul `NCryptSetProperty` = DACL (`poser_ace_cle_tpm`) | VRAI (absence) | persona_tpm:409-428. Non-exportabilité = défaut du fournisseur, jamais posée ni vérifiée |
| Liaison PCR / politique de libération | **FAUX** : aucune liaison PCR dans le code (les hits « PCR » du recon sont des faux positifs). Clé utilisable quel que soit l'état de boot | recon + lecture persona_tpm |
| Usage de clé | signature seule de fait (ECDSA), non déclaré via propriété NCrypt | persona_tpm |
| Publique exportée en JWK (`ECCPUBLICBLOB`) ; privée jamais exportée | VRAI | persona_tpm:560-598 |
| Tag persona `tpm:<hex16>` = SHA-256 tronqué de la signature (signature jetée) | VRAI | persona_tpm:755 ; non vérifiable par un tiers |

## 2. `tpm_available()` et tests de capacité

- `tpm_available()` = `NCryptOpenStorageProvider` réussit puis libération (persona_tpm:95-105). **VRAI : prouve seulement
  l'ouverture du fournisseur** — ni TPM 2.0 physique utilisable, ni support ECDSA P-256, ni droit d'ouvrir/créer une clé,
  ni capacité de signer. Le code le dit (persona_tpm:669-670).
- Autres sondes : `etat_cle_tpm` (174-203) et `descripteur_cle_tpm` (213-296) prouvent existence/accès d'une clé, pas une signature.
  Vraies sondes de capacité : `sign(...)`→None si échec ; `_signataire_tpm` signe `b"amorce"` (signature_hub:144) ;
  `forge_tpm_agent_keys` cycle sign_as/verify_etat_agent. `_signataire_tpm_identite` (signature_hub:121-136) n'utilise que
  `tpm_available()` puis construit la clé, sans signature d'essai.
- Aucun test de capacité d'algorithme (P-384, ML-DSA…) : FAUX qu'il en existe.
- `CapabilityToken.decode` : `tpm_available()` faux ⇒ vérification TPM **ignorée silencieusement** (integrity:343 ; `require_tpm=False`
  par défaut) ; `require_tpm=True` exige `tpm_ok` (369-370).

## 3. Carte producteur → vérificateur

| Producteur | Algo | Vérificateur | Verdict |
|---|---|---|---|
| `signature_hub.emettre_jws` (jetons OAuth at+jwt du hub ; `obtenir_signataire(identite="HUB")`, nokido_hub:7199) ; clé TPM identité ou repli logiciel coffre | ES256 | `verifier_jws` (alg strict) ; appelé par `forge_oauth_clients` :789, :840 | produit ET vérifié |
| `forge_dpop.CleTpm.sign` / `creer_preuve_tpm` | ES256 | `forge_dpop.verifier` (:392), jkt = `tpm_jkt` de `config/agent_identities.json` ; `decision_admin_tpm` (:320) en **OBSERVATION par défaut** (refus seulement si `LAFORGE_ADMIN_TPM_ENFORCE=1`) | vérifié, non contraignant par défaut |
| `forge_integrity.CapabilityToken` : HMAC + 3ᵉ segment TPM optionnel | HMAC-SHA256 + ECDSA P-256 | `CapabilityToken.decode` (integrity:306-370) | vérifié ; TPM contournable en omettant le segment sauf `require_tpm` |
| `sign_identity` → `[ANCHOR_SIG]` (`forge_persona_engine`:232-234, si `FORGE_PERSONA_SIGN=1`, turn≥3) | tag tronqué / `hmac:` / `aucune:` | **aucun vérificateur trouvé** | **produit jamais vérifié** (signalé) |
| `sign_as` | ECDSA P-256 | `verify_etat_agent` ; seul appelant direct : sonde `tools/forge_tpm_agent_keys.py` ; sinon via `CleTpm` | — |
| `forge_acp_hub.sceller` / `forge_acp_router.signer_hub` | **EdDSA Ed25519** (acp_hub:137-174) | `forge_acp_hub.verifier` + `verifier_decision` (router:243-257), clé épinglée, nonce | vérifié ; hors TPM/ES256 |
| `forge_m2m_protocol.sceller_message` | aucune signature : empreinte, `preuve_origine=False` | `verifier_sceau` (m2m:351+) | intégrité seule, dit explicitement |
| Passeports, livraisons, handoffs | non établi | non établi | ILLISIBLE (non lus ; recon sans `sign`/ES256 visible) |

Avis externe : « ES256 dans forge_signature_hub » VRAI pour les jetons OAuth du hub uniquement.

## 4. Non-exportabilité vs isolation

- Privée non exportable : VRAI par construction du fournisseur (non vérifié dans le code, cf. §1).
- Qui peut utiliser la clé : tout code pouvant l'ouvrir dans le magasin. Clés agents/hub en magasin **MACHINE**
  (signature_hub:118 ; nom_cle_agent:468-472) ; clé persona USER par défaut (:13). Accès régi par la DACL
  (`poser_ace_cle_tpm` refuse FA/GA/KA/WD, :302), pas par le TPM.
- Le code reconnaît la limite : « attribution forte, PAS une isolation inter-process » (persona_tpm:468-472, 511-531 ;
  dpop:200-205 ; signature_hub:109-111). Mitigation applicative : `CleTpm` exige le credential propre `FORGE_TOKEN_<AGENT>`
  (`_porteur_autorise`, temps constant, dpop:208-222) → la sécurité dépend du coffre, pas du TPM.
- Corollaire PQ : un attaquant quantique brisant P-256 forge sans toucher au TPM ; publiques (JWK, `tpm_jkt`) exposées par conception.

## 5. Points d'insertion ML-DSA (hybride)

Aucune trace de ML-DSA/Dilithium/liboqs dans `app/` et `tools/`. Organes existants à réutiliser (aucun nouveau système) :
1. `forge_signature_hub` : `SignataireHub`, `emettre_jws`, `verifier_jws` (alg/kid déjà dans l'en-tête) → second signataire +
   double signature ; `verifier_jws` exigeant les deux en mode hybride. Point principal.
2. `forge_persona_tpm` : ne portera pas ML-DSA (`_ALG` fixe, TPM actuel sans PQ) ; ML-DSA logiciel au coffre `forge_secrets`
   (comme `_signataire_logiciel`). La racine matérielle ne couvrirait que la part ECDSA.
3. `forge_dpop` + registre `config/agent_identities.json` : empreinte ML-DSA à côté de `tpm_jkt`.
4. `forge_integrity.CapabilityToken` : segment optionnel supplémentaire ou `cnf`.
5. `forge_acp_hub.sceller/verifier` : second algo à épingler.
6. `forge_m2m_protocol.sceller_message` : chantier « clé par agent » déjà décrit, à greffer sur 1/3.

## 6. Écarts L3 à documenter (réponse à la revue)

| Exigence L3 | État dans le code | Verdict |
|---|---|---|
| Export policy (interdire l'export) | jamais posée ni relue (`NCRYPT_EXPORT_POLICY_PROPERTY` absent) ; repose sur le défaut du fournisseur (persona_tpm:108-128) | **FAUX** (non configurée) |
| UI policy | jamais posée ; flag SILENT seul (persona_tpm:45-53) | **FAUX** |
| Liaison PCR / attestation | aucune ; pas d'attestation de clé (pas de `NCRYPT_PCP_*` ni quote) | **FAUX** |
| DACL | seule propriété posée (persona_tpm:409-428) | VRAI |
| `tpm_available()` | ouverture du fournisseur seule (persona_tpm:95-105) | VRAI, cf. §2 |

Recommandation (hors périmètre, aucun code modifié) : à la création, poser Export Policy = 0, UI Policy = aucune invite,
et relire ces propriétés dans `etat_cle_tpm`/`descripteur_cle_tpm` ; ajouter une sonde de capacité qui signe un défi ;
liaison PCR/attestation = chantier séparé.

Prérequis : (a) `[ANCHOR_SIG]` consommé par un vérificateur ; (b) `decision_admin_tpm` contraignant ; (c) PCR/Export/UI Policy
si l'on veut une racine matérielle au-delà de « fournisseur ouvert ».
