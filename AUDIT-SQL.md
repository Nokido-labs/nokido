# Audit des requêtes SQL dynamiques — préliminaire

**État : incomplet — ne pas considérer comme un recensement exhaustif.**
Périmètre demandé : `app/` et `tools/`, requêtes construites par f-string,
`.format()` ou concaténation et passées à `execute()`, `executemany()` ou
`executescript()`. Revue statique seulement : aucune requête ni base de données
n'a été exécutée; aucun code n'a été corrigé.

La revue a repéré **424 appels candidats dans 164 fichiers Python**. Ce nombre
inclut des méthodes `execute()` génériques et n'est donc pas le nombre confirmé
de requêtes SQL correspondantes. Leur adjudication et le suivi de toutes les
origines n'ont pas été achevés. Les lignes ci-dessous sont les sites examinés
et non l'inventaire complet; les appels non répertoriés n'ont pas reçu de
verdict `NON_INJECTABLE`.

## Sites à risque, classés par gravité

| Gravité | Fichier:ligne | Sink et origine de la partie variable | Verdict | Correctif proposé |
|---|---|---|---|---|
| HIGH | `app/mcp_bridge.py:455,459-462` | `db.execute()`. `w` vient de `args["question"]`, entrée externe du tool MCP `query_rag`, et est interpolé dans des littéraux `LIKE`. Seul `k` est lié comme paramètre. | **INJECTABLE** — l'entrée peut altérer la requête et élargir les résultats lus. | Construire `text LIKE ?` et lier chaque motif ainsi que `k`. Échapper `%` et `_` si la recherche doit les traiter littéralement. |
| MEDIUM | `app/forge_renal_clearance.py:22-29,49-54` | `conn.execute()`. `rule.table`, `rule.age_column` et `rule.protect_where` sont des champs fournis au helper; origine et appelants non établis. `cutoff` est lié. | **INCONNU** — des champs peuvent modifier la syntaxe SQL si une source externe les contrôle. | Allowlist stricte pour table/colonne; remplacer `protect_where` par des prédicats internes prédéfinis et lier leurs valeurs. Tracer les appelants. |
| MEDIUM | `app/forge_mcp_registry.py:4955,4971,4973,4977` | `conn.execute()`. `_tbl` peut venir de `args["table"]` (entrée externe) ou du schéma SQLite; l'argument externe est comparé aux noms de tables du schéma, pas à une allowlist statique. | **INCONNU** — une modification du schéma contrôlée par un attaquant n'a pas été établie. | Allowlist d'identifiants de confiance, puis quoting correct des identifiants. Tracer qui peut modifier le schéma des bases concernées. |
| MEDIUM | `app/forge_events.py:289-292` | `execute()`. Des identifiants lus depuis la base sont concaténés dans une clause `IN`; validation de type/contrôle de la source non établie. | **INCONNU** — l'origine en base n'établit pas à elle seule une entrée fiable. | Utiliser une liste de marqueurs `?` et lier chaque identifiant; vérifier les types et la provenance. |
| MEDIUM | `app/forge_encrypt.py:403,425,435` | `conn.execute()`. `table` et `col` viennent du dictionnaire `tables` passé à `rotate_encryption_key`; valeurs chiffrées et `rowid` sont liées. Défaut observé : paires fixes; appelants non trouvés dans le périmètre. | **INCONNU** — contrôlabilité du dictionnaire par un appelant non établie. | Allowlist stricte des couples table/colonne; tracer les appelants. |
| LOW | `app/forge_proprioception.py:284-296` | `conn.execute()`. Identifiants provenant du schéma de la base. | **INCONNU** — le contrôle externe du schéma n'est pas établi. | Allowlist des identifiants du schéma de confiance et quoting sûr des identifiants. |
| LOW | `app/forge_health_diagnostic.py:398-413` | `conn.execute()`. Identifiants provenant du schéma de la base. | **INCONNU** — le contrôle externe du schéma n'est pas établi. | Allowlist des identifiants du schéma de confiance et quoting sûr des identifiants. |
| LOW | `tools/forge_db_compact.py:49-61` | `c.execute()`. Identifiants provenant du schéma de la base. | **INCONNU** — le contrôle externe du schéma n'est pas établi. | Allowlist des identifiants du schéma de confiance et quoting sûr des identifiants. |
| LOW | `tools/forge_db_recover.py:19-44` | `s.execute()` / `d.executemany()`. Identifiants provenant d'une base source ou de son schéma. | **INCONNU** — le contrôle externe du schéma n'est pas établi. | Allowlist des identifiants attendus et quoting sûr; lier les valeurs. |
| LOW | `tools/forge_db_bootstrap.py:69,72-83,108-116,183` | `c.execute()`. Le nom de table vient du nom du fichier JSONL; les colonnes viennent des clés JSON et sont filtrées par `PRAGMA table_info`. Les valeurs sont liées. | **INCONNU** — la confiance dans le répertoire de seed et le schéma n'est pas démontrée. | Allowlist des tables restaurables, quoting sûr des identifiants validés et liaison des valeurs; confirmer que les seeds et le schéma ne sont pas contrôlables par un attaquant. |

## Constructions non injectables examinées (exemples seulement)

Pour ces sites observés, les valeurs sont liées séparément et/ou les fragments
SQL dynamiques sont des marqueurs ou des constantes internes. Verdict
`NON_INJECTABLE` pour ces formes et lignes seulement; cela ne couvre pas les
autres appels candidats du dépôt.

| Fichier:ligne | Origine des variables | Verdict | Correctif proposé |
|---|---|---|---|
| `app/forge_rag_engine.py:1154,2458` | Marqueurs générés; valeurs transmises séparément. | **NON_INJECTABLE** | Aucun correctif requis pour cette forme; conserver le binding des valeurs. |
| `app/forge_graph_rag.py:334-347` | Fragments fixes; valeurs liées séparément. | **NON_INJECTABLE** | Aucun correctif requis pour cette forme; conserver le binding des valeurs. |
| `app/forge_memory_archival.py:512-535` | Fragments fixes; valeurs liées séparément. | **NON_INJECTABLE** | Aucun correctif requis pour cette forme; conserver le binding des valeurs. |
| `tools/forge_task_executor.py:420-496` | Fragments fixes; valeurs liées séparément. | **NON_INJECTABLE** | Aucun correctif requis pour cette forme; conserver le binding des valeurs. |
| `tools/forge_backup_hotswap.py:456-457,523-529` | Identifiants explicitement échappés dans les constructions examinées. | **NON_INJECTABLE** | Conserver l'échappement; préférer une allowlist stricte des identifiants si la liste des tables/colonnes est connue. |

## Suite nécessaire pour un audit exhaustif

Il faut trier les 424 appels candidats, exclure les méthodes qui ne sont pas
des sinks SQL, remonter les helpers et appelants, puis attribuer à chaque
requête son origine, son verdict et sa correction. Tant que cette passe n'est
pas faite, le nombre exact de requêtes qualifiantes et la couverture
`NON_INJECTABLE` restent inconnus.
