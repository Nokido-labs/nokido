# Audit de maturité documentaire — Nokido (lecture seule, 2026-12-09)

Base : alpha `810cea0af`. Périmètre réellement lu dans cette passe : `docs/INDEX.md`, `README.md`, `CONTRIBUTING.md`,
`docs/README_complet.md`, `AGENTS.md`, `RULES_SHARED.md`, `docs/ARCHITECTURE.md`, `docs/CLAUDE_CADRAGE_LLM_EXTERNES.md`,
`docs/RULES_ANATOMIE_DU_CORPS.md`, `docs/specs/01_SCHEMA.md`, la matrice CI/CD, `organ_map_full.json` (extraits) et les
listings `docs/`, `docs/specs/`, `docs/wiki/`.
**Limites** : audit PARTIEL, révisé. Audités sur le code : outils docsets et coffre Obsidian (§6). Mesurés : liens, couverture
par organe (§3 bis). Restent **UNKNOWN** (pas « absents »), voir §8 : échantillon par organe, état réel du coffre et des docsets.
Aucun RAG interrogé, aucun test lancé.

Légende : OBSERVED / DECLARED / UNKNOWN / CONTRADICTED / OUTDATED.

## 1. Cartographie de l'existant
| Catégorie | Éléments | Statut |
|---|---|---|
| Normatif (SSoT) | `docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md` (RFC 2119, statuts PASS/FAIL/UNKNOWN) ; `RULES_SHARED.md` ; `docs/RULES_ANATOMIE_DU_CORPS.md` (déporté) | OBSERVED |
| Pédagogie | `README.md`, `CONTRIBUTING.md`, `docs/README_complet.md` (~47 k car.), `docs/wiki/01..08` en EN + FR, `docs/FAQ.md`, `docs/GLOSSAIRE.md`, `docs/GUIDE_SURVIE.md` | OBSERVED |
| Généré | `docs/specs/01_SCHEMA.md`…`06_PLAN.md` (extracteur, commit `a2e38692d`, 2026-12-09) ; `docs/INDEX.md` (2234 lignes, `forge_docs_index.py`) | OBSERVED / DECLARED (en-tête) |
| Autres specs | `docs/specs/*.md` non numérotés, `docs/specs/redige/` (archives) | OBSERVED |
| Audits / veilles / handoffs | nombreux `AUDIT_*`, `GEMINI_*`, `HANDOFF_*`, `docs/veilles/` (39 veilles « ingéré non digéré », plus ancienne 2026-08-28) | OBSERVED / DECLARED |
| Docsets, Obsidian | outils `forge_docset_*`, `forge_coffre_obsidian.py` | UNKNOWN (non audités) |

Quantité ≠ couverture : `docs/` compte des centaines de fichiers, dont beaucoup de transmissions inter-agents et de rapports
datés qui ne sont pas de la pédagogie.

## 2. Couverture pédagogique et technique (mesurée)
- Liens vers la matrice CI/CD : seul `RULES_SHARED.md` la référence (grep sur README, CONTRIBUTING, INDEX, README_complet,
  RULES_SHARED). **OBSERVED : 0/4 documents pédagogiques** la citent (le brouillon « 3/4 » est à corriger : c'est 4/4 sans lien,
  INDEX inclus). Un contributeur ne trouve donc pas le référentiel normatif depuis l'entrée humaine.
- `docs/wiki/` couvre installation, quick start, architecture, clients MCP, providers, API hub, sécurité, coffre : bon squelette
  pédagogique bilingue. Fraîcheur : UNKNOWN (non comparée au code).
- `docs/specs/01_SCHEMA.md` : fiable pour la forme des bases (introspection), mais **n'est pas une preuve d'exécution** ni une intention.
- Couverture par organe (census) : UNKNOWN — à mesurer par script (voir P0).

