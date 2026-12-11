# Délégation : ce que font bien les systèmes de référence, appliqué aux échecs du 19/11

Demande owner (19/11) : « beaucoup trop d'échecs de délégation, inspire-toi des systèmes concurrents qui le font bien ».

## Échecs mesurés le 19/11 (aucun ne vient de la qualité du travail des agents)

| # | Échec mesuré | Preuve |
|---|---|---|
| E1 | Exécuteurs **tués en plein travail** par une relance « des inactifs » | `redemarrer_executeurs_inactifs.py` (job_c066bcd8d8b8) : `_famille` rattache les tâches de Codex et d'AGY à GLM, puis relance Codex et Antigravity |
| E2 | Tâches **orphelines** (running/pending figés, plus de processus derrière) | job_9683f577 (AGY), job_39a24b7e (Codex) |
| E3 | Exécuteurs **vivants mais qui ne réclament plus** après la relance hub+master de 16:24 | tâches 17:46-17:51 pending ; `service/start` sans effet (déjà running) |
| E4 | **Régulation qui endort** un exécuteur ayant une tâche pending | `POST /supervisor/sleep/…Gptoss` 17:48:18, `…Codex` 17:56:31 |
| E5 | **Faux échecs** de vérification de livraison | worktree de tâche non cherché (corrigé 0cf3a6f69), nom nu « supervisor.ts », tests Deno « ILLISIBLE » comptés failed |
| E6 | **Coupe-circuit ouvert** par ces faux échecs (surface fermée à tort) | OPENCODE_GPTOSS OPEN jusqu'à 18:21 |
| E7 | **Quota découvert à l'exécution** (gratuits OpenCode épuisés → échec, pas reroutage) | job_6c920d38, job_35c7dc0d |

## Patrons de référence → correctif Nokido

| Patron | Qui le fait | Ce qu'il résout | Correctif proposé |
|---|---|---|---|
| **Bail + pouls + re-file automatique** : une tâche réclamée porte une échéance ; le worker la renouvelle ; échéance dépassée = la tâche revient en file (tentative +1), puis file morte au-delà de N | SQS (visibility timeout), Temporal (activity heartbeat timeout), dstack (`lock_timeout` + `heartbeat`), Onyx (vivacité par le progrès) | E2, E3 | colonnes `bail_jusqu_a`, `tentatives` dans tasks.db ; renouvellement par la boucle de l'exécuteur ; balayeur unique qui re-file |
| **Vivacité = pouls de la BOUCLE de travail**, pas l'existence du processus | Temporal (poll du worker), Sidekiq (heartbeat) | E3 | l'exécuteur écrit un pouls à chaque tour de réclamation ; pouls périmé = relance par le superviseur |
| **Arrêt gracieux / drain** : SIGTERM = finir ou rendre la tâche, jamais la perdre | Kubernetes (preStop + grace period), Celery (warm shutdown, `acks_late`) | E1, E2 | l'exécuteur intercepte l'arrêt : il rend sa tâche à la file avec un motif ; toute relance passe par « drainer puis arrêter » |
| **Protection de mise à l'échelle** : on ne réduit jamais un worker occupé | KEDA / autoscalers (scale-in protection, cooldown) | E4 | UNE fonction `executeur_occupe(service)` (bail actif ou tâche pending de SON agent exact), appelée par TOUS les chemins qui endorment ou relancent |
| **Le livrable est un objet structuré** : une branche ou une PR, vérifiée par l'orchestrateur qui rejoue l'oracle dans le bac de l'agent | GitHub Copilot coding agent (PR + CI), SWE-agent / OpenHands (patch + tests en sandbox) | E5 | livrable = commits sur `tache/<agent>/<id>` ; vérification = diff de cette branche + tests du contrat joués DANS ce worktree ; plus aucun chemin deviné dans la prose |
| **Classes d'erreurs distinctes** : retryable, non-retryable, illisible | Temporal (`ApplicationError` non_retryable), Celery (`autoretry_for`) | E5, E6 | seul un échec de TÂCHE compte pour le coupe-circuit ; infra/quota = re-file ; vérification ILLISIBLE = `done` marqué, à relire |
| **Routage conscient de la capacité** avant envoi, et reroutage sur quota sans échec | LiteLLM Router, OpenRouter (fallbacks) | E7 | pré-vol de quota au moment de la réclamation ; erreur de quota = la tâche repasse à un autre exécuteur de la même classe, sans compter d'échec |

## Ordre proposé (le plus d'échecs supprimés par effort)

1. **Bail + pouls de boucle + re-file** (E2, E3, une partie de E1).
2. **Livrable = branche + vérification dans le worktree, classes d'erreurs** (E5, E6).
3. **Drain à l'arrêt + `executeur_occupe` unique** (E1, E4).
4. **Reroutage sur quota** (E7).

Chaque lot : NR rouge d'abord, rejeu des NR existants de l'exécuteur, aucune relance pendant un travail en vol.
