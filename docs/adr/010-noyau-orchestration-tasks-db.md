# ADR-010 : tasks.db est l'unique autorité d'exécution ; pas de nouvel orchestrateur

**Date** : 2026-11-15
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Un pair proposait un « noyau » d'orchestration neuf (TaskSpec). La carte qu'il donnait était fausse sur le chemin réel : certains modules n'étaient importés que par leur test, et `forge_task_bus` constituait un deuxième magasin.

## Décision

- L'autorité d'état est `sandbox/tasks.db` avec `tools/forge_task_executor.py` (un daemon par agent) ; pas de TaskSpec neuf. Corriger les défauts mesurés (verrou lié au PID au lieu de la tâche/bail, etc.), NR rouge d'abord, table de transitions unique.
- Répartition (2026-11-28) : `forge_cowork` = mission persistante (pas un 2e exécuteur) ; `forge_goap` = décomposition ; le worktree = isolement d'écriture seulement ; `forge_swarm_blackboard` = état partagé ; `forge_context_ledger` = livrables par pointeur ; `forge_task_bus` = délibérations, jamais autorité.

## Conséquences

- Aucune cloture de tâche d'exécution hors tasks.db.

## Preuve dans le code

- `app/forge_task_bus.py:65` : « `sandbox/tasks.db` est seule autorité de cloture des taches d'execution ».
- `tools/forge_task_executor.py:134` : exécuteur à parallélisme borné.
- Le fencing par bail (et non par PID) : INCONNU, non vérifié.

Source : fiches `decision_noyau_orchestration_tasks_db_2026-11-15`, `decision_f1f2_architecture_collective_2026-11-28`
