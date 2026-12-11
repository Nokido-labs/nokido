# Audit « Nokido oublie » — Option 4 (01/12/2026, nuit)

Décision owner du 01/12 soir (AskUserQuestion, option 4), complétée par le collage owner du 01/12 ~19 h 15
(Gate 0 bis : ingestion multi-LLM et triangulation git). Méthode : lecture seule, aucun LLM, chaque fait renvoie au job
qui l'a mesuré (`Nokido/sandbox/jobs/<job>.log`). Les quatre correctifs livrés pendant l'audit sont listés en §6.

Trois états partout : **OK / KO / ILLISIBLE**. Piège mesuré : `run_job` tourne sous le compte bac à sable, donc
`~/.claude` (réglages owner, transcriptions) y est **ILLISIBLE** (`PermissionError`), jamais « absent ».

---

## 1. Gate 0 — santé et continuité des émetteurs anti-oubli

| Émetteur | Câblage | Dernière émission | Verdict | Source |
|---|---|---|---|---|
| Capture des tours (`claude_capture` → `cli_capture_lib.record_turn`) | prouvé par l'effet (réglages owner illisibles depuis le bac) | 01/12 17:58Z, 1er tour 15:24Z (m2m.db) | **OK depuis 01/12 15:24Z** | job_cee2d97b90d9, job_796849bb21a3 |
| `forge_intent_verifier` (registre des demandes) | lanceur ILLISIBLE (introuvable par nom dans services.toml / config) | `demandes_verifiees.json` 22/11 23:58 (211 h) ; `demandes_owner_registre.json` 30/11 22:03 | **STALE** | job_cee2d97b90d9, job_2f3763810c99 |
| `hook_recon_first` | ILLISIBLE depuis le bac (hors périmètre lu) | `recon_first_state.json` frais (0 h) | **OK** (effet constaté) | job_cee2d97b90d9 |
| Census `organ_map_full.json` | producteurs : `forge_module_census`, `forge_module_cards`, `forge_organ_edges`… (21 écrivains) | 29/11 13:33 (53 h) | **STALE** | job_cee2d97b90d9, job_5f1d46b28265 |

### Fenêtre aveugle de la capture — exacte
- Destination historique : `RAG/embeddings.db` jusqu'à `807de8807` (06/09, bascule sur l'interrupteur m2m), puis
  `sandbox/m2m.db` (job_c9aa99025cc3).
- Comptage exact (`max/min(rowid)` couverts par `idx_agent_messages_method`, aucun balayage, job_796849bb21a3) :
  **%NOKIDO_DATA%\embeddings.db = 0 et RAG/embeddings.db = 0 `conversation.turn` de toute leur histoire** ; m2m.db : premier
  tour 2026-12-01T15:24:32Z. m2m.db garde ses messages depuis le 04/05 (aucune purge) : l'absence est réelle.
- `cli_capture_errors.log` (2 965 lignes) : tentatives en échec du 21/05 au 01/09 (« database or disk is full »,
  « database is locked ») — le code le chiffre : 2 964 tours perdus jusqu'au 01/09. Après le 01/09 : **aucune trace,
  ni tour ni erreur**, jusqu'au 01/12 → hook décâblé à une date **ILLISIBLE**.
- Verdict : la capture EN DIRECT n'a jamais conservé un tour owner avant le 01/12 15:24Z.

### Backfill possible ? Oui, partiellement, par une autre voie déjà en place
`forge_intent_verifier._enonces` (l.631) lit les **historiques ingérés** dans `rag_chunks`, familles `conv_*`
(conv_claude, conv_claude_m, conv_agy, conv_chatgpt…) et `agy*`, par plages de `idx_rag_source` avec `EXPLAIN`
obligatoire. La fenêtre aveugle de la capture n'est donc pas une fenêtre aveugle de la mémoire, **dans la mesure où les
transcriptions ont été ingérées** — couverture par jour non mesurée ici (prochaine mesure, §7).

---

## 2. Gate 0 bis — ingestion multi-LLM (réponse à la question du collage)

