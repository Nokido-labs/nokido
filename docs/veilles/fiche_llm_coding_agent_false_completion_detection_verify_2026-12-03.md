## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Figure 4: Changes proposed by _AlphaEvolve_ to discover faster matrix multiplication algorithms. (source: https://arxiv.org/abs/2506.13131)
- Figure 4: Changes proposed by _AlphaEvolve_ to discover faster matrix multiplication algorithms. (source: https://arxiv.org/abs/2506.13131)
- Figure 4: Changes proposed by _AlphaEvolve_ to discover faster matrix multiplication algorithms. (source: https://arxiv.org/abs/2506.13131)

## NOKIDO_EXISTING
- `app/forge_graph_search.py:20` search (Graph/Connaissances)
- `app/forge_handler_evolve.py:40` handle_evolve (Cognition/Agentique/Raisonnement)
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « Figure 4: Changes proposed by _AlphaEvolve_ to discover faster matrix multiplication algorithms. » extrait verbatim des fragments complets (rag_chunks) (source: wj_6a93a6c658)
- [OBSERVED] score deterministe 77/100 = nouveaute 30 + pertinence 7 (cos moyen top-3 0.484, embedder local BGE-M3) + vivant 20 + densite technique 5 + source 15, triage hors_sujet (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_6a93a6c658_llm_coding_agent_false_completion_detect_2026-12-03.md@0d347e09a395)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_graph_search.py:20)

## GAPS
- mot-cle « AlphaEvolve » sans emplacement correspondant dans le code cite
- mot-cle « arxiv.org html » sans emplacement correspondant dans le code cite
- mot-cle « https arxiv.org » sans emplacement correspondant dans le code cite
- mot-cle « matrix multiplication » sans emplacement correspondant dans le code cite
- mot-cle « algorithm » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune : matiere hors du theme (cos moyen top-3 0.484, embedder local BGE-M3), relancer la veille sur de meilleures sources plutot que la digerer

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: A_ECARTER
- triage hors_sujet de wj_6a93a6c658 par la voie deterministe de l'organe
