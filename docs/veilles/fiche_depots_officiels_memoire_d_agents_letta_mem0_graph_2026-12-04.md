## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Graphiti is a framework for building and querying temporal context graphs for AI agents. (source: https://github.com/getzep/graphiti)
- Unlike static knowledge graphs, Graphiti's context graphs track how facts change over time, maintain provenance to source data, and support both prescribed and learned ontology — making them purpose-built for agents operating on evolving, real-world data. (source: https://github.com/getzep/graphiti)
- Use Graphiti to: - Build temporal knowledge graphs that evolve with every interaction — tracking what's true now and what was true before. (source: https://github.com/getzep/graphiti)

## NOKIDO_EXISTING
- `app/forge_graph_rag.py:89` GraphRAG (Memoire (hippocampe/RAG))
- `app/forge_graph_rag_hops.py:156` graph_rag_search (Memoire (hippocampe/RAG))
- `app/forge_handler_rag.py:29` _handle_rag (Memoire (hippocampe/RAG))

## EVIDENCE
- [OBSERVED] « Graphiti is a framework for building and querying temporal context graphs for AI agents. » extrait verbatim des fragments complets (rag_chunks) (source: wj_064b153151)
- [OBSERVED] score deterministe 79/100 = nouveaute 30 + pertinence 7 (cos moyen top-3 0.491, embedder local BGE-M3) + vivant 20 + densite technique 8 + source 14, triage hors_sujet (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_064b153151_depots_officiels_memoire_d_agents_letta_2026-12-04.md@0e3436049179)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_graph_rag.py:89)

## GAPS
- mot-cle « import » sans emplacement correspondant dans le code cite
- mot-cle « print » sans emplacement correspondant dans le code cite
- mot-cle « Memory » sans emplacement correspondant dans le code cite
- mot-cle « Graphiti graphiti » sans emplacement correspondant dans le code cite
- mot-cle « data » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune : matiere hors du theme (cos moyen top-3 0.491, embedder local BGE-M3), relancer la veille sur de meilleures sources plutot que la digerer

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: A_ECARTER
- triage hors_sujet de wj_064b153151 par la voie deterministe de l'organe