**Comment les conversations sont ingérées aujourd'hui** (mesuré, job_c6e55d245a64) : deux voies.
1. **Historiques** : exports/transcriptions ingérés dans la base RAG (`rag_chunks`, sources `conv_<surface>/<session>/…`),
   relus par `_enonces` et par `forge_intent_miner` (que réutilise `tools/forge_archaeology_conversations.py`).
2. **Direct** : capture des tours (`record_turn` → `agent_messages` de m2m.db, méthode `conversation.turn`) + spool des
   tours refusés, relus par `_enonces_captures` / `_enonces_du_spool`.

| Parade du collage | État dans le code | Verdict |
|---|---|---|
| 1. Rôles séparés (seul `user` crée une intention) | `_ROLES_OWNER = {user, human, humain, user_explicit}` (l.436) ; `_tours_owner` coupe au rôle suivant ; sessions d'exécuteur exclues (`_MARQUEURS_DELEGATION`) ; collages ChatGPT → « pistes » à part (`est_collage_chatgpt_web`) | **EN PLACE** |
| 2. Dédup inter-modèles (écho des copier-coller) | `cle_demande` = sha256 du texte normalisé (l.1630) : dédup **exacte** seulement ; aucun MinHash / shingles dans le vérificateur | **PARTIEL** — une citation retouchée compte deux fois |
| 3. Timeline UTC + `SUPERSEDED` | `_instant` convertit en epoch UTC (l.309-317) ; `_supersessions` (l.787) existe mais la dette `supersession_sans_emetteur` est ouverte depuis 98,8 j (PARTIEL, suspendu) | **PARTIEL** |
| 4. Triangulation git `[T, T+Δ]` | `forge_archaeology_conversations` croise intentions × couverture git × vestiges (IMPLEMENTED / PARTIAL / VESTIGE / NOT_FOUND) ; la couverture git de `forge_intent_miner` = mot-clef dans un message de commit, **sans fenêtre temporelle** | **PARTIEL** |

La table « Discours × Git × Code vivant » du collage recoupe les 4 états de `forge_archaeology_conversations` : il
manque la fenêtre `[T, T+7 j]`, l'état **Régression / Érosion** (committé puis disparu du code vivant, que VESTIGE
approche) et **Piste écartée** (`REJECTED`). À étendre dans ce module, pas à reconstruire.

---

## 3. Audit consolidé