## 3. Contradictions et documents périmés
1. `docs/ARCHITECTURE.md` : « RAG + FTS5 (535k chunks) », `brain_worker :5557` (port arrêté depuis le 2026-06-03) — l'en-tête admet lui-même des chiffres datés
   (audit 2026-06-11) et renvoie à `CLAUDE.md` §8/§10/§13. **OUTDATED** (avertissement présent, corps non corrigé).
2. `docs/ARCHITECTURE.md` présenté comme « sous le capot » mais pointe `CLAUDE.md` (protocole agent) comme référence : **CONTRADICTED** avec
   la consigne que CLAUDE.md n'est pas la pédagogie humaine.
3. `docs/CLAUDE_CADRAGE_LLM_EXTERNES.md` : l'ancien bloc `pre_flight` est signalé FAUX et corrigé le 2026-09-12 (pre_flight = garde binaire).
   Le bloc corrigé coexiste avec l'ancien texte : risque de lecture du mauvais bloc. **OUTDATED/CONTRADICTED partiel** (à relire en entier).
4. `AGENTS.md` et `CLAUDE.md` ont le **même sha256 (8641a7ad49d3)** et un contenu « tâche déléguée allégée » : ce sont des fichiers
   de worktree de tâche, pas la doc d'agent complète. Un contributeur qui les ouvre dans ce contexte n'y trouve rien d'utile. **OBSERVED**
   (vérifier ce que contient la branche alpha : UNKNOWN).
5. `README.md` et `docs/README_complet.md` dupliquent le même bandeau/pitch ; dérive probable. Liens relatifs `../LICENSE` : à vérifier
   par `forge_docs_chemins_morts` (non exécuté : UNKNOWN).
6. Deux installations : `CONTRIBUTING.md` (`bash install.sh`, venv `source .venv/bin/activate`) vs `RULES_SHARED.md`
   (`LAFORGE_PYTHON = ~/miniforge3/python.exe`, hub `:8766`) — chemins/OS différents, non réconciliés pour un débutant. **CONTRADICTED**
   (plateformes) à arbitrer.
7. Dette de veille : 39 veilles non digérées (plan arrière `docs/veilles/PLAN_ARRIERE_DIGESTION_2026-11-23.md`). **DECLARED**.

## 4. Parcours de contribution simulé
| Étape | Résultat | Document manquant / insuffisant |
|---|---|---|
| Comprendre la mission | OK | README (AGENT-BOOT + pitch) |
| Architecture générale | PARTIEL | ARCHITECTURE.md périmé ; wiki 03 non vérifié |
| Responsabilités des organes | PARTIEL | census JSON (110 k car.) lisible machine, pas de fiche humaine par organe |
| Requête de bout en bout | ÉCHEC probable | aucun document « vie d'une requête » repéré (UNKNOWN : chercher dans wiki 03/06) |
| Installer un environnement minimal | PARTIEL | deux chemins divergents (§3.6) |
| Retrouver le module d'une fonctionnalité | PARTIEL | `organ_map_full.json` + skill `forge-anatomy`, mais pas dans INDEX/README |
| Règles de sécurité | OK pour le modèle (wiki 07) ; normatif non relié | lien vers la matrice |
| Écrire/exécuter un test | PARTIEL | `pytest -x tests/test_forge_scorecard…` dans CONTRIBUTING ; la voie réelle des agents (`forge_nr_worktree`) n'est pas expliquée aux humains |
| Soumettre une modification | OK | CONTRIBUTING + `COMMIT_MESSAGES.md` + `GIT_WORKFLOW.md` |

## 5. Documents à enrichir en priorité
1. `README.md` / `CONTRIBUTING.md` : section « Où est la vérité » (liens vers matrice, RULES_SHARED, census, specs générées).
2. `docs/ARCHITECTURE.md` : remplacer les chiffres datés par des renvois aux `docs/specs/*` générés, ou les retirer.
3. Une page « vie d'une requête » et un tableau organe → modules principaux → tests, **générés** depuis le census.
4. `docs/INDEX.md` : 2234 lignes sans hiérarchie de lecture ; ajouter en tête un parcours « débutant » (5 liens).
5. Marquer chaque doc d'une ligne `statut: normatif|pédagogique|généré|archive` + date + SHA de vérification.

