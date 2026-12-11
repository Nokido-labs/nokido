# PQ L1 — census TPM + CNG (lecture seule) — 2026-12-08

## Mesure locale par le hub (08/12 ~04 h, job_09b31537c769, script C:/tmp/drafts/census_pq_local.py) — FAIT FOI

Lecture seule : `tpmtool getdeviceinformation` (lignes d'identité masquées), TBS `TPM2_GetCapability(TPM_CAP_ALGS)`,
`NCryptEnumAlgorithms`, `BCryptEnumAlgorithms`. Aucun accès BIOS/UEFI, aucune écriture TPM, aucune clé créée, aucun EK
ni numéro de série collecté.

| Mesure | État | Détail |
|---|---|---|
| Windows | VRAI | Windows 11 build 26300 |
| TPM | VRAI | présent, TPM 2.0, fabricant AMD (fTPM), version fabricant 6.26.0.7, PPI 1.3, initialisé |
| Algorithmes annoncés par le TPM (TPM_CAP_ALGS) | VRAI | 28, tous classiques : RSA, SHA1, HMAC, AES, KDF1_SP800_108, KEYEDHASH, XOR, SHA256, SHA384, RSASSA, RSAES, RSAPSS, OAEP, ECDSA, ECDH, ECDAA, ECSCHNORR, MGF1, KDF1_SP800_56A, KDF2, ECC, SYMCIPHER, CMAC, CTR, … |
| **PQC exécuté DANS le TPM (ML-DSA / ML-KEM)** | **FAUX** | aucun identifiant d'algorithme hors table classique |
| CNG `Microsoft Platform Crypto Provider` | ILLISIBLE | énumération rendue vide (0) alors que Nokido y signe déjà en ECDSA_P256 : sonde suspecte, pas « aucun algorithme » |
| CNG `Microsoft Software Key Storage Provider` | VRAI | ML-DSA, ML-KEM, Composite-ML-DSA, Composite-ML-KEM (+ classiques) |
| BCrypt (primitives logicielles) | VRAI | ML-DSA, ML-KEM, Composite-ML-DSA, Composite-ML-KEM |

**Verdict L1.** PQC matériel : NON (fTPM AMD 6.26.0.7 sans ML-DSA/ML-KEM). PQC logiciel natif Windows : OUI, y compris les
hybrides *Composite* (classique + ML-DSA/ML-KEM). Ligne de la matrice qui s'applique : « TPM sans PQC → ML-DSA/ML-KEM
logiciels, clés protégées au repos par le TPM » et « transition hybride », la variante Composite étant native.
Une clé ML-DSA du Software KSP n'est PAS non exportable dans le TPM : elle est en mémoire à l'usage.

## Rapport initial de la tâche (bac de l'agent API, sans PowerShell)

**Statut : mesures NON obtenues (ILLISIBLE).** Le bac d'exécution de cette tâche a refusé chaque commande
PowerShell (« requires approval » / « compiles and loads .NET code »). Rien n'a été contourné (consigne : accès refusé = ILLISIBLE).
Aucun effet sur le TPM, aucun accès BIOS/UEFI, aucun identifiant matériel exporté.

| # | Mesure | Commande tentée | Résultat | Extrait |
|---|--------|-----------------|----------|---------|
| 1a | TPM présent / fabricant / firmware | `Get-Tpm` | ILLISIBLE | refus d'approbation du bac |
| 1b | Révision spec (WMI Win32_Tpm) | `Get-CimInstance -Namespace root\cimv2\security\microsofttpm -ClassName Win32_Tpm` | ILLISIBLE | idem |
| 1c | `tpmtool getdeviceinformation` | idem | ILLISIBLE | idem |
| 2 | TPM_CAP_ALGS (ML-DSA / ML-KEM / HashML-DSA) | TBS ou `tpm2_getcap` | ILLISIBLE | liste non obtenue (différent de FAUX) |
| 3 | CNG : Platform Crypto Provider vs Software KSP vs BCrypt | NCryptEnumAlgorithms / BCryptEnumAlgorithms (P/Invoke) | ILLISIBLE | « compiles and loads .NET code » refusé |
| 4 | Build Windows | `Get-CimInstance Win32_OperatingSystem` | ILLISIBLE | refus d'approbation |

## Verdicts
1. TPM (présence, fabricant, spec) : ILLISIBLE.
2. PQC annoncé par le TPM (ALGS) : ILLISIBLE — ne pas conclure « non » ; la spéc v185 reste non vérifiée.
3. PQC exposé par CNG (logiciel vs TPM) : ILLISIBLE.
4. Build Windows : ILLISIBLE.
5. **PQC matériel sur cette machine : ILLISIBLE.**

## Pour débloquer
L'owner approuve ces commandes lecture seule dans le bac, ou les lance lui-même dans une console ; masquer tout
numéro de série avant de coller la sortie.