- **hook_integrity --detail** (job_5f1d46b28265) : 15 câblages vérifiés OK ; 14 « CABLAGE ABSENT » et 9 « DORMANT »
  rapportés **depuis le compte bac à sable, qui ne lit que 2 réglages** → ILLISIBLES, pas prouvés absents
  (`claude_inbox_tick` est déclaré absent alors qu'il tourne à chaque prompt). 2 réglages du projet parent signalés
  ORPHELINS (hors périmètre lu, les éditer est sans effet). 37 services en pouls INCERTAIN, 19 DISABLED_BY_POLICY, 0 écart.
  → la mesure fiable doit tourner sous le compte owner (commande au tray).
- **forge_docs_chemins_morts** : plantait sans argument (corrigé, §6) ; après correctif (job_0de095e34b61) :
  908 pages, 358 références à instruire, **288 chemins MORTS** (surtout plans et passations d'avril–mai).
  En-tête demandé par l'owner : l'outil ne couvre **que les chemins de fichiers** — symboles, ports et variables
  d'environnement cités dans les docs ne sont PAS vérifiés.
- **forge_intent_verifier** : NON relancé — `--help` ne rend pas la main en 60 s (job_a5a377121b2e), il exécute au
  lieu d'aider ; à relancer en job sous son lanceur, une fois celui-ci identifié.

---

## 4. Archéologie git (90 j, job_003d66d1df81)

6 329 commits ; 21 commits de plus de 30 fichiers exclus du couplage.

**Points chauds** (nb commits × lignes) : `tools/ci_local.py` (1 453 commits, 9 382 l.) écrase tout, puis
`forge_task_executor` (446, 13 479 l.), `forge_mcp_registry` (185, 12 018 l.), `nokido_hub` (118), `forge_resource_manager` (113).

**Couplage temporel** : `ci_local.py` est dans 13 des 17 premières paires (conf. 0,20–0,51) — c'est un **point
d'enregistrement** (liste des NR) touché à chaque livraison, pas un couplage de conception ; il masque les vrais couplages.
Couplages forts hors ci_local : `forge_dist_publish` ↔ `test_outils_publication_effet_nr` (conf. 0,80),
`forge_task_executor` ↔ `test_agy_worktree_et_effet_nr` (0,83).

**Découvrabilité** : 1 538 `forge_*.py` (app/ + tools/) ; 220 sans commit depuis 90 j ; **145 gelés sans import
statique entrant** ; dont **14 jamais cités nulle part** (ni import, ni chaîne) : 9 `forge_patch_*` de juin–juillet
(patchs ponctuels appliqués), `forge_env_recomment_openrouter`, `forge_jepa_finetune_colab`, `forge_swe_smoke_launch`,
`forge_swe_smoke_restart`, `forge_swebench_detach`. Borne : les imports dynamiques ne sont pas vus → « sans import
statique », jamais « orphelin prouvé ».

---

## 5. Dérives candidates à devenir des gardes exécutables (décision owner)

| # | Dérive mesurée | Garde proposée |
|---|---|---|
| G1 | Capture muette 3 mois sans alerte | sonde de fraîcheur : 0 `conversation.turn` depuis 24 h alors que des sessions ont tourné → alerte au démarrage |
| G2 | intent_verifier figé 9 jours | fraîcheur de `demandes_verifiees.json` > 72 h → ligne d'alerte (même patron que la dette veille) |
| G3 | Census figé 53 h | recensement au-delà de 48 h → relance par l'organe propriétaire |
| G4 | Audits des hooks faux depuis le bac | `hook_integrity` refuse de conclure ABSENT hors compte owner (ILLISIBLE) |
| G5 | Écho inter-LLM | dédup quasi-exacte des énoncés (le MinHash/LSH de la voie déterministe veille existe déjà) |
| G6 | Triangulation sans fenêtre | fenêtre `[T, T+7 j]` + états Régression et Piste écartée dans `forge_archaeology_conversations` |

---

## 6. Correctifs livrés pendant l'audit (rien poussé)

| Commit | Objet | Preuve |
|---|---|---|
| `fd1ae3687` | seuils cos de la barrière de domaine recalibrés (0,52 / 0,585) sur 29 veilles étiquetées | NR 36 verts job_f7e41c86047b |
| `13a8c0714` | capture : un tour à surrogates isolés n'est plus perdu sans trace (perte mesurée 01/12 15:33Z) | rouge job_2280d3f0fb79, vert job_58e9da42b754 |
| `b47443b9a` | introspect : un domaine rogné par le budget reste noté — le garde cognitif refusait 3 fois après introspect + sweep. **Effectif après restart du hub.** | rouge job_d74cd59a2b3c, vert job_dbc937d340fc |
| `4c1a2f55b` | chemins_morts : ellipse = EXEMPLE, dossier illisible = ILLISIBLE, plus de plantage | rouge job_df65ef52544c, vert + outil réel job_0de095e34b61 |

**Rouge préexistant, hors de ces correctifs** : `test_gate_cognitif_consultation_vue_nr::test_introspect_nommant_module_existant_accepte`
est refusé aussi avec l'introspect de HEAD (job_3c41a9c87ee7). Il exige qu'une question qui *nomme* un module couvre son
domaine ; la doctrine écrite dans `noter_consultation` (revue Codex 17/10, CONFIRMÉ) dit l'inverse : seuls les domaines
RENDUS comptent. → trancher : corriger le test, ou revenir sur la doctrine.

---

## 8. Évaluation complète du collage Gemini web (01/12 17:34Z) — rattrapage

Faute reconnue : la partie 3 avait été refaite à la main d'après une fiche « verbatim condensé » qui avait perdu les
OUTILS proposés. Ci-dessous, chaque proposition des deux réponses collées, vérifiée (dépôts : API GitHub publique,
job_0746c388f0eb ; corps : job_6a1a07282eea ; RAG : aucune veille antérieure sur ces outils). Rien n'est installé.

### 8.1 Outils proposés

| Outil | Vérifié | Ce qu'il apporte EN PLUS de l'existant | Coût / risque | Verdict proposé |
|---|---|---|---|---|
| **tach** (tach-org) | MIT, Rust, 2 880★, actif 10/2026 | frontières d'organes **exécutées** (`tach check` en pre-commit/CI) : `__FORGE_COLOR__` déclare l'organe mais rien n'interdit un import entre organes ; `.import_baseline` est **vide (0 Ko)** | pip (roue Rust) ; écrire `tach.toml` pour 88 `app/agent_*` + organes | **OUI, en observation d'abord** (gate non bloquant le temps de mesurer son bruit) |
| **import-linter** | BSD-2, 1 280★, actif | contrats en couches dans pytest, pur Python | recouvre tach | alternative à tach, pas les deux |
| **vulture** | MIT, 5 018★, actif | code mort au niveau **fonction** (mon audit s'arrête au module) | pip, pur Python, lecture seule | **OUI** (bac à sable) |
| **radon** | MIT, 2 046★, dernier push 10/2024 | complexité cyclomatique → vrai « churn × complexité » (j'ai fait churn × lignes) | pip, stable mais peu entretenu | **OUI** (bac à sable) |
| **Code Maat** | Clojure, 2 657★, dernier push 07/2025, licence non déclarée par l'API (ILLISIBLE) | entropie des commits, âge du code, couplage par auteur, au-delà de mon script | JVM **absente** → via image Docker dans le bac, sans installer de JVM sur l'hôte | **PEUT-ÊTRE** : seulement si le couplage maison s'avère insuffisant |
| **strata** (nikhilcherry) | MIT, Python, **0★**, un seul auteur, 10/2026 ; code relu : 14 fichiers, zéro dépendance, seul appel externe `git` (job_58ef656833d4) | **couplage CACHÉ** (co-changements SANS import entre les fichiers, ce que mon couplage pollué par ci_local ne sépare pas), fossiles (inactifs ET importés par rien), cycles d'import (Tarjan), chaleur imbrication × changements récents ; sortie `--json` | auteur unique → épinglé sur `c2081d5b`, exécuté hors réseau en bac | **OUI en bac** (verdict corrigé après relecture du README, demande owner) |
| **strata** — mesures réelles | job_c963792625ad, job_042f1ebfe184 | — | **2 échecs** : rc=137 à 6,2 Go (1 an), puis rc=137 à 3 Go (90 j, exclusions) ; AUCUN artefact | **ÉCARTÉ** (pas à l'échelle de Nokido) ; sa valeur — le couplage caché — recalculée par tach + git (§8.1 bis) |
| **Strata** (strata-org ; lien évoqué puis écarté par l'owner : la cible était nikhilcherry/strata) | Apache-2.0/MIT, Lean 4, 307★, origine Amazon, actif (push 01/12) | **autre outil** : plateforme de VÉRIFICATION FORMELLE (dialectes, langage intermédiaire Laurel, frontal Python compilé vers Laurel puis SMT cvc5/z3). Pas d'archéologie git ; mais rejoint le chantier « Lean 4 arbitre formel » : prouver des invariants critiques au lieu de les écrire en .md | Lean 4 + cvc5 + z3 (+ JDK pour certains tests), « breaking changes » annoncés, doc du frontal Python introuvable (lien mort) | **pas pour cet audit** ; candidat pour le chantier Lean : essai en bac sur UN invariant Python court |
| **spec-drift** (chenhz01) | **404 : n'existe pas** | — | proposé par Gemini comme outil « à déployer immédiatement » | **ÉCARTÉ (hallucination du collage)** ; l'idée (4 signaux déterministes spec↔tests) reste valable, à porter dans intent_verifier |
| **serena** | 31 874★, licence NOASSERTION | navigation par symboles via LSP | recouvre le hub (`get_file_skeleton`, `read_function_body`, `introspect`, graphe 1 907 nœuds) ; licence floue | **NON** (doublon) |
| **codebase-memory-mcp** / **CodeGraphContext** | MIT, 49 444★ / 4 465★ | graphe de code persistant exposé en MCP | recouvre `forge_graph_ppr` + introspect | **NON** ; banc comparatif possible plus tard |
| **beads** | MIT, Go, 29 285★ | mémoire de tâches anti-amnésie, lien `discovered-from` | système PARALLÈLE à tasks.db / tableau noir / dettes (interdit par la constitution) | **NON** ; transposer `discovered-from` dans tasks.db |
| **OpenSpec** / **spec-kit** | MIT, 76 181★ / 153 306★ | cycle SDD, deltas ADDED/MODIFIED/REMOVED | change le processus entier | **NON en bloc** ; reprendre le format delta pour le registre des demandes |

### 8.1 bis Mesures en observation (accord owner 01/12 ~19 h 40 ; venv jetable `C:/tmp/outils_archeo_venv`, job_f9c25a5feb0f)

- **tach 0.35.3** (sur une COPIE des .py, aucune écriture dans le dépôt). **Premier passage FAUX** (job_f9c25a5feb0f :
  194 arêtes, « 8 cycles ») : tach ne résolvait pas le style d'import dominant de Nokido, `from nokido_agent.app.forge_X`
  (1 102 occurrences dans 300 fichiers d'app/, job_26e7cbbb80c3), ni les imports à plat → ~6 % du graphe vu.
  **Passage canonique** (job_351a5c5e5d44, copie `C:/tmp/tach_bac2`, imports réécrits `nokido_agent.app.X → app.X`,
  à plat → app/ ou tools/) : 2 019 modules, 3 368 arêtes, « 321 modules en cycle » — chiffre lui aussi FAUX d'une
  unité : la ligne d'aide de tach (« unset 'forbid_circular_dependencies' ») était comptée comme un module.
  **Mesure de référence** (outil intégré, `forge_module_wiring.py --tach`, job_d0d562660a68) : 2 019 modules,
  **3 332 arêtes, 286 modules dans des cycles d'import** ; cliquet fixé à 286. Adopté (décision owner) : copie
  canonisée (aucun codemod, règle owner 09/09), venv `sandbox/venvs/archeo`, observation.
- **Couplage CACHÉ** (la valeur que promettait strata ; job_fe72be0f2fce : graphe canonique × co-changements git 90 j,
  commits > 30 fichiers, ci_local et tests exclus) : 24 paires co-modifiées ≥ 5 fois, **20 expliquées par un import,
  4 cachées** : `nokido_launcher` ↔ `nokido_tray` (10, conf. 0,53), `nokido_hub` ↔ `nokido_tray` (7),
  `forge_install_prerequis` ↔ `forge_install_acceptance` (6), `forge_composants` ↔ `forge_install_acceptance` (6, conf. 0,55)
  — liées par un protocole (fichiers, commandes), pas par le code : là où un agent oubliera la seconde édition.
- **radon 6.0.1** : **964 fonctions de rang D à F** (616 D, 185 E, **163 F**). Vrai « churn × complexité » (90 j) :
  `ci_local._main_impl` cc **218** × 1 451 commits, `forge_task_executor` (cc 112 × 446), `forge_mcp_registry._handle_run_brut`
  (cc 124 × 185), `forge_resource_manager` (108 × 112). Fonctions les plus complexes : `forge_ui_campaign.run` (210),
  `forge_roadmap_keeper.vagues` (153), `forge_llm_router.call_cascade` (143), `forge_dispatch_ai.dispatch_ai` (133).
- **vulture 2.16** (confiance ≥ 80 %) : 85 éléments seulement (49 imports, 31 variables inutilisées), dominés par
  **`app/backups/auto_boot_*.py`, des copies de sauvegarde rangées DANS `app/`** (bruit pour tout agent qui lit app/).
  Mesure utile à refaire à 60 % en excluant les sauvegardes.
- **vulture ≥ 60 %, sauvegardes exclues** (job_89ac786053db, brut `C:/tmp/vulture60_obs.txt`) : 2 452 éléments sur
  797 fichiers, dont **2 387 à 60 %** = surtout FAUX POSITIFS (routes FastAPI/MCP, handlers enregistrés par
  décorateur ou par nom : vulture ne voit pas l'appel). Un « unused function » à 60 % n'est donc **jamais** une preuve
  de mort (`INCERTAIN`, pas `NON`). Signal fiable = **65 éléments à 90-100 %** : 29 imports, 31 variables (presque
  toutes des PARAMÈTRES ignorés, compat d'API), et **5 défauts de logique à vérifier** :
  `tools/fast_test_runner.py:346` et `tools/forge_epistemic_daemon.py:994` (`if` insatisfiable),
  `tools/forge_ping_monitor.py:335` et `app/legacy/scoring.py:544` (code inatteignable),
  `tools/forge_purge_redteam_runtime.py:304` (condition redondante) ; plus `app/forge_graph_rag.py:308` (paramètre
  `query_embedding` ignoré : la recherche n'utiliserait pas l'embedding reçu ?).
- **hash AST des `app/agent_*`** (fonctions ≥ 5 lignes, nom et docstring retirés) : 425 fichiers, 940 fonctions,
  **9 groupes ×83-85 = 753 copies en trop**. Les 85 agents métier sont un GABARIT recopié (`main`, `mcp_server.root/
  mcp_endpoint/mcp_sse_endpoint/run_server/event_stream`, `mcp_stdio.run_stdio_loop`, `agent_core.ping/get_tools`) :
  un correctif du transport MCP doit aujourd'hui s'appliquer 85 fois. Factorisation dans une base commune = décision
  owner (non engagée).

### 8.2 Méthode proposée (réponse 1) — couverture réelle

| Proposition | État dans Nokido / cet audit |
|---|---|
| A. graphe d'imports **depuis les vrais points d'entrée** | **MANQUANT** : j'ai compté les imports entrants, pas l'atteignabilité depuis les entrypoints |
| A. vulture + radon + hash AST des 88 `app/agent_*` | **FAIT 01/12** (§8.1 : radon, vulture 80 % puis 60 % hors sauvegardes, hash AST : 85 agents = gabarit ×85) |
| B. `pytest --cov` → fichiers à 0 % | **NON FAIT** : coverage/pytest-cov présents, mais une suite complète = CI complète → **GO owner requis** |
| B. registre MCP réel vs disque | PARTIEL (hook_integrity, capability contracts hors v1) |
| C. churn × complexité / co-changements / gelés | FAIT en version maison (§4), complexité remplacée par lignes |
| C. commits `revert/workaround/WIP/hack/disable` | **NON ANALYSÉ** : 287 commits trouvés (filtre bruité : « disable » attrape « politique ») |
| Intent Ledger + statuts PROVEN/PARTIAL/DORMANT/GHOST | PARTIEL : intent_verifier + registre + crosswalk ; GHOST ≈ chemins morts (288) |
| Cristalliser en gardes (semgrep, tests AST) | PARTIEL : `.semgrep/*.yml` présents mais **semgrep absent de l'environnement** (exécution des règles d'or ILLISIBLE) ; `.import_baseline` vide |
| Passe 2 doc ↔ code (symboles, ports, env) | PARTIEL : chemins seulement |
| Passe 3 contradictions entre CLAUDE/GEMINI/AGENTS/RULES/SKILL | **NON FAIT** |
| Balises `# INTENT[ID]` + hook | NON FAIT (existence d'une convention équivalente non vérifiée) |

## 9. Mesures suivantes (complétées)
1. Couverture par jour des familles `conv_*` dans `rag_chunks` (plages d'index, EXPLAIN) → fenêtre aveugle réelle de la mémoire.
2. hook_integrity et câblage de la capture relus **sous le compte owner** (commande tray).
3. Lanceur de `forge_intent_verifier` identifié, puis relance en job.
