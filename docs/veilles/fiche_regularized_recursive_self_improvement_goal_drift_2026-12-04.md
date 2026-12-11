## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- This paper proposes _Self-Aware Recursively Self-Improving_ (SARSI) agents: governed agents that maintain a persistent, machine-readable self-model of identity, goals, capabilities, limitations, uncertainty, relationships, autobiographical history, and developmental change, and use that model to guide and evaluate recursive improvement. (source: https://arxiv.org/abs/2607.12254v2)
- Each agent has a signed goal contract, bounded scope, validated tool registry, tool tests, end-to-end benchmarks, owner-controlled autonomy, routing, memory, self-model, and improvement policy. (source: https://arxiv.org/abs/2607.12254v2)
- Keywords: self-aware agents; recursive self-improvement; SARSI; computational self-awareness; LLM agents; autonomous agents; agent scope; tool benchmarks; personal singularity; agent governance. (source: https://arxiv.org/abs/2607.12254v2)
- This is functional computational self-awareness, not a claim of sentience or phenomenal consciousness. (source: https://arxiv.org/abs/2607.12254v2)
- A functional model of agent self-awareness covering identity, autobiographical continuity, goals, scope, capabilities, knowledge boundaries, uncertainty, tool authority, social context, and developmental history. (source: https://arxiv.org/abs/2607.12254v2)

## NOKIDO_EXISTING
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))
- `app/forge_llm_router.py:1427` LLMRouter (Metabolisme LLM (routage/backends))
- `app/forge_llm_transport.py:46` LLMTransport (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « This paper proposes _Self-Aware Recursively Self-Improving_ (SARSI) agents: governed agents that maintain a persistent, machine-readable self-model of identity, goals, capabilities, limitations, uncertainty, relationship » extrait verbatim des fragments complets (rag_chunks) (source: wj_56b55aaac9)
- [OBSERVED] score deterministe 88/100 = nouveaute 30 + pertinence 20 (cos moyen top-3 0.644, embedder local BGE-M3) + vivant 20 + densite technique 3 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_56b55aaac9_regularized_recursive_self_improvement_g_2026-12-04.md@24942d20fbca)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_llm_budget.py:234)

## GAPS
- mot-cle « drift » sans emplacement correspondant dans le code cite
- mot-cle « improvement » sans emplacement correspondant dans le code cite
- mot-cle « alignment » sans emplacement correspondant dans le code cite
- mot-cle « constraint » sans emplacement correspondant dans le code cite
- mot-cle « system » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_56b55aaac9_regularized_recursive_self_improvement_g_2026-12-04.md@24942d20fbca), score 88 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_56b55aaac9 par la voie deterministe de l'organe
