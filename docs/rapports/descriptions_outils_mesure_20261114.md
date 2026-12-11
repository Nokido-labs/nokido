# Mesure — comprehensibilite des descriptions d'outils du hub (2026-11-14)

**Mandat** : `roadmap_p1_veille_gepa_descriptions_outils_20261114` (choix owner) — **MESURER**
d'abord la comprehensibilite des descriptions d'outils du hub, *avant* toute evolution par gepa.
Une reecriture de descriptions qu'on ne sait pas noter ne se juge pas : elle remplace un texte
par un autre, et personne ne sait si le lecteur (un LLM appelant qui doit choisir SON outil)
comprend mieux.

**Portee de cette tache : mesure seule.** `app/forge_mcp_registry.py` n'est **pas** modifie
(interdit explicite de la consigne). Aucun appel LLM dans le test, aucune CI complete.

| | |
|---|---|
| Registre mesure | `app/forge_mcp_registry.py` — `ToolRegistry._raw_tool_catalog()` + `_forge_dynamic_catalog()` |
| Outils mesures | **58** |
| Volume de descriptions | 9 752 caracteres, **168 caracteres / outil** en moyenne |
| NR de mesure | `tests/nr/test_descriptions_outils_comprehensibles_nr.py` (5 tests, 4 regles) |
| Cout de la mesure | ~2,6 s, 0 LLM, 0 reseau, 0 ecriture |

---

## 1. Ce qui est mesure, et ce qui ne l'est pas

Quatre regles **deterministes** (deux executions donnent le meme verdict) :

| Regle | Question posee | Seuil |
|---|---|---|
| **(a) QUAND** | la description dit-elle dans quel cas prendre l'outil ? | au moins 1 indice d'usage parmi une liste **fermee** (21 entrees ecrites, **17 indices distincts** apres normalisation : `quand`, `when`, `utiliser`, `en cas de`, `avant`, `pour`, `afin de`, `obligatoire`, ...) |
| **(b) POINT D'ENTREE** | nomme-t-elle ce qu'il faut fournir ? | dispatcher (`action`/`op`/`sub` a enum) : le champ **ou** une de ses valeurs ; sinon **chaque** parametre requis |
| **(c) BORNE** | reste-t-elle lisible d'un coup d'oeil ? | <= **50 mots** |
| **(d) AMBIGUITE** | se distingue-t-elle des autres ? | <= **5** mots significatifs communs avec tout autre outil (hors mots vides) |

**Ce que ces regles ne mesurent PAS** : nommer `action` et rester incomprehensible est possible.
Elles mesurent la *presence* de l'information minimale, jamais sa qualite. C'est un plancher.
Deux consequences assumees :

- la liste d'indices d'usage est **fermee et ecrite en clair** dans le test : l'elargir deplace le
  score, elle ne le maquille pas. Un detecteur qui crie a faux se fait desarmer (meme lecon que
  `test_AF1_declaration_vs_comportement_nr.py`) ;
- la regle (b) exige le nom **du parametre tel qu'il est dans le schema**, pas un synonyme. C'est
  volontaire : un synonyme (« question » pour `query`) est vrai pour un humain et **non
  verifiable** par un appelant outille. Le prix est une accusation parfois severe (`introspect`
  est excellent et echoue la regle) — c'est dit ici, pas cache.

---

## 2. Resultat global

| Score (regles satisfaites / 4) | Outils | Part |
|---|---|---|
| 4 / 4 | 3 | 5 % |
| 3 / 4 | 38 | 66 % |
| 2 / 4 | 17 | 29 % |
| 0–1 / 4 | 0 | 0 % |
| **Moyenne** | **2,76 / 4** | |

Par regle :

| Regle | Outils fautifs | Part |
|---|---|---|
| (a) QUAND | **43** | 74 % |
| (b) POINT D'ENTREE | **24** | 41 % |
| (c) BORNE | **5** | 9 % |
| (d) AMBIGUITE | **0 paire** | 0 % |

**Le defaut n'est pas la longueur, c'est le « quand ».** Trois descriptions sur quatre disent ce
que fait l'outil sans jamais dire dans quel cas le prendre. Le catalogue est un dictionnaire de
verbes, pas un mode d'emploi : l'appelant sait ce qu'existe, pas ce qu'il doit choisir.

Les trois seuls outils a 4/4 : `acp`, `governed_edit`, `forge_spawn_swarm`.

*(Le score par outil ci-dessous est le denombrement exact des quatre listes de fautifs produites par
le NR — score = 4 − violations. La regle (d) n'ayant aucun fautif aujourd'hui, elle n'entre pas
dans le decompte ; elle reste dans le test comme garde anti-collision pour la passe gepa.)*

