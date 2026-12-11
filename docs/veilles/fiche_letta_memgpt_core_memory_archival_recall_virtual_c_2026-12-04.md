## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Long-term memory remains a critical bottleneck for conversational AI agents, whose finite context windows cannot support coherent recall across thousands of turns. (source: https://arxiv.org/abs/2608.00009)
- We present AgentMemBench, a unified and fully reproducible benchmark that evaluates five memory management strategies under identical conditions: in-context windowing (ICW), external key-value store (EKV), graph-based episodic memory (GEM), compression-based summarisation (CBS), and web-augmented memory (WAM). (source: https://arxiv.org/abs/2608.00009)
- Our measured results show that (1) EKV dominates on every quality axis, achieving the highest macro-averaged Recall@5 (0.7920.792), MRR (0.6770.677), Answer F1 (0.1560.156), and Faithfulness (0.3540.354); (2) long-range recall is the decisive case: on LoCoMo, where the gold turn lies many sessions back, ICW, WAM, GEM, and CBS retrieve almost nothing (Recall@5 ≤0.005\leq 0.005) while EKV alone reaches 0.5730.573, showing that recency windows, summaries, and entity graphs collapse at long horizons and only dense retrieval scales; (3) CBS is the clear runner-up on retrieval (macro 0.5560.556) by inheriting the provenance of the turns it compresses; (4) WAM is equivalent to ICW on in-corpus recall by construction—its external results carry no in-corpus provenance—so WAM is best understood as ICW augmented with optional external grounding; and (5) EKV’s recall advantage carries a footprint cost (∼\sim5,100 vs. (source: https://arxiv.org/abs/2608.00009)
- ICW maintains a fixed-length sliding window of the ww most recent turns directly in the LLM context. (source: https://arxiv.org/abs/2608.00009)
- (b) Core vs extension: should memory live in core MCP, as one of the primitives, or always as an extension? (source: https://arxiv.org/abs/2606.01138)

## NOKIDO_EXISTING
- `tools/forge_cve_osv_fallback.py:88` search_cve (Graph/Connaissances)
- `tools/forge_cve_propagation_graph.py:32` CVENode (Graph/Connaissances)
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « Long-term memory remains a critical bottleneck for conversational AI agents, whose finite context windows cannot support coherent recall across thousands of turns. » extrait verbatim des fragments complets (rag_chunks) (source: wj_4273388fcd)
- [OBSERVED] score deterministe 81/100 = nouveaute 30 + pertinence 11 (cos moyen top-3 0.538, embedder local BGE-M3) + vivant 20 + densite technique 5 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_4273388fcd_letta_memgpt_core_memory_archival_recall_2026-12-04.md@870ee7456943)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: tools/forge_cve_osv_fallback.py:88)

## GAPS
- mot-cle « memory » sans emplacement correspondant dans le code cite
- mot-cle « recall » sans emplacement correspondant dans le code cite
- mot-cle « ICW » sans emplacement correspondant dans le code cite
- mot-cle « memorywire » sans emplacement correspondant dans le code cite
- mot-cle « WAM » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.538, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_4273388fcd par la voie deterministe de l'organe