## 3 bis. Mesures ajoutées (révision après avis conseiller, base `83052c015` / alpha `810cea0af`)
**Liens relatifs (OBSERVED, script de lecture seule sur les `[](...)` locaux)** : README 41 liens / 0 cassé ; CONTRIBUTING 5/0 ;
`README_complet` 46/0 (dont `../LICENSE` : valide) ; ARCHITECTURE 1/0 ; 56 pages `docs/wiki/*` : 0 cassé.
**`docs/INDEX.md` : 1251 liens cassés sur 2219** (OBSERVED ; ex. `veilles/brouillons/…`, `veilles/archives_retirees/…`,
`rapports/…`, `skills/nokido/JOURNAL_COMMITS.md` : cibles absentes de l'arbre versionné, probablement non suivies par git ;
cause exacte UNKNOWN). Le point d'entrée « Index des documents » est donc majoritairement non navigable. `forge_docs_chemins_morts`
n'a pas été exécuté (sonde hub limitée) ; ce script ad hoc ne le remplace pas (il ignore les chemins en texte brut).

**Couverture technique par organe (census 2026-12-09T11:56Z : 1923 modules, 15 organes ; OBSERVED)**. Indicateur = module dont le
nom `forge_x` apparaît au moins une fois dans README, README_complet, ARCHITECTURE, CONTRIBUTING ou `docs/wiki/*.md`. Une
mention n'est PAS une explication : borne haute de la couverture pédagogique.
| Organe | Modules | Cités |
|---|---|---|
| Infra/Bootstrap/Config | 258 | 179 |
| SNC (cerveau/moelle/SNP) | 224 | 151 |
| Mémoire (hippocampe/RAG) | 195 | 166 |
| Immunitaire (firewall/garde) | 183 | 165 |
| Cognition/Agentique/Raisonnement | 162 | 145 |
| SN végétatif (autonome) | 155 | 128 |
| Qualité/Build/Spec | 140 | 108 |
| Observabilité/Trace | 135 | 116 |
| Locomoteur/Orchestration | 126 | 96 |
| Métabolisme LLM | 109 | 96 |
| Digestif/Sens | 99 | 73 |
| Graph/Connaissances | 55 | 50 |
| Réseau/Distribué/Sync | 52 | 40 |
| Interface/UI | 25 | 19 |
| SWE-bench | 5 | 5 |
Total cité : 1537/1923 (80 %). Le chiffre est élevé parce que `docs/wiki/20-Modules-Reference.md` et README_complet listent
massivement des noms ; il mesure la présence d'un nom, pas la compréhension (DECLARED). Le résultat est à relativiser :
l'exploration réelle d'un organe exige un renvoi vers le module, ses entrées/sorties et ses tests, absents des listes.

**Échantillon qualité technique par organe (§3 de la consigne)** : l'échantillonnage par organe (mission, E/S, invariants, états
dégradés, tests, SHA) n'a pas pu être exécuté : le hub a refusé les sondes au-delà de 4 par 90 s (« fusionner en UN script »). Statut
des 15 organes : **UNKNOWN** (non mesuré, pas « absent »). Preuves disponibles et transférables : le coffre n'extrait du code
que la première ligne de docstring (240 car.) — `forge_coffre_obsidian._doc` ; `docs/specs/01_SCHEMA.md` fournit schémas et contrats
mesurés (commit `a2e38692d`) mais pas d'entrées/sorties de fonctions. Aucune fiche organe ne porte SHA de vérification (OBSERVED
côté coffre : le frontmatter a `source_hash`, hash de la note, non SHA git du code). Le protocole de mesure est en P0 (script unique).

