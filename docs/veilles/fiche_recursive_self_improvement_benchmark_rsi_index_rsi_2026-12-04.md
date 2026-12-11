## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- The environment’s configurable controls also let us examine how outcomes vary with the starting harness, available budget, and access to external data. (source: https://arxiv.org/abs/2610.10310v1)
- Our contributions are threefold: * • An Agent-Native RSI Environment. (source: https://arxiv.org/abs/2610.10310v1)
- We define RSI-Index, compare six frontier research models across five benchmarks, and analyze how research decisions and experimental settings shape improvement. (source: https://arxiv.org/abs/2610.10310v1)
- In the Harness track, it revises the execution code with model weights held fixed. (source: https://arxiv.org/abs/2610.10310v1)
- In the Harness track, it revises the execution code with model weights held fixed. (source: https://arxiv.org/abs/2610.10310v1)

## NOKIDO_EXISTING
- `app/forge_research_agent.py:366` research_agent (Cognition/Agentique/Raisonnement)
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))
- `app/forge_llm_router.py:1427` LLMRouter (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « The environment’s configurable controls also let us examine how outcomes vary with the starting harness, available budget, and access to external data. » extrait verbatim des fragments complets (rag_chunks) (source: wj_e1e8020231)
- [OBSERVED] score deterministe 89/100 = nouveaute 30 + pertinence 19 (cos moyen top-3 0.642, embedder local BGE-M3) + vivant 20 + densite technique 5 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_e1e8020231_recursive_self_improvement_benchmark_rsi_2026-12-04.md@7dfe65be47c5)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_research_agent.py:366)

## GAPS
- mot-cle « harness » sans emplacement correspondant dans le code cite
- mot-cle « training » sans emplacement correspondant dans le code cite
- mot-cle « Service » sans emplacement correspondant dans le code cite
- mot-cle « data » sans emplacement correspondant dans le code cite
- mot-cle « agents » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_e1e8020231_recursive_self_improvement_benchmark_rsi_2026-12-04.md@7dfe65be47c5), score 89 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_e1e8020231 par la voie deterministe de l'organe
