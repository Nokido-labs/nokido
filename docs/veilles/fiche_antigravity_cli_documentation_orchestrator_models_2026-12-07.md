## PATTERNS
- Mode headless (`agy -p`) : un seul passage non interactif. La réponse sort sur stdout et les diagnostics sur stderr, ce qui permet de scripter le CLI et de l'utiliser en CI.
- Sortie lisible par machine : soit une enveloppe JSON unique en fin d'exécution (statut, réponse, erreur, durée, tours, usage), soit un flux NDJSON d'événements `init` → `step_update` → `result`.
- Réponse structurée : un `json-schema` passé en entrée contraint la réponse, et l'objet analysé est renvoyé dans `structured_output`.
- Chaque appel part sans état. Pour reprendre une conversation, on passe explicitement `continue`/`-c` ou un `conversation` suivi d'un ID.
- Limites de l'exécution : délai maximal via `print-timeout`, auto-approbation des permissions via `dangerously-skip-permissions`, confinement OS via `sandbox`.
- On choisit par drapeau le modèle (`model`), l'effort de raisonnement (`effort`) et l'agent (`agent`) pour chaque exécution.

## NOKIDO_EXISTING
- [UNKNOWN] Nokido distingue déjà le mode interactif et le mode autonome d'AGY à partir du registre `config/agent_identities.json`, et non d'une constante écrite en dur (source: tools/forge_task_executor.py:2040) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Un slot headless dont le profil n'a pas de magasin de jetons est refusé, sans repli sur le profil de l'owner (source: tools/forge_task_executor.py:3161) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [OBSERVED] Il existe un exécuteur headless dédié (source: tools/nokido_headless.py:71) (code: C3 @eff4ed995d2b)
- [OBSERVED] Une fonction de provenance est associée à l'exécution headless (source: tools/nokido_headless.py:80) (code: C4 @eff4ed995d2b)
- [UNKNOWN] Les modèles sont scorés et choisis par rôle via `best_for(role, arch)` (source: app/forge_agents.py:1847) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Les rôles sont attribués aux modèles par un algorithme glouton : 70 % profil statique, 30 % benchmark live (source: app/forge_agents.py:1186) (code: C6 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## EVIDENCE
- [DECLARED] Avec `-p`, `print` ou `prompt`, le CLI exécute une seule fois puis s'arrête ; la réponse va sur stdout et les diagnostics sur stderr (preuve: E2)
- [DECLARED] Avec `output-format json`, le CLI émet en fin d'exécution une enveloppe unique contenant conversation_id, status, response, error, duration_seconds, num_turns, structured_output, json_schema et usage (preuve: E6 -- PARTIALLY_SUPPORTED)
- [DECLARED] `json-schema` contraint la réponse à un schéma, et l'objet analysé apparaît dans `structured_output` (preuve: E7)
- [DECLARED] `output-format stream-json` émet des événements NDJSON : d'abord `init`, puis des `step_update`, et enfin `result` (preuve: E8, E9)
- [DECLARED] Les exécutions headless sont sans état par défaut ; on reprend le contexte avec `continue` ou `conversation` suivi d'un ID (preuve: E14, E15)
- [DECLARED] Le drapeau `print-timeout` vaut 0s par défaut, ce qui signifie attendre la fin du tour (preuve: E45, E46)
## GAPS
- [UNKNOWN] Aucune analyse de l'enveloppe JSON headless (statut et usage) n'a été trouvée dans l'exécuteur Nokido (recherche: structured_output; duration_seconds; num_turns dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Aucune réponse contrainte par schéma côté appel agy n'a été trouvée (recherche: json-schema; json_schema dans app/,tools/) (21 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs json-schema; json_schema)
- [UNKNOWN] Aucune borne temporelle native n'est transmise à agy en headless (recherche: print-timeout; print_timeout dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Aucune reprise de session par `conversation_id` n'a été trouvée (recherche: conversation_id; --conversation dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Aucune consommation du flux d'événements NDJSON n'a été trouvée (recherche: stream-json; step_update dans app/,tools/) -- lacune non jugee (DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=CONTRADICTED)

## MINIMAL_EXPERIMENT
- Dans `tools/nokido_headless.py`, derrière un drapeau désactivé par défaut, ajouter à l'appel agy `output-format json` et `print-timeout`.
- Analyser l'enveloppe JSON : un `status` différent de succès ou un code de sortie non nul conduit à un échec explicite, sans repli silencieux sur le texte brut.
- Tracer `usage`, `duration_seconds` et `conversation_id` dans la provenance (`_provenance`).
- Sur 10 tâches réelles, mesurer le taux d'enveloppes analysables et le nombre de timeouts, en comparant au mode texte actuel.

## NR
- Test : une enveloppe JSON valide est correctement analysée en statut, réponse et usage.
- Test : une enveloppe mal formée ou un code de sortie non nul lève une erreur explicite, sans réponse vide acceptée.
- Test : un `print-timeout` dépassé produit un échec typé et ne bloque pas le slot.
- Test : `SlotHeadlessNonAutorise` est toujours levée pour un profil sans magasin de jetons quand le drapeau JSON est actif.
- Test : `_interactive_clis` renvoie le même ensemble avec le drapeau activé et désactivé.

## DECISION
valeur: EXPERIENCE
Veille wj_27fb3d3604 : le mode headless JSON, `json-schema` et `print-timeout` d'agy sont exploitables. On les valide derrière un drapeau par l'expérience minimale avant toute généralisation.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes d'orchestration des modèles headless par l'Antigravity CLI en environnement souverain 2026? (affirmations: 1, 4, 5)
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour exécuter l'orchestration locale-first de cette CLI?
- [NON_COUVERTE] Quelles sont les limites opérationnelles en termes de latence et de taille de contexte pour ces modèles headless?
- [NON_COUVERTE] Quel est le coût en tokens et en ressources de calcul induit par l'utilisation de cet orchestrateur?
- [NON_COUVERTE] Comment l'Antigravity CLI se compare-t-elle aux orchestrateurs standard en matière d'efficacité et de consommation?
- [NON_COUVERTE] Quelles sont les applications pratiques directes pour l'automatisation DevOps et la sécurité locale?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 2/6, hors sujet 0 ; lacunes 1/5 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:50:47.962602+00:00

> Couverture de la matiere : PARTIAL -- 9/56 fragments cites, 51/56 montres en entier au modele ; non cites : E1, E3, E4, E5, E10, E11, E12, E13, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E47, E48, E49 ; tronques : E52 ; NON montres au modele : E53, E54, E55, E56
