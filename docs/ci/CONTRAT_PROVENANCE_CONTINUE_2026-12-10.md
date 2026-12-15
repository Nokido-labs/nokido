# Contrat de provenance continue (« ADN recombiné ») — spécification, 10/12/2026

Statut : **SPEC SEULE**. Aucun code, aucune installation, aucun workflow modifié (décision owner 10/12 ; code après la
preuve complète P0). Mots-clés RFC 2119/8174. « Mesuré » = lu à `fichier:ligne` dans le worktree à `273c87046` ; ce n'est
pas une exécution. `INCONNU` = non trouvé ou non vérifié, jamais « absent ».

Principe : **une seule chaîne de preuve**, celle de `tools/forge_ci_proof.py`. Ce contrat lui donne un format d'échange
(in-toto Statement v1 dans une enveloppe DSSE) et relie les organes existants à elle. Aucun second magasin de verdicts.

## 1. Étapes de la chaîne

Sujet = ce que l'étape atteste. Les prédicats `nokido.dev/...` sont des identifiants à créer, non enregistrés.

| # | Étape | Matériaux (par empreinte) | Produits | Acteur autorisé | predicateType | Signataire cible | Organe porteur | Mesuré aujourd'hui |
|---|---|---|---|---|---|---|---|---|
| E1 | Naissance : écriture gouvernée | blob avant, consigne | blob après | agent admis par la gouvernance | `https://nokido.dev/edit/v1` | identité de l'agent (TPM) | `tools/forge_governed_edit.py:358` `governed_write` | verdict rendu avec `bytes` (`:504`), **aucune empreinte** ; trace `emit_introspection` sans empreinte (`:493`) ; seul journal fichier : dérogation critique `{ts,path,agent}` (`:412-416`) |
| E1b | Naissance : commit | arbre parent, blobs | commit, arbre | auteur du commit | `https://slsa.dev/source...` (Source Track) : type exact INCONNU | identité de l'auteur | git ; contrôle gouverné au commit : INCONNU ici | sha et arbre existent ; signature des commits : INCONNU |
| E2 | Livraison d'un délégué | commit de la branche de tâche, base, fichiers nommés | commit d'intégration | intégrateur (réconciliation) ; l'exécutant ne se juge pas | `https://nokido.dev/delivery/v1` (in-toto `link`) | intégrateur, clé distincte de l'exécutant | `tools/forge_merge_gate.py:476` `reconcilier` ; contrôle après coup `app/forge_delivery_integrity.py:308` `_juger_attestation` | filiation = texte du message `(reconcilie <sha>…)` (`forge_merge_gate.py:262-263`), non signée ; le juge compare des dates et des commits, aucune empreinte de contenu ; chemin des commits-témoins de l'exécuteur : `forge_task_executor.py:4208` |
| E3 | Vérification (CI) | arbre, plan, contrat, lock, env | `ci_proof.json` | lanceur CI, jamais l'auteur du code jugé | `https://in-toto.io/attestation/test-result/v0.1` + extension Nokido | constructeur CI | `tools/ci_local.py:10385` `_ecrire_ci_proof` → `tools/forge_ci_proof.py:173` `manifeste` | manifeste complet, **non signé** (JSON écrit puis relu, `forge_ci_proof.py:419-432`) |
| E4 | Composition | sous-modules (sha), instantané filtré | `RELEASE_LOCK.json` ; dépôt public généré | émetteur de verrou, publieur de distribution | `https://nokido.dev/composition/v1` | clé machine | `tools/forge_release_lock.py:324` `emettre` ; `tools/forge_dist_publish.py:852` `heritage_de_preuve` | verrou signé TPM ou HMAC (`:215-235`) ; la signature couvre `workspace, components, emis_le, gate` (`:174-175`), pas `note` ; `gate` est un paramètre déclaré (`:324`), non lié à un `ci_proof` |
| E5 | Build (wheel, sdist) | commit public, backend et outils de build, `SOURCE_DATE_EPOCH` | wheel, sdist | job `build` de `release.yml` | `https://slsa.dev/provenance/v1` | constructeur isolé (cible), pas le dépôt | `.github/workflows/release.yml:157-206` | `uv build` ; sha256 de la **wheel** seule en sortie de job (`:191-202`) ; sdist sans empreinte à cette étape ; aucune attestation de build trouvée |
| E6 | Publication | artefacts de E5, preuve E3, verrou E4 | version PyPI, Release GitHub | environnement `pypi` (OIDC) | `https://docs.pypi.org/attestations/publish/v1` (PEP 740) + VSA | identité Trusted Publisher | `release.yml:700-718`, `:727-775` ; sélection de la preuve `tools/dist_promotion.py:72` `certifications` | égalité wheel PyPI = wheel Release mesurée (`:754-772`) ; `SHA256SUMS.txt` (`:773-775`) ; `publish` ne dépend pas d'un `ci_proof.json` (`:706`) ; attestation PEP 740 effectivement servie : INCONNU |
| E7 | Consommation | artefact téléchargé, attestations, politique | verdict accepter/refuser | installateur / vérificateur | `https://slsa.dev/verification_summary/v1` | vérificateur | INCONNU (aucun organe vérificateur trouvé) | — |

