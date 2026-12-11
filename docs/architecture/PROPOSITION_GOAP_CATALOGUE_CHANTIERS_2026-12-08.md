# Proposition — GOAP « par chantier » : catalogue d'actions à effets prouvés

Statut : PROPOSITION (document seul, aucun code de production). Demande owner du 07/12 ~21 h.
Principe directeur : **un effet n'est pas ce que l'action dit avoir fait, c'est ce qu'un capteur lit sur un artefact.**
`UNKNOWN` n'est pas `NO` : une source muette ne prouve rien (RULES_SHARED).

## 0. Limites de cette lecture (dites, pas supposées)

- `tools/forge_retrieval_sweep.py goap` : **introuvable** (le préchargement le signale). Aucun balayage RAG n'a été fait,
  conformément à l'interdit ; la lecture est directe, par chemin::fonction.
- `consigne_enquete_tmp_qui_ecrit_ou.md` : absente du worktree, lue dans l'arbre principal sous
  `sandbox/consignes/`. Le §2.2 suit son texte.
- Le bilan de `run_job` n'a été lu que dans l'aiguillage (`app/forge_mcp_registry.py`, `act == "run_job"` l. 5828) ; le
  schéma exact de `job_status` est `UNKNOWN` ici (voir §4, lot 1 : première chose à mesurer).

## 1. Ce que l'existant porte déjà

