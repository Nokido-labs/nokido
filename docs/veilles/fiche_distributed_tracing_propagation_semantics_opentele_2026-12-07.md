# Fiche Pipeline B — wj_f1ca669a02 (distributed tracing, propagation de contexte, conventions sémantiques)

## PATTERNS
- Traçage non intrusif via eBPF : le contexte de trace est injecté et extrait côté noyau, sans modifier le code applicatif.
- Propagation du contexte à travers des frontières asynchrones (files de messages) : un porteur clé/valeur texte, injection chez l'émetteur, extraction chez le consommateur avant le span enfant.
- Corrélation de bout en bout d'une session agentique sous un seul `traceparent` W3C : entrée API, retrieval RAG, inférence LLM, appels d'outils MCP, tours de boucle agent, avec les spans `gen_ai.*`.
- Échantillonnage en queue (tail-based) : on garde toutes les traces en erreur, en boucle ou lentes, et seulement une fraction du trafic nominal.
- Nettoyage des PII de télémétrie à la périphérie du collecteur, avant stockage.

## NOKIDO_EXISTING
- [UNKNOWN] Le périmètre des ancres de veille cite OpenTelemetry comme terme de surveillance (source: config/soif_ancres_perimetre.json:21) (code: - -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED(deterministe) ; gemini-4-hydrogen-low=NOT_SUPPORTED(deterministe))
- [OBSERVED] OpenTelemetry n'apparaît dans le code que comme cause de panne : le cœur natif de semgrep construit un client OpenTelemetry au lancement et meurt sous compte de service, d'où la sonde `--version` des binaires (source: tools/forge_archi_lint.py:37) (code: C1 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Nahida trace les requêtes au niveau du noyau via eBPF, sans intrusion ni modification du noyau Linux (preuve: E1, E9, E14)
- [DECLARED] Zipkin, Jaeger, OpenTelemetry et OpenTracing exigent d'imbriquer du code de traçage dans le code source ou les bibliothèques tierces (preuve: E2, E3, E10)
- [DECLARED] OpenTelemetry transporte le contexte de trace à travers des frontières non HTTP comme les files de messages, via une interface TextMapCarrier qui lit et écrit des clés de métadonnées texte (preuve: E53)
- [DECLARED] Les émetteurs OpenTelemetry injectent le contexte du span actif dans les messages sortants et les consommateurs l'extraient avant de démarrer les spans enfants (preuve: E53)
- [DECLARED] Les spans gen_ai.* avec corrélation W3C relient l'API d'entrée, le retrieval RAG, l'inférence LLM, les appels d'outils MCP et les tours de boucle agent sous un seul traceparent W3C (preuve: E83)
- [DECLARED] L'échantillonnage en queue conserve 100 % des traces en erreur, en boucle ou lentes, échantillonne 10 % du trafic nominal, et les PII sont nettoyées au collecteur OTel avant stockage (preuve: E83)
## GAPS
- [UNKNOWN] Pas de propagation d'un identifiant de trace W3C entre l'orchestrateur, les sous-processus et les appels de fournisseurs LLM (recherche: traceparent; TraceContextTextMapPropagator; start_as_current_span dans app/,tools/) -- recherche tronquee (43 occurrences > 40 dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs traceparent; TraceContextTextMapPropagator; start_as_current_span)
- [UNKNOWN] Pas de spans sémantiques pour les appels LLM et les outils MCP (recherche: gen_ai.operation.name; gen_ai.request.model dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de rétention ciblée des traces en erreur ou en boucle, de type tail sampling (recherche: tail_sampling; TailSamplingProcessor dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de nettoyage des PII sur les attributs de télémétrie avant persistance (recherche: redact_span_attributes; SpanProcessor dans app/,tools/) (2 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs redact_span_attributes; SpanProcessor)

## MINIMAL_EXPERIMENT
- Périmètre : une seule chaîne forge (orchestrateur → un sous-processus outil → un appel fournisseur LLM), opentelemetry-sdk en dépendance optionnelle.
- Exporteur local uniquement (fichier JSONL ou console), aucun exporteur OTLP réseau par défaut : c'est le mode de défaillance déjà vu avec semgrep (tools/forge_archi_lint.py:37).
- Un span racine par tâche ; `traceparent` passé au sous-processus par variable d'environnement, puis extrait côté enfant.
- Attributs `gen_ai.request.model` et `gen_ai.operation.name` sur l'appel LLM ; aucun contenu de prompt ou de réponse dans les attributs.
- Mesure : part des spans enfants rattachés au même trace_id (cible 100 % sur la chaîne), surcoût de latence par tâche comparé à un run sans traçage.
- Source de veille : wj_f1ca669a02.

## NR
- Sans opentelemetry installé, la chaîne forge s'exécute sans changement et sans exception.
- Aucun exporteur ne tente de connexion réseau tant qu'il n'est pas configuré explicitement.
- Le trace_id du sous-processus est identique à celui du span racine.
- Aucun attribut de span ne contient de texte de prompt, de clé API ou d'e-mail.
- Le surcoût de latence mesuré reste sous un seuil fixé avant l'essai (ex. 3 %).

## DECISION
valeur: EXPERIENCE
- La partie eBPF/noyau Linux (Nahida, Deepflow) n'est pas transposable à un hôte Windows local-first. Écartée.
- La propagation W3C, les spans `gen_ai.*` et la rétention des traces en erreur ou en boucle répondent à des manques non trouvés dans Nokido. On valide d'abord par l'essai borné ci-dessus avant d'intégrer.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de propagation des contextes de trace (W3C Trace Context) à travers les limites de processus et de protocoles dans OpenTelemetry ? (affirmations: 3, 4)
- [NON_COUVERTE] Quelles sont les conditions requises pour assurer une intégrité de propagation sans perte de données sous forte charge asynchrone ?
- [NON_COUVERTE] Quelles sont les limites techniques actuelles de la propagation de métadonnées volumineuses (baggage) sur la latence réseau ?
- [NON_COUVERTE] Quel est l'impact chiffré sur l'utilisation CPU et mémoire des agents d'instrumentation lors de la propagation à haut débit ?
- [NON_COUVERTE] Comment OpenTelemetry compare-t-il ses spécifications de propagation face aux standards historiques (B3, Jaeger, Datadog) en termes de surcharge ?
- [NON_COUVERTE] Quelle est la méthodologie d'application pratique pour auditer et valider la conformité de la propagation distribuée dans une architecture microservices hétérogène ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 1/2, hors sujet 0 ; lacunes 1/4 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:41:02.664651+00:00

> Couverture de la matiere : PARTIAL -- 8/90 fragments cites, 41/90 montres en entier au modele ; non cites : E4, E5, E6, E7, E8, E11, E12, E13, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46 ; tronques : E42 ; NON montres au modele : E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82