`app/forge_signature_hub.py` et `app/forge_persona_tpm.py` ne sont pas des étapes : ce sont les signataires disponibles (§6).

## 2. Champs obligatoires communs (CHAMPS)

Relevé de la preuve CI existante (`tools/forge_ci_proof.py`, `SCHEMA = 2`, `:38`) :

| Champ émis | `fichier:ligne` | Portée réelle |
|---|---|---|
| `target_sha` | `:191` | sha **demandé** ; requis (`:56`) |
| `observed_head` | `:192` ; source `ci_local.py:10508` | sha **mesuré** ; requis |
| `observed_tree` | `:195` ; source `ci_local.py:10331-10332` | `HEAD^{tree}` ; non requis par `certifie` |
| `test_plan_hash` | `:203` ; `hash_plan` `:73-84` | **noms** des tests, blocs, exclusions ; pas leur contenu |
| `ci_contract_hash` | `:204` ; `hash_contrat` `:87-115` ; `ci_local.py:7405-7406` | 3 fichiers : `ci_local.py`, `forge_ci_selection.py`, `forge_ci_proof.py` |
| `dependency_lock_hash` | `:205` ; `forge_ci_lock.py:115-124` | paquets=versions et racines ; **ni les `--hash=` d'artefacts ni `--extra-index-url`** |
| `dependency_match` | `:210` ; `ci_local.py:10459-10482` | CONFORME / DIVERGENT / ILLISIBLE ; exigé CONFORME (`:278`) |
| `environment_fingerprint` | `:213-214` | hash(contexte hors commit + substrat) |
| `execution_id` | `:202` ; `ci_local.py:10406` | variable `NOKIDO_EXECUTION_ID` ; **peut valoir `None`**, non requis |

Toute attestation, à toute étape, MUST porter :

| id | Champ | Forme dans le Statement | État dans la preuve CI |
|---|---|---|---|
| PROV-SUJET-001 | sujet par empreinte `sha256` (`sha512` ajouté à côté quand émis, jamais à la place) | `subject[].digest` | sujet = sha/arbre git ; sha256 de fichier non émis |
| PROV-GIT-001 | arbre git **et parents** | `digest.gitCommit`, `gitTree`, `predicate.parents` | arbre oui ; parents non |
| PROV-REGLE-001 | version de la règle appliquée | `predicate.policy.digest` (= `ci_contract_hash` en E3) | oui, périmètre à étendre (§3) |
| PROV-ENV-001 | empreinte d'environnement | `predicate.environment` | oui |
| PROV-EXEC-001 | identifiant d'exécution non nul | `predicate.invocation.id` | peut être nul |
| PROV-TEMPS-001 | horodatage UTC dans le contenu signé | `predicate.timestamps` | **non** : la reprise trie par `mtime` du fichier (`forge_ci_proof.py:499`) |
| PROV-FILI-001 | empreintes des attestations amont consommées | `predicate.materials[]` | non |

## 3. Réutilisation et invalidation par adressage de contenu

