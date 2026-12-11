## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- **Per-request protocol-version downgrade.** Because each request carries its own version, an attacker (or a buggy client) can present a *newer* version to pass a capability check and then quietly drop to an *older* version on the request that matters — dodging a `MUST` that the newer version introduced. (source: https://github.com/freyesperales/dev-experiment-020)
- **Per-request authentication bypass.** "Without a session handshake, every request must be independently authenticated" (SEP-2575 §Security). (source: https://github.com/freyesperales/dev-experiment-020)
- `passport` is the smallest artifact that proves the idea: a **34-rule** catalog over a captured session, a severity-weighted score, and a CI exit-code gate, shipping a conformant reference capture that scores **100/A** and a trojaned capture with **26 ground-truth findings across all six families including 3 CRITICALs**. (source: https://github.com/freyesperales/dev-experiment-020)
- This framework provides quantified efficiency gains by enabling intelligent tool selection with interactions throughout the design process, allowing LLMs to maintain context and make informed decisions based on accumulated design knowledge and feedback. (source: http://arxiv.org/abs/2507.19570v1)
- The challenge of insufficient dynamic tool selection is addressed through MCP4EDA’s agent-based architecture, which enables LLMs to function as intelligent orchestration agents. (source: http://arxiv.org/abs/2507.19570v1)

## NOKIDO_EXISTING
- `app/forge_anatomy_state.py:825` get_anatomy_state (Observabilite/Trace)
- `app/forge_event_stream.py:191` EventStream (SNC (cerveau/moelle/SNP))
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « **Per-request protocol-version downgrade.** Because each request carries its own version, an attacker (or a buggy client) can present a *newer* version to pass a capability check and then quietly drop to an *older* versi » extrait verbatim des fragments complets (rag_chunks) (source: wj_d373f634a0)
- [OBSERVED] score deterministe 86/100 = nouveaute 30 + pertinence 15 (cos moyen top-3 0.591, embedder local BGE-M3) + vivant 20 + densite technique 6 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_d373f634a0_model_context_protocol_specification_202_2026-12-01.md@af2c1cc9c786)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_anatomy_state.py:825)

## GAPS
- mot-cle « synthesis » sans emplacement correspondant dans le code cite
- mot-cle « through » sans emplacement correspondant dans le code cite
- mot-cle « design » sans emplacement correspondant dans le code cite
- mot-cle « LLMs » sans emplacement correspondant dans le code cite
- mot-cle « dynamic » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_d373f634a0_model_context_protocol_specification_202_2026-12-01.md@af2c1cc9c786), score 86 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_d373f634a0 par la voie deterministe de l'organe
