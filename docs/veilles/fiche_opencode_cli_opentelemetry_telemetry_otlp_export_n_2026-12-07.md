## PATTERNS
- L'agent de code émet ses traces, métriques et logs en OTLP vers n'importe quel collecteur compatible. Un seul point de configuration fixe l'adresse du collecteur et le protocole de transport (grpc ou http).
- On peut couper chaque type de signal séparément, et même une métrique ou un type de trace précis, sans toucher aux autres.
- Le contenu sensible (prompts, contexte vu par le modèle) n'est pas capturé par défaut. Il faut l'activer explicitement, et seulement vers un collecteur de confiance.
- Le contexte de trace W3C (`traceparent`) passe de l'agent vers la passerelle LLM. Il est limité aux requêtes de la boucle principale et à une liste de fournisseurs autorisés.
- Les en-têtes d'authentification peuvent être générés au moment voulu par un programme externe. Leurs valeurs ne sont jamais journalisées.
- Les noms de métriques peuvent être préfixés pour réutiliser un tableau de bord existant.

## NOKIDO_EXISTING
- [OBSERVED] `_collector_present` vérifie par une courte connexion TCP qu'un collecteur OTLP accepte `host:port`. Un collecteur absent est traité comme une politique, pas comme une panne, et une adresse illisible compte comme absente. (source: tools/forge_otel_export.py:56) (code: C1 @eff4ed995d2b)
- [OBSERVED] Une fonction d'export de span existe déjà côté Nokido. (source: tools/forge_otel_export.py:172) (code: C2 @eff4ed995d2b)
- [OBSERVED] L'exécuteur de tâches construit une clé de modèle OpenCode de la forme `OPENCODE:<MODELE>`, donc il lance déjà des modèles OpenCode. (source: tools/forge_task_executor.py:1689) (code: C3 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] L'adresse du collecteur OTLP se règle avec `OPENCODE_OTLP_ENDPOINT`, qui exige un schéma d'URL explicite, et le protocole avec `OPENCODE_OTLP_PROTOCOL` (grpc, http/protobuf, http/json). (preuve: E135)
- [DECLARED] Le plugin opencode-plugin-otel envoie en OTLP les métriques, logs et traces des sessions opencode, et suit le cycle de vie des sessions, les tokens, le coût et la durée des outils. (preuve: E187)
- [DECLARED] `OPENCODE_CAPTURE_PROMPT_IN_LOGS` peut faire fuiter des secrets ou des données personnelles issus des messages précédents, des instructions système ou du texte des outils. (preuve: E148)
- [DECLARED] La propagation de trace ajoute le `traceparent` W3C du span `opencode.llm` pour les fournisseurs listés dans `OPENCODE_TRACE_PROPAGATION_PROVIDERS`. Elle est désactivée si la variable n'est pas définie. (preuve: E148)
- [DECLARED] `OPENCODE_DISABLE_LOGS=1` coupe tous les logs OTLP du plugin, tandis que métriques et traces continuent d'être exportées. (preuve: E153, E154)
- [DECLARED] `OPENCODE_OTLP_HEADERS_HELPER` lance un script ou un binaire qui produit les en-têtes OTLP au format JSON. (preuve: E146)
## GAPS
- [UNKNOWN] Aucune activation de la télémétrie OTLP d'OpenCode trouvée dans les tâches OpenCode lancées par l'exécuteur. (recherche: OPENCODE_OTLP_ENDPOINT; OPENCODE_ENABLE_TELEMETRY dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune propagation du `traceparent` W3C entre les spans Nokido et les appels LLM trouvée. (recherche: traceparent; OPENCODE_TRACE_PROPAGATION_PROVIDERS dans app/,tools/) -- recherche tronquee (42 occurrences > 40 dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs traceparent; OPENCODE_TRACE_PROPAGATION_PROVIDERS)
- [UNKNOWN] Aucun verrou explicite trouvé contre la capture des prompts dans la télémétrie OpenCode. (recherche: OPENCODE_CAPTURE_PROMPT_IN_LOGS; OPENCODE_CAPTURE_MODEL_CONTEXT dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Sur une seule tâche OpenCode de l'exécuteur, définir `OPENCODE_ENABLE_TELEMETRY=1` et `OPENCODE_OTLP_ENDPOINT` vers le collecteur local, uniquement si `_collector_present` renvoie vrai.
- Forcer `OPENCODE_CAPTURE_PROMPT_IN_LOGS` et `OPENCODE_CAPTURE_MODEL_CONTEXT` à vide, et `OPENCODE_DISABLE_LOGS=1`, pour n'exporter que les traces et métriques.
- Mesurer le nombre de spans `opencode.llm` et `tool` reçus, ainsi que l'écart de durée de la tâche avec et sans télémétrie.
- Exiger un collecteur local uniquement, aucun point d'ingestion cloud.
- Seuil d'acceptation : au moins un span LLM reçu par tâche, un surcoût de durée inférieur à 5 %, et zéro contenu de prompt dans le collecteur.

## NR
- Collecteur absent : la tâche OpenCode se termine normalement, aucune variable OTLP n'est injectée et aucune exception ne remonte.
- Les variables de capture de prompt ou de contexte ne sont jamais présentes dans l'environnement transmis au sous-processus OpenCode.
- Un endpoint sans schéma d'URL est refusé avant le lancement, pas transmis tel quel.
- La clé `OPENCODE:<MODELE>` et la résolution du jeton restent inchangées.

## DECISION
valeur: EXPERIENCE
- Source : veille wj_32d7fea349. Nokido a déjà un export OTLP local et lance déjà OpenCode, mais il ne relie pas encore les deux. L'essai se limite à une tâche, avec un collecteur local et sans capture de contenu.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 3 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact d'export OTLP (natif versus via le plugin opencode-plugin-otel) pour l'outil OpenCode CLI ? (affirmations: 1, 2, 6)
- [PARTIELLE] Quelles sont les conditions de configuration requises pour activer la variable d'environnement OPENCODE_OTLP_ENDPOINT ? (affirmations: 1)
- [PARTIELLE] Comment les métriques d'utilisation des tokens (token usage metrics) sont-elles capturées et structurées dans le payload OTLP sortant ? (affirmations: 2)
- [NON_COUVERTE] Quelles sont les limites de compatibilité et de performance de l'ingestion de ces flux OTLP par OpenObserve à la date du 07/12/2026 ?
- [NON_COUVERTE] Quels sont les coûts induits en ressources locales et en bande passante par l'activation continue de cette télémétrie sur OpenCode CLI ?
- [NON_COUVERTE] Comment cette approche d'observabilité se compare-t-elle aux méthodes de journalisation traditionnelles (fichiers de log locaux) en termes de latence et de surcharge ?
- [NON_COUVERTE] Quelle est l'application pratique pour corréler les métriques de tokens OpenCode avec les tableaux de bord de supervision centralisés dans OpenObserve ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 3/4, hors sujet 1 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:45:40.674753+00:00

> Couverture de la matiere : PARTIAL -- 6/229 fragments cites, 41/229 montres en entier au modele ; 171 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40 ; tronques : E42 ; NON montres au modele : E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82
