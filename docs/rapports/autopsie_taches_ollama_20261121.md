# Autopsie : deux taches OLLAMA closes sans texte (21/11/2026)

Lecture seule. Aucune correction appliquee. Methode : chaine producteur -> consommateur.
Les lignes citees sont celles du worktree `tache/claude_headless_oauth_fd3f694ff095` (HEAD e59c64fd1).

## Verdict en une phrase

Le texte n'est pas absent, il est ECRASE. `handle_task_result` garde le plus LONG entre le texte de l'executeur et
l'enveloppe M2M (~100 car.) ; quand le texte de l'executeur est plus court que l'enveloppe, l'enveloppe gagne et
l'execution devient illisible. Le consommateur n'est pas une surface inconnue : c'est l'executeur GENERIQUE (sans
`--agent`) qui sert OLLAMA par `PROVIDER_CHAIN`.

## Chaine producteur -> consommateur

1. **Table de service** : `tools/forge_task_executor.py:290` `"OLLAMA": ["ollama"]` (et `:291` NOKIDO).
   `_servables_par_le_generique()` (`:2240-2244`) = toutes les cles de `PROVIDER_CHAIN` hors CLI interactifs, hors
   `CODE_AGENT`, hors agents delegues (`_AGY_DELEGATE_AGENTS`, `:2535`), hors agents ayant une delegation dediee.
   OLLAMA n'est dans aucune exclusion : l'executeur sans `--agent` le sert (publie dans `ident["servables"]`, `:2293-2294`).
   -> C'est la reponse a (1) : une instance `--agent OLLAMA` n'est pas necessaire, le generique reclame.
   *Non prouve* : que ce soit bien le generique qui ait reclame le 21/11 a 21:36 (logs du process ILLISIBLES, non lus).
   `executant_reel: INCONNU` dit seulement que l'observateur n'a pas su attribuer ; ce n'est pas une preuve d'absence.
2. **Traitement** : boucle `run_loop`, `ok, result = process_task(task, token)` (`:11121`).
   `process_task` (`:10533-10583`) : pour OLLAMA, un seul fournisseur `ollama` via `_ask` (`:228-241`, hub `ask`).
   - succes : `return True, "[ollama] " + text` si `len(text) > 30` et sans motif d'erreur (`:10572-10579`) ;
   - echec : `return False, "Tous providers échoué: ['ollama']"` (`:10583`), ~35 car. ;
   - consigne < 20 car. : `"Message trop court..."` (`:10543-10544`).
3. **Cloture en base** : `_mark_done` (`:2467-2501`) ecrit `completed|failed` + `result` (borne 8000).
4. **Accuse M2M** : `_emit_m2m_result(task_id, ok, token)` (`:2504-2520`, appel `:11128`). Elle fabrique
   `{"intent": "OK_DONE"|"ERR_INTERNAL", "status_code": ..., "pointer_ref": "tasks.db:<task_id>"}` et l'envoie au hub
   via `task action=result`. **Elle n'envoie ni le texte ni `detail`.** Le `pointer_ref` pointe sur la tache ELLE-MEME
   par construction (`:2515`) : c'est la signature observee, produite par ce seul producteur (grep : aucune autre
   source d'enveloppe `tasks.db:<id>` dans `tools/` hors executeur et tests).
