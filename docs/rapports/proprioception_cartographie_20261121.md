# Proprioception — cartographie du retour d'action (21/11/2026, lecture seule)

Périmètre : chaîne DEMANDE → PRISE EN CHARGE → EXÉCUTION → RÉSULTAT → VÉRIFICATION. Aucune modification de code, aucune
écriture en base, aucun balayage de `%NOKIDO_DATA%\embeddings.db`. Preuves = `fichier:ligne` lus dans ce worktree (HEAD 42c906cc1).

## 0. Ce qui n'a PAS pu être consulté (ILLISIBLE, jamais NON)

| Source | Raison | Conséquence |
|---|---|---|
| `tasks.db` réel (`sandbox/tasks.db`) | absent du worktree (Glob `**/tasks.db` vide ; base non versionnée) | AUCUN chiffre d'incidence (nombre de tâches réaffectées, de `done` sans artefact) n'est établi ici. Tout « effet mesuré » ci-dessous est celui que les commentaires du code citent (autopsies 17/10, 30/10, 31/10…), pas une mesure de ce lot. |
| Registre de motivation (`RESULTATS` de `forge_motivation`) | fichier hors worktree | taux d'intégration par répondeur ILLISIBLE. |
| Fiches `jobs_state` / `load_job` | hors worktree | cohérence jobs_state ↔ tasks.db non rejouée. |
| Rejeu des NR existants | Bash restreint à `git status/diff` et `pytest` ; rejeu non lancé | présence des NR vérifiée par grep seulement (`tests/nr/test_task_status_executant_reel_nr.py`), pas leur verdict. |
| Banc NPU (artefact du 21/11) | fichier non localisé (aucun `*npu*.py` ne contient NPU_REEL/REPLI_CPU) ; le correctif est le commit 609658d23 | cas « lignes réelles sans horodatage » cité d'après le message de commit, non relu. |

Les chiffres « illisibles » : le brief du conseiller en demande ; ils ne peuvent pas être fabriqués. Ils sont à extraire par
une requête **lecture seule** sur tasks.db dans le lot 1 ci-dessous.

## 1. Schéma de la chaîne par surface (qui écrit, qui lit, vocabulaire)

### 1.1 Tâches déléguées (`task assign / claim / result`)