## 3 ter. Échantillon par organe — mesure déterministe (OBSERVED, alpha `72beaf12a`)

Comble le §3, que la passe déléguée n'a pas pu exécuter. Mesure : `organ_map_full.json` (`module_organ`, 1 923 noms,
15 organes ; 29 noms non résolus dans `app/`, `tools/` ou la racine) ; pour chaque organe, les deux modules `forge_*`
les plus volumineux. Colonnes : docstring de module (AST), `__FORGE_COLOR__` présent, nombre de NR (`tests/nr/`) et de
documents (`docs/*.md`) qui CITENT le module, dernier commit. Une citation n'est pas une preuve de test ; une docstring
présente ne dit pas que mission, contrats et états dégradés sont documentés (non mesuré ici : UNKNOWN).

| Organe | Module | Docstring | Organe déclaré | NR qui le citent | Docs qui le citent | Dernier commit |
|---|---|---|---|---|---|---|
| Cognition | `app/forge_watch_agent.py` | 924 car. | non | 174 | 7 | d37c6b07b 2026-12-09 |
| Cognition | `app/forge_agents.py` | ABSENTE | oui | 7 | 4 | f01e71f2d 2026-10-19 |
| Digestif | `tools/forge_veille_clone_ingest.py` | 1369 car. | non | 18 | 3 | 39fc40780 2026-11-25 |
| Digestif | `app/forge_web_service.py` | 213 car. | oui | 4 | 2 | f01e71f2d 2026-10-19 |
| Graph | `app/forge_introspect.py` | 1827 car. | oui | 30 | 2 | 55d8eaac7 2026-12-03 |
| Graph | `app/forge_graph_explorer.py` | 717 car. | non | 10 | 5 | be96d0c28 2026-12-07 |
| Immunitaire | `app/forge_sandbox_exec.py` | 739 car. | non | 34 | 13 | 3deb5c99c 2026-12-08 |
| Immunitaire | `tools/forge_banc_amelioration.py` | 1431 car. | oui | 32 | 2 | 215d45463 2026-11-04 |
| Infra | `app/forge_health_diagnostic.py` | 1222 car. | non | 40 | 11 | 59cff16ea 2026-12-08 |
| Infra | `tools/forge_dist_publish.py` | 1216 car. | non | 24 | 4 | 9da078b1c 2026-12-02 |
| Interface | `tools/forge_ui_campaign.py` | 1068 car. | non | 22 | 5 | 4e0572890 2026-12-08 |
| Interface | `tools/forge_ui_nervous_census.py` | 2937 car. | oui | 1 | 0 | 25d0cfa9b 2026-10-19 |
| Locomoteur | `tools/forge_task_executor.py` | 868 car. | oui | 361 | 8 | 810cea0af 2026-12-09 |
| Locomoteur | `tools/forge_swebench_runner.py` | 1030 car. | non | 2 | 3 | 25d0cfa9b 2026-10-19 |
| Mémoire | `tools/forge_free_tier_census.py` | 1262 car. | non | 43 | 4 | e6c04b1ff 2026-12-08 |
| Mémoire | `app/forge_rag_engine.py` | 188 car. | oui | 48 | 17 | 6c6b519e7 2026-11-22 |
| Métabolisme LLM | `app/forge_agent_proxy.py` | 1312 car. | oui | 92 | 20 | f691e1217 2026-12-08 |
| Métabolisme LLM | `app/forge_llm_router.py` | 556 car. | oui | 58 | 24 | e6c04b1ff 2026-12-08 |
| Observabilité | `app/forge_signal_atlas.py` | 3525 car. | oui | 4 | 0 | 244b98ad7 2026-12-07 |
| Observabilité | `tools/forge_feature_checklist.py` | 1664 car. | oui | 2 | 1 | 16668da22 2026-11-08 |
| Qualité | `tools/forge_worktree.py` | 1129 car. | oui | 45 | 2 | 441a97b2b 2026-11-30 |
| Qualité | `tools/forge_bench_takehome.py` | 1127 car. | oui | 22 | 0 | 8a93536c3 2026-12-08 |
| Réseau | `app/forge_ssh.py` | 770 car. | oui | 7 | 1 | f01e71f2d 2026-10-19 |
| Réseau | `app/forge_network_logger.py` | 790 car. | non | 23 | 1 | 5cf78b27d 2026-11-23 |
| SN végétatif | `app/forge_resource_manager.py` | 2181 car. | non | 141 | 15 | b48438c2d 2026-12-08 |
| SN végétatif | `app/forge_autonomous_loops.py` | 1391 car. | oui | 66 | 8 | 37875e7f3 2026-12-07 |
| SNC | `app/forge_mcp_registry.py` | 2656 car. | oui | 200 | 35 | 192f78cc8 2026-12-09 |
| SNC | `app/forge_code.py` | 215 car. | oui | 15 | 10 | f01e71f2d 2026-10-19 |
| SWE-bench | `app/forge_swe_ast_whole_func.py` | 790 car. | non | 1 | 1 | 3aef3a344 2026-09-10 |
| SWE-bench | `app/forge_swe_multifile.py` | 719 car. | non | 1 | 1 | f01e71f2d 2026-10-19 |

