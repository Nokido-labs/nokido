## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Zep’s graph construction begins with the ingestion of raw data units called Episodes. (source: https://arxiv.org/abs/2501.13956v1)
- Episodes and their derived semantic edges maintain bidirectional indices that track the relationships between edges and their source episodes. (source: https://arxiv.org/abs/2501.13956v1)
- We introduce Zep, a novel memory layer service for AI agents that outperforms the current state-of-the-art system, MemGPT, in the Deep Memory Retrieval (DMR) benchmark. (source: https://arxiv.org/abs/2501.13956v1)
- Importantly, the same fact can be extracted multiple times between different entities, enabling Graphiti to model complex multi-entity facts through an implementation of hyper-edges. (source: https://arxiv.org/abs/2501.13956v1)
- The central result is the stale-fact-error rate: when required to answer, RAG serves the superseded value 15–40% of the time; MemStrata drives this to ∼0%{\sim}0\%, a failure class RAG cannot avoid by construction. (source: https://arxiv.org/abs/2606.26511v1)

## NOKIDO_EXISTING
- `app/forge_graph_rag.py:89` GraphRAG (Memoire (hippocampe/RAG))
- `app/forge_graph_rag_hops.py:156` graph_rag_search (Memoire (hippocampe/RAG))
- `app/forge_handler_rag.py:29` _handle_rag (Memoire (hippocampe/RAG))

## EVIDENCE
- [OBSERVED] « Zep’s graph construction begins with the ingestion of raw data units called Episodes. » extrait verbatim des fragments complets (rag_chunks) (source: wj_35c30c32ea)
- [OBSERVED] score deterministe 86/100 = nouveaute 30 + pertinence 16 (cos moyen top-3 0.600, embedder local BGE-M3) + vivant 20 + densite technique 5 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_35c30c32ea_graphiti_zep_temporal_knowledge_graph_ag_2026-12-04.md@0783d2a422ca)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_graph_rag.py:89)

## GAPS
- mot-cle « temporal » sans emplacement correspondant dans le code cite
- mot-cle « value » sans emplacement correspondant dans le code cite
- mot-cle « knowledge » sans emplacement correspondant dans le code cite
- mot-cle « model » sans emplacement correspondant dans le code cite
- mot-cle « edges » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_35c30c32ea_graphiti_zep_temporal_knowledge_graph_ag_2026-12-04.md@0783d2a422ca), score 86 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_35c30c32ea par la voie deterministe de l'organe
