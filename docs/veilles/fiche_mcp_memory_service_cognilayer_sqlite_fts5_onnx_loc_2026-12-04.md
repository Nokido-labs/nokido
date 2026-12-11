## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- The gap: No system converts local text memory stores into soft prompt templates automatically. (source: https://arxiv.org/abs/2604.04514)
- ### 3.2 Code Knowledge Graph V3.3 integrates a code knowledge graph module that bridges developer code structure with memory. (source: https://arxiv.org/abs/2604.04514)
- Mem0 [[17](https://arxiv.org/html/2604.04514#bib.bib17)] provides a hosted memory API with graph-based storage, achieving 64.2% on LoCoMo. (source: https://arxiv.org/abs/2604.04514)
- No forgetting, consolidation, or learning mechanisms exist. (source: https://arxiv.org/abs/2604.04514)
- Its Graphiti engine implements bi-temporal knowledge graphs with triple-modality search (vector + BM25 + graph traversal), achieving 85.2% on LoCoMo. (source: https://arxiv.org/abs/2604.04514)

## NOKIDO_EXISTING
- `app/forge_code_ast.py:15` analyze_ast (Qualite/Build/Spec)
- `tools/ast_surgery.py:151` ast_surgery (Qualite/Build/Spec)
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « The gap: No system converts local text memory stores into soft prompt templates automatically. » extrait verbatim des fragments complets (rag_chunks) (source: wj_b64d41372b)
- [OBSERVED] score deterministe 81/100 = nouveaute 30 + pertinence 13 (cos moyen top-3 0.567, embedder local BGE-M3) + vivant 20 + densite technique 3 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_b64d41372b_mcp_memory_service_cognilayer_sqlite_fts_2026-12-04.md@88a230690db3)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_code_ast.py:15)

## GAPS
- mot-cle « Memory » sans emplacement correspondant dans le code cite
- mot-cle « System » sans emplacement correspondant dans le code cite
- mot-cle « retrieval » sans emplacement correspondant dans le code cite
- mot-cle « graph » sans emplacement correspondant dans le code cite
- mot-cle « memories » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.567, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_b64d41372b par la voie deterministe de l'organe
