## PATTERNS
- Une seule interface de pilotage commande plusieurs backends d'agents (local, Docker, VM, cloud), et l'on passe de l'un à l'autre sans changer d'interface.
- Chaque conversation peut tourner dans son propre conteneur, avec son propre serveur d'agent. Son espace de travail et son état restent persistés.
- Un contrôle de vivacité arrête le processus en échec visible si le serveur ne répond plus. La relance est confiée à une politique de redémarrage externe.
- Le séquenceur d'automatisations décide quand une tâche part (planning, webhooks, historique des exécutions), et le serveur d'agent décide ce qui s'exécute.
- Le service écoute par défaut sur la boucle locale avec une clé de session injectée. Si l'écoute s'ouvre sur le réseau, l'injection de la clé est coupée et une clé API est exigée.
- Côté chaîne d'approvisionnement, un paquet doit avoir au moins 7 jours avant d'être installé, et l'installation rejoue le lockfile tel qu'il a été commité.

## NOKIDO_EXISTING
- [OBSERVED] Le module de cartographie des outils du dépôt mentionne OpenHands (source: app/forge_repo_map_tools.py:4) (code: C1 @eff4ed995d2b)
- [OBSERVED] Le lanceur de campagne de veille mentionne OpenHands (source: tools/forge_veille_campagne_run.py:11) (code: C2 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Agent Canvas fait tourner OpenHands, Claude Code, Codex, Gemini, Pi, OpenCode ou tout agent compatible ACP, sur des backends locaux, distants ou cloud (preuve: E1)
- [DECLARED] Les automatisations s'intègrent à Slack, GitHub et Linear, et se déclenchent sur un planning ou sur des événements webhook (preuve: E2)
- [DECLARED] L'entrypoint arrête le conteneur avec le code de sortie 1 quand l'Agent Server ne répond plus à son contrôle `/alive` pendant environ 30 secondes, et la relance automatique demande une politique `restart unless-stopped` (preuve: E6)
- [DECLARED] Avec `OH_CONVERSATION_RUNTIME=docker`, chaque nouvelle conversation tourne dans son propre conteneur, avec son Agent Server et ses outils. Cela isole l'exécution des conversations, mais pas le service d'automatisation (preuve: E7)
- [DECLARED] Les lanceurs locaux écoutent seulement sur la boucle locale pour que la clé de session injectée ne soit pas joignable depuis le réseau. Avec une écoute sur toutes les interfaces, la clé n'est pas injectée et une clé API est demandée (preuve: E8)
- [DECLARED] Le service d'automatisation décide quand le travail s'exécute et transmet les conversations à l'Agent Server/SDK, qui décide ce qui s'exécute (preuve: E10)
## GAPS
- [UNKNOWN] Pas de watchdog de vivacité qui fait tomber l'orchestrateur en échec visible quand un sidecar ne répond plus (recherche: alive_watchdog; liveness_probe; exit_on_unresponsive dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas d'isolation d'exécution par conversation, avec un conteneur et un état persisté propres à chacune (recherche: conversation_runtime_docker; per_conversation_sandbox dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de registre de backends d'agents permettant de passer de l'un à l'autre depuis un même point de contrôle (recherche: agent_backend_registry; switch_backend dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de garde réseau qui coupe l'injection de la clé de session quand l'écoute sort de la boucle locale (recherche: bind_host_guard; session_key_injection dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de filtre sur l'âge minimal des dépendances à l'installation (recherche: min_release_age dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Écrire un watchdog qui interroge un endpoint de vivacité du sidecar local toutes les 5 s, puis sort avec le code 1 après environ 30 s sans réponse.
- Le brancher sur un seul organe long, sans toucher au thymus.
- Mesurer le délai entre la panne simulée (processus suspendu) et la sortie en code 1, puis vérifier que la relance passe par le superviseur externe.
- Critère de réussite : aucun état « zombie » qui répond en erreur 502 ou équivalent pendant plus de 35 s.

## NR
- Test : un sidecar suspendu entraîne une sortie en code 1 en 35 s au plus.
- Test : un sidecar sain ne déclenche aucune sortie sur 5 minutes, donc pas de faux positif.
- Test : une réponse lente mais sous le seuil ne provoque pas de sortie.
- Test : le watchdog ne lit et n'écrit aucun fichier d'état hors de son propre répertoire.

## DECISION
valeur: EXPERIENCE
- Veille wj_3a76fe5d23 (OpenHands Agent Canvas) : le motif le plus actionnable à coût minimal est le watchdog de vivacité qui provoque un échec visible.
- Isolation par conversation, registre de backends et garde de clé de session sont gardés comme candidats NOUVEAU, à condition que les recherches de GAPS confirment l'absence.
- Le code des deux citations de NOKIDO_EXISTING est illisible : on ne sait pas ce que Nokido fait déjà d'OpenHands au-delà de ces mentions.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes architecturaux fondamentaux de la plateforme OpenHands pour l'exécution autonome de tâches de développement en 2026 ? (affirmations: 4, 6)
- [PARTIELLE] Quelles sont les conditions matérielles, logicielles et d'environnement d'exécution requises pour déployer OpenHands en mode local-first souverain ? (affirmations: 4, 5)
- [NON_COUVERTE] Quelles sont les limites actuelles d'OpenHands en matière de résolution de bugs complexes et de gestion des dépendances circulaires ?
- [NON_COUVERTE] Quels sont les coûts de calcul, d'inférence LLM et de stockage associés à l'utilisation continue d'OpenHands pour un projet de taille moyenne ?
- [NON_COUVERTE] Comment OpenHands se compare-t-il aux solutions concurrentes (Aider, Claude Engineer, agent open-source équivalent) en termes de latence et de taux de réussite ?
- [NON_COUVERTE] Quels cas d'usage industriels concrets peuvent être confiés à OpenHands de manière fiable sans supervision humaine constante ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 2/2, hors sujet 0 ; lacunes 0/5 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T03:42:28.998496+00:00

> Couverture de la matiere : COMPLETE -- 6/11 fragments cites, 11/11 montres en entier au modele ; non cites : E3, E4, E5, E9, E11