Modèle mesuré, `reprenable()` (`tools/forge_ci_proof.py:456-477`) — liste blanche, tout champ absent ou différent refuse :
1. `certifie(m, exiger=("dependency_lock_hash",))` (`:459`) ;
2. même sujet : même `observed_head`, **ou** même `observed_tree` mesuré des deux côtés (`:480-486`) ;
3. `plan`, `contrat`, `lock` égaux à ceux que le **repreneur mesure** (`:466-469`) ;
4. repreneur lui-même CONFORME au lock (`:470`) ;
5. même `os`, `arch`, `modele_cpu`, `processeur` (`:453,473-476`).
6. même **contexte d'environnement hors compte** (`contexte_reprise_hash` de la preuve = `attendu["contexte"]` que le
   repreneur recalcule par `contexte_reprise(empreinte_contexte())`) : interpréteur de l'orchestrateur, nom et empreinte
   de préfixe de l'env, empreintes des fichiers résidents du profil. Absent d'un côté = `NON_MESURE`, refus ; les preuves
   antérieures au 14/12 ne portent pas le champ et ne sont plus reprenables (SPEC_CI_ACCELEREE_2026-12-12 l.104 ;
   NR `tests/nr/test_reprise_contexte_hors_compte_nr.py`).
Non comparé et déclaré : le compte seul. `environment_fingerprint` (qui le hache) n'est toujours pas comparé tel quel.
Effet assumé : une preuve du runner n'est reprise par l'owner (et inversement) que si leurs postes de profil ont la même
empreinte ; tant que la trace par test (C6) n'existe pas, toute différence de poste refuse.

**Généralisation (PROV-REPRISE-001).** Une attestation d'étape est réutilisable si et seulement si (a) elle est
certifiante pour son étape, (b) sa clé `H(étape, matériaux, règle, lock, classe d'environnement)` égale la clé que le
repreneur calcule lui-même, (c) sa signature vérifie quand l'étape en exige une. Les empreintes déclarées dans la preuve
ne servent jamais de valeur attendue.

| Modification | Preuves invalidées | Constaté aujourd'hui sur E3 |
|---|---|---|
| Contenu d'un fichier suivi (code, test) | E3 et tout l'aval | oui, par sha/arbre |
| Message, auteur ou date seuls (même arbre) | aucune E3 ; E1b change | oui (reprise par arbre) |
| Nom ou liste de tests, exclusions | E3 | oui (`test_plan_hash`) |
| Un des 3 fichiers du contrat | E3 | oui |
| Autre organe qui juge (`forge_ci_lock.py`, politique future) | E3 | non par `contrat` ; seul un autre arbre jugé l'invalide, pas un organe pris hors de cet arbre |
| Version d'un paquet ou racine du lock | E3, E5 | oui |
| `--hash=` d'artefact ou index du lock, hors arbre | E3, E5 | **non** : `hash_lock` ne les couvre pas |
| Machine (OS, arch, CPU) | E3 pour ce repreneur | oui |
| Version de Python | E3 | oui (14/12) : interpréteur de l'orchestrateur dans `contexte_reprise_hash` ; celui de l'env lock via la réconciliation du repreneur |
| Fichier résident du profil (hors Git) | E3 pour ce repreneur | oui (14/12), `contexte_reprise_hash` |
| Modules du substrat (torch, faiss, onnxruntime…) | à décider (owner) | non comparés |
| Backend de build, `uv`, image du runner | E5 | INCONNU : E5 ne produit pas de preuve |
| Composant d'un sous-module | E4 et aval | oui, `verifier()` (`forge_release_lock.py:374`) |
| Version, CHANGELOG, workflows seuls | héritage admis (décision owner 21/10) : l'attestation aval MUST citer le sha certifié ET le sha publié | `heritage_de_preuve` (`forge_dist_publish.py:852`) ; la filiation n'est pas attestée |
| Instantané filtré/généré (dépôt public ≠ privé) | E5 part d'un autre arbre que E3 : attestation de composition MUST relier les deux | non attesté |

Portée des deux lignes « non » : la reprise exige aussi le même sha ou le même arbre, qui couvre tout fichier suivi
(lock et organes juges compris). L'écart touche ce qui est lu **hors de l'arbre jugé** et les étapes aval, où l'arbre
n'est plus le sujet.

## 4. États

`DRAFT → OBSERVED → TESTED → BUILT → VERIFIED`. L'état est **recalculé à la lecture** depuis les attestations (même
principe que `certifie`, `forge_ci_proof.py:246-250`), jamais un drapeau stocké.

| État | Condition (conjonction, liste blanche) |
|---|---|
| DRAFT | écrit, aucune identité de contenu établie |
| OBSERVED | commit et arbre mesurés, arbre propre |
| TESTED | OBSERVED + `certifie(m, exiger=("dependency_lock_hash",))` vrai pour cet arbre |
| BUILT | TESTED (même arbre, ou héritage/composition attesté) + sha256 de **chaque** artefact + provenance de build |
| VERIFIED | BUILT + signatures vérifiées contre des identités attendues + politique satisfaite, par un vérificateur distinct des producteurs |

