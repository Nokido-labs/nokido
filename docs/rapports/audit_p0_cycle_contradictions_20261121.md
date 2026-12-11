# Audit P0 — cycle des contradictions (lecture seule)

Date : 2026-11-21. Taille M. Aucune écriture en base. Aucun appel à `RAGEngine`. Base lue en mode `ro` : `%NOKIDO_DATA%\embeddings.db`.

## 0. Pré-requis vérifiés

- `LAFORGE_EPISTEMIC_FERMER` : non défini (`None`) — fermeture désactivée, comme requis.
- Accès lecture seule à `chunk_claims` et `claim_reevaluations` (plus `rag_chunks` par clé primaire, borné).
- Aucune lecture massive de `%NOKIDO_DATA%\embeddings.db` ni de `rag_chunks` : jointures par `IN (...)` sur 16 claims / 12 chunks.

Provenance env : commande shell `python -c "..."` (nokido `run` action=shell), sortie `FERMER= None`.

## 1. Échantillonnage

- `claim_reevaluations` : 91 lignes au total (agrégation `GROUP BY reevaluation_type` : `contradicts` 17, `supersedes` 68, `supports` 6).
- `chunk_claims` : 956 lignes.
- Échantillon audité : **les 17 lignes** `reevaluation_type = 'contradicts'` (≤ 200), soit 16 claims distincts et 12 chunks distincts.

`EXPLAIN QUERY PLAN` (commande shell, base `%NOKIDO_DATA%\embeddings.db`, mode ro) :

```
SCAN claim_reevaluations
USE TEMP B-TREE FOR ORDER BY
```

L'index nommé dans le plan (`idx_claim_reev_contr`) **n'existe pas** ; le filtre par `reevaluation_type` se fait par SCAN. Indexes réels sur `claim_reevaluations` : `sqlite_autoindex_claim_reevaluations_1`, `idx_reeval_older(older_claim_id, reevaluation_type)`, `idx_reeval_newer(newer_claim_id)`.

Sur `chunk_claims`, l'index nommé `idx_chunk_claims_contradiction` **n'existe pas** et la colonne `contradiction` n'existe pas non plus (colonnes : id, chunk_id, text, predicates, confidence_authored, is_technical, abstract_embedding, extracted_by, extracted_at). Les contradictions opérationnelles sont donc lues via `claim_reevaluations.reevaluation_type = 'contradicts'`. `EXPLAIN QUERY PLAN SELECT id FROM chunk_claims WHERE id IN (...)` : `SEARCH chunk_claims USING COVERING INDEX sqlite_autoindex_chunk_claims_1 (id=?)`.

## 2. Mesure par étape

### Étape 1 — Contradiction détectée : 17/17

Chaque ligne de `claim_reevaluations` (`reevaluation_type='contradicts'`) constitue une détection. Détecteur : `ollama_qwen2.5-coder:1.5b`. Dates : 2026-11-11 (15 lignes) et 2026-11-17 (2 lignes). `confidence = 1.0` pour les 17.

Provenance : requête `SELECT older_claim_id, newer_claim_id, reevaluation_type, confidence, rationale, detected_by, detected_at FROM claim_reevaluations WHERE reevaluation_type='contradicts'`, sortie shell (nokido `run`).

### Étape 2 — Sources et provenances comparées

Méthode : extraction de `source_id` (chunk.source), `timestamp` (chunk.ingested_at / claim.extracted_at) et `predicates` (claim.predicates), comparaison par ensembles (intersection en O(n)).

- **17/17** : intersection de prédicats non vide (prédicats partagés).
- **15/17** : même URL source ET même `ingested_at` pour le chunk ancien et le chunk nouveau.
- **2/17** : sources différentes (WSL GitHub vs MicrosoftDocs) et `ingested_at` différents (2026-11-10 vs 2026-11-16).
- **17/17** : le texte de claim est **identique** entre ancien et nouveau (`"No projects"`, `"No one assigned"`, `"No milestone"`, `"You can't perform that action at this time"`). Le juge a donc étiqueté « contradiction » des énoncés identiques : faux positifs, pas une opposition sémantique.

### Étape 3 — Arbitrage effectué ou conflit maintenu

Critère de fermeture testé sur le chunk ancien : `active = 0` OU `meta.valid_to` renseigné OU `superseded_by = chunk nouveau` OU `retraction_status` renseigné.

- **0/17** fermées.
- **17/17** conflits maintenus (`active = 1`, `valid_to = NULL`, `superseded_by = NULL`, `retraction_status = NULL`, `epistemic_weight = 0.5` des deux côtés).
- Aucun `superseder` invoqué pour ces 17 lignes (cohérent avec `LAFORGE_EPISTEMIC_FERMER` non défini).

### Étape 4 — Résultat et incertitude conservés en mémoire

- **17/17** lignes persistent dans `claim_reevaluations` avec `rationale` non nul.
- `confidence = 1.0` pour les 17 → aucune valeur < 1 : l'incertitude n'est pas quantifiée ni conservée sous forme de plage ; le juge ne produit qu'une certitude maximale.
- Mémoire au-delà de `claim_reevaluations` (tableau noir, etc.) non mesurée dans cet audit — hors périmètre déclaré.

### Étape 5 — Restitution lors d'une question ultérieure

Test sur 9 chunks couvrant 3 groupes, via `forge_epistemic_retrieve.cluster_aware_retrieve(chunks=..., db_path='%NOKIDO_DATA%\embeddings.db')` et `qualifier_resultats(...)` :

- `conflict_unresolved = 3` (un par groupe de chunks anciens), avec refuters listés.
- `qualifier_resultats` : 3 clés de conflit, `illisible = None`, `retenus = 9`, `ecartes = 0`.
- Restitution fonctionne : les contradictions réapparaissent comme conflits. Mais comme ce sont des faux positifs sur des énoncés identiques, elles propagent du bruit (3 groupes de conflit pour des affirmations identiques).

Provenance : script `tools/audit_step5_tmp.py` (lecture seule), sortie shell (nokido `run`).

## 3. Cas non mesurables

- Index `idx_chunk_claims_contradiction` et `idx_claim_reev_contr` absents du schéma réel → le prédicat sélectif `contradiction = 1` du plan n'est pas exécutable tel quel.
- Aucune colonne `contradiction` dans `chunk_claims` → opérationnalisation par `claim_reevaluations.reevaluation_type = 'contradicts'`.
- Incertitude : toutes les confidences à 1.0, pas de distribution mesurable.
- Étape 4 au-delà de `claim_reevaluations` non mesurée.

## 4. Taux par étape

- Étape 1 (détection) : 17/17.
- Étape 2 (provenance comparable) : 17/17 prédicats partagés ; indépendance faible : 15/17 même source + même timestamp.
- Étape 3 (arbitrage) : 0/17 arbitrés ; 17/17 conflits maintenus.
- Étape 4 (mémoire) : 17/17 persistés ; 0/17 avec confiance < 1.
- Étape 5 (restitution) : 3/3 groupes de conflit restitués (test sur 3 groupes) ; `illisible = 0`.

## 5. Conclusion (aucun score global)

Le cycle détecte et enregistre des contradictions, mais ne les arbitre pas (fermeture désactivée) et elles sont en majorité des faux positifs sur des énoncés identiques. La restitution fonctionne mais propage ce bruit. La couverture d'index est insuffisante pour le prédicat prévu.

{"intent":"OK_DONE","pointer_ref":"docs/rapports/audit_p0_cycle_contradictions_20261121.md"}