| Brique (chemin::fonction) | Ce qu'elle porte déjà | Ce qui manque au besoin |
|---|---|---|
| `tools/forge_goap_hub_bridge.py::Action` / `Goal` / `GOAPPlanner._astar` | Action = nom, coût, préconditions, effets, `hub_tool`, `capteur` (l. 49-60). A* à refus nommés (`REFUS_*`). | Pas de **rôle**, pas de **surface autorisée** ; les effets sont des booléens sans nature de preuve. |
| `…::_fait_prouve` / `_satisfait` (l. 100-107) | **Tri-état en liste blanche** : seul un `bool` mesuré satisfait une précondition ; `UNKNOWN`/absent jamais. C'est déjà la doctrine voulue. | À étendre du fait au **prédicat typé sur artefact**. |
| `…::GOAPPlanner._mesurer` + `poursuivre` (l. 545-617) | Le point clé : « REQUESTED n'est pas ACHIEVED ». Après exécution, le **capteur** mesure ; clés réservées `__en_cours__`, `__echec__`, `__illisible__` ; un effet non mesuré compte comme échec, pénalité `PENALITE_ECHEC`, replanification bornée (`max_replans`). **Mais** : sans capteur, `etat.update(a.effects)` (l. 606-607) — l'effet est *supposé*. | Rendre le capteur **obligatoire** dans le catalogue de chantier (l. 606-607 = la porte par où l'affirmation entre). |
| `…::action_deleguee` (l. 662) | Action exécutée par `task assign` (agent, consigne, `contrat`, `capteur`). C'est le moule de « un LLM exécute ». | Le rôle `executeur` y est implicite ; planificateur et juge absents. |
| `…::read_task_scorecard` / `route_next_action` (l. 673-724) | Un **juge** existe : `Scorecard` → `close/refine/ban_and_retry/judge` ; absence de scorecard → `judge`. | Pas rattaché au catalogue comme action de rôle `juge`. |
| `tools/forge_goap_workflow.py::capter_etat`, `capter_*`, `actions_workflow`, `plan_workflow` | **Le modèle à imiter** : capteurs en lecture seule (`_ro` = SQLite `mode=ro`), tri-état, `capter_brouillon` lit le fichier et exige `chunks_lus>0` (pas le rc), invariant « `decisions_owner` jamais effet d'une action », arrêt nommé `ATTENTE_DECISION_OWNER`. | Catalogue figé sur le flux **veille** ; pas de notion de chantier. |
| `app/forge_goap.py::GoalPlanner`, `PlanTree`, `persist_plan`, `tasks_to_plan` (l. 285, 156, 320, 1353) | Plan hiérarchique LLM + garde `_valider_plan_strict`, `plafonner_plan`. Ancrage `_but_catalogue` (l. 240) → `plan_workflow`. | Plan LLM libre ≠ catalogue prouvé : à ne pas confondre (voir §3, planificateur). |
| `app/forge_mcp_registry.py::handle_task_assign` (l. 7836), `_poser_contrat_livrable` (l. 543), `_normaliser_depend_de` (l. 626) | `depend_de=[ids]` : dépendances = **préconditions de tâches**. `contrat` `{type: commit\|fichier\|tests_verts\|aucun, chemins}` écrit en `[LIVRABLE_CONTRAT]` : c'est déjà un **prédicat de livrable déclaré**. Écriture bornée aux chemins du contrat (l. 4412). | Le contrat est jugé par le juge de tâche, pas relu comme fait GOAP. Effet de `task.done` ≠ artefact lu. |
| `run_job` (`app/forge_mcp_registry.py`, `act == "run_job"` l. 5828 ; `app/forge_job_runner.py::launch_job`, `admettre_lancement`) | Job détaché, `job_id` immédiat, reprise par `job_status` (état sur disque), admission par lane. | Le `rc` seul ne dit rien : il faut lire le **bilan** (§3). |
| `tools/forge_merge_gate.py::verifier_livraison` (l. 886), `oracle_gele` (l. 694), `evaluer`/`merger` (l. 149/199), `pre_revue` (l. 809) | **Le meilleur précédent d'effet prouvé** : verdict `nokido.delivery-verdict/1`, fichiers nommés **lus au sha** (`git show`), tests pris à la **BASE** (`tests/` protégé), `PASS` seulement si la suite a tourné et passe, liste de tests vide refusée, `UNKNOWN`/`TIMEOUT`/`INVALID`/`SUITE_INCOMPLETE` distincts, `promotion: NOT_ATTEMPTED`. | À réutiliser **tel quel** comme capteur `nr_vert`/`commit_livre`, pas à réécrire. |
| `app/forge_chain_executor.py::ChainExecutor` (l. 325) | Orchestration de **chaînes de veille** (nœuds `agent_chain_nodes`, `_clore_job_si_chaine_terminee`, `_arreter_chaine`, `_marquer_stalled`). Porte la **reprise/stall/arrêt**. | Spécifique veille (crawl, RAM, docker) ; pas un exécuteur générique de chantier. Ne pas le généraliser : le planificateur reste `GOAPPlanner`. |

**Constat.** Le *mécanisme* est déjà là (tri-état, `capteur`, `__illisible__`, `poursuivre`, `action_deleguee`, contrat de
livrable, verdict de livraison). Ce qui manque est de **le rendre obligatoire et typé** pour un catalogue par chantier :
(a) l'effet est un prédicat sur artefact, (b) le capteur n'est jamais optionnel, (c) rôle et surface sont déclarés.

## 2. Schéma d'une action de chantier

Une action de chantier **enveloppe** `Action` (pas de modification de `gb.Action`) :

```
ActionChantier
  nom            str                      # unique dans le chantier
  cout           int                      # unité = coût GOAP existant (1..5), plus PENALITE_ECHEC mesurée
  pre            {fait: bool}             # faits mesurés ; jamais d'affirmation d'une autre action
  effets         {fait: Preuve}           # chaque effet = UN prédicat sur UN artefact (ci-dessous)
  role           planificateur|executeur|juge|owner
  surface        {ecrit: [chemins], lit: [chemins], outils: [hub_tool]}   # = contrat de livrable existant
  executeur      hub_tool + hub_args      # ex. task assign / run_job / governed_edit
```

`Preuve` (le prédicat vérifiable) :

```
Preuve
  fait       str                          # clé d'état, ex. "lot3_commit"
  artefact   (type, ref)                  # commit:<sha|motif> | fichier:<chemin> | nr:<tests@base> | job:<job_id>
  predicat   str                          # nommé, de la liste fermée ci-dessous
  attendu    valeur
  lecteur    callable lecture seule       # rend True | False | UNKNOWN, ne lève jamais
```

Liste fermée de prédicats (chacun lit l'artefact, jamais le `rc`) :

| Prédicat | Lecture | Précédent à réutiliser |
|---|---|---|
| `commit_contient(sha, fichiers)` | `git rev-parse --verify sha^{commit}` + `git show sha:chemin` | `verifier_livraison` l. 907-919 |
| `fichier_ecrit(chemin, marqueur)` | le fichier existe **et** contient le marqueur (non vide) | `capter_brouillon` (`chunks_lus>0`) |
| `nr_vert(tests, base)` | verdict `PASS` du `delivery-verdict/1` (suite exécutée, tests pris à la base) | `verifier_livraison` / `oracle_gele` |
| `job_bilan(job_id, champ, attendu)` | lecture de l'état disque du job (bilan structuré), **pas** son `rc` | `job_status` (schéma à mesurer, lot 1) |
| `tache_livree(task_id)` | `tasks.db` en `mode=ro` : `done` **et** contrat de livrable relu sur l'artefact | `capter_chantier`, `_ro` |

**Rôles LLM** (qui planifie / exécute / juge) :

- **planificateur** : `GOAPPlanner` A* **sur le catalogue** (déterministe). Un LLM ne planifie que par `plan_relu`, déjà
  encadré : « le conseiller conseille, A* décide ». Un LLM ne crée **jamais** une action ni un fait hors catalogue.
  Distinct de `forge_goap.py::GoalPlanner` (plan LLM libre) qui **n'est pas** la source du plan prouvé.
- **exécuteur** : agent délégué par `action_deleguee` / `task assign` sous `surface` bornée (écriture = chemins du
  contrat). Il ne déclare aucun effet ; son `OK_DONE` dit « tentative finie » (décision owner 21/10, `verifier_livraison`).
- **juge** : `route_next_action` (scorecard) pour la qualité ; `verifier_livraison` pour l'acceptation. **Jamais** le
  même agent que l'exécuteur de l'action jugée (invariant à tester).
- **owner** : geste non automatisable (`decisions_owner`) → arrêt `ATTENTE_DECISION_OWNER`, comme `plan_workflow`.

**Fiche mémoire réduite à une ligne-pointeur** : l'état d'un chantier vit dans l'artefact + le journal du plan
(`persist_plan`, `_log_action`, traces `record_trajectory_step`). La fiche mémoire ne contient que :
`chantier <nom> : catalogue=<chemin::fonction> ; etat=capter_etat_chantier("<nom>")` — le **pointeur**, jamais l'état.

**But d'un chantier** : un `gb.Goal(name, priority, preconditions, effects)` existant. Ses `effects` sont des faits
prouvés par une `Preuve`. L'état initial est **mesuré** par tous les lecteurs avant le premier plan : un lot déjà livré
n'est pas rejoué.

### 2.1 Chantier « Atlas vivant » (lots 1-6, `1809eeaee` → `0b4329e10`)

Lots réels, lus dans `git log` (24 commits). Je mappe un lot à ses commits-jalons ; le découpage fin en 6 lots est
une **lecture** de l'historique, pas une source déclarée (`UNKNOWN` quant à la numérotation officielle, sauf « lot 6 » cité
dans `098b96866`/`2e0c130f5`).

| Action (lot) | Pré | Effet = prédicat sur artefact | Preuve (commit-jalon) | Rôle |
|---|---|---|---|---|
| `sites_appel` (1) | — | `commit_contient` sites d'appel v2 (`330934758` suit `1809eeaee`) + `nr_vert` du NR callgraph | `1809eeaee`, `330934758` | exécuteur / juge |
| `raccorder_sources` (2) | `sites_appel` | `commit_contient` `389741570` (actes_agents, mcp_clients, contenu exclu) | `389741570` | exécuteur |
| `atlas_communications` (3) | `raccorder_sources` | `commit_contient` `8eddea4b4`, `7da69da18` ; `fichier_ecrit` du livrable CLI `--communications` | `8eddea4b4`, `7da69da18`, `1b1a9de33` | exécuteur |
| `page_explorer` (4) | `atlas_communications` | `commit_contient` `be96d0c28` (page autonome, cytoscape vendorisé) | `be96d0c28` | exécuteur |
| `audit_atlas` (5) | `page_explorer` | `fichier_ecrit` `1b00ba80e` (audit) | `1b00ba80e` | juge |
| `retrait_v1` (6) | `audit_atlas` | `commit_contient` `098b96866`, `2e0c130f5` ; `nr_vert` ; **négatif prouvé** : `fichier_ecrit` *absent* du scanner v1 | `098b96866`, `2e0c130f5` | exécuteur / juge |
| `vues_passives` (6) | `retrait_v1` | `commit_contient` `b36c28eca` (n8n/Node-RED + validateur) | `b36c28eca`, `505719761` | exécuteur |
| `greffe_page` (suite) | `page_explorer` | `commit_contient` `c50692e9b`, `0b4329e10` ; `nr_vert` | `0b4329e10` | exécuteur |

But : `Goal("atlas_vivant_livre", 1, {}, {"greffe_page_commit": True, "retrait_v1_commit": True,
"vues_passives_commit": True, "atlas_nr_vert": True})`. Pré-conditions du but : aucune ; celles des actions sont dans
la table. Les `fix(...)` intercalés (`1b1a9de33`, `244b98ad7`,
`0a495ed5e`, `8cfe7d670`, `d67d840d7`) sont des **réparations de preuve** : ils illustrent pourquoi l'effet doit être
relu — un lot « fini » dont l'artefact était faux. Les commits `docling`/`supervisor`/`rag_store` du même intervalle sont
**hors chantier** (intercalés) : le capteur filtre par fichiers nommés, pas par plage de sha.

### 2.2 Chantier « enquête C:/tmp » (consigne_enquete_tmp_qui_ecrit_ou.md)

Livrable unique R = `docs/audits/ENQUETE_TMP_QUI_ECRIT_OU_2026-12-08.md`, commité en branche `tache/*`. R n'a pas été
trouvé dans l'arbre principal à la rédaction ; son existence sur une autre branche est `UNKNOWN`. Entrée de la
consigne : mesure `job_ea10c8684603` (13 694 Mo, 360 081 fichiers).

| Action | Pré | Effet = prédicat sur artefact | Rôle |
|---|---|---|---|
| `resumer_organes` | — | `fichier_ecrit(R)` : couverture et manques de `forge_audit_copies_hors_depot.py`, `forge_log_retention.py`, `cleanup_stale_jobs_20260708.py`, en chemin::fonction | exécuteur |
| `cartographier_ecrivains` | organes résumés | `fichier_ecrit(R)` : chaque ligne porte fichier:ligne, sous-dossier, compte (ou `ILLISIBLE`, jamais vide), nature | exécuteur |
| `classer_20_dossiers` | carte écrite | `fichier_ecrit(R)` : 20 lignes classées RÉGÉNÉRABLE / SAUVEGARDE / INCONNU, chacune avec preuve ou `ILLISIBLE` | exécuteur |
| `proposer_regle` | inventaire classé | `fichier_ecrit(R)` : règle de placement, **un** organe existant à étendre, son NR | exécuteur |
| `livrer_rapport` | règle proposée | `commit_contient(sha, [R])` et diff du commit limité à R | exécuteur |
| `juger_rapport` | rapport commité | verdict d'un autre agent sur un échantillon de lignes relues au fichier:ligne (ajout proposé, hors consigne) | juge |
| `decider_nettoyage` | rapport jugé | arrêt `ATTENTE_DECISION_OWNER` : tout nettoyage est un choix owner | owner |

But : `Goal("enquete_tmp_livree", 1, {}, {"rapport_commite": True, "diff_limite_au_rapport": True,
"compte_rendu_complet": True})`. `compte_rendu_complet` se lit sur `task result` : sha, nombre d'écrivains, Mo par classe.

Le prédicat `diff_limite_au_rapport` (à ajouter à la liste fermée) prouve la surface **du dépôt** seulement. Il ne prouve
pas l'interdit « aucune suppression ni déplacement dans C:/tmp », qui reste `UNKNOWN` sans capteur du système de
fichiers : il doit être tenu par la surface autorisée de l'exécuteur.

`fichier_ecrit` avec un simple marqueur ne suffit pas ici : le lecteur doit compter les lignes et refuser les cases vides.

## 3. Comment un effet se prouve — et ILLISIBLE

Règle unique : **le lecteur lit l'artefact ; le `rc` d'un job ou d'un agent n'est jamais un effet.**

1. L'exécuteur termine (`OK_DONE` = tentative finie, pas acceptation).
2. `GOAPPlanner._mesurer` appelle le `lecteur` de chaque `Preuve` de l'action, en lecture seule (`_ro`, `git show`).
3. Seul un `bool` mesuré entre dans `etat`. Pré-conditions des actions suivantes = `_fait_prouve` (liste blanche).
4. `nr_vert` lit le verdict JSON écrit par `verifier_livraison` (paramètre `sortie`) pour le même `commit_sha` ; le
   capteur ne relance pas la suite. `PASS` seulement si elle a tourné ; aucun test collecté (rc 4 ou 5) donne
   `SUITE_INCOMPLETE`. Les tests venant de la **base**, un NR créé par le commit jugé demande un traitement à part
   (comportement d'`oracle_gele` sur ce cas non lu : `UNKNOWN`).
5. Un `job_bilan` lit l'état disque du job : `rc 0` + bilan absent/incomplet = `UNKNOWN`.

**ILLISIBLE** (artefact absent, base verrouillée, git muet, JSON cassé, lecteur qui lève) :

- le lecteur rend `UNKNOWN` ; aujourd'hui `_mesurer` ne pose `__illisible__` (l. 553) que si le capteur **lève**. Le
  capteur composé doit donc poser lui-même `__illisible__` avec le motif quand un lecteur rend `UNKNOWN` ;
- l'effet n'est pas établi, l'action est comptée en échec (`echecs[nom] += 1`, coût +`PENALITE_ECHEC`) ;
- **limite de l'existant** : `poursuivre` replanifie et **réexécute** l'action si elle reste la seule voie, jusqu'à
  `BORNE_REPLANS`. Pour une délégation coûteuse, le catalogue de chantier appelle donc `poursuivre(max_replans=0)` :
  un seul essai, puis arrêt ;
- le motif du lecteur reste dans le `journal` du bilan, remonté à l'owner. Un arrêt propre `ILLISIBLE_<fait>`, sans
  réexécution, demanderait de modifier `forge_goap_hub_bridge.py` : lot suivant. Jamais d'`ATTEINT` par défaut.
- Distinct de `False` : `False` = « lu, et ce n'est pas là » (on peut replanifier l'action) ; `UNKNOWN` = « non lu »
  (on ne sait pas, on ne conclut pas). Les deux ne satisfont aucune précondition.

## 4. Plus petit premier lot implémentable

Étendre `tools/forge_goap_workflow.py` (la brique existante), sans toucher `forge_goap_hub_bridge.py` :

1. **`Preuve` + 3 lecteurs** (`commit_contient`, `fichier_ecrit`, `nr_vert` lu sur le verdict de `verifier_livraison`), lecture seule,
   tri-état, ne lèvent jamais. ~70 lignes.
2. **`ActionChantier.vers_action()`** : produit une `gb.Action` dont le `capteur` est composé des `lecteur` de ses
   `Preuve`, et **refuse** (`ValueError`) toute action sans `Preuve` (ferme la porte de `etat.update(a.effects)`, l. 606-607). ~30 lignes.
3. **Catalogue d'essai** `actions_chantier("atlas_vivant")` limité à 3 actions (`sites_appel`, `atlas_communications`,
   `greffe_page`) — rôles déclarés en métadonnée, pas encore appliqués. ~25 lignes.
