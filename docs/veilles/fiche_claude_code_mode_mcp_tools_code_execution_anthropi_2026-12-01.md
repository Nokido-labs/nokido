## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Deny wins over allow regardless of specificity.", "harness": "claude-code" } ], "findings": [ { "id": "mcp-risky-filesystem", "severity": "medium", "category": "mcp", "title": "Template defines risky MCP server: filesystem", "description": "Repository template includes a high-risk filesystem MCP server.", "file": "mcp-configs/mcp-servers.json", "runtimeConfidence": "template-example" } ] } ``` Notes: - `runtimeConfidence` is emitted for active runtime config, `settings.local.json`, docs/examples, installed Claude plugin caches, plugin manifests, and manifest-resolved non-shell hook code. (source: https://github.com/affaan-m/agentshield)
- - Findings from `settings.local.json` are emitted as `runtimeConfidence: project-local-optional`. (source: https://github.com/affaan-m/agentshield)
- - Findings from locations such as `mcp-configs/`, `config/mcp/`, or `configs/mcp/` indicate risky MCP definitions present in repository templates, not guaranteed active runtime enablement. (source: https://github.com/affaan-m/agentshield)
- - `template-example` means template/catalog files such as `mcp-configs/` or `config/mcp/`. (source: https://github.com/affaan-m/agentshield)
- - `runtimeConfidence` now appears on MCP findings, `settings.local.json`, docs/examples, installed Claude plugin caches, plugin manifests, and manifest-resolved non-shell hook code. (source: https://github.com/affaan-m/agentshield)

## NOKIDO_EXISTING
- `tools/forge_claude_desktop_sync.py:46` chemin_config_claude_desktop (Reseau/Distribue/Sync)
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))
- `tools/forge_gemini_mcp_proxy.py:287` GeminiMCPProxy (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « Deny wins over allow regardless of specificity.", "harness": "claude-code" } ], "findings": [ { "id": "mcp-risky-filesystem", "severity": "medium", "category": "mcp", "title": "Template defines risky MCP server: filesyst » extrait verbatim des fragments complets (rag_chunks) (source: wj_5c7fabdbd8)
- [OBSERVED] score deterministe 89/100 = nouveaute 30 + pertinence 14 (cos moyen top-3 0.576, embedder local BGE-M3) + vivant 20 + densite technique 11 + source 14, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_5c7fabdbd8_claude_code_mode_mcp_tools_code_executio_2026-12-01.md@681723b7b0b3)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: tools/forge_claude_desktop_sync.py:46)

## GAPS
- mot-cle « findings » sans emplacement correspondant dans le code cite
- mot-cle « AgentShield » sans emplacement correspondant dans le code cite
- mot-cle « Opus » sans emplacement correspondant dans le code cite
- mot-cle « scan » sans emplacement correspondant dans le code cite
- mot-cle « hook » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_5c7fabdbd8_claude_code_mode_mcp_tools_code_executio_2026-12-01.md@681723b7b0b3), score 89 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_5c7fabdbd8 par la voie deterministe de l'organe
