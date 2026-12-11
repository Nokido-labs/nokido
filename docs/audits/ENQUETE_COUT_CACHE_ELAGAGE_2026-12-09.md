# Enquête lecture seule : coût, cache, élagage (2026-12-09)

Aucun code modifié, aucun correctif appliqué. Méthode : lecture statique du worktree et recherche dans la doc ingérée.
**Aucun trafic API n'a été capturé et aucun test n'a été lancé.** Les verdicts portent sur ce que Nokido construit, pas
sur ce que Claude Code met réellement sur le fil.

## Verdicts

| Question | Verdict | Preuve (fichier:ligne) | Correctif proposé (NON appliqué) |
|---|---|---|---|
| **5.** `SymbioticBridge` réécrit-il un résultat d'outil déjà envoyé (400 ou surcoût sur 5.x) ? | **NON** pour les résultats d'outils et la réflexion. Réserve de cache sur le proxy, voir A. | Seul appelant en production trouvé : `app/forge_agent_proxy.py:975-985`. Il ne reçoit que `message`, le nouveau tour (`:1033`), jamais `thread_messages`. Recherche sur les `*.py` du dépôt : aucun import de la classe hors `forge_agent_proxy` et `tests/`, donc aucun dans l'exécuteur headless. | Rien pour le risque de 400. Pour le cache, voir A. |
| **3.** Un contenu variable précède-t-il le dernier point d'arrêt cache ? Chemin **proxy** | **OUI** | Contexte RAG, calculé depuis le message, placé dans le système (`:377-378`, `:4368-4371`), `rag_context=True` par défaut (`:4144`). La persona ajoute leçons, pression de coût et humeur avec pourcentages (`app/forge_persona_engine.py:195-215`) **après** l'alignement (`forge_agent_proxy.py:1116` puis `:1026`). Ce système porte `cache_control` (`:1167`, `app/forge_prompt_cache.py:69`). | Garder le système figé (persona sans volet dynamique). Mettre RAG, mémoire de fil, budget et humeur en fin du dernier tour utilisateur. |
| **3.** Même question, chemin **headless** (`claude -p`) | **INCONNU** sur le fil. Côté Nokido, rien de variable n'est réinjecté pendant la session. | Un seul envoi puis EOF (`tools/forge_task_executor.py:9781-9782`). La carte d'attention préfixe la consigne une fois (`:352-369`). Les points d'arrêt sont posés par Claude Code, non observés. | Mesurer `cache_read_input_tokens` / `cache_creation_input_tokens` sur une tâche réelle. |
| **4.** `tools` changent-ils en cours de session headless ? | **NON** par notification du hub. **INCONNU** si Claude Code relit la liste (reconnexion) ou la réordonne. | `app/forge_mcp_ressources.py:340` (`"tools": {}`, sans `listChanged`), servi par `tools/nokido_hub.py:3874`. La liste est recalculée à chaque `tools/list` selon la portée et l'usage (`app/forge_mcp_registry.py:2566-2583`, `app/forge_tool_scope.py:286-310`) : une relecture pourrait donc différer. | Figer la liste d'outils par session MCP. |
| **4.** Le **système** change-t-il en cours de session ? | **INCONNU** (construit par Claude Code). Aucune option Nokido ne le modifie après le lancement. | `tools/forge_task_executor.py:9664-9677`. Pas de `--resume` ni `--continue` pour Claude : une relance est une nouvelle session (`:10364`, `:10369`). | Vérifier par le journal de cache ci-dessus. |
| **4.** L'**effort** change-t-il en cours de session ? | **NON** pour ce que Nokido règle. **INCONNU** sur le traitement interne de Claude Code (non observé). | `--effort` fixé au lancement (`:9647`, `:9669`). `_job_claude` ne transmet pas d'`escalade` (`:9779`). | Aucun. |
| **6a.** Valeur de `max_tokens` des délégations headless ? | **INCONNU** | Aucun `--max-tokens` dans les arguments (`:9664-9677`). `CLAUDE_CODE_MAX_OUTPUT_TOKENS` introuvable dans `app/`, `tools/`, `config/`. C'est donc le défaut de Claude Code, non relevé, sauf variable héritée de l'environnement ou d'un profil. | Fixer la variable explicitement (64 000 d'après la moelle) pour l'enfant `claude_api` / `claude_abo`. |
| **6b.** `stop_reason: max_tokens` est-il traité comme un échec ? | **NON** pour un contrôle explicite. **INCONNU** si Claude Code le signale par `is_error` / `subtype`. | `_limite_de_tours` ne lit que `subtype` et `is_error` (`:9831-9838`). `stop_reason` n'est jamais lu par l'exécuteur. | Lire `stop_reason` dans l'objet `result` et passer `ok=False` s'il vaut `max_tokens`. |

Sur 6b : `_juger_livraison` et `_classer_aucun_effet` (`:10347`, `:10353`) peuvent rattraper une troncature qui n'a rien
livré. Un livrable partiel déjà écrit peut passer. Non vérifié : Claude Code convertit-il lui-même `max_tokens` en
`is_error` (**INCONNU**) ?

## Constats annexes (chemin proxy, `ask`)

**A. L'historique rejoué diffère de ce qui a été envoyé.** Au tour N, `message` peut partir compressé (`:1033`). Le fil
enregistre pourtant l'original (`:4433`). Au tour N+1, le préfixe n'est plus celui que le modèle a vu : le cache ne
peut pas être relu à partir de ce point. Même effet quand `align` déplace un jeton volatil en queue (`:1116`).
Correctif possible : enregistrer dans le fil le texte réellement envoyé.

**B. Élagage en tête d'historique.** Fenêtre glissante (`:486-487`) et `_borner_contexte` (`:462-465`) retirent les
messages les plus anciens, ce qui change le préfixe.

**C. Pas de 400 attendu sur ce chemin.** Le fil ne garde que du texte (`:482-485`), aucun bloc de réflexion n'est
renvoyé, même si l'appelant surcharge le modèle vers un 5.x. A et B coûtent du cache, pas une erreur.

**D. Le point d'arrêt sur l'historique ne se déclenche pas.** `build_cached_messages` ne marque le dernier message du
fil que s'il est `user` (`app/forge_prompt_cache.py:92`), alors que le fil finit toujours par `assistant`
(`forge_agent_proxy.py:4433-4434`). Il ne reste que le point d'arrêt système, qui est variable (question 3). Chaque
changement paie donc une écriture de cache sans relecture, si le bloc dépasse la taille minimale cacheable. Le montant
n'est pas mesuré.

## Repères documentaires (index `claude_docs`)

- `optimizing-for-cost-and-intelligence.md`, chunk `931796a23322e7f0` : texte propre à la requête en fin du dernier
  tour utilisateur, après le dernier point d'arrêt.
- Même page, chunk `aea4e3321cde4347`, et `api/errors.md`, chunk `deccb85607d167d8` : modifier `system`, `tools` ou un
  message antérieur à un bloc de réflexion renvoyé peut donner un 400.
- `preserved-thinking/prefix-checks.md`, chunk `93cdbf24adf38a05` : selon le modèle, l'échec du contrôle donne ou non
  un 400.

## Écarts avec la consigne

- `SymbioticBridge` localisé par recherche de texte, pas par `introspect`.
- Le harness est `app/forge_cli_harness.py` (la consigne dit `tools/`).

## Priorité suggérée

1. Question 3, chemin proxy, avec D : coût certain en structure, montant à mesurer.
2. Question 6b : un contrôle court qui évite un faux succès.
3. Mesure des compteurs de cache sur une tâche headless, pour lever les INCONNU des questions 3 et 4.