4. **Hors lot** (lots suivants) : `job_bilan` (schéma `job_status` à mesurer d'abord), rôle `juge` ≠ `executeur`,
   chantier « enquête », fiche ligne-pointeur.

Taille : **≈ 125 lignes dans 1 module existant + 1 NR**, 0 fichier critique touché (à confirmer : `governed_edit` dira
si `tools/forge_goap_workflow.py` l'est ; sinon dérogation `allow_critical` à demander).

NR `tests/nr/test_goap_chantier_nr.py` (ROUGE d'abord, sur dépôt git temporaire, sans RAG ni `RAGEngine`) :

1. `commit_contient` : sha réel + fichier présent → `True` ; fichier absent du commit → `False` ; sha inexistant → `UNKNOWN`.
2. `fichier_ecrit` : fichier avec marqueur → `True` ; fichier vide → `False` ; chemin absent / illisible → `UNKNOWN`.
3. `nr_vert` : suite verte → `True` ; 0 test collecté → pas `True` (`SUITE_INCOMPLETE`) ; rc 0 sans verdict → `UNKNOWN`.
4. **Anti-affirmation** : une action dont l'exécuteur rend `ok=True` mais dont l'artefact manque **n'établit pas** son effet
   et le plan suivant ne la tient pas pour acquise.
5. `ActionChantier` sans `Preuve` → `ValueError` (la porte l. 606-607 est fermée).
6. **ILLISIBLE** : lecteur qui lève → `UNKNOWN`, `__illisible__` posé, effet absent de `etat`, replan borné, pas de boucle.
7. Régression : `tests/nr/test_goap_workflow_nr.py` reste vert (le catalogue veille est inchangé).

## 5. Risques et questions pour l'owner

- Le pointeur-fiche d'une ligne ne vaut que si `capter_etat_chantier` est **rapide et lecture seule** ; sinon il
  réintroduit un balayage (interdit).
- Les commits du chantier se désignent par sha/fichiers nommés : si l'historique est réécrit, la preuve devient `UNKNOWN`
  (acceptable, dit), non fausse.
- Question : faut-il un capteur du système de fichiers (inventaire borné avant/après) pour prouver « rien supprimé dans
  C:/tmp », ou la surface bornée de l'exécuteur suffit-elle ? À trancher avant le lot « enquête ».
