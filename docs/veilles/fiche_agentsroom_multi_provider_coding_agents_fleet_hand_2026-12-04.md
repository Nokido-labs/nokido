## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- The predicted crossover sits at depth 10 and the shallowest depth we ran was 20, so the runs test the winner past the crossover and not the crossing itself. (source: https://arxiv.org/abs/2610.06069v1)
- [3]](#bib.bib3) prove that the relative gain of a multi-agent system over a single agent increases in both task depth and task width, and grows without bound in depth. (source: https://arxiv.org/abs/2610.06069v1)
- The predicted crossover sits at depth 10 and the shallowest depth we ran was 20, so the runs test the winner past the crossover and not the crossing itself. (source: https://arxiv.org/abs/2610.06069v1)

## NOKIDO_EXISTING
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))
- `app/forge_llm_router.py:1427` LLMRouter (Metabolisme LLM (routage/backends))
- `app/forge_llm_transport.py:46` LLMTransport (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « The predicted crossover sits at depth 10 and the shallowest depth we ran was 20, so the runs test the winner past the crossover and not the crossing itself. » extrait verbatim des fragments complets (rag_chunks) (source: wj_0b6032000a)
- [OBSERVED] score deterministe 72/100 = nouveaute 30 + pertinence 7 (cos moyen top-3 0.491, embedder local BGE-M3) + vivant 20 + densite technique 0 + source 15, triage hors_sujet (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_0b6032000a_agentsroom_multi_provider_coding_agents_2026-12-04.md@6202db763bb2)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_llm_budget.py:234)

## GAPS
- mot-cle « model » sans emplacement correspondant dans le code cite
- mot-cle « agent » sans emplacement correspondant dans le code cite
- mot-cle « context » sans emplacement correspondant dans le code cite
- mot-cle « task » sans emplacement correspondant dans le code cite
- mot-cle « handoff » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune : matiere hors du theme (cos moyen top-3 0.491, embedder local BGE-M3), relancer la veille sur de meilleures sources plutot que la digerer

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: A_ECARTER
- triage hors_sujet de wj_0b6032000a par la voie deterministe de l'organe
