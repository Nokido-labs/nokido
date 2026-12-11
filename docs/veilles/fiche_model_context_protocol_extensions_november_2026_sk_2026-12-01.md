## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Approach 1: Input Parameter Workaround. (source: https://arxiv.org/abs/2603.13417)
- Approach 3: Native Protocol Support (Future). (source: https://arxiv.org/abs/2603.13417)
- Three primitives are missing at the protocol level: identity propagation (who is this request for?), adaptive tool budgeting (how long should each tool get?), and structured error semantics (what should the agent do when a tool fails?). (source: https://arxiv.org/abs/2603.13417)
- The Context-Aware Broker Protocol (CABP) for MCP user context propagation, formalizing the broker/gateway pattern with verifiable security properties. (source: https://arxiv.org/abs/2603.13417)
- Production enterprise deployments, however, expose three protocol-level gaps that the current specification does not address: identity propagation, adaptive tool budgeting, and structured error semantics. (source: https://arxiv.org/abs/2603.13417)

## NOKIDO_EXISTING
- `app/mcp_server_tools.py:1133` github_mcp_tools (SNC (cerveau/moelle/SNP))
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))
- `tools/forge_gemini_mcp_proxy.py:287` GeminiMCPProxy (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « Approach 1: Input Parameter Workaround. » extrait verbatim des fragments complets (rag_chunks) (source: wj_a79182f600)
- [OBSERVED] score deterministe 83/100 = nouveaute 30 + pertinence 15 (cos moyen top-3 0.584, embedder local BGE-M3) + vivant 20 + densite technique 3 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_a79182f600_model_context_protocol_extensions_novemb_2026-12-01.md@93a891cdd69c)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/mcp_server_tools.py:1133)

## GAPS
- mot-cle « agent » sans emplacement correspondant dans le code cite
- mot-cle « Protocol » sans emplacement correspondant dans le code cite
- mot-cle « AI » sans emplacement correspondant dans le code cite
- mot-cle « Context » sans emplacement correspondant dans le code cite
- mot-cle « client » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_a79182f600_model_context_protocol_extensions_novemb_2026-12-01.md@93a891cdd69c), score 83 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_a79182f600 par la voie deterministe de l'organe
