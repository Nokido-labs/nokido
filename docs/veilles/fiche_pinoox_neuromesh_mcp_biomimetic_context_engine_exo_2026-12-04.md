## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- The Model Context Protocol has emerged as a transformative standard for connecting large language models to external data sources and tools, rapidly gaining adoption across major AI providers and development platforms. (source: http://arxiv.org/abs/2508.14704v1)
- ###### Index Terms: Model Context Protocol, MCP, LLM integration, software architecture, software maintenance, software evolution, design patterns, AI agents, industry experience (source: https://arxiv.org/abs/2606.30317v1)
- ###### Index Terms: Model Context Protocol, MCP, LLM integration, software architecture, software maintenance, software evolution, design patterns, AI agents, industry experience (source: https://arxiv.org/abs/2606.30317v1)

## NOKIDO_EXISTING
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))
- `tools/forge_gemini_mcp_proxy.py:287` GeminiMCPProxy (SNC (cerveau/moelle/SNP))
- `app/forge_github_mcp_connector.py:104` _mcp_headers (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « The Model Context Protocol has emerged as a transformative standard for connecting large language models to external data sources and tools, rapidly gaining adoption across major AI providers and development platforms. » extrait verbatim des fragments complets (rag_chunks) (source: wj_493d915120)
- [OBSERVED] score deterministe 80/100 = nouveaute 30 + pertinence 9 (cos moyen top-3 0.518, embedder local BGE-M3) + vivant 20 + densite technique 6 + source 15, triage hors_sujet (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_493d915120_pinoox_neuromesh_mcp_biomimetic_context_2026-12-04.md@85b72aa15685)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: tools/forge_gemini_mcp_connector.py:76)

## GAPS
- mot-cle « Context » sans emplacement correspondant dans le code cite
- mot-cle « LLM » sans emplacement correspondant dans le code cite
- mot-cle « agents » sans emplacement correspondant dans le code cite
- mot-cle « servers » sans emplacement correspondant dans le code cite
- mot-cle « https » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune : matiere hors du theme (cos moyen top-3 0.518, embedder local BGE-M3), relancer la veille sur de meilleures sources plutot que la digerer

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: A_ECARTER
- triage hors_sujet de wj_493d915120 par la voie deterministe de l'organe
