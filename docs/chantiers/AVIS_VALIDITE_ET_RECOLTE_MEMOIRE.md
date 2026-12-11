# Avis d'architecture : Validité et récolte de la mémoire

## 1. Dette et suspension (Lu : blackboard active_bugs/supersession_sans_emetteur)
- **Pourquoi suspendu (commit 8abee7a74)** : Le commit 99d5d7e1b a réparé l'erreur d'exécution `TypeError op(conn)`. Lors du rejeu des 42 paires (job_b4faefd3c850, annulé par job_0e679b758f7d), le juge local codé en dur (`ollama_qwen2.5-coder:1.5b`) a rendu 100 % de verdicts "supersedes" (28/28, confiance 0,9–1,0, raison stéréotypée). 10 fermetures sur 22 portaient sur des textes différents, et des paires étaient fermées dans les deux sens (A et B fermées mutuellement).
- **Conséquence** : Fermeture suspendue par défaut (`LAFORGE_EPISTEMIC_FERMER=1` requis), conditionnée à un juge qualifié et une première passe réelle relue.

## 2. Briques existantes identifiées (Lu)
- **Émetteur existant** : `tools/forge_epistemic_extract_claims.py` (commit 738651e6f) réévalue déjà les assertions (Jaccard >= 0,34), enregistre dans `claim_reevaluations` et appelle `superseder`. Aucun émetteur neuf à coder (principe anti-dup).
- **Gestion des versions RAG** : `app/forge_rag_truth.py` fournit `retirer_versions_anterieures` (utilisé par `tools/forge_memory_ingest._superseder_les_anciens`, retrait FTS5 et mise à jour `active=0` via l'index `idx_rag_source`) et `promote_chunk` (progression DRAFT → VERIFIED → GOLD via `TripleCheckResult`).
- **Audit de véracité hors base** : `tools/forge_memory_staleness.py` confronte les mémoires au réel en 3 s sur ~600 fiches (chemins de fichiers, ports à 3 états, recouvrement lexical marquant `RECOUVERTE` ou `A_VERIFIER`).

## 3. Détection sans balayage RAG (Lu et doctrine)
- `rag_chunks` (650k lignes) n'a pas d'index sur `superseded_by`. Une clause `WHERE superseded_by IS NOT NULL` déclenche un balayage complet (proscrit).
- **Mécanismes ciblés conformes** :
  1. *Par source* : `WHERE source = ?` exploite `idx_rag_source` (modèle de `retirer_versions_anterieures`).
  2. *Hors RAG* : analyse directe des fichiers markdown de mémoire par `forge_memory_staleness` (zéro requête SQL).
  3. *Par journal dédié* : requêtes sur la table ciblée `claim_reevaluations` ou les tables de faits du tableau noir.

## 4. Ce qu'il reste à faire et plus petit premier pas
- **Reste à faire** :
  - Remplacer le juge 1.5b en dur par un modèle qualifié routable (120b ou cloud via le hub).
  - *Supposé* : Brancher le critère `RECOUVERTE` de `forge_memory_staleness` en amont pour pré-filtrer les candidats et économiser les appels du juge.
  - *Supposé* : Un juge qualifié éliminera les fermetures réciproques (A ferme B et B ferme A).
- **Plus petit premier pas** :
  - *Lu/Constaté* : Les 42 paires historiques sont enregistrées et rejouables.
  - *Action* : Rejouer hors ligne ces 42 paires avec un juge qualifié (sans activer `LAFORGE_EPISTEMIC_FERMER=1`), comparer la distribution des verdicts aux 100 % du 1.5b, et valider manuellement l'échantillon de fermetures.
