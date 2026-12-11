# Audit — Atlas vivant des communications de Nokido

Généré le 07/12/2026 depuis `alpha`. Pas de push.

## 1. Ce qui a été fait, et ce qui ne l'a PAS été

La première version (commits 82df45860, d055bb39f, 825aa0fbc) construisait un quatrième scanner AST
(`scripts/extract_static_graph.py`) à côté de `forge_callgraph_jit`, `forge_ast_index`,
`forge_panorama_builder` et `forge_signal_atlas`, et exportait des workflows n8n porteurs de nœuds
opérationnels (`httpRequest`, `executeCommand`, `executeWorkflow`). Faute reconnue. La seconde version
fait parler les organes existants :

| Brique existante | Étendue par | Commit |
|---|---|---|
| `forge_callgraph_jit` | `sites_appel()` : sites d'appel (ligne, colonne, expression, receveur, 1er argument littéral, mots-clés, `**`) ; index v2 | 1809eeaee, 330934758 |
| `forge_trace_spine` | afférences `actes_agents` et `mcp_clients`, `champs_exclus`, `relire()` (archives comprises) | 389741570 |
| `forge_ast_index` | `_parse_one(path, lignes)` : ligne de chaque import | 8eddea4b4 |
| `forge_signal_atlas` | `atlas_communications()` : IR à niveaux de preuve ; CLI `--communications` ; fenêtre couverte ; identité agent | 8eddea4b4, 7da69da18, 1b1a9de33 |
| `forge_graph_explorer` | `page_autonome(ir)` : page hors serveur, cytoscape vendorisé | be96d0c28 |

Aucun scanner nouveau. Aucun service vivant, conteneur ou workflow opérationnel touché.

## 2. Contrat de l'IR (`call_graph.ir.json`, schéma `nokido.atlas.communications/1`)

- Niveau de preuve, jamais fusionné : `DECLARED` (liste blanche du hub, fédération MCP, signaux déclarés),
  `STATIC_AST` (site d'appel ou import, fichier:ligne:colonne), `OBSERVED` (relais tracés : compte d'appels,
  erreurs, p50/p95, dernier vu UTC), `TEST_VERIFIED` (fichier de test passé qui importe le module).
  Une arête DECLARED et une arête OBSERVED entre les mêmes extrémités restent DEUX arêtes.
- Résolution : `RESOLVED`, `AMBIGUOUS` (nom porté par plusieurs modules, SDK LLM sans fournisseur lisible),
  `DYNAMIC` (cible calculée à l'exécution : jamais devinée), `UNKNOWN` (serveur fédéré non sondé),
  `UNREADABLE` (fichier illisible, listé dans `perimetre.illisibles`).
- Appels LLM : `has_tools_definition` à trois états (`true` vu, `false` tout explicite et absent,
  `null` = `**kwargs` ou charge HTTP opaque) et `tools_definition_status` PRESENT / ABSENT / DYNAMIC / UNKNOWN.
- Sources : chaque source vivante publie son état (`ok (n)` ou `ILLISIBLE: cause`) ; une source illisible
  produit un constat `SOURCE_ILLISIBLE`, jamais un silence.

## 3. Mesures (passage réel du 07/12, `trusted_script app/forge_signal_atlas.py --communications`)

| | |
|---|---|
| Périmètre | `git ls-files` app/ + tools/ : 2 532 fichiers Python, 0 illisible |
| Nœuds / arêtes | 3 117 / 13 847 |
| Par niveau | STATIC_AST 13 427 · OBSERVED 239 · DECLARED 139 · TEST_VERIFIED 42 |
| Par résolution | RESOLVED 8 015 · DYNAMIC 5 080 · AMBIGUOUS 749 · UNKNOWN 3 |
| Par protocole | import 7 384 · dynamique 2 593 · subprocess 1 427 · sqlite 965 · http 819 · signal 345 · mcp 193 · llm_http 49 · llm_sdk 30 · pytest 42 |
| Appels LLM (79) | tools ABSENT 30 · UNKNOWN 27 · DYNAMIC 22 · PRESENT 0 |
| Sources | 105 signaux · 112 outils déclarés · fédération lue · actes_agents ~2 860 évts (38,3 h couvertes) · mcp_clients 696 évts dans la fenêtre · junit 42 fichiers |
| Fuite (contrôle job_ca934975f024) | 0 chemin privé, 0 motif de clé, 0 ressource réseau dans la page |

## 4. Constats et limites

- **105 outils annoncés sans appel journalisé.** Ce n'est PAS une preuve d'absence d'usage : le relais
  `actes_agents` ne couvre que 38,3 h (rotation, 168 h demandées) et ne journalise que 10 outils distincts
  (`introspect`, appelé dans la même session, n'y figure pas). La raison de chaque constat cite la fenêtre
  couverte. Lacune ouverte : la couverture du relais lui-même.
- **5 080 cibles DYNAMIC** (37 %) : URL, chemins et ports calculés à l'exécution. Conservées, jamais devinées ;
  seule l'observation peut les résoudre.
- **0 appel LLM avec `tools=` visible** : 22 passent par `**kwargs` (DYNAMIC), 27 par charge HTTP opaque
  (UNKNOWN). « Aucun outil déclaré » ne se conclut pas de ce chiffre.
- **TEST_VERIFIED partiel** : 42 fichiers de test d'un junit de la matrice, pas la CI complète (aucune CI de
  référence sans GO owner).
- **Identité agent** : un même client OAuth apparaissait sous deux casses selon le relais ; normalisé (1b1a9de33).
- **Node-RED : NON VALIDÉ.** Aucune instance joignable ; aucun schéma inventé.
- **n8n : export passif** (noOp, stickyNote, `active: false`, sans `executeWorkflow`) en cours par un délégué ;
  importé dans aucune instance.

## 5. Régénérer

```
run action=trusted_script path=app/forge_signal_atlas.py script_args="--communications docs/architecture [--junit <xml>] [--depuis-h 168]"
```