---

## 3. Score par outil

### 4 / 4 — 3 outils

`acp` (21 mots), `governed_edit` (27), `forge_spawn_swarm` (25).

### 3 / 4 — 38 outils

| Outil | Mots | Regle cedee | Ce qui manque |
|---|---|---|---|
| `tool_scope` | 28 | a | — |
| `agy_run` | 6 | a | — |
| `agy_config` | 5 | a | — |
| `agy_add_dir` | 7 | a | — |
| `nokido_ensure_service` | 31 | a | — |
| `forge_deep_explore` | **55** | **c** | 5 mots de trop |
| `netcfg` | 10 | a | — |
| `md` | 15 | a | — |
| `query` | 12 | a | — |
| `absorb_rfc_knowledge` | 30 | b | `concept_query` |
| `query_documentation` | 18 | b | `docset_name`, `search_query` |
| `query_local_json` | 19 | b | `path`, `key_filter` |
| `delegate_to_local_scout` | 21 | b | `path`, `prompt` |
| `oracle_python_repl` | 32 | b | `code` |
| `forge_trigger_audit` | 36 | a | — |
| `docker_action` | 27 | a | — |
| `hub` | **118** | **c** | 68 mots de trop |
| `task` | 34 | a | — |
| `event` | 2 | a | — |
| `rag` | **63** | **c** | 13 mots de trop |
| `bundle` | 19 | a | — |
| `manage_forge_lifecycle` | 33 | a | — |
| `trigger_autonomous_evolution` | 8 | a | — |
| `biblio` | 3 | a | — |
| `crawl` | 3 | a | — |
| `secret` | 11 | a | — |
| `github` | 6 | a | — |
| `memory` | 3 | a | — |
| `skill` | 6 | a | — |
| `orchestrate` | 22 | a | — |
| `loop_orchestrate` | 7 | a | — |
| `read_function_body` | 29 | b | `file_path`, `function_name` |
| `get_file_skeleton` | 37 | b | `file_path` |
| `get_function_dependencies` | 34 | b | `function_name` |
| `introspect` | 35 | b | `query` |
| `forge_stats` | 16 | a | — |
| `graph_ppr` | 12 | a | — |
| `forge_list_dynamic_tools` | 8 | a | — |

### 2 / 4 — 17 outils (les pires)

| Outil | Mots | Regles cedees | Ce qui manque |
|---|---|---|---|
| `run` | **106** | a, c | usage + 56 mots de trop |
| `read` | **78** | a, c | usage + 28 mots de trop |
| `write` | 4 | a, b | usage ; `path`, `content` |
| `web_search` | 3 | a, b | usage ; `query` |
| `ask` | 3 | a, b | usage ; `message` |
| `route_task` | 24 | a, b | usage ; `task_type` |
| `plan` | 9 | a, b | usage ; `goal` |
| `research_agent` | 4 | a, b | usage ; `objective` |
| `auto_test` | 4 | a, b | usage ; `filepath` |
| `search_local_file` | 19 | a, b | usage ; `path`, `pattern` |
| `graph_edge_score` | 12 | a, b | usage ; `src`, `dst` |
| `graph_cve_propagate` | 11 | a, b | usage ; `cve_id` |
| `blackboard_read_zone` | 30 | a, b | usage ; `zone_name` |
| `blackboard_propose_fact` | 22 | a, b | usage ; `zone_name` |
| `cross_platform_fs` | 7 | a, b | usage ; `action` / ses 3 valeurs |
| `auto_ingest` | 8 | a, b | usage ; `action` / ses 4 valeurs |
| `forge_call_dynamic` | 22 | a, b | usage ; `name` |

---

## 4. Ambiguites (regle d) — aucune, mais la marge est mince

**0 paire** au-dessus du seuil sur 1 653 paires (58 × 57 / 2). Recouvrement maximal observe :
**5 mots** — soit exactement le seuil, donc a la limite du rouge.

Les deux paires les plus proches (mesurees, sous le seuil) :

| Paire | Mots communs | Lecture |
|---|---|---|
| `run` / `hub` | `commande`, `etat`, `restart`, `ring`, `seul` | **vraie proximite** : `hub` dit `demander_ordre restart` / `restart-hub`, `run` dit `run_job`, `job_kill`. Un appelant peut confondre « relancer » et « executer ». |
| `blackboard_read_zone` / `blackboard_propose_fact` | `mission`, `architecture_rules`, `discovered_facts`, `active_bugs`, `zone` | **faux positif probable** : deux moities complementaires du meme organe, qui doivent nommer les memes zones. Ne pas « corriger » en supprimant les noms de zones. |

