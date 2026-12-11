# RAM réelle par exécuteur — mesure du 20/11/2026 ~20 h 51

Remplace le rapport du lot C (`41a6f14b3`, tâche CODEX réaffectée à MISTRAL), **refusé** : ses chiffres (15 Go au
repos, 10 exécuteurs) recopiaient l'estimation du 15/11 et la « commande de mesure » citée était un lanceur de NR.

## Méthode (lecture seule, aucun processus touché)

1. Organe existant `tools/forge_process_inventory.py --json` : croise le DÉCLARÉ (`/supervisor/status`, service → pid)
   et le RÉEL (psutil), sans dépendre des lignes de commande, illisibles depuis un autre compte (302 sur 442 ici).
2. Pour chaque pid `identifies` dont le service contient `TaskExecutor`, et chaque `enfants_herites` rattaché
   (`via_parent`) : mémoire privée lue par `psutil.Process(pid).memory_info()` ; refus -> ILLISIBLE (0 ici).
3. Script : `C:/tmp/laforge_jobs/ram_executeurs_par_inventaire_20261120.py`, job `job_01a4a81c6a6a`.

Un premier script direct (filtre sur la ligne de commande) ne voyait **aucun** exécuteur depuis le compte bac à sable :
résultat ILLISIBLE, pas « zéro » (job `job_b296cf87909f`).

## Résultats

| Exécuteur | Go (worker + enfants) | Contexte |
|---|---:|---|
| NokidoTaskExecutorMistral | 1,48 | a exécuté une tâche ce soir |
| NokidoTaskExecutorClaudeOAuth | 1,48 | a exécuté une tâche ce soir |
| NokidoTaskExecutorAntigravity | 1,47 | a exécuté une tâche ce soir |
| NokidoTaskExecutorMammouth | 1,46 | a exécuté des sondes ce soir |
| 9 autres NokidoTaskExecutor* (Codex, Agy, OpenCode…) | 0,08 chacun | sans tâche depuis leur démarrage |
| NokidoTaskExecutor | 0,04 | — |
| **Total (14 exécuteurs)** | **6,66** | 0 lecture illisible |

Machine vue par le compte de mesure : 23,7 Go au total, 4,85 Go disponibles.

## Lecture

- L'estimation du 15/11 (10 × 1,5 Go = 15 Go récupérables) est **fausse** : un exécuteur qui n'a jamais travaillé
  coûte ~0,08 Go ; c'est **après une tâche** qu'il garde ~1,4 Go résident (modules lourds chargés et jamais rendus).
- Gain réel accessible : ~5,9 Go (4 × ~1,4 Go), en **rendant la mémoire après chaque tâche** — pas en endormant les
  exécuteurs vides (gain ≤ 0,8 Go).
- Piste de correctif à mesurer : exécuter la délégation dans un sous-processus qui meurt avec la tâche, ou recycler le
  worker au repos après une tâche ; NR d'acceptation : RAM du worker après tâche ≈ RAM avant tâche (± 0,1 Go).

## Limites

Une seule mesure (pas de P95) ; la RAM pendant la tâche (CLI enfant actif) n'est pas mesurée ici.
