## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- 企业级免密鉴权 Bridge->>ADC: 读取 OAuth Token & Project ID Note over Bridge,GCP: 4. (source: https://github.com/LilZeeCN/agy-argon-bridge)
- </div> 3. (source: https://github.com/LilZeeCN/agy-argon-bridge)
- **终端重新授权**： ```bash gcloud auth application-default login ``` 在弹出的浏览器中登录新账号并点击允许。 3. (source: https://github.com/LilZeeCN/agy-argon-bridge)
- _Harness engineering_ , named as a discipline in early 2026, is the design and evolution of that runtime. (source: https://arxiv.org/abs/2609.00006)
- It is a source-code anatomy of eleven production coding harnesses: Claude Code (Anthropic), Codex CLI (OpenAI), Gemini CLI (Google), Mistral Vibe (Mistral), OpenHands, Aider, Mini-SWE-Agent, Hermes (Nous Research), Pi, OpenCode, and OpenClaw, plus Omnigent (Databricks), the first meta-harness we are aware of, analyzed as a contrast point. (source: https://arxiv.org/abs/2609.00006)

## NOKIDO_EXISTING
- `app/forge_gemini_bridge.py:93` GeminiBridge (Infra/Bootstrap/Config)
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))
- `tools/forge_gemini_mcp_proxy.py:287` GeminiMCPProxy (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « 企业级免密鉴权 Bridge->>ADC: 读取 OAuth Token & Project ID Note over Bridge,GCP: 4. » extrait verbatim des fragments complets (rag_chunks) (source: wj_6d5ebc550f)
- [OBSERVED] score deterministe 97/100 = nouveaute 30 + pertinence 19 (cos moyen top-3 0.634, embedder local BGE-M3) + vivant 20 + densite technique 13 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_6d5ebc550f_antigravity_gemini_cli_vertex_ai_google_2026-12-01.md@93b2d3f4e96d)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_gemini_bridge.py:93)

## GAPS
- mot-cle « CLI » sans emplacement correspondant dans le code cite
- mot-cle « Google » sans emplacement correspondant dans le code cite
- mot-cle « harness » sans emplacement correspondant dans le code cite
- mot-cle « Claude Code » sans emplacement correspondant dans le code cite
- mot-cle « systems » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_6d5ebc550f_antigravity_gemini_cli_vertex_ai_google_2026-12-01.md@93b2d3f4e96d), score 97 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_6d5ebc550f par la voie deterministe de l'organe
