# Revue de securite — requetes SQL dynamiques

Branche : `audit/sql-fstring`

## Portee et limites

Revue statique ciblee des constructions SQL dynamiques dans `app/` et
`tools/`. Aucune requete ni base de donnees n'a ete executee et aucun code
applicatif n'a ete modifie.

La recherche a releve 424 appels candidats dans 164 fichiers Python. Tous
n'ont pas ete qualifies comme sinks SQL ni examines jusqu'a leurs appelants.
Ce document resume les sites examines et ne constitue pas un inventaire
exhaustif. Les sites non listes n'ont pas recu de verdict de surete.

## Constats

| # | Severite | Fichier: lignes | Constat et origine | Verdict / confiance | Remediation proposee |
|---|---|---|---|---|---|
| 1 | HIGH | `app/mcp_bridge.py:455,459-462` | `args["question"]`, entree externe du tool MCP `query_rag`, est interpolee dans des motifs `LIKE`; seul `k` est lie. | **INJECTABLE** — 9/10 | Lier chaque motif et `k` avec `?`. Echapper `%` et `_` si la recherche doit les traiter litteralement. |
| 2 | MEDIUM | `app/forge_renal_clearance.py:22-29,49-54` | `rule.table`, `rule.age_column` et `rule.protect_where` sont interpoles; l'origine des appelants n'est pas etablie. `cutoff` est lie. | **INCONNU** — 4/10 | Allowlist stricte pour table/colonne; remplacer `protect_where` par des predicats internes fixes et lier leurs valeurs. Tracer les appelants. |
| 3 | MEDIUM | `app/forge_mcp_registry.py:4955,4971,4973,4977` | `_tbl` peut venir de `args["table"]` ou du schema SQLite; l'argument est compare aux noms du schema, pas a une allowlist statique. | **INCONNU** — 5/10 | Allowlist d'identifiants de confiance et quoting correct; verifier qui peut modifier le schema. |
| 4 | MEDIUM | `app/forge_events.py:289-292` | Des identifiants lus depuis la base sont concaténés dans une clause `IN`; validation et controle de la source non etablis. | **INCONNU** — 4/10 | Generer des marqueurs `?` et lier chaque identifiant; verifier type et provenance. |
| 5 | MEDIUM | `app/forge_encrypt.py:403,425,435` | `table` et `col` viennent du dictionnaire passe a `rotate_encryption_key`; valeurs chiffrees et `rowid` sont liees. Les appelants n'ont pas ete retrouves dans le perimetre. | **INCONNU** — 4/10 | Allowlist des couples table/colonne et tracer les appelants. |
| 6 | LOW | `app/forge_proprioception.py:284-296` | Identifiants provenant du schema SQLite; controle externe du schema inconnu. | **INCONNU** — 4/10 | Allowlist des identifiants attendus et quoting sur schema de confiance. |
| 7 | LOW | `app/forge_health_diagnostic.py:398-413` | Identifiants provenant du schema SQLite; controle externe du schema inconnu. | **INCONNU** — 4/10 | Allowlist des identifiants attendus et quoting sur schema de confiance. |
| 8 | LOW | `tools/forge_db_compact.py:49-61` | Identifiants provenant du schema SQLite; controle externe du schema inconnu. | **INCONNU** — 4/10 | Allowlist des identifiants attendus et quoting sur schema de confiance. |
| 9 | LOW | `tools/forge_db_recover.py:19-44` | Identifiants provenant d'une base source ou de son schema. | **INCONNU** — 4/10 | Allowlist des identifiants attendus, quoting sur identifiants valides et binding des valeurs. |
| 10 | LOW | `tools/forge_db_bootstrap.py:69,72-83,108-116,183` | Table derivee du nom du fichier JSONL; colonnes issues de cles JSON puis filtrees par `PRAGMA table_info`; valeurs liees. | **INCONNU** — 4/10 | Allowlist des tables restaurables, quoting des identifiants valides et binding des valeurs; verifier le controle des seeds et du schema. |

Les notes de confiance sont des estimations statiques de la preuve disponible,
pas des probabilites de compromission. Les constats `INCONNU` signalent une
origine ou une controllabilite qui reste a verifier; ils ne prouvent pas une
exploitation.

## Formes examinees sans injection identifiee

Les formes suivantes ont ete classees `NON_INJECTABLE` uniquement aux lignes
examinees, car les valeurs sont liees separement et/ou les fragments SQL sont
fixes ou des marqueurs :

| Fichier: lignes | Observation |
|---|---|
| `app/forge_rag_engine.py:1154,2458` | Marqueurs generes; valeurs transmises separement. |
| `app/forge_graph_rag.py:334-347` | Fragments fixes; valeurs liees separement. |
| `app/forge_memory_archival.py:512-535` | Fragments fixes; valeurs liees separement. |
| `tools/forge_task_executor.py:420-496` | Fragments fixes; valeurs liees separement. |
| `tools/forge_backup_hotswap.py:456-457,523-529` | Identifiants explicitement echappes dans les constructions examinees. |

Cette liste est representative, pas exhaustive.

## Suite recommandee

1. Corriger le binding des motifs `LIKE` dans `app/mcp_bridge.py`.
2. Remonter les appelants des constructions `INCONNU` et etablir la provenance
   des identifiants et fragments de predicat.
3. Qualifier les 424 appels candidats restants, exclure les methodes qui ne
   sont pas des sinks SQL, puis attribuer un verdict et une remediation a
   chaque requete qualifiante.