| Maillon | ÉCRIT par | LU par | Vocabulaire | Preuve |
|---|---|---|---|---|
| DEMANDE | `handle_task_assign` → ligne `tasks` (`agent`, `from_agent`, `from_ring`, `job_id`) | claim, exécuteur, veilleur | `pending` (+ `agent='AUTO'` = non routée) | `app/forge_mcp_registry.py:6802` |
| ROUTAGE AUTO | exécuteur : `AUTO → vers` tracé dans `reaffectations` | `task status` | `{de:"AUTO",vers,motif:"choix Nokido"}` | `tools/forge_task_executor.py:9457-9466` |
| PRISE EN CHARGE | `handle_task_claim` : `status='claimed'` + `ctx.mark_running()` (jobs_state) | exécuteur | `claimed` ; jobs_state dit `running` | `app/forge_mcp_registry.py:6993-7001` |
| RÉAFFECTATION | `_reaffecter` : `UPDATE agent=vers, status='pending'` + trace `{de,vers,motif,quand,hedoniste,arme,cause,rendu}` | `task status`, veilleur (`_nb_reaffectations`) | `pending` chez le nouveau | `tools/forge_task_executor.py:9583-9598` |
| EXÉCUTION | exécuteur (`_fin` → `_clore_delegation`) ; battement `progress_at`, fichier `task_executor_*.heartbeat` | veilleur | `running`, `done`, `failed`, `completed` | `tools/forge_task_executor.py:5553` ; `tools/forge_job_watch_cli.py:145,166` |
| RÉSULTAT | `handle_task_result` (texte tronqué à 2000 car., enveloppe M2M) ; l'exécuteur écrit aussi le sien | `task status`, notifications | `done` / `failed` (refus modèle, accusé de réception rétrogradés) | `app/forge_mcp_registry.py:7028,7141-7198` |
| VÉRIFICATION | `_statut_livraison` (lit l'ARTEFACT), `scorecard_de_resultat`, `verdict_automatique`, puis intégrateur | veilleur `_livraison`, motivation | SUCCESS / PARTIEL / LIVRE_NON_COMMITTE / NEEDS_HUMAN / FAILURE ; VIDE / REJETEE / INCONNU ; INTEGREE / PARTIELLE / REJETEE | `tools/forge_task_executor.py:3914` ; `:4689` ; `app/forge_motivation.py:412` |

### 1.2 Jobs (`run_job`, `job_status`, veilleur)

| Maillon | ÉCRIT | LU | Remarque |
|---|---|---|---|
| état riche | `jobs_state` (`persist_job`) | `handle_task_status` en priorité | garde le statut de l'ASSIGNATION (`pending` pendant que tasks.db dit `running`, mesure 30/10 citée au code) |
| état réel | tasks.db | `handle_task_status` (`status: reel or ctx.status`) | l'écart est dit par `statut_jobs_state` (`app/forge_mcp_registry.py:6448-6450`) |
| activité | `.heartbeat`, `progress_at`, arbre de processus | `forge_job_watch_cli` (`_pouls_executeur`, `_progres_tache`, `_activite_arbre`) | « STALE n'est pas DEAD » : un progrès déclaré repousse le gel |

### 1.3 Décisions d'intégration

`decider_integration(job_id, repondeur, verdict, …)` → `recompenser_resultat` → ligne append-only + reward/punish
(`app/forge_motivation.py:412-418, 357-383`). Lu par `taux_pertinence`, `force_repondeurs`, `ordre_hedoniste*` (routage des
réaffectations, `tools/forge_task_executor.py:9557-9572`). Le verdict automatique est écrit par `_consigner_verdict_auto`
sous le nom de l'agent PASSÉ PAR LE SITE D'APPEL (`:6592` « CODEX », `:6940` « MISTRAL », `:7468` `nom_agent`, `:8455/8771` `inst`).

### 1.4 Ordres du tray

ILLISIBLE : non cartographié dans ce lot (surface non ouverte ; aucune preuve fichier:ligne collectée). À traiter avant
tout lot qui la touche.

## 2. Table des trous

Gravité : H = fausse l'état présenté à l'owner ou le routage ; M = perte d'information récupérable ; B = cosmétique.

| # | Maillon | Symptôme | Preuve | Brique à ÉTENDRE | Grav. |
|---|---|---|---|---|---|
| T1 | EXÉCUTION / provenance | `executant_reel` = DERNIÈRE réaffectation (`vers`), sinon `agent` initial. C'est la destination DÉCIDÉE, pas un exécutant OBSERVÉ : une tâche réaffectée dont l'exécution n'a jamais commencé affiche déjà le nouvel exécutant ; une exécution par une autre surface (cas vécu « assignée CODEX, exécutée OAuth ») ne se voit que si la réaffectation a été tracée. Vocabulaire unique pour REQUESTED = ACCEPTED = ACHIEVED. | `app/forge_mcp_registry.py:6376-6390` | `handle_task_status` / colonne `reaffectations` (f78157393) | H |
| T2 | EXÉCUTION / provenance | Aucun champ écrit PAR l'exécuteur au démarrage réel (« j'ai pris cette tâche, surface X, pid P »). Le claim passe `claimed` sans identité de l'exécutant (`ag` vient de la ligne, pas du preneur). | `app/forge_mcp_registry.py:6987-6993` | `handle_task_claim` + heartbeat (`:166` du veilleur lit déjà `tache`) | H |
| T3 | VÉRIFICATION / provenance | `decider_integration(repondeur=…)` accepte un texte libre, mis en MAJUSCULES sans contrôle contre l'exécutant réel : une décision peut récompenser/punir un agent qui n'a pas exécuté (après réaffectation, c'est l'`agent` initial qu'un intégrateur pressé saisit). Même risque côté `verdict_automatique` : l'agent est codé en dur par site d'appel. | `app/forge_motivation.py:363,412-418` ; `tools/forge_task_executor.py:6592,6940` | `decider_integration` + `executant_reel` | H |
| T4 | RÉSULTAT / rendu écrasé | Rendu d'une surface réaffectée : traité (31/10) par `_preserver_rendu_delegue` (fichier `sandbox/rendus_delegues/<id>__<agent>.txt`, 20 000 car., caviardé) et `entree["rendu"]` dans la trace. Reste : écriture tolérante (échec = simple log, la réaffectation continue) ; chemin RELATIF au cwd ; nom de fichier `<id>__<agent>` → deux passages du même agent s'écrasent ; `handle_task_result` tronque à 2000 car. | `tools/forge_task_executor.py:9472-9489,9586-9589` ; `app/forge_mcp_registry.py:7028` | `_preserver_rendu_delegue` | M |
| T5 | RÉSULTAT / faux vert | `handle_task_result` écrit `done` par défaut (`_statut="done"`) ; seuls refus de modèle, accusé de réception et enveloppe ERR_* le rétrogradent. Un `done` de transport sans artefact passe ; la vérité sur l'artefact n'est lue qu'après, par le veilleur (`_livraison` → `_statut_livraison`). Deux vocabulaires (`done` vs `completed`) réconciliés à la main (`_equiv`). | `app/forge_mcp_registry.py:7153-7198` ; `:6448` ; `tools/forge_job_watch_cli.py:1279-1298` | `_statut_livraison` (déjà canonique) | H |
| T6 | VÉRIFICATION / faux état | `verdict_automatique` : `ok=True` → `None` (« réussite » = pas de ligne), donc une réussite n'est JAMAIS consignée ; seuls les échecs alimentent le registre. Le taux de réussite d'un agent n'a pas de dénominateur de réussites automatiques. | `tools/forge_task_executor.py:4689-4693` | `_consigner_verdict_auto` | M |
| T7 | VÉRIFICATION / rc=0 sans effet | Déjà traités par marqueurs textuels : `[RIEN PRODUIT]`, `[AUCUN EFFET]`, `[LIVRAISON VIDE]`, `[artefact ABSENT]`, `[RECOPIE CONSIGNE]`, `[RED_NON_OBSERVE]`. Fragilité : la détection est une liste BLANCHE de chaînes dans un texte libre ; un nouvel exécuteur qui n'émet pas la marque passe. | `tools/forge_task_executor.py:3939,4685-4686` | `_MARQUES_VIDE`, `_statut_livraison` | M |
| T8 | VÉRIFICATION / NR vert sur synthétique | Cas vécu 21/11 : lignes « réelles » du banc NPU sans horodatage → faux `REPLI_CPU` ; parseur rendu tolérant (609658d23). Le NR protège le parseur, pas la règle « une mesure sans horodatage est dite INCONNUE, jamais REEL ni CPU ». Source du banc ILLISIBLE ici. | commit 609658d23 (message seul) | parseur Vitis | M |
| T9 | Confusions | Voir §3. | | | |
| T10 | Ordres du tray | ILLISIBLE (§1.4). | | | ? |

## 3. Confusions demandées

| Confusion | Existe aujourd'hui ? | Où / effet |
|---|---|---|
| CLI disponible ≠ capable | **Traitée** pour le routage : `surface_capable(a, exigences)` + `_candidat_eligible` + `exigences_consigne` (ring0 jamais délégué). Résiduelle : « disponible » reste déclaratif (pouls frais, coupe-circuit), pas une preuve de capacité sur CETTE tâche. | `tools/forge_task_executor.py:9549-9551,9524-9528` |
| Distribuée ≠ prise en charge | **Partielle** : `pending` → `claimed` existent. Mais la réaffectation remet `pending` sans trace du « prise en charge » antérieur autre que `rendu`/`motif` ; `claimed` ne porte pas l'identité du preneur (T2). | `:9590` ; `app/forge_mcp_registry.py:6993` |
| Acceptée ≠ achevée | **Partielle** : `done` écrit au transport, livraison lue après (T5). `claimed` jamais rapproché d'une activité observée par le registre (le veilleur, lui, lit pouls + `progress_at`). | `tools/forge_job_watch_cli.py:145-188` |
| Reçu ≠ valide | **Traitée en grande partie** : M2M `check`, scorecard déterministe, quality gate (non bloquant, « warn only »), refus/accusé rétrogradés. Le quality gate n'inspecte que les blocs de code. | `app/forge_mcp_registry.py:7037-7103` |
| Déclaré vivant ≠ activité observée | **Traitée côté veilleur** (pouls limité à la tâche citée ; arbre de processus ; « un pouls illisible est ignoré »). Non exposée dans `task status` (T2). | `tools/forge_job_watch_cli.py:166-188,658` |

## 4. Briques qui portent déjà le contrat (à étendre, jamais doubler)

1. `handle_task_status` + `reaffectations` : porte `agent`, `executant_reel`, `statut_jobs_state` (écart dit).
2. `_statut_livraison` : fonction canonique de lecture de l'artefact, déjà réutilisée par le veilleur.
3. `forge_job_watch_cli` : pouls, `progress_at`, vue `delegations_en_vol`, ILLISIBLE ≠ PAS_LA ≠ EN_COURS (`:94-99`).
4. `_preserver_rendu_delegue` + `entree["rendu"]` : provenance des rendus.
5. `recompenser_resultat` (`source`, `job_id`, `sha`, `motif`) : registre append-only déjà traçable par job.

## 5. Lots proposés (≤ 5), chacun avec son NR

1. **Mesurer avant d'agir (lecture seule)** — requête `mode=ro` sur tasks.db : tâches réaffectées ≥ 1, `done` dont `_statut_livraison` ≠ SUCCESS, `claimed` sans heartbeat. Produit les chiffres ILLISIBLES du §0. NR : le script de mesure refuse toute connexion non `mode=ro` (test d'URI) et rend ILLISIBLE si la base manque.
2. **Exécutant observé (T1, T2)** — l'exécuteur écrit `executant_observe` (surface, pid, quand) au démarrage réel ; `task status` expose `executant_reel` = observé, sinon `INCONNU` + `execute_decide=<vers>` (jamais le décidé présenté comme réel). NR : tâche réaffectée jamais démarrée → `executant_reel == "INCONNU"` ; réaffectée puis démarrée par X → `"X"`.
3. **Décision d'intégration contrôlée (T3)** — `decider_integration` compare `repondeur` à l'exécutant observé du `job_id` ; désaccord → ligne marquée `repondeur_declare ≠ observe`, récompense sur l'observé. NR : job assigné CODEX, exécuté OAUTH, décidé INTEGREE avec `repondeur=CODEX` → la récompense va à OAUTH et l'écart est consigné.
4. **Rendus préservés sans collision (T4)** — nom `<id>__<agent>__<n>` et chemin absolu depuis `ROOT` ; l'échec d'écriture devient un champ `rendu_preserve: false` dans la trace. NR : deux réaffectations successives du même agent → deux fichiers distincts ; échec d'écriture → trace porte `rendu_preserve=false`.
5. **Réussite et mesure sans horodatage (T6, T8)** — consigner aussi les réussites automatiques (dénominateur) ; règle générale « mesure sans horodatage = INCONNUE ». NR : banc dont les lignes n'ont pas d'horodatage → verdict `INCONNU`, ni `NPU_REEL` ni `REPLI_CPU`.

## 6. Limites de ce rapport

Aucun test rejoué, aucune base lue : les gravités sont des jugements sur le code, non des fréquences. T10 (tray) non traité.
