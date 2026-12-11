## PATTERNS
- Un même agent CLI parle plusieurs protocoles fournisseurs (OpenAI, Anthropic, Gemini, local Ollama/vLLM) et change de fournisseur à chaud.
- Un daemon d'agent tourne longtemps et partage ses sessions entre clients (web, éditeur, SDK) via HTTP + SSE (ACP). Par défaut, il écoute en loopback sans authentification.
- Mode headless (`-p`) pour les scripts et la CI. L'éditeur se branche par le protocole ACP.
- Le fournisseur LongCat expose des endpoints au format OpenAI et Anthropic. En cas de dépassement, il renvoie un 429 structuré avec `retry_after` et recommande un backoff exponentiel côté client.
- Le harnais agentique est intégré : sous-agents, équipes, arène multi-modèles en worktrees, objectifs validés par un vérificateur indépendant sous budget de tokens.
- Veille source : wj_5e1694436f.

## NOKIDO_EXISTING
- [OBSERVED] Le hub identifie le processus client par l'en-tête déclaratif `X-Client-Process` (64 caractères au plus, sinon `INCONNU`). Cet en-tête n'est pas un jeton d'authentification (source: tools/nokido_hub.py:394) (code: C1 @eff4ed995d2b)
- [OBSERVED] La façade unique regroupe LLM (ask_llm, ask_cascade), RAG, agents, sécurité et orchestration, avec des imports backend paresseux (source: app/api_facade.py:43) (code: C5 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Qwen Code accepte les API OpenAI, Anthropic, Gemini et Qwen ainsi que les modèles locaux Ollama/vLLM, avec bascule à l'exécution (preuve: E1, E12)
- [DECLARED] Le daemon Qwen Code écoute par défaut en loopback sans authentification. Tout processus local qui l'atteint peut utiliser toute l'API, y compris l'exécution de code. Sur les hôtes partagés, il faut définir `QWEN_SERVER_TOKEN` (preuve: E6)
- [DECLARED] `qwen -p` s'exécute en headless dans les scripts et la CI, et `qwen serve` connecte les clients en HTTP + SSE (ACP) (preuve: E5)
- [DECLARED] L'API LongCat est compatible avec `/v1/chat/completions` (format OpenAI) et `/v1/messages` (format Anthropic) (preuve: E27, E28)
- [DECLARED] Quand le débit est limité, LongCat renvoie HTTP 429 avec le code `rate_limit_exceeded` et `retry_after: 60`, et recommande un backoff exponentiel côté client (preuve: E32)
- [DECLARED] Kiro CLI exécute des prompts en headless dans la CI/CD avec une authentification par clé API et se branche aux éditeurs via ACP (preuve: E22)
## GAPS
- [UNKNOWN] Aucun jeton d'authentification sur le hub local : seul l'en-tête déclaratif `X-Client-Process` identifie le client (recherche: SERVER_TOKEN; require_auth dans app/,tools/) -- lacune non jugee (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Le délai `retry_after` des réponses 429 fournisseur n'est pas exploité dans la cascade (recherche: retry_after; rate_limit_exceeded dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Le fournisseur LongCat ne figure pas dans la cascade (recherche: LongCat; longcat dans app/,tools/) -- lacune non jugee (DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=CONTRADICTED)

## MINIMAL_EXPERIMENT
- Créer un faux fournisseur local au format OpenAI qui renvoie un 429 avec `{"error":{"code":"rate_limit_exceeded","retry_after":2}}`, puis le brancher en tête de `ask_cascade`.
- Mesurer si la cascade bascule immédiatement ou attend `retry_after`, et compter les appels envoyés pendant la fenêtre de limitation.
- Critère de réussite : aucun appel vers ce fournisseur avant l'expiration de `retry_after`, et la cascade passe au fournisseur suivant sans erreur remontée.
- Hors périmètre : aucune clé LongCat réelle, aucun appel réseau sortant.

## NR
- `test_cascade_respecte_retry_after_nr` : un 429 avec `retry_after` doit écarter le fournisseur pendant ce délai.
- `test_cascade_429_sans_retry_after_nr` : un 429 sans `retry_after` doit déclencher le backoff exponentiel sans planter.
- `test_client_process_inconnu_nr` : un en-tête `X-Client-Process` absent doit toujours donner `INCONNU` (non-régression de `_client_process`).
- `test_reseau_client_illisible_nr` : une IP illisible doit toujours donner None (non-régression de `_reseau_client`).

## DECISION
valeur: EXPERIENCE
- Le delta actionnable est la gestion du 429 `retry_after` dans la cascade LLM. L'authentification par jeton du hub local reste une lacune à instruire séparément.
- Pas d'intégration de Qwen Code ni de Kiro : leur harnais recouvre les capacités existantes de Nokido.
- Source : wj_5e1694436f.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 5 partielles, 2 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les prérequis d'installation et les protocoles d'authentification pour chaque outil (Qwen Code, Kiro CLI, Qoder CLI, LongCat API) ? (affirmations: 1, 2, 4, 6)
- [NON_COUVERTE] Quels sont les volumes exacts, les limites de débit (rate limits) et les conditions de renouvellement des quotas gratuits offerts ?
- [PARTIELLE] Comment configurer et exécuter chaque outil en mode non interactif pour une automatisation par script (CI/CD ou agents) ? (affirmations: 3, 6)
- [PARTIELLE] Quels sont les protocoles de communication supportés (Agent Client Protocol / ACP, SSE, gRPC, REST) par chaque exécuteur ? (affirmations: 3, 4, 6)
- [PARTIELLE] Quels sont les coûts induits et les mécanismes de bascule (fallback) en cas de dépassement des quotas gratuits ? (affirmations: 1, 5)
- [NON_COUVERTE] Quelles sont les limites techniques intrinsèques (taille de contexte, formats de fichiers pris en charge, latence) de chaque solution ?
- [PARTIELLE] Comment ces CLI se comparent-ils en termes de consommation de tokens et de souveraineté des données pour un usage local-first ? (affirmations: 1, 2)

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 2/6, hors sujet 4 ; lacunes 0/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T03:37:32.783411+00:00

> Couverture de la matiere : COMPLETE -- 8/41 fragments cites, 41/41 montres en entier au modele ; non cites : E2, E3, E4, E7, E8, E9, E10, E11, E13, E14, E15, E16, E17, E18, E19, E20, E21, E23, E24, E25, E26, E29, E30, E31, E33, E34, E35, E36, E37, E38, E39, E40, E41