Constats (OBSERVED) :
- docstring de module présente 29/30 ; absente : `app/forge_agents.py`. Courte (< 250 car.) pour 3 modules centraux :
  `forge_rag_engine` (188), `forge_web_service` (213), `forge_code` (215).
- `__FORGE_COLOR__` absent 13/30, dont des modules centraux (`forge_watch_agent`, `forge_sandbox_exec`,
  `forge_health_diagnostic`, `forge_resource_manager`) : l'organe ne s'y lit que dans le census, pas dans le fichier.
  CONTRADICTED avec la règle RULES_SHARED « tout nouveau forge_*.py déclare __FORGE_COLOR__ » pour ceux créés après elle
  (date de création non mesurée : UNKNOWN au cas par cas).
- 3/30 modules ne sont cités par AUCUN document de `docs/*.md` (`forge_ui_nervous_census`, `forge_signal_atlas`,
  `forge_bench_takehome`) ; la couverture documentaire suit l'histoire des incidents (forte sur `forge_mcp_registry`,
  35 docs) plus que l'importance pédagogique.
- Écart docstring / doc : un contributeur novice trouve la mission d'un module dans sa docstring (souvent riche, jusqu'à
  3,5 Ko) mais aucun document ne relie organe → modules → contrat ; c'est le manque « note d'organe » du §7 (P1).
- SWE-bench : 2 modules quasi orphelins (1 NR, 1 doc, derniers commits en septembre et octobre) : OUTDATED probable,
  à confirmer par l'owner (organe actif ou archive).

## 6. Docsets et Obsidian — audit statique des outils (OBSERVED sur le code) et inconnues
### 6.1 Docsets (`forge_docset_reader.py`, `forge_docset_sync.py`)
- Lecteur : dossier `LAFORGE_DOCSETS_DIR` sinon `data/docsets` ; `<nom>.docset` Dash/Zeal ; sortie tronquée à 4 000 car. de texte
  brut HTML (BeautifulSoup) ; aucune métadonnée de provenance ni de version dans la réponse (OBSERVED). Le journal `logging.basicConfig`
  est posé à l'import (effet de bord).
- Sync : `TECH_MAPPING` (fichier détecté → docsets : Python, Requests, Flask, Django, FastAPI, JavaScript, NodeJS, React, TypeScript, Rust,
  Go, Docker, NumPy, Pandas, PyTorch, C/C++, CMake, Terraform) tirés des flux kapeli ; l'échec silencieux du nom `Python_3` est documenté
  dans le code (mesure 2026-07-31, désormais « Python » 3.14.6). Couverture vs technologies réelles : **gaps probables** (SQLite, ZeroMQ,
  MCP, Deno, llama.cpp, Qdrant, snnTorch, Go services) : **UNKNOWN** (non absents prouvés ; flux kapeli non lus).
