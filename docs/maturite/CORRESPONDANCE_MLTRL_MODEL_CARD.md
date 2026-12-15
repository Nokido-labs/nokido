# Correspondance MLTRL / Model Card avec le contrat NTP/TRL de Nokido

## Légende
- **ABSENT DU CONTRAT** : concept ou niveau non couvert par le contrat NTP/TRL (niveaux NTP `0..6`, états de lacune `NOT_IMPLEMENTED`, `NOT_REACHABLE`, `NOT_OBSERVED`, `NOT_VERIFIED`, `STALE_EVIDENCE`, `BLOCKED`, `UNKNOWN`, exigences `EX-*`).
- **ABSENT** : champ inexistant dans les cartes de modules Nokido (`forge_module_cards.py`, `forge_coffre_obsidian.py`, `forge_capability_crosswalk.py`).
- **PARTIEL** : champ partiellement couvert par les registres ou cartes Nokido (ex. code Python couvert, mais pas les hyperparamètres/datasets ML).
- **INCONNU** : information non extraite des sources disponibles.

---

## 1. Tableau de correspondance : MLTRL ↔ NTP/TRL

### 1.1 Niveaux MLTRL (0..9)

> **Source primaire (corrigé le 13/12)** : Lavin et al., « Technology readiness levels for machine learning systems »,
> *Nature Communications* 13, 6039 (20 octobre 2022) ; préprint arXiv 2101.03989 (11 janvier 2021). Les deux sont
> ingérés (`recherche_ml:www.nature.com/articles/s41467-022-33128-9`, 185 fragments ;
> `recherche_ml:arxiv.org/pdf/2101.03989`, 189 fragments). Intitulés relus dans le texte ingéré, forme
> « Level n—titre » : niveaux 0, 1, 2, 3, 7, 8, 9 (Nature) et 5 (arXiv : « Machine Learning 'Capability' ») ;
> niveaux 4 et 6 : intitulés de la version Nature transmis par le pair (vérification externe), non recaptés par sonde.
>
> **MLTRL n'est pas monotone** : l'article définit des retours en arrière (« switchbacks ») — découverte d'une
> lacune technique qui renvoie à un stade antérieur, revue de jalon qui rétrograde des composants, retours prévus
> par le processus (une modification du déployé revient au niveau 7 ou avant). NTP, lui, est une progression
> probatoire monotone : les deux échelles se mettent en regard, elles ne se fondent pas. La colonne NTP ci-dessous
> est une correspondance indicative (livrable AGY), pas une équivalence.