PROV-ETAT-001 : la promotion MUST être une liste blanche. `UNKNOWN`, `STALE`, `BLOCKED`, `INDETERMINE`, `ILLISIBLE`,
`ABSENTE`, `aucune`, `none` ne sont **jamais** sains et ne promeuvent rien. Une étape rétrogradée rétrograde l'aval.

Écart mesuré : `dist_promotion.certifications` (`tools/dist_promotion.py:83-87`) ne rappelle pas `certifie()` : elle
vérifie `SUITE_COMPLETE`, `CAPTURED`, `incoherences`, `non_couvert`, mais **pas `dependency_match == "CONFORME"`**, ni le
schéma, ni les contrôles de tests (`_controle_tests`, `:289`). Une preuve que `certifie()` refuse peut y être retenue
(lecture de code, non exécuté).

## 5. Ce que la chaîne continue NE prouve PAS

1. **SLSA Build L3** : exige un constructeur isolé du développeur et des secrets de signature inaccessibles au build. La
   CI de référence et le runner tournent sur la machine du poste : même silicium, même administrateur. Aucune
   revendication L3 (matrice R6).
2. **Repli HMAC** (`forge_release_lock.py:227-235`, `forge_persona_tpm.py:762-776`) : intégrité pour qui détient la clé
   partagée, **non vérifiable par un tiers**, et tout détenteur peut forger. Le tag `tpm:<hex16>` de `sign_identity` est
   un condensat tronqué de signature, **non vérifiable** comme signature.
3. **TPM** : prouve que la clé d'une machine a signé, pas que le contenu est vrai ni quel processus l'a demandé (la
   non-exportabilité n'est pas une isolation entre appelants, `forge_signature_hub.py:105-112`).
4. **PEP 740** : prouve l'identité de l'éditeur (Trusted Publisher), **pas la fabrication** ni les matériaux.
5. Une suite verte ne prouve pas l'absence de défaut ; un hash ne prouve ni licéité ni innocuité des matériaux.
6. L'antériorité sur E1 : une écriture faite hors `governed_edit` (écriture native en worktree, imposée aux exécuteurs
   autonomes, `forge_governed_edit.py:373-376`) n'a pas d'attestation de naissance. La chaîne MUST la marquer `INCONNU`.
7. Pas de preuve d'horloge : sans horodatage tiers, `timestamps` est déclaratif.

## 6. Agilité cryptographique

PROV-CRYPTO-001 : l'enveloppe est **DSSE** (`payloadType=application/vnd.in-toto+json`, PAE signé, `signatures[]` avec
`keyid`). Le vérificateur applique un seuil sur des identités attendues ; une signature d'algorithme inconnu est ignorée
et comptée comme non satisfaite ; zéro signature reconnue = refus. L'algorithme attendu vient de la politique, jamais de
l'enveloppe (même discipline que `forge_signature_hub.py:19-20`).

- Signature 1 (disponible) : ECDSA P-256 / SHA-256. Briques : `forge_persona_tpm.sign` (`:616`, R||S 64 octets),
  `cle_publique_jwk` (`:560`), `forge_signature_hub.empreinte_jwk` (`:48`) comme `keyid`. Ces briques signent
  aujourd'hui des jetons et des verrous, **pas de DSSE** (aucune occurrence dans les organes lus). Le repli logiciel DIT
  (`:174-178`) MUST rester visible (`origine`) ; le repli HMAC MUST NOT être admis en VERIFIED.
- Signature 2 (prévue, non implémentée) : **ML-DSA (FIPS 204)**, entrée supplémentaire dans `signatures[]`, charge
  inchangée. Support par le TPM du poste et par les outils tiers : INCONNU.
- `sha512` : clé ajoutée dans `digest`, `sha256` conservé.

## 7. Outil : in-toto Witness + Archivista contre export natif