- **Mesure 2026-12-09 14:55** (`sandbox/consignes/mesure_docsets_coffre.md`, OBSERVED) : `data/docsets` **Présent**, 10 docsets
  (le worktree d'audit n'en contient pas : répertoire non versionné). Taille (Mo) / modifié : Django 40,0 / 2026-07-16 ; Flask 5,0 /
  2026-02-22 ; Go 69,1 / 2026-10-19 ; JavaScript 1325,8 / 2026-07-16 ; PostgreSQL 18,3 / 2026-05-16 ; Python 91,6 / 2026-06-19 ;
  React 64,6 / 2026-06-19 ; Redis 704,0 / 2026-06-19 ; SQLite 38,0 / 2026-10-16 ; TypeScript 52,9 / 2026-04-17. Total ≈ 2 409 Mo.
  **Version : ILLISIBLE dans Info.plist** (la mesure rend le nom du docset à la place de la version ; la version n'est pas dite
  « absente », elle n'est pas lue). Âge : le plus récent a ~50 j (Go), le plus ancien ~290 j (Flask) : OBSERVED, fraîcheur vs amont UNKNOWN.
- **Couverture vs `requirements.txt` et technologies de l'audit** (croisement par nom, OBSERVED) : couvert : Python, SQLite (+ Flask,
  Django, React, TypeScript, JavaScript, Go, PostgreSQL, Redis, dont la plupart ne sont pas des dépendances de `requirements.txt`).
  **Technologies sans docset** : FastAPI, Starlette, Pydantic, httpx, uvicorn, SQLAlchemy, NumPy, faiss, litellm, DSPy, pyzmq (ZeroMQ),
  networkx, paramiko/netmiko, cryptography, MCP, Deno, llama.cpp, Qdrant, snnTorch. Inversement 5 docsets (Django, Flask, React,
  Redis, PostgreSQL) n'ont pas de dépendance correspondante dans `requirements.txt` : usage réel UNKNOWN. Le `TECH_MAPPING` de la
  sync cite FastAPI, Requests, NumPy : ils ne sont pas installés, donc la sync n'a pas (encore) été menée jusqu'au bout ou a échoué : UNKNOWN.
- Séparation externe / doctrine / observé : aucune structure ne la porte dans le lecteur (un docset est rendu comme du texte). **OBSERVED**.
  Risque : le texte externe est servi sans étiquette et peut être pris pour doctrine. Mesure : étiqueter la sortie `provenance: externe`.
- `rag` du hub : non interrogé pour cette passe (périmètre limité par la sonde) ; capacité de retrouver une doc pertinente : UNKNOWN.