5. **Ecrasement** : `app/forge_mcp_registry.py:7096` `handle_task_result`. Ligne decisive :
   - `:7102` `result_text = args["result"][:2000]` (= l'enveloppe) ;
   - `:7215-7216` `_prev = row.result` ; `_keep = result_text if len(result_text) >= len(_prev) else _prev`.
   Le commentaire `:7207-7214` suppose que le texte de l'executeur est toujours plus long que l'accuse (180 car.).
   Faux des que le texte est court : l'enveloppe (~100 car., id de tache inclus) l'emporte.
   - `:7294` `UPDATE tasks SET status=?, result=?` ecrit `_keep` ; `:7227` pose `_statut="done"` (vocabulaire du hub,
     distinct du `completed` de l'executeur), degrade en `failed` si `statut_depuis_resultat(result_text)=="echec"` (`:7287`).

## Reponses

**(2) Pourquoi le texte du LLM n'est pas dans result.**
- job_ccf0cd65 (`failed`, `ERR_INTERNAL`, 21:36:56, ~15 s apres l'assignation) : `process_task` a rendu
  `False, "Tous providers échoué: ['ollama']"` (~35 car.). `_emit_m2m_result(ok=False)` envoie l'enveloppe ERR_INTERNAL
  (~100 car.) ; `:7216` la retient car plus longue ; `:7287` -> `failed`. La CAUSE reelle de l'echec est effacee.
  Coherent avec la mesure ; non prouve par lecture de la base (voir limites).
- job_36212257 (`done`, `OK_DONE`, 21:38:16, ~94 s) : un `done` hub exige une enveloppe non echec. Hypothese
  coherente avec le code : `process_task` a rendu `True, "[ollama] <texte court>"` (30 < len(texte) et total < ~100 car.),
  ecrase par l'enveloppe. Une reponse de tri/changelog de plus de ~100 car. n'aurait PAS ete ecrasee ; l'hypothese
  suppose donc une reponse courte. **Non prouvee** : le texte perdu n'est lisible nulle part cote `tasks.result`
  (la copie complete n'existe que si elle a ete poussee dans `agent_messages` ; `:7329` n'y met que `result_text` =
  l'enveloppe, donc non plus).

**(3) Le LLM a-t-il ete appele ? Pourquoi D a echoue en 15 s ?**
- `tokens_used 0, duration_ms 0` ne prouve PAS l'absence d'appel : le scorecard est calcule par le hub sur l'ENVELOPPE
  (`:7170` `scorecard_de_resultat(result_text, ...)`, `result_text` = enveloppe), qui ne porte aucune mesure. Cet indice
  est un artefact du meme ecrasement.
- Pour job_36212257, 94 s entre assignation et cloture sont compatibles avec un appel reel ; pour job_ccf0cd65, 15 s
  sont compatibles avec un echec rapide de `_ask` (erreur hub, `:231-232`, ou reponse jugee en echec `:10572-10580`).
- Cause precise de l'echec en 15 s : **ILLISIBLE**. Je n'ai lu ni les logs de l'executeur, ni le journal du hub
  (`ask` provider=ollama), ni la base. Pistes a verifier, NON deduites : nom de fournisseur `ollama` non reconnu par le
  routeur du hub (le repli du hub liste `"ollama"`, `app/forge_mcp_registry.py:7994`, tandis que `forge_handoff.py:285`
  nomme `ollama_local`) ; Ollama :11434 eteint ou modele a charger ; faux positif du filtre `"ERR"` (`:10565`) qui rejette
  tout texte contenant « err » ou « 401 » (ex. « terminer », « error handling » : l'echec peut etre un texte valide rejete).

## Cause nommee

`app/forge_mcp_registry.py:7216` (consommateur) combinee a `tools/forge_task_executor.py:2504-2520` (producteur) :
l'arbitrage « le plus long gagne » compare un livrable a un accuse de taille fixe. Tout resultat plus court que
l'enveloppe est detruit, succes comme echec. Secondairement, `_emit_m2m_result` n'envoie pas `detail`, et
`process_task:10583` ne dit pas POURQUOI le fournisseur a echoue.

## Correctif PROPOSE (non applique)

1. `forge_mcp_registry.py:7215-7216` : ne plus decider par la longueur. Si `args["result"]` est une enveloppe M2M
   (intent + pointer_ref, via `forge_m2m_protocol`) et que `_prev` est non vide, garder `_prev` ; ne remplacer
   que si `_prev` est vide. Le statut applicatif de l'enveloppe continue de s'appliquer (`:7287`).
2. `_emit_m2m_result` : ajouter `"detail": result[:180]` (le texte de l'executeur) a l'enveloppe, pour qu'un hub
   qui ne conserve que l'enveloppe garde au moins la cause.
3. `process_task:10583` : inclure dans le message le `text` d'erreur du dernier `_ask` (aujourd'hui rejete).
4. Scorecard : le calculer sur `_keep` et non sur l'enveloppe (`:7170`), sinon `tokens 0` reste trompeur.
5. NR : (a) texte de 40 car. + enveloppe de 100 car. -> `result` garde le texte ; (b) echec avec cause courte ->
   la cause survit ; (c) la boucle `run_loop` sert bien OLLAMA sans instance `--agent`.
6. Instrumentation (demande du conseiller) : journaliser a l'entree de `process_task` `task_id`, provider, horodatage.
   Ce point est reel : l'origine « generique » de l'execution du 21:36-21:38 n'est pas prouvee faute de ce journal.

## Limites : ILLISIBLE, jamais deduit

- `sandbox/tasks.db` : non lue (la consigne est lecture seule et le shell de l'executeur n'admet pas sqlite) ; les
  chiffres (21:36:41-21:38:16, tokens 0) sont ceux de la consigne.
- Logs de l'executeur et du hub du 21/11 : non lus. Le processus qui a reclame est donc DESIGNE par le code, pas
  observe.
- Longueur exacte de l'enveloppe : ~100 car. estimee (gabarit + id de tache) ; non mesuree sur les lignes reelles.
- Cause de l'echec en ~15 s de job_ccf0cd65 : ILLISIBLE (pistes ci-dessus, aucune confirmee).
- Pas de lecture de `forge_llm_router` / handler hub `ask` pour le fournisseur `ollama`.

## Reserves sur l'avis du conseiller

Point 1 (perte de texte, `detail` absent) : CONFIRME, c'est la cause nommee ci-dessus. Point 2 (origine non prouvee) :
exact, repris en limite. Point 3 (`done` vs `completed`) : les deux ecritures sont sequentielles dans la meme boucle
(`:11124` puis `:11128`) ; l'ordre est deterministe, mais les vocabulaires divergent (`completed` executeur, `done` hub)
et c'est le hub qui ecrit en dernier. Point 4 tronque dans l'avis : non evalue.