Le catalogue est donc **bien separe aujourd'hui** : c'est la seule des quatre regles qui ne
reclame rien. Elle est conservee comme garde — c'est en **reecrivant** (passe gepa) qu'on cree des
collisions, pas en l'etat.

---

## 5. Propositions de texte pour les 5 pires — SANS toucher au registre

Critere de selection : score 2/4 **et** routage courant ou erreur couteuse (les trois verbes
centraux `run`/`read`/`write`, plus `ask` — quota/facturation — et `web_search` — egress).
Chaque texte est propose tel quel ; il respecte (a) indice d'usage, (b) point d'entree nomme,
(c) <= 50 mots, et a ete verifie a la main contre (d) (recouvrement avec les outils voisins).
**Confirmation mecanique attendue du NR une fois le registre modifie.**

### `run` — 106 → 42 mots

> Execute une action sur la machine quand il faut agir plutot que lire. action=shell
> (code=une commande ou commands=[...]), trusted_script (path + script_args), run_job
> (script detache -> job_id) ; job_status/job_kill suivent un job. network est le SEUL
> levier d'egress, sandbox choisit le bac.

Gagne : le « quand », et la sortie des 15 valeurs d'action recopiees (elles sont dans l'enum).
Perd : `rss_cap_mb`, `lane`, `notify_agent`, `github` — a remettre dans la description
*des parametres* (`inputSchema`), pas dans celle de l'outil.

### `read` — 78 → 40 mots

> Lit un fichier quand il faut voir son contenu : action=file avec path, offset (1-indexe)
> et limit pour une fenetre ; tail_logs (path, lines, pattern) ; archived (id) pour une
> sortie mise de cote. Un resultat deja tronque reste tronque.

Gagne : le « quand », et `offset`/`limit`/`pattern` nommes (le texte actuel explique le
comportement de troncature mais ne nomme pas les trois leviers qui comptent).

### `write` — 4 → 25 mots

> Ecrire un fichier quand il faut le creer ou l'ecraser : path (chemin dans l'arbre) et
> content (texte integral). Une modification ciblee passe par governed_edit.

Gagne : `path`, `content`, et surtout le renvoi vers `governed_edit` (l'ancien texte suggere
qu'ecrire « un fichier » est anodin ; dans ce depot, deux outils le font avec deux regimes
de gouvernance differents).

### `ask` — 3 → 33 mots

> Appelle un modele quand il faut une reponse LLM : provider (claude, gemini, groq, ollama,
> gemini_cli, claude_cli...) et message ; thread_id poursuit une conversation, max_tokens
> borne la sortie, rag_context joint la memoire RAG.

Gagne : `message` (le parametre obligatoire qui manquait) et la distinction avec `route_task`
(qui *choisit* un provider ; `ask` en *appelle* un).

### `web_search` — 3 → 38 mots

> Cherche sur le web quand la reponse est hors du depot : query = la question, max_results
> borne le nombre de resultats. Rend des liens et extraits (SearXNG local) ; pour garder le
> contenu, enchainer crawl ou rag.

Gagne : `query`, `max_results`, et la chaine d'aval (`crawl` pour le contenu, `rag` pour
memoire) — c'est exactement l'information qui manquait pour preferer `web_search` a `crawl`
ou a `research_agent`.

### Le geste de fond (a valider par gepa)

Les 5 textes ci-dessus ne sont pas 5 corrections isolees : c'est **un gabarit**.

> `<verbe d'action> quand <cas d'usage> : <champ dispatcheur>=<valeur> ... / <parametres requis
> nommes>. [renvoi vers l'outil voisin quand le choix se joue la].` — 50 mots maximum.

Ce gabarit traite les trois regles rouges d'un coup : le « quand » force l'usage, l'enumeration
force le point d'entree, la borne force le tri (ce qui ne tient pas dans 50 mots appartient a la
description du parametre, pas a celle de l'outil).

---

## 6. Sortie du NR (rouge, mesuree)

Commande (lanceur borne au worktree de tache, `PYTHONPATH` = worktree) :

```
python tools/forge_nr_worktree.py <worktree> tests/nr/test_descriptions_outils_comprehensibles_nr.py --timeout 40
```

```
FAILED tests/nr/test_descriptions_outils_comprehensibles_nr.py::test_regle_a_la_description_dit_quand_utiliser
FAILED tests/nr/test_descriptions_outils_comprehensibles_nr.py::test_regle_b_la_description_nomme_le_point_d_entree
FAILED tests/nr/test_descriptions_outils_comprehensibles_nr.py::test_regle_c_la_description_reste_bornee
========================= 3 failed, 2 passed in 2.59s =========================
```

