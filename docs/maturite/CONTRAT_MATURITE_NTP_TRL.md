# Contrat de maturité : TRL par profil et NTP (niveau de tenue de promesse)

Statut : **SPÉCIFICATION v0 — 2026-12-13**, demande owner « il faut mettre ça en place » (analyse ChatGPT web du
13/12, base alpha `a42e49a32cfa`, source : [ANALYSE_TRL_NTP_SOURCE_2026-12-13.md](ANALYSE_TRL_NTP_SOURCE_2026-12-13.md)).
Chantier : worktree `nokido_worktrees/claude_maturite_ntp`, branche `chantier/maturite-ntp`.

Règle appliquée (RULES_SHARED, owner 09/12) : spécification vérifiable → correspondance avec le code vivant
→ preuve d'effet (NR positif ET négatif + mesure réelle), dans cet ordre, AVANT de modifier les organes.

## 1. Objet

Nokido doit savoir distinguer, pour chaque **capacité** (service rendu, pas module) :
ce qu'il **souhaite** devenir, ce qu'il a **construit**, ce qu'il sait **exécuter**, ce qu'il a **vérifié**,
ce dont il a **démontré l'effet**. Deux échelles, jamais fusionnées en un score :

| Échelle | Question | Unité jugée |
|---|---|---|
| **TRL / MLTRL** | À quel point la technologie qui porte la capacité est-elle mature ? | composant, puis profil déployable |
| **NTP 0–9** | Jusqu'où la promesse fonctionnelle est-elle tenue et démontrée ? | capacité `CAP-*` |

Ambition déclarée (owner) : TRL 9. Maturité **non certifiée** à ce jour : l'estimation « TRL 4 global » de
l'analyse source est un AVIS, pas une mesure ; aucune valeur globale n'est publiée tant que la carte (§6, A) n'existe pas.

## 2. Échelle NTP (extension de J2, fiche_capability_graph_joint_2026-09-27)

| NTP | État | Preuve minimale exigée |
|---|---|---|
| 0 | ENVISAGÉE | mention dans une intention (roadmap, veille) |
| 1 | DÉCLARÉE | promesse explicite rattachée à un organe propriétaire (`promise_ref`, `owner_organ`) |
| 2 | SPÉCIFIÉE | contrat testable : préconditions, effet attendu, limites, critères d'acceptation |
| 3 | IMPLÉMENTÉE | handler / code présent et branché (≠ fonctionne) |
| 4 | ATTEIGNABLE | invocable par un chemin réel et autorisé (ring, allowed_methods) |
| 5 | OBSERVÉE | une exécution réelle capturée, attribuée, tracée |
| 6 | VÉRIFIÉE | un observateur INDÉPENDANT établit que le résultat satisfait le prédicat d'acceptation |
| 7 | VALIDÉE | tient sur scénarios représentatifs, environnement pertinent (profil) |
| 8 | EFFET DÉMONTRÉ | bénéfice attribuable, mesuré contre une référence, incertitude dite |
| 9 | FIABLE ET DURABLE | tient dans le temps sous surveillance (dérive, pannes, redémarrages) |