### 6.2 Obsidian (`forge_coffre_obsidian.py`, v2)
- OBSERVED (code) : projection unidirectionnelle census → `00_mocs/` (MOC accueil, index, un MOC par organe, MOC veille), `10_organes/`
  (une note par module, 1923 attendues), `20_veille/` (dépôts de l'index veille), `30_memoire/` (copies de `memory/*.md`), `90_owner/`
  (jamais écrit). Frontmatter : `id, type, source, provenance: generated, tags, source_hash, updated` ; arêtes `clé:: [[cible]]`.
  Protection : un fichier sans `provenance: generated` n'est jamais écrasé ; hash inchangé → pas d'écriture. IDs uniques (collisions
  suffixées). Dataview pour tableaux (module par organe, veille par taille).
- Qualité des fiches (OBSERVED, code) : une fiche organe = titre, chemin, **première ligne de docstring** ; relations : seulement
  `organe:: [[moc_<organe>]]`. Donc pas de lien vers tests, specs, matrice, appelants/appelés, dates de vérification. Le graphe est
  un arbre (accueil → organe → module), sans arêtes transverses ; un LLM peut naviguer en profondeur 2 mais ne peut pas suivre une
  requête ni les dépendances. Le champ `updated` est la date d'écriture, pas de vérification du fait ; `source_hash` = hash de la note.
- **Mesure 2026-12-09 14:55** (`sandbox/consignes/mesure_docsets_coffre.md`, `<coffre>` présent) :
  | Indicateur | Valeur | Classe |
  |---|---|---|
  | Fiches | 3 691 (10_organes 1 878, 30_memoire 1 443, 20_veille 351, 00_mocs 18, Memoire 1) | OBSERVED |
  | Frontmatter | 3 683 / 3 691 (8 sans) ; `provenance` présent sur 2 247 | OBSERVED |
  | Fiches générées (clé genere/generated/source) | 2 249 ; le reste (≈ 1 442, dont 1 436 avec `name`/`description`) est de forme mémoire/owner | OBSERVED |
  | Liens `[[…]]` | 11 189 sortants ; 146 fiches sans lien sortant ; 0 orpheline | OBSERVED |
  | Liens morts | 99 cibles distinctes absentes (ex. `service`, `critical_point_guards`, `id,score`) | OUTDATED |
  | Fraîcheur | médiane 21,9 j ; plus récente 20,3 j ; plus ancienne 21,9 j (~20 j) | OBSERVED |
  Écart : l'audit code attendait 1 923 notes organes, le coffre en porte 1 878 (census plus récent que le coffre : OUTDATED probable).
  Le MOC index annonce 17 notes `00_mocs` pour 18 fichiers mesurés (index antérieur à un MOC) : indice de projection non rejouée.
- **Déclencheur de régénération : UNKNOWN.** `forge_coffre_obsidian.py` n'a qu'un `main(argv)` (exécution manuelle ou appel externe) ;
  aucun cron, planificateur ni webhook dans le fichier, et la recherche (py/toml/json du worktree) ne trouve que ses deux tests NR
  et `organ_map_full.json`. Un appelant hors de ces types de fichiers n'est pas exclu : à ne pas lire « jamais ». Les 30_memoire
  (copies) expliquent probablement les liens morts (cibles non copiées).
- **Fiche exemple `00_mocs/moc_index.md` vs structure cible owner** : Mission **absente** ; Responsabilités **absente** ;
  Fonctionnement **absente** (compteurs + tableaux Dataview seulement) ; Relations **présente** (liste `[[…]]` vers les MOC/notes,
  sans type d'arête) ; Modules **présente** (listes par dossier) ; Contrats **absente** ; Défaillances connues **absente** ;
  Preuves **partielle** (`source`, `source_hash`, `updated` du 2026-11-19 ; pas de SHA de code ni de test). Bilan : 2/8 présentes,
  1 partielle, 5 absentes (un MOC n'est pas une fiche organe : à confirmer sur une fiche `10_organes`, non lue ici).
- Fraîcheur (code) : le coffre dépend du census (`generated_at` 2026-12-09) et d'un index de veille `H:`. Aucune ligne dans README/INDEX/CONTRIBUTING ne mentionne le coffre (grep nom du fichier
  non exécuté sur toute la doc : UNKNOWN ; le wiki 08 traite du « Vault » secrets, homonyme : **risque de confusion coffre-fort de secrets /
  coffre Obsidian**, OBSERVED sur les titres).
- Fiches de `30_memoire/` : copiées sous leur nom, donc leurs `[[liens]]` peuvent pointer des notes absentes ; non mesuré.

### 6.2 bis Opportunités (pistes, rien n'est adopté)
- Réutiliser `forge_docset_reader` (3 résultats, 4 000 car.) pour rattacher à chaque organe les docs externes pertinentes, en séparant
  « doc externe / doctrine adoptée / comportement observé ». Aucune connaissance externe ne devient doctrine sans validation owner.
- Réutiliser `forge_coffre_obsidian` (projection unidirectionnelle) : une fiche par organe avec frontmatter (organe, modules, SHA, date,
  statut), liens vers specs générées et matrice ; distinguer notes owner / générées. Pas de second système.

## 7. Plan de correction (par impact)
Réordonnancement après mesure : le coffre est lisible (0 orpheline, 99 liens morts) mais vieux de ~20 j et sans déclencheur connu ; la
régénération planifiée remonte donc avec P0. Chaque action est portée par un organe existant, aucun nouveau système.
**P0 bis — coffre vivant (outil : `forge_coffre_obsidian.py`, `loop_orchestrate`/superviseur existant)**
- Vérifier : identifier l'appelant réel (owner), puis rejouer la projection (le hash inchangé évite les écritures inutiles).
- Comprendre en profondeur : traiter les 99 liens morts (cibles de `30_memoire`) ; ajouter Mission/Contrats/Défaillances/Preuves aux fiches organe.
**P0 — fraîcheur + parcours contributeur**
- Comprendre : ajouter le bloc « Où est la vérité » et le parcours débutant ; unifier l'installation (une page, tableau par OS).
- Comprendre en profondeur : purger/renvoyer les chiffres de `ARCHITECTURE.md` ; clarifier l'ancien bloc de `CLAUDE_CADRAGE_LLM_EXTERNES.md`.
- Vérifier : lancer `forge_docs_chemins_morts` en lecture ; script de couverture organe→doc (census vs docs) ; lien de la matrice depuis README/CONTRIBUTING/INDEX.
**P1 — graphe Obsidian explicatif + contextualisation docsets**
- Docsets (`forge_docset_sync.py` / `forge_docset_reader.py`) : Vérifier : lire les versions autrement que par Info.plist ; Comprendre : étiqueter `provenance: externe` ; combler FastAPI, Pydantic, NumPy, SQLAlchemy si le flux existe (sinon documenter l'absence).
- Comprendre : fiches organe lisibles. Profondeur : liens organe↔module↔test↔spec. Vérifier : SHA et date de projection en frontmatter, contrôle de fraîcheur.
**P2 — documentation générée enrichie**
- Étendre l'extracteur (entrées/sorties, invariants, états dégradés, tests) en gardant la mention « constat, pas intention » ; échantillon ≥1 module/organe avec SHA de vérification.

## 8. Traçabilité et reliquat
- Révision après avis conseiller (A_CORRIGER) : ajout §3 bis (liens, couverture par organe), §6 (docsets, Obsidian). Pas de tag
  `v1.0-audit-draft` créé : « Aucune publication » interdit un tag public ; la traçabilité = ce fichier + commits du worktree de tâche.
- Corrections de précision : « 3/4 » du brouillon → les 4 documents d'entrée (README, CONTRIBUTING, INDEX, README_complet) ne
  citent pas la matrice CI/CD ; 2234 lignes d'INDEX est un chiffre de brouillon non re-vérifié (le script compte 2219 liens).
- **Preuve lot 2** : mesure `sandbox/consignes/mesure_docsets_coffre.md` du 2026-12-09 14:55 (docsets, coffre `<coffre>`), croisée avec
  `requirements.txt` et la lecture de `forge_coffre_obsidian.py`. Levés : présence/taille/date des docsets, état du coffre.
  Restent UNKNOWN : versions des docsets (Info.plist illisible), déclencheur de régénération du coffre, fiche `10_organes` type, usage réel des docsets sans dépendance.
- **Reliquat UNKNOWN (cause : hub, 4 sondes max/90 s)** : échantillon par organe (15), exécution de `forge_docs_chemins_morts`, requête `rag`. Protocole : UN script `run_job` unique en
  lecture seule produisant ces compteurs ; à relancer par l'owner ou une tâche dédiée.
