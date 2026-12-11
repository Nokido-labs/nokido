## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Single-agent leaf execution replaces each leaf’s local orchestration with a single ReAct researcher while retaining HTN planning, synthesis, and task-network rebuilding. (source: https://arxiv.org/abs/2610.22195)
- The full system’s higher accuracy therefore comes at the cost of this additional research, which the rebuilding mechanism makes possible by retaining findings and revising the task network when the initial decomposition cannot resolve the task. (source: https://arxiv.org/abs/2610.22195)
- This summary conditions the construction of a new network rooted at the original task, providing planning context rather than automatically marking any new subtask as completed, so that the next epoch can pursue a different decomposition while retaining useful evidence. (source: https://arxiv.org/abs/2610.22195)
- The Planner emits its decision through tool calls. (source: https://arxiv.org/abs/2610.22195)
- For decomposition, it emits one decompose call per subtask. (source: https://arxiv.org/abs/2610.22195)

## NOKIDO_EXISTING
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))
- `app/forge_llm_router.py:1427` LLMRouter (Metabolisme LLM (routage/backends))
- `app/forge_llm_transport.py:46` LLMTransport (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « Single-agent leaf execution replaces each leaf’s local orchestration with a single ReAct researcher while retaining HTN planning, synthesis, and task-network rebuilding. » extrait verbatim des fragments complets (rag_chunks) (source: wj_8ab8cf75a3)
- [OBSERVED] score deterministe 88/100 = nouveaute 30 + pertinence 20 (cos moyen top-3 0.653, embedder local BGE-M3) + vivant 20 + densite technique 3 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_8ab8cf75a3_goap_goal_oriented_action_planning_hiera_2026-12-03.md@a6a9c5f80112)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_llm_budget.py:234)

## GAPS
- mot-cle « task » sans emplacement correspondant dans le code cite
- mot-cle « execution » sans emplacement correspondant dans le code cite
- mot-cle « planning » sans emplacement correspondant dans le code cite
- mot-cle « decomposition » sans emplacement correspondant dans le code cite
- mot-cle « leaf » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_8ab8cf75a3_goap_goal_oriented_action_planning_hiera_2026-12-03.md@a6a9c5f80112), score 88 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_8ab8cf75a3 par la voie deterministe de l'organe