Correspondance avec l'existant : `DECLARED` (crosswalk) ≈ NTP 1 ; `DECLARED_TESTED` = NTP 1 + mention de test
(**pas** NTP 2 : une mention n'est pas un contrat) ; `INVOCABLE` (appel réussi au gel) ≈ NTP 4–5.

## 3. Exigences normatives

| Id | Exigence | Critère d'acceptation observable | Menace couverte |
|---|---|---|---|
| EX-NTP-01 | Le NTP d'une capacité est **calculé à partir des preuves**, jamais déclaré à la main. | `verified_ntp` = fonction pure des `evidence_refs` ; un NR modifie une preuve et voit le niveau bouger. | Fausse certification par déclaration |
| EX-NTP-02 | `verified_ntp` et `target_ntp` sont deux champs distincts ; la cible n'est jamais présentée comme atteinte. | Le rendu affiche les deux ; NR : cible 9, preuves de niveau 3 → rendu « 3 (cible 9) ». | Confusion ambition / maturité |
| EX-NTP-03 | Un niveau n'est atteint que si TOUS les niveaux inférieurs le sont (pas de saut). | NR : preuve d'effet (8) sans contrat (2) → niveau 1, trou nommé « NTP 2 manquant ». | Effet anecdotique pris pour capacité tenue |
| EX-NTP-04 | Trois états, jamais deux : une preuve absente, illisible, périmée, désactivée par politique ou bloquée par dépendance ne vaut PAS « non tenue » et ne vaut PAS « tenue ». | États du §3 bis conservés distincts dans `trou.etat` ; une preuve absente = `UNKNOWN` ; un agrégat classe par liste BLANCHE (seul `True` prouve). | Faux calme / fausse panne (constitution sémantique) |
| EX-NTP-05 | NTP 6 exige trois rôles distincts : producteur de l'effet, observateur, vérificateur (`Preuve3Roles`). | NR : même identité aux trois rôles → plafond NTP 5. | Auto-certification par l'agent |
| EX-NTP-06 | Chaque capacité visant NTP ≥ 6 porte un **prédicat d'acceptation exécutable** comparant postcondition attendue et observée. | NR positif (postcondition conforme → ACHIEVED) et négatif (observée ≠ attendue → pas ACHIEVED). | `ACHIEVED` sur simple observation d'un changement |
| EX-NTP-07 | Une preuve est attachée au SUJET jugé : arbre (sha observé), plan de tests, contrat, environnement ; pour le ML : poids, config, empreinte du corpus. | Preuve sans `observed_head` → non certifiante (comportement déjà tenu par `forge_ci_proof`). | Preuve d'un autre arbre / d'un autre modèle |
| EX-NTP-08 | La présence d'un fichier n'établit aucun niveau de maturité (registre de découverte seulement). | NR : fichier présent, aucune autre preuve → NTP ≤ 3, TRL non établi. | `file_exists` pris pour TRL 1 |
| EX-NTP-09 | Le NTP d'un profil est BORNÉ par la capacité indispensable la plus faible (jamais une moyenne) ; une capacité optionnelle ne pénalise pas un profil qui ne l'utilise pas. | NR : 9 capacités NTP 8 + 1 indispensable NTP 2 → profil 2. | Moyenne qui masque le maillon faible |
| EX-TRL-01 | Le TRL système se calcule PAR PROFIL déployable = min des composants critiques du profil (règle du maillon faible, NASA / MLTRL). | NR sur deux profils partageant un composant. | Afficher le TRL du meilleur composant |
| EX-TRL-02 | `runtime_dependencies` (nécessaires à l'exécution) ≠ `evidence_dependencies` (bancs, contrôles nécessaires à la preuve). | Un banc d'évaluation n'apparaît jamais dans le graphe opérationnel d'un profil. | Banc compté comme organe de production |
| EX-MAP-01 | La carte est une **vue fédérée en lecture seule** des registres existants : aucun nouveau magasin, aucun nouveau système de verdicts. | Le livrable A n'écrit qu'un rapport ; il ne crée ni base ni table. | Système parallèle (doctrine anti-dup) |
| EX-MAP-02 | Le rapport commence NON BLOQUANT ; une porte CI ne s'arme qu'après mesure de son bruit. | Phase C seulement après 3 rapports stables. | Gate neuf bruyant qui bloque tout |

| EX-MAP-03 | La carte cherche aussi l'INVERSE : capacités qui existent sans promesse (potentiel dormant ou investissement inutile). | Une capacité `INVOCABLE` sans `promise_ref` apparaît dans la section « sans promesse ». | Code vivant invisible du pilotage |
| EX-MAP-04 | Et les promesses orphelines : sans organe propriétaire, ou sans consommateur. | Une promesse de roadmap sans capacité ni `owner_organ` apparaît dans « orphelines ». | Engagement qui ne sera jamais tenu ni retiré |
| EX-EVAL-01 | Le niveau est décidé par un JUGE DÉTERMINISTE (portes, preuves périmées, dépendances) ; un investigateur IA ne fait que PROPOSER l'action probatoire suivante, jamais un niveau. | Retirer l'investigateur ne change aucun `verified_ntp`. | LLM qui certifie |

| EX-FED-01 | Owner 13/12 « faire parler ces données » : les cartographies EXISTANTES du corps (census d'organes, atlas des signaux, état anatomique, atlas vivant, proprioception, agents d'organe, carte nerveuse, atlas du savoir, census UI, graphe des skills, panorama Mermaid, surface des journaux, atteignabilité, contrats, histoire) sont des SOURCES DE PREUVE de la carte, jointes par une clé commune (chemin de module relatif), jamais recopiées dans un magasin neuf. | Chaque source est déclarée par un adaptateur pur `source -> {module: preuves}` avec sa fraîcheur ; une source illisible est NOMMÉE dans `non_consulte`, jamais ignorée en silence. | Quinze cartes muettes, chacune juste, aucune ne parlant aux autres |
| EX-FED-02 | Les CONTRADICTIONS entre cartes sont des constats de premier rang (ex. organe « vivant » pour la proprioception et INERTE pour l'atlas des signaux ; capacité atteignable sans consommateur ; module classé dans un organe sans agent). | Section « contradictions » : paire de sources, module, les deux affirmations, leur date. NR : deux sources fixtures en désaccord → un constat. | Faux calme d'une carte qui contredit sa voisine |
| EX-FED-03 | Une source PÉRIMÉE (plus vieille que le dernier changement du module qu'elle décrit) rend `STALE_EVIDENCE`, jamais une preuve. | NR : source datée avant le commit du module → `STALE_EVIDENCE`. | Carte vieille de 4 jours prise pour l'état présent |

| EX-FED-04 | RENDU HUMAIN = le coffre Obsidian EXISTANT (`tools/forge_coffre_obsidian.py`, `plan()` : notes par module `10_organes/`, MOC par organe, vues `.base`), jamais un nouveau site : les propriétés `verified_ntp`, `target_ntp`, `trou_etat`, `contradictions` s'ajoutent au frontmatter des notes de module ; vues `.base` neuves : « Lacunes NTP », « Contradictions entre cartes », « Sans promesse », « Promesses orphelines ». | Le coffre régénéré porte ces propriétés ; les dossiers `90_owner/` restent intouchés ; une source illisible apparaît en propriété `non_consulte`. | Carte calculée que personne ne lit |
| EX-FED-05 | Collision de vocabulaire interdite : le `evidence_status=VERIFIED` du coffre (`etat_preuve`, l.204 : NR vert au même blob) n'est PAS le NTP 6 « vérifiée » (observateur indépendant, trois rôles). Il alimente au plus `implementee` + test lié ; il est renommé ou qualifié à l'affichage (« NR vert au blob courant »). | NR : `evidence_status=VERIFIED` seul → `verified_ntp` ≤ 3. | Un test unitaire vert lu comme vérification indépendante |

## Cartes exportables (EX-CARD)

| Id | Exigence | Critère d'acceptation observable | Menace couverte |
|---|---|---|---|
| EX-CARD-01 | Génération automatique sans saisie manuelle : toute carte exportable au format Model Card / MLTRL d'un module Nokido DOIT être générée exclusivement à partir des registres et preuves existants (`carte_maturite`, `card_for`, `etat_preuve`), sans champ saisi à la main. | NR-CARD-01 (à écrire) : la suppression du fichier exporté suivie de sa régénération produit un contenu déterministe identique (hors horodatage), et chaque champ non dérivé d'une preuve existante porte la valeur `ABSENT` ou `UNKNOWN`. | Saisie manuelle non prouvée / dérive entre carte et registres |
| EX-CARD-02 | Traçabilité cryptographique et détection de péremption : la section `quantitative_analysis` / `Testing status` d'une carte exportée DOIT exposer `current_blob_sha`, `verified_blob_sha` et `evidence_status` (`VERIFIED`, `STALE`, `FAILED`, `UNKNOWN`), et interdire le statut `VERIFIED` en l'absence de `source_sha` valide. | NR-CARD-02 (à écrire) : après modification d'un module sans ré-exécution JUnit, la carte exportée bascule automatiquement de `VERIFIED` à `STALE` ; sans `source_sha` valide, `VERIFIED` est rétrogradé en `UNKNOWN`. | Preuve périmée ou sans commit source affichée comme vérifiée |
| EX-CARD-03 | Exposition des lacunes et limites : la section `considerations.limitations` d'une carte exportée DOIT agréger automatiquement les `trous` NTP (`NOT_IMPLEMENTED`, `NOT_REACHABLE`, `NOT_OBSERVED`, `BLOCKED`), l'état `necrotic` et `summary_perimee`. | NR-CARD-03 (à écrire) : tout module présentant un trou dans `carte_maturite` ou `health == "necrotic"` voit ce défaut listé dans `limitations` de la carte exportée. | Dissimulation des lacunes ou d'un module nécrotique dans la carte exportée |
| EX-CARD-04 | Déclaration des usages, compromis et risques : la carte exportée DOIT prévoir les champs `intended_use`, `unacceptable_use_cases`, `tradeoffs` et `ethical_considerations`, alimentés depuis le contrat (`preconditions`, `expected_effect`, `profiles`) et marqués `ABSENT` lorsqu'aucune donnée contractuelle n'existe. | NR-CARD-04 (à écrire) : le schéma de sortie valide la présence des 4 clés pour tout module exporté, sans valeur inventée par défaut. | Omission silencieuse des usages inacceptables, compromis ou risques éthiques |
| EX-CARD-05 | Séparation MLTRL / NTP et traçabilité des switchbacks : la carte exportée porte le niveau MLTRL et le niveau NTP SÉPARÉS, jamais l'un déduit de l'autre ; un retour en arrière MLTRL (*switchback*, cf. `CORRESPONDANCE_MLTRL_MODEL_CARD.md` §1.1) est un événement tracé, pas une baisse de preuve NTP. | NR-CARD-05 (à écrire) : une carte exportée expose deux champs distincts (`mltrl` et `verified_ntp`) ; un événement `switchback` sur MLTRL (ex. rétrogradation 7 → 4) est enregistré dans l'historique sans modifier `verified_ntp`. | Fusion des deux échelles (fausse équivalence) |

### 3 bis. Vocabulaire des lacunes (champ `trou.etat`)

`NOT_IMPLEMENTED` (non construite), `NOT_REACHABLE` (existe, inaccessible), `NOT_OBSERVED` (aucune exécution réelle
observée), `NOT_VERIFIED` (exécutée, résultat non vérifié), `STALE_EVIDENCE` (preuve d'un autre arbre / trop
ancienne), `BLOCKED` (dépendance ou autorisation manquante, = `BLOQUE_PAR_DEPENDANCE`), `DISABLED_BY_POLICY` (choix,
pas panne), `FAILED` (preuve négative mesurée), `ROLES_CONFONDUS` (NTP 6 sans trois rôles distincts), `UNKNOWN`
(impossible de conclure — y compris toute valeur hors de ce vocabulaire). Seul `True` prouve un niveau (liste blanche).

### 3 ter. Sortie attendue de l'évaluateur (forme d'une lacune)

Pas « il manque des tests d'intégration » mais : capacité, niveau atteint, niveau visé, obstacle (`trou.etat` +
preuve manquante nommée), **action probatoire** (quel banc, sur quel corpus/arbre, quel artefact, quel critère),
confiance. Exemple : « recherche documentaire DÉCLARÉE, endpoint répond ; aucune preuve que le chemin dense fonctionne
sur le corpus cible ; dernière mesure sur un autre arbre (`STALE_EVIDENCE`) ; pour franchir NTP 6 : exécuter tel banc
sur tel corpus, produire tel artefact, vérifier tel critère ».

`EFFECT_BLOCKED` / `PROTECTED` (`forge_effect_surface`) sont des notions de SÉCURITÉ : elles ne prouvent aucune
promesse fonctionnelle et ne comptent jamais pour le NTP.

## 4. Correspondance garantie → organe → code vivant (alpha `a42e49a32`)

| Besoin | Brique existante | Fichier | État pour ce contrat |
|---|---|---|---|
| Échelle de preuve par capacité | `_etat_preuve` (J2 partiel) | `tools/forge_capability_crosswalk.py:232` | à ÉTENDRE vers NTP 0–9 (EX-NTP-01/03) |
| Capacités → actions planifiables | `actions_prouvees` | `tools/forge_capability_crosswalk.py` | consommateur (GOAP) à préserver |
| Contrats par capacité | `forge_capability_contracts` | `tools/forge_capability_contracts.py` | source NTP 2 (TRANSPORT ≠ APPLICATIF ≠ CAPACITÉ) |
| Atteignabilité | `forge_reachability_ledger` | `tools/forge_reachability_ledger.py` | source NTP 3–5 ; angles morts dynamiques documentés |
| Anatomie | census | `sandbox/workspace/organ_map_full.json` | `owner_organ` |
| Surfaces UI | `forge_ui_manifest` | `tools/forge_ui_manifest.py` | `cap=None` ne prouve aucune capacité métier |
| Observation runtime | `observer` / `observer_tout` | `app/forge_runtime_observer.py:158`, `:194` | source NTP 5 (lecture seule, portée dite) |
| Résultat d'action | `verdict_etape` (REQUESTED/ACCEPTED/ACHIEVED) | `app/forge_harness_contract.py:88` | EX-NTP-06 : comparaison postcondition attendue/observée à AJOUTER |
| Trois rôles | `Preuve3Roles` | `tools/forge_effect_surface.py:163` | réutiliser pour EX-NTP-05 |
| Livrable vérifié | `verdict_livrable` | `app/forge_swarm_evidence.py:384` | source NTP 6 (preuves, pas des voix) |
| Preuve CI | `etat_arbre`, `verdict_recalcule`, `verifier_signature` | `tools/forge_ci_proof.py:379`, `:372`, `:509` | EX-NTP-07 ; signature : `hub signer_preuve_ci` + `verifier_signature` EXISTENT (l'analyse source disait « non signé » : à nuancer) — une signature présente ne prouve rien tant qu'elle n'est pas vérifiée |
| Promesses / trajectoire | `forge_roadmap_keeper` | `tools/forge_roadmap_keeper.py` | `promise_ref`, rendu fédéré (§6 C) |
| Droits des comptes | `forge_compte_capabilites` | `tools/forge_compte_capabilites.py` | droits d'EXÉCUTION seulement, pas un inventaire de capacités |
| EX-CARD-01 : Génération automatique sans saisie manuelle | `card_for`, `carte_maturite` | `tools/forge_module_cards.py:123`, `tools/forge_capability_crosswalk.py:492` | à ÉTENDRE pour exporter la carte depuis les registres sans saisie manuelle |
| EX-CARD-02 : Traçabilité cryptographique et péremption | `etat_preuve`, `note` | `tools/forge_coffre_obsidian.py:204`, `tools/forge_coffre_obsidian.py:86` | porte `current_blob_sha`, `verified_blob_sha`, `evidence_status` et garde-fou `source_sha` |
| EX-CARD-03 : Exposition des lacunes et limites | `carte_maturite`, `card_for` | `tools/forge_capability_crosswalk.py:492`, `tools/forge_module_cards.py:123` | agrège `trous`, `health == "necrotic"`, `summary_perimee` |
| EX-CARD-04 : Déclaration usages, compromis, risques | `card_for` | `tools/forge_module_cards.py:123` | à ÉTENDRE pour exposer `intended_use`, `unacceptable_use_cases`, `tradeoffs`, `ethical_considerations` |
| EX-CARD-05 : Séparation MLTRL / NTP et switchbacks | `carte_maturite`, `niveau_ntp` | `tools/forge_capability_crosswalk.py:492`, `tools/forge_capability_crosswalk.py:270` | à ÉTENDRE pour séparer `mltrl` et `verified_ntp` et tracer les *switchbacks* |

Correspondance résolue le 13/12 (job_5e0b91d2b93f) ; aucune brique introuvable.

## 5. Fiche d'une capacité (champs)

`capability_id`, `promise_ref`, `owner_organ`, `runtime_dependencies`, `evidence_dependencies`, `profiles`,
`preconditions`, `expected_effect`, `acceptance_criteria`, `evidence_refs`, `verified_ntp` (calculé),
`target_ntp` (déclaré), `trl` (si établissable, sinon `UNKNOWN`), `trous` (niveaux manquants nommés).

## 6. Trajectoire (sans nouveau moteur de certification)

- **A — Carte en lecture seule** : vue fédérée (crosswalk + contracts + reachability + census + roadmap) →
  `docs/maturite/CARTE_MATURITE_<date>.md` + JSON ; par promesse : capacités, organes, NTP vérifié/cible, TRL si
  établissable, **trous de preuve**. NR positif/négatif sur EX-NTP-01/02/03/04/08/09.
- **B — Trois capacités transversales vérifiées de bout en bout** : (1) mémoire/RAG (ingestion → recherche →
  références vérifiables), (2) collaboration multi-agents (assignée ≠ reçue ≠ livrée vérifiée),
  (3) modification gouvernée (intention → autorisation → édition → test → preuve CI sur le bon arbre → réconciliation).
- **C — Automatisation** : rapport fédéré via `forge_roadmap_keeper`, non bloquant ; porte CI seulement après mesure
  du bruit (EX-MAP-02).

Premier jalon de maturité visé : **TRL 5 / NTP 7** sur les trois capacités de B, reproductible par un tiers.

## 6 bis. Références externes (inspiration, aucune installation)

Analyse ChatGPT web n°3 du 13/12 : aucune solution de référence n'automatise intégralement le MLTRL. On emprunte des
PRINCIPES, pas un framework : **MLTRL** (Lavin et al. ; dépôt `ai-infrastructure-alliance/mltrl` = cartes à remplir,
pas de moteur) pour les critères ; **OSSTRL** (`adulau/osstrl` : signaux du dépôt → preuves → niveau 1–9, couverture et
confiance séparées) pour l'extraction automatique ; **Exadel Agentic Readiness Assessment** (14 domaines, commandes
sûres, constats rattachés à des preuves, backlog priorisé, abstention quand non vérifiable) pour l'inspection
exécutable ; Fraunhofer FOKUS MLOps Maturity et INL COGNITO comme grilles. Ces pages sont à ingérer en veille rapide
AVANT d'en reprendre un élément (lire la source, jamais le résumé).

## 7. Hors périmètre de cette version

- Aucune valeur TRL globale publiée (ni README ni communication) avant la carte A.
- `mltrl_gate.py` du texte source : adaptation, non normative, non branchée.
- Signature des preuves CI : chantier séparé (convergence CI/CD, décision 09/12).
