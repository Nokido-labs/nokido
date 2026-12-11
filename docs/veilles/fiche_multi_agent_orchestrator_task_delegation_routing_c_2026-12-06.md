## PATTERNS
- [DECLARED] Agents operating in loops require observable completion conditions and rigorous permission boundaries (preuve: E1 -- PARTIALLY_SUPPORTED)
- [UNKNOWN] Installation, permission enforcement, sandboxing, and OS isolation form distinct control stack layers that must not be conflated (preuve: E1 -- DESACCORD : jury en desaccord : claude-opus-4-8=CONTRADICTED ; gemini-3.1=PARTIALLY_SUPPORTED ; reparation rejetee (forme ou preuve hors de ses propres preuves))
- [DECLARED] Third-party connectors, MCP servers, and skills constitute software supply-chain dependencies requiring governance (preuve: E1 -- PARTIALLY_SUPPORTED)
- [DECLARED] Trust in agentic execution must rest on verified evidence rather than agent self-reporting (preuve: E1)
- [DECLARED] Authentication paths and subscription states dictate feature availability across CLI and cloud surfaces (preuve: E2, E4)
## NOKIDO_EXISTING
- [OBSERVED] L'orchestration des tâches et l'isolation des worktrees agent s'appuient sur un worktree dédié par slot et par agent sans repli sur la racine partagée (source: tools/forge_task_executor.py:7726) (code: C1 @b802591a77ef)
- [OBSERVED] L'identification des slots d'exécution Codex est paramétrée par variable d'environnement (source: tools/forge_task_executor.py:7750) (code: C2 @b802591a77ef)

## EVIDENCE
- [DECLARED] Capability without a defined and observable completion condition is not productivity (preuve: E1)
- [DECLARED] Sandboxing is unavailable on native Windows while Chrome integration is unsupported under WSL 2 (preuve: E3, E4)
- [DECLARED] Working folder boundaries act as permission prompts rather than strict hardware walls for un-sandboxed routines (preuve: E6 -- PARTIALLY_SUPPORTED)
- [DECLARED] Effort levels and configuration flags exhibit behavioral differences across CLI, VS Code extension, and API surfaces (preuve: E7, E8 -- PARTIALLY_SUPPORTED)
- [DECLARED] Early inspection of file reads, external actions, and delegation briefs prevents systemic failure modes (preuve: E9 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] absence de validation formelle des conditions de complétude avant validation de tâche (recherche: motif dans app/,tools/) -- lacune non instrumentee : motif de gabarit recopie de la consigne (motif)
- [UNKNOWN] absence de crosswalk explicite entre les frameworks de gouvernance externe et la pile de contrôle locale (recherche: motif dans app/,tools/) -- lacune non instrumentee : motif de gabarit recopie de la consigne (motif)
- [UNKNOWN] absence de registre d'incidents d'exécution fondé sur des preuves vérifiées (recherche: motif dans app/,tools/) -- lacune non instrumentee : motif de gabarit recopie de la consigne (motif)

## MINIMAL_EXPERIMENT
- [DECLARED] Ajouter un mécanisme de vérification explicite des conditions de complétude par observable avant validation de tâche (preuve: E1 -- PARTIALLY_SUPPORTED)
## NR
- [UNKNOWN] Aucune exécution réseau non contrôlée ni contournement des bacs à sable ne doivent être tolérés dans les worktrees de tâches (preuve: E1, E3 -- DESACCORD : jury en desaccord : claude-opus-4-8=NOT_SUPPORTED ; gemini-3.1=PARTIALLY_SUPPORTED ; reparation rejetee (forme ou preuve hors de ses propres preuves))
## DECISION
valeur: NOUVEAU

> Veille : `wj_edc74799a7` (reference posee par l'organe : le modele ne l'a pas citee)

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 5/5 couvertes, 0 partielles, 0 non couvertes, 0 illisibles.

- [COUVERTE] Quels sont les mécanismes exacts de routage et de délégation de tâches entre agents dans les architectures multi-agents actuelles de 2026 ? (affirmations: 1, 2, 3, 4, 5)
- [COUVERTE] Quelles sont les conditions requises pour déclencher un pré-contrôle (preflight) et une réessai (retry) automatisé en cas d'échec d'un sous-agent ? (affirmations: 6, 7, 8, 9, 10)
- [COUVERTE] Quels protocoles d'escalade gèrent la transition d'un agent autonome vers un contrôle humain ou un modèle souverain local-first ? (affirmations: 1, 2, 3, 4, 5)
- [COUVERTE] Quels sont les coûts computationnels et en tokens associés à l'utilisation conjointe d'agents en arrière-plan (background agents) et de subagents spécialisés ? (affirmations: 1, 2, 3, 4, 5)
- [COUVERTE] Comment les solutions OpenHands, SWE-agent, Claude Code et Cursor comparent-elles leurs capacités de délégation et de persistance d'état ? (affirmations: 1, 2, 3, 4, 5)

> Manifeste : modele gemini-flash-lite-latest ; code @b802591a77ef ; preuves 4/4 ; code 2/4, hors sujet 2 ; lacunes 0/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T21:51:35.314478+00:00

> Couverture de la matiere : SAMPLED -- 8/46 fragments cites, 46/46 montres en entier au modele ; 66 ecarte(s) par le tri au budget ; non cites : E5, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46