Rejoue deux fois de suite : **meme verdict** (2,63 s puis 2,59 s), memes listes, memes
compteurs — la mesure est deterministe, elle ne depend ni de l'heure ni de la charge.

Messages (extraits, listes completes dans la sortie) :

- **(a)** `43/58 descriptions ne disent pas dans quel cas prendre l'outil` — fautifs :
  `agy_add_dir, agy_config, agy_run, ask, auto_ingest, auto_test, biblio, blackboard_propose_fact,
  blackboard_read_zone, bundle, crawl, cross_platform_fs, docker_action, event, forge_call_dynamic,
  forge_list_dynamic_tools, forge_stats, forge_trigger_audit, github, graph_cve_propagate,
  graph_edge_score, graph_ppr, loop_orchestrate, manage_forge_lifecycle, md, memory, netcfg,
  nokido_ensure_service, orchestrate, plan, query, read, research_agent, route_task, run,
  search_local_file, secret, skill, task, tool_scope, trigger_autonomous_evolution, web_search, write`
- **(b)** `24/58 descriptions ne nomment pas ce qu'il faut fournir` — fautifs :
  `absorb_rfc_knowledge (concept_query) ; ask (message) ; auto_ingest (action=...) ;
  auto_test (filepath) ; blackboard_propose_fact (zone_name) ; blackboard_read_zone (zone_name) ;
  cross_platform_fs (action=...) ; delegate_to_local_scout (path, prompt) ;
  forge_call_dynamic (name) ; get_file_skeleton (file_path) ; get_function_dependencies
  (function_name) ; graph_cve_propagate (cve_id) ; graph_edge_score (src, dst) ;
  introspect (query) ; oracle_python_repl (code) ; plan (goal) ; query_documentation
  (docset_name, search_query) ; query_local_json (path, key_filter) ; read_function_body
  (file_path, function_name) ; research_agent (objective) ; route_task (task_type) ;
  search_local_file (path, pattern) ; web_search (query) ; write (path, content)`
- **(c)** `5/58 descriptions depassent 50 mots` — `forge_deep_explore (55) ; hub (118) ;
  rag (63) ; read (78) ; run (106)`
- **(d)** vert : `0 paire` au-dessus de 5 mots communs.

Le test **ne se contente pas de rougir** : les quatre regles sont quatre tests separes, pour que
la passe gepa sache **laquelle** cede, outil par outil. Il rougit aussi si le catalogue devient
illisible (moins de 40 outils, nom en double, description vide) — sans quoi il mesurerait du vide
en silence.

---

## 7. Limites et dettes ouvertes

1. **Ce NR n'est pas dans `PURE_TESTS`** (`tools/ci_local.py`) : la consigne l'interdit
   explicitement. Tant qu'il n'y est pas, il ne tourne pas en CI distante. **Geste owner a
   prevoir** : ajouter `"tests/nr/test_descriptions_outils_comprehensibles_nr.py"` a `PURE_TESTS`
   en meme temps que la passe gepa.
2. **Le rouge est le point de depart, pas un incident** : 43 outils ne disent pas quand les
   prendre. Faire passer ce NR au vert demande de reecrire quasiment tout le catalogue — c'est
   exactement le perimetre de la passe gepa, et c'est pourquoi la mesure precedait.
3. **La regle (b) ne reconnait pas les synonymes** : `introspect` (« question » pour `query`),
   `get_file_skeleton` (« Chemin du fichier .py » pour `file_path`) sont de bons textes et sont
   comptes fautifs. Choix assume (verifiabilite machine) ; il devra etre revalide si la passe gepa
   produit massivement des noms canoniques dans les descriptions.
4. **La regle (d) ne mesure rien aujourd'hui** (0 paire). Elle ne prouve pas l'absence
   d'ambiguite : deux outils peuvent se confondre en pratique sans partager 6 mots. Elle garde
   seulement contre la collision *textuelle* que la reecriture risque de creer (`run` / `hub` est
   deja a 5).
5. **Aucune mesure d'usage reel** : ce rapport note les descriptions, pas les erreurs de choix
   d'outil. Le signal veritable (un appelant choisit `crawl` la ou `web_search` suffisait) serait
   dans les traces — non exploite ici, faute de mandat.

---

*Mesure du 2026-11-14. Aucune modification de `app/forge_mcp_registry.py` ni de
`tools/ci_local.py`. Aucun appel LLM. Aucune execution de la CI complete.*
