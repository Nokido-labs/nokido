# Preuve `subscriptions/listen` sur le hub réel (:8766), 2026-12-08

## Verdict : le push N'EST PAS prouvé

Le processus de test lancé depuis ce job reçoit **HTTP 401** du hub. Aucun flux n'a pu être ouvert.
Seul le point (c) est établi, par la session MCP du job (outil `task` et lecture de ressource).
Je n'ai pas cherché d'autre jeton pour passer le refus.

| Point | Sujet | Verdict |
|---|---|---|
| a | accusé `notifications/subscriptions/acknowledged` | **ILLISIBLE** |
| b | `resources/updated` avec `subscriptionId` | **ILLISIBLE** |
| c | `resources/read` cohérente avec la transition | **VRAI** |
| d | fermeture client, flux libéré | **ILLISIBLE** |
| e | coupure, repli sondage puis reconnexion | **ILLISIBLE** |

## Préalable : refus d'identité

```
ARTEFACT {"point": "prealable", "ts": "2026-12-08T06:33:57", "http": 401, "schema": "Bearer",
          "agent": "CLAUDE", "pid_ecoute_8766": [20620]}
```

- Corps de la réponse à `resources/read` au premier passage : `{"error":"Unauthorized"}`.
- La cause du 401 n'est **pas établie**. Par lecture du code (`tools/nokido_hub.py`, `_resolve_ring`), ce refus
  correspond à un jeton que le hub n'admet pas (`bad_token`). La ligne `Token invalide agent=CLAUDE` n'a pas été
  trouvée par recherche dans `Nokido/logs`.
- Hypothèse non vérifiée : le jeton statique `CLAUDE` lisible par ce processus n'est pas celui que le hub connaît.
- La consigne annonçait le pid 24248 (restart 03:25). Au test, :8766 est tenu par le pid **20620**
  (parent 11204), créé à **05:36:19** heure locale : le processus a donc changé depuis le pid annoncé.

## a, b : ILLISIBLE

Aucun abonnement ouvert. La tâche factice a bien changé d'état (voir c), mais sans flux pour recevoir
la notification.

## c : VRAI

Tâche `e2e_listen_preuve_20261208`, agent `E2E_FACTICE`, contrat `aucun`, close en fin d'essai.

| Geste | Réponse du hub (tronquée) | Relecture `nokido://taches` |
|---|---|---|
| `assign` | `{"ok": true, ... "avertissement": "aucun executeur ne porte --agent E2E_FACTICE ..."}` | présente dans `taches`, `pending` ; transition `2026-12-08T06:34:03.323074` ; `version` `a3d93a303a5a7378` |
| `result` | `{"ok": true, ..., "status": "done"}` | absente de `taches` ; transition `done` à `2026-12-08T06:34:05.868380` ; `version` `4f4470afb32339ae` |

Portée : la relecture suit la transition. Cela ne dit rien de la notification.

## d : ILLISIBLE

Défaut trouvé : **aucun compteur de flux ouverts n'existait**. Il est ajouté dans ce lot
(`app/forge_mcp_ressources.py`, champ `flux_listen_ouverts` de `nokido://abonnements`).
Attention au nom : cette ressource porte les abonnements fournisseurs, le compteur y est un champ distinct.
Le hub en cours d'exécution ne l'a pas : la lecture réelle de `nokido://abonnements` faite pendant cet essai
ne contient pas ce champ. Il faudra un redémarrage, après intégration, pour le lire.

- NR `tests/nr/test_mcp_listen_compteur_flux_nr.py` : 3 échecs avant le code, 3 succès après.
- Avec les quatre NR voisines (ressources, câblage hub, veilleur) : `42 passed in 12.24s`.

## e : ILLISIBLE

Observé, avant l'ajout du préalable, avec le veilleur réel contre le hub réel :

```
06:33:13 OUVERTURE
06:33:13 PUSH indisponible : HTTP 401 -- repli sondage 2 s
06:33:15 OUVERTURE
06:33:15 PUSH indisponible : HTTP 401 -- repli sondage 2 s
06:33:17 OUVERTURE
06:33:17 PUSH indisponible : HTTP 401 -- repli sondage 2 s
06:33:17 PUSH abandonne apres 3 echecs : sondage seul toutes les 2 s
06:33:39 DELEGATIONS : fin de veille apres 26 s -- a re-armer
```

Cela montre le repli **sur un refus**. Ni l'expiration d'un flux établi ni la reconnexion n'ont été vues.

## Pour terminer la preuve

Depuis un terminal dont l'identité est admise par le hub :

```
python -m pytest tests/e2e/test_listen_hub_reel_e2e.py -m e2e -s -rs
```

- Le test n'a **jamais dépassé le préalable** : les scénarios a à e restent à éprouver, un défaut du test
  lui-même est possible.
- Compter plusieurs minutes (le hub bat toutes les 30 à 45 s).
- Si le préalable rend encore 401, le veilleur `--delegations --listen` est probablement touché aussi :
  à diagnostiquer côté hub.
- Les lignes `ARTEFACT` fournissent les pièces à reporter ici. Pour d, le compteur restera vide tant que le hub
  n'aura pas rechargé ce lot ; les sockets relevés prouvent la libération TCP, pas la fin du générateur.