**Limite de source.** Les docs Witness et Archivista dites ingérées le 10/12 n'ont **pas été retrouvées** par le `rag
search` (requêtes de la consigne et variantes) : les colonnes Witness/Archivista reposent sur la connaissance générale du
rédacteur et sont **à vérifier sur la doc** avant tout choix définitif. Rien n'est installé.

| Critère | Witness + Archivista (à vérifier) | Export natif (Statement + DSSE depuis les organes) |
|---|---|---|
| Vérifiable par un tiers | oui : outil `witness verify`, politique signée | oui **si** DSSE standard ES256 et clé publique publiée ; vérifiable par un vérificateur DSSE/in-toto générique |
| Intégration Windows | binaire Go ; comportement des attesteurs sous Windows et comptes de service : INCONNU ; traçage de processus orienté Linux | Python stdlib + `cryptography`, déjà utilisé par `forge_signature_hub` |
| Compatibilité `forge_ci_proof` | `witness run` produit ses propres collections : la preuve CI serait enveloppée comme produit, risque de **second système de preuve** | traduction directe des champs du manifeste, sans second jugement |
| Stockage | Archivista : serveur, base SQL et stockage d'objets à exploiter | fichiers à côté de `ci_proof.json`, puis assets de Release |
| Règle Rego | politique Witness avec modules Rego | Rego possible sur le même JSON via OPA ; sinon liste blanche Python ; OPA non installé : INCONNU |
| Coût / dépendance | élevé (binaire, serveur, clés au format de l'outil ; TPM CNG : INCONNU) | faible ; maintenance du format à notre charge |

**Recommandation : export natif**, au format standard (in-toto Statement v1 + DSSE), pour garder une seule source de
verdict et ne pas exploiter un serveur sur un poste unique. Witness reste un **vérificateur tiers candidat** (PROV-VERIF
du pas 7) ; Archivista n'est justifié qu'à partir de plusieurs producteurs ou consommateurs distants. Condition de
révision : doc relue montrant que Witness consomme nos Statements sans reproduire le jugement et signe via CNG.

## 8. Plan de raccord ordonné (un pas par organe, après P0)

Chaque pas ajoute une sortie ; aucun ne change un verdict existant sauf les pas 2 et 6, à valider par l'owner.
`forge_governed_edit.py` est critique et les modules juges demandent la dérogation prévue.

| Pas | Organe | Action | NR positif attendu | NR négatif attendu |
|---|---|---|---|---|
| 1 | `forge_ci_proof` | ajouter horodatage, parents, `execution_id` toujours rempli ; étendre le contrat à `forge_ci_lock.py` ; couvrir hashes et index du lock | deux preuves du même arbre portent ces champs ; reprise acceptée | `--hash=` modifié → reprise refusée ; `execution_id` nul → non certifiant en VERIFIED |
| 2 | `dist_promotion.certifications` | juger par `forge_ci_proof.certifie(exiger=lock)` | preuve CONFORME retenue | `dependency_match=DIVERGENT` écartée avec motif |
| 3 | nouveau codec DSSE (bibliothèque, pas un magasin), clés via `forge_signature_hub`/`forge_persona_tpm` | exporter `ci_proof.json` en Statement signé, à côté | signature vérifiée avec la seule clé publique | un octet de charge changé → refus ; HMAC → refus |
| 4 | `forge_merge_gate` | attestation `delivery` : sha d'origine, base, empreintes des fichiers nommés | digests = blobs du commit d'intégration | fichier altéré après réconciliation → refus ; exécutant = signataire → refus |
| 5 | `forge_release_lock` | lier `gate=PASS` à l'empreinte du `ci_proof` ; attestation de composition source→instantané public | verrou citant une preuve certifiante du bon arbre | `gate=PASS` sans preuve → verrou non VERIFIED |
| 6 | `release.yml` + `dist_promotion` | sha256 wheel ET sdist, provenance SLSA v1 jointe ; `publish` exige la preuve (PROOF-PROMO-001) | Release avec provenance dont les digests égalent les octets servis | preuve absente ou d'un autre arbre → `publish` ne tourne pas |
| 7 | vérificateur de consommation (organe INCONNU, à créer ou Witness) | politique liste blanche, VSA | artefact publié → VERIFIED | artefact non attesté, signataire inattendu ou état STALE → refus |
| 8 | `forge_delivery_integrity` | signaler toute attestation manquante ou contredite par contenu | chaîne complète → aucun constat | maillon retiré → constat `high` |
| 9 | `governed_write` | journal append-only `{blob avant, blob après, agent, execution_id}` | écriture → entrée dont le digest égale le disque | journal impossible à écrire → étape `INCONNU`, jamais OBSERVED-attesté |

E1 vient en dernier : coût sur le chemin chaud du hub et couverture partielle (§5.6).

## Revue

Conseiller consulté après lecture des organes : **indisponible (surcharge)**. Plan de raccord et document non relus par lui.