| MLTRL | Intitulé MLTRL exact (Lavin et al. 2022) | Risques (MLTRL) | Responsable (MLTRL) | Niveau NTP (contrat) | État de lacune (contrat) | Exigence EX-* (contrat) | Source (fragment) |
|---|---|---|---|---|---|---|---|
| Niveau 0 | First principles | INCONNU | Project owners | NTP 0 (`envisagee` : mention dans une intention / promesse / roadmap) | `UNKNOWN` | ABSENT DU CONTRAT | `tools/forge_capability_crosswalk.py:353-355` ; `[chunk:ece93da9172f6f47]` |
| Niveau 1 | Goal-oriented research | INCONNU | Project owners | NTP 1 (`declaree` : promesse explicite + organe) | `UNKNOWN` | ABSENT DU CONTRAT | `tools/forge_capability_crosswalk.py:357-364` |
| Niveau 2 | Proof of Principle (PoP) development | INCONNU | Project owners | NTP 2 (`specifiee` : contrat testable : preconditions + effet + critères) | `FAILED` (si dégradé) | `EX-NTP-08` (mention de test != contrat) | `tools/forge_capability_crosswalk.py:345,366-376` |
| Niveau 3 | System development | Dette technique ou de connaissance | Project owners / Reviewers | NTP 3 (`implementee` : handler présent et branché) | `NOT_IMPLEMENTED` | `EX-NTP-08` (fichier seul != niveau) | `tools/forge_capability_crosswalk.py:345,378-392` ; `[chunk:a6288bd8c3f0c8bd]` ; `[chunk:bfb0901bf7846a85]` |
| Niveau 4 | Proof of Concept (PoC) development | INCONNU | Project owners / Reviewers | NTP 4 (`atteignable` : invocable par un chemin réel et autorisé) | `NOT_REACHABLE` / `BLOCKED` / `DISABLED_BY_POLICY` | ABSENT DU CONTRAT | `tools/forge_capability_crosswalk.py:394-419` |
| Niveau 5 | Machine learning “capability” | Usages inacceptables | Project owners / Reviewers | NTP 5 (`observee` : exécution réelle capturée, attribuée, tracée) | `NOT_OBSERVED` / `STALE_EVIDENCE` | ABSENT DU CONTRAT | `tools/forge_capability_crosswalk.py:421-433` ; `[chunk:a6288bd8c3f0c8bd]` |
| Niveau 6 | Application development | Usages inacceptables | Project owners / Reviewers | NTP 6 (niveau cible supérieur du contrat) | `NOT_VERIFIED` | ABSENT DU CONTRAT | Consigne (`NTP 0..6`) ; `[chunk:a6288bd8c3f0c8bd]` |
| Niveau 7 | Integrations | Usages inacceptables | Project owners / Reviewers | ABSENT DU CONTRAT (NTP s'arrête à 6) | `NOT_VERIFIED` | ABSENT DU CONTRAT | `[chunk:a6288bd8c3f0c8bd]` |
| Niveau 8 | Mission-ready | Usages inacceptables | Project owners / Reviewers | ABSENT DU CONTRAT (NTP s'arrête à 6) | `NOT_VERIFIED` | ABSENT DU CONTRAT | `[chunk:a6288bd8c3f0c8bd]` |
| Niveau 9 | Deployment | INCONNU | Project owners / Reviewers | ABSENT DU CONTRAT (NTP s'arrête à 6) | `NOT_VERIFIED` | ABSENT DU CONTRAT | `[chunk:9fe041ef8331ed3c]` |

### 1.2 Champs de la carte MLTRL

| Champ MLTRL | Description (MLTRL) | Équivalent NTP / Contrat Nokido | État de lacune / Exigence | Source (fragment) |
|---|---|---|---|---|
| `Project owners and reviewers` | Propriétaires et relecteurs du projet | `owner_organ` dans `carte_maturite` | ABSENT DU CONTRAT | `tools/forge_capability_crosswalk.py:495-497` ; `[chunk:ece93da9172f6f47]` |
| `Development status` | Statut d'avancement par niveau | `verified_ntp`, `target_ntp`, `trl` | `EX-MAP-01` | `tools/forge_capability_crosswalk.py:517-519` ; `[chunk:ece93da9172f6f47]` |
| `Datasets` (complément Datasheets) | Données utilisées et provenance | ABSENT DU CONTRAT | ABSENT DU CONTRAT | `[chunk:6aaea04524792ed3]` ; `[chunk:ece93da9172f6f47]` |
| `Code and deployment characteristics` | Caractéristiques code et déploiement | `runtime_dependencies`, `profiles` | ABSENT DU CONTRAT | `tools/forge_capability_crosswalk.py:508-510` ; `[chunk:ece93da9172f6f47]` |
| `Semantic versioning` (code, models, data) | Versionnement sémantique tripartite | `source_sha`, `current_blob_sha` (code uniquement) | ABSENT DU CONTRAT (models/data absents) | `tools/forge_coffre_obsidian.py:94-100` ; `[chunk:ece93da9172f6f47]` |
| `Intended use` | Usages prévus et inacceptables | `preconditions`, `expected_effect` (partiel) | ABSENT DU CONTRAT (usages inacceptables absents) | `tools/forge_capability_crosswalk.py:511-512` ; `[chunk:a6288bd8c3f0c8bd]` |
| `Testing status` | État des tests algorithmiques et d'implémentation | `evidence_refs`, `etat_preuve` (JUnit) | `EX-NTP-08` | `tools/forge_capability_crosswalk.py:345,514` ; `tools/forge_coffre_obsidian.py:204-238` ; `[chunk:a6288bd8c3f0c8bd]` |
| `MLTRL stage debrief` | Résumé Q/R d'avancement à la revue | ABSENT DU CONTRAT | ABSENT DU CONTRAT | `[chunk:bfb0901bf7846a85]` |
| `Technical or knowledge debt` | Dette technique ou de connaissance | `trous` (lacunes techniques uniquement) | ABSENT DU CONTRAT | `tools/forge_capability_crosswalk.py:520` ; `[chunk:bfb0901bf7846a85]` |

---

## 2. Tableau de correspondance : Model Card (TensorFlow / Mitchell et al.) ↔ Cartes Nokido

| Section Model Card | Champ / Sous-section | Champ déjà porté par une carte Nokido (`fichier:fonction`) | État |
|---|---|---|---|
| `model_details` | Nom, version, description, auteur/organisation | `module`, `organ`, `sha`, `doc`, `summary` (`tools/forge_module_cards.py:card_for`) ; `id_`, `source_sha` (`tools/forge_coffre_obsidian.py:note`) ; `owner_organ` (`tools/forge_capability_crosswalk.py:carte_maturite`) | PARTIEL (pas de champ `license` ni `citation` dans les cartes) |
| `model_parameters` | Architecture, paramètres d'entraînement, données | `api`, `classes`, `imports`, `calls_top`, `effects`, `loc` (`tools/forge_module_cards.py:card_for`) ; `runtime_dependencies`, `profiles` (`tools/forge_capability_crosswalk.py:carte_maturite`) | PARTIEL (couvre le code Python, pas les hyperparamètres/datasets ML) |
| `quantitative_analysis` | Résultats d'évaluation, métriques, jeux de test | `etat_preuve` : statut `VERIFIED`/`STALE`/`FAILED`, `verified_by` (cas JUnit) (`tools/forge_coffre_obsidian.py:etat_preuve`) ; `calls_au_gel`, `verified_ntp` (`tools/forge_capability_crosswalk.py:preuves_depuis_registres`, `carte_maturite`) | PARTIEL (binaire/JUnit, pas de métriques quantitatives de performance ML) |
| `considerations` | `users` (utilisateurs cibles) | `profiles` (`tools/forge_capability_crosswalk.py:carte_maturite:510`) | PARTIEL |
| `considerations` | `use_cases` (cas d'usage prévus) | `expected_effect`, `preconditions` (`tools/forge_capability_crosswalk.py:carte_maturite:511-512`) | PARTIEL |
| `considerations` | `limitations` (limites connues) | `trous`, `health` (`necrotic`), `summary_perimee` (`tools/forge_module_cards.py:card_for:142,188`) | PARTIEL |
| `considerations` | `tradeoffs` (compromis techniques) | ABSENT | ABSENT |
| `considerations` | `ethical_considerations` (biais, risques éthiques) | ABSENT | ABSENT |

---

## 3. Écarts identifiés

### 3.1 Ce que MLTRL / Model Card exigent et que Nokido ne mesure pas
1. **Usages inacceptables et considérations éthiques (`ethical_considerations`, `unacceptable use-cases`)** : absents de `carte_maturite` (`tools/forge_capability_crosswalk.py:438-551`) et de `card_for` (`tools/forge_module_cards.py:123-195`).
2. **Compromis techniques (`tradeoffs`)** : aucun champ dédié dans les cartes de modules ni dans le crosswalk.
3. **Versionnement sémantique des données et modèles (`datasets`, `semantic versioning` data/model)** : Nokido suit le `sha` du code (`tools/forge_coffre_obsidian.py:94-100`), pas celui des jeux de données ni des poids de modèles.
4. **Revues de passage de jalon (`MLTRL stage debrief`)** : pas de compte-rendu structuré Q/R par jalon.

### 3.2 Ce que Nokido mesure et que MLTRL / Model Card n'ont pas
1. **Preuve par observation réelle (`observee`, `calls_au_gel > 0`)** : `preuves_depuis_registres` (`tools/forge_capability_crosswalk.py:421-433`) exige une exécution réelle capturée, attribuée et tracée, pas seulement une déclaration d'auteur.
2. **Détection de preuve périmée (`STALE_EVIDENCE` / `STALE`) et nécrotique (`necrotic`)** : `etat_preuve` (`tools/forge_coffre_obsidian.py:204-238`) invalide `VERIFIED` si le `blob_sha` courant diffère du `verified_blob_sha` du JUnit ; `card_for` (`tools/forge_module_cards.py:136-145`) préserve la dernière carte saine avec un drapeau `necrotic` en cas d'erreur de syntaxe.
3. **Détection des promesses orphelines et capacités sans promesse** : `carte_maturite` (`tools/forge_capability_crosswalk.py:523-544`) isole `sans_promesse` et `promesses_orphelines`.
4. **Contradiction explicite de preuve** : `note` (`tools/forge_coffre_obsidian.py:91-92`) rétrograde `VERIFIED` en `UNKNOWN` si `source_sha` est absent.

---

## 4. Proposition d'exigences `EX-CARD-*` (sans code)

- **EX-CARD-01 (Génération automatique sans saisie manuelle)** : Toute carte exportable au format Model Card / MLTRL d'un module Nokido DOIT être générée exclusivement à partir des registres et preuves existants (`carte_maturite`, `card_for`, `etat_preuve`), sans champ saisi à la main.
  - *Critère d'acceptation* : La suppression du fichier exporté suivie de sa régénération produit un contenu déterministe identique (hors horodatage), et chaque champ non dérivé d'une preuve existante porte la valeur `ABSENT` ou `UNKNOWN`.
  - *Organe porteur* : `tools/forge_module_cards.py` (en s'appuyant sur `tools/forge_capability_crosswalk.py`).

- **EX-CARD-02 (Traçabilité cryptographique et détection de péremption)** : La section `quantitative_analysis` / `Testing status` d'une carte exportée DOIT exposer `current_blob_sha`, `verified_blob_sha` et `evidence_status` (`VERIFIED`, `STALE`, `FAILED`, `UNKNOWN`), et interdire le statut `VERIFIED` en l'absence de `source_sha` valide.
  - *Critère d'acceptation* : Un test vérifie qu'après modification d'un module sans ré-exécution JUnit, la carte exportée bascule automatiquement de `VERIFIED` à `STALE`.
  - *Organe porteur* : `tools/forge_coffre_obsidian.py`.

- **EX-CARD-03 (Exposition des lacunes et limites)** : La section `considerations.limitations` d'une carte exportée DOIT agréger automatiquement les `trous` NTP (`NOT_IMPLEMENTED`, `NOT_REACHABLE`, `NOT_OBSERVED`, `BLOCKED`), l'état `necrotic` et `summary_perimee`.
  - *Critère d'acceptation* : Tout module présentant un trou dans `carte_maturite` ou `health == "necrotic"` voit ce défaut listé dans `limitations` de la carte exportée.
  - *Organe porteur* : `tools/forge_capability_crosswalk.py`.

- **EX-CARD-04 (Déclaration des usages, compromis et risques)** : La carte exportée DOIT prévoir les champs `intended_use`, `unacceptable_use_cases`, `tradeoffs` et `ethical_considerations`, alimentés depuis le contrat (`preconditions`, `expected_effect`, `profiles`) et marqués `ABSENT` lorsqu'aucune donnée contractuelle n'existe.
  - *Critère d'acceptation* : Le schéma de sortie valide la présence des 4 clés pour tout module exporté, sans valeur inventée par défaut.
  - *Organe porteur* : `tools/forge_module_cards.py`.

---

## 5. Références
- `tools/forge_capability_crosswalk.py` : `preuves_depuis_registres` (L336-435), `carte_maturite` (L438-551).
- `tools/forge_module_cards.py` : `card_for` (L123-195), `card_text` (L224-239).
- `tools/forge_coffre_obsidian.py` : `note` (L86-109), `etat_preuve` (L204-238).
- Sources externes (RAG) : `[chunk:ece93da9172f6f47]`, `[chunk:a6288bd8c3f0c8bd]`, `[chunk:bfb0901bf7846a85]`, `[chunk:9fe041ef8331ed3c]`, `[chunk:6aaea04524792ed3]`.
