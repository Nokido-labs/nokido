# Migration `rag_fts` -> contenu externe (GO owner 17/11)

## Pourquoi (mesures du 17/11, copie E: `embeddings_mesure_20261117_175239.db`)
- `rag_fts` (FTS5 autonome) = **14,79 Go** : `rag_fts_content` 11,00 (2e copie integrale du texte) + data 3,66 + docsize 0,13.
- Prototype `rag_fts_ext` (contenu externe sur vue des fragments ACTIFS, texte seul indexe) = **4,81 Go** -> **gain 9,98 Go** ;
  reconstruction 2 883 s pour 9 133 406 fragments.
- Qualite, juge a l'aveugle LOCAL (ollama, 16 requetes, `C:/tmp/proto_rag_fts_ext.json`) : moyenne 1,594 vs 1,619,
  nDCG@10 0,921 vs 0,928 (-1,5 % / -0,7 %, dans le bruit d'un juge 7B) ; les ecarts viennent du CORPUS (rag_fts actuel =
  8 975 514 lignes, pas exactement les 9 133 406 actifs).
- Effet de bord voulu : plus d'index autonome -> plus de fantomes, plus de purge nocturne (`purge_rag_fts_fantomes`).

## Schema cible
```sql
CREATE VIEW v_rag_fts AS SELECT rowid AS rid, id AS chunk_id, text, source, domain
  FROM rag_chunks WHERE coalesce(active, 1) = 1;
CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text, source UNINDEXED, domain UNINDEXED,
  content='v_rag_fts', content_rowid='rid');
```
Meme NOM et memes COLONNES que l'actuel : **les ~41 lecteurs ne changent pas** (`MATCH`, `bm25(rag_fts)`,
`JOIN ... f.chunk_id`, `f.text` restent valides).

Maintenance par triggers sur `rag_chunks`, calques sur `rag_chunks_fts_bi/_ai/_ad/_au` deja en base, plus `active` :
- `rag_fts_bi` BEFORE INSERT : 'delete' de l'ancienne ligne de meme `id` si elle etait active (INSERT OR REPLACE) ;
- `rag_fts_ai` AFTER INSERT WHEN coalesce(new.active,1)=1 : `INSERT INTO rag_fts(rowid, chunk_id, text, source, domain)` ;
- `rag_fts_ad` AFTER DELETE WHEN coalesce(old.active,1)=1 : commande 'delete' avec les anciennes valeurs ;
- `rag_fts_au` AFTER UPDATE OF id, text, source, domain, active : 'delete' si ancien actif, insertion si nouveau actif.

## Ecrivains a modifier (recensement `C:/tmp/recensement_rag_fts.json`, production hors tests)
| Categorie | Fichiers | Geste |
|---|---|---|
| `INSERT INTO rag_fts` | 33 | RETIRER (le trigger `_ai` indexe) |
| `DELETE FROM rag_fts` | 8 | RETIRER (`_ad` / `_au`) ; `forge_db_path.purger_fts` devient sans objet |
| `UPDATE rag_fts` | 1 | RETIRER |
| commandes FTS ('rebuild', ...) | 8 | 'rebuild' reste valide (relit la vue) ; verifier chaque cas |
| DDL `CREATE VIRTUAL TABLE rag_fts` | 2 (`forge_graph_rag`, `seed/schema_base.sql`) | aligner sur le schema cible |
Sans ce retrait, chaque INSERT manuel cree une entree dont le rowid ne correspond a rien = index FAUX.

## Ordre d'execution
1. Cliquet NR : interdire `INSERT/DELETE/UPDATE rag_fts` en production (liste des fichiers en attente, qui ne peut que
   decroitre) ; NR des triggers sur base factice (insert, delete, desactivation, reactivation, INSERT OR REPLACE).
2. Retrait des ecritures manuelles par lots, delegue (code public, aucun acces base), chaque lot verifie par NR + cliquet.
3. Bascule V: a un **STOP seul** (hub arrete) : copie de secours `rag_fts_content` sur E: (11 Go), DROP rag_fts,
   CREATE vue + table + triggers, 'rebuild' (~48 min mesurees), controles (lignes = actifs, requetes temoins), VACUUM
   pour rendre les ~10 Go, START.
4. Retour arriere : la copie E: + l'ancien DDL restaurent l'index autonome ; les ecrivains retires restent sans effet
   nefaste (les triggers ne sont alors plus la, l'index ne serait plus alimente -> retour arriere = remettre aussi le code,
   d'ou un commit de migration UNIQUE et revertible).
5. Apres : retirer `purge_rag_fts_fantomes` et la reconstruction `rebuild_fts_index` (sans objet).
