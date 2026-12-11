## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- **Per-request protocol-version downgrade.** Because each request carries its own version, an attacker (or a buggy client) can present a *newer* version to pass a capability check and then quietly drop to an *older* version on the request that matters — dodging a `MUST` that the newer version introduced. (source: https://github.com/freyesperales/dev-experiment-020)
- **Capability inference across requests.** The spec now says a server **MUST NOT** infer capabilities from prior requests and **MUST** return `-32021` when a request needs a capability it didn't declare. (source: https://github.com/freyesperales/dev-experiment-020)
- **Per-request authentication bypass.** "Without a session handshake, every request must be independently authenticated" (SEP-2575 §Security). (source: https://github.com/freyesperales/dev-experiment-020)
- `passport` is the smallest artifact that proves the idea: a **34-rule** catalog over a captured session, a severity-weighted score, and a CI exit-code gate, shipping a conformant reference capture that scores **100/A** and a trojaned capture with **26 ground-truth findings across all six families including 3 CRITICALs**. (source: https://github.com/freyesperales/dev-experiment-020)
- --- ## What it checks — 34 rules in 6 families | Family | What it audits | Rules | | ------ | -------------- | ----- | | **DISC** | `server/discover` conformance — must-implement, `DiscoverResult` schema (`supportedVersions`/`capabilities`/`serverInfo`/`instructions`), unknown capability keys | DISC01–06 | | **INJ** | The `instructions` / `serverInfo` injection surface — prompt-injection signatures (**CRITICAL**), invisible/bidi/tag Unicode, homoglyph server names, embedded credentials, metadata-endpoint/SSRF URLs, token bombs | INJ01–06 | | **VER** | Per-request version negotiation — required `protocolVersion` `_meta`, mandatory `MCP-Protocol-Version` header, header/`_meta` mismatch, **per-request downgrade**, `-32022` error shape, accepting an unsupported version | VER01–06 | | **CAP** | Per-request capability coherence — required `clientCapabilities`, **reliance on an undeclared capability (CRITICAL)**, **inference from a prior request**, `-32021` error shape, `clientInfo` legality | CAP01–05 | | **STATE** | Statelessness invariants — use of a **removed RPC** (`initialize`/`ping`/`logging/setLevel`/`roots/list`/`resources/subscribe`…), `Mcp-Session-Id` reliance, **per-request auth bypass (CRITICAL)**, `Last-Event-ID` resumption, removed HTTP GET endpoint, session/init-state enforcement | STATE01–06 | | **STREAM** | Per-request logging opt-in (`logLevel` MUST precede any log notification) and `subscriptions/listen` (acknowledgment-first, opt-in-only notification types, `subscriptionId` correlation, notifications-only stream) | LOG01–02, SUB01–03 | Run `python -m passport rules` for the full annotated catalog with spec references. (source: https://github.com/freyesperales/dev-experiment-020)

## NOKIDO_EXISTING
- `app/forge_anatomy_state.py:825` get_anatomy_state (Observabilite/Trace)
- `app/forge_event_stream.py:191` EventStream (SNC (cerveau/moelle/SNP))
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « **Per-request protocol-version downgrade.** Because each request carries its own version, an attacker (or a buggy client) can present a *newer* version to pass a capability check and then quietly drop to an *older* versi » extrait verbatim des fragments complets (rag_chunks) (source: wj_d373f634a0)
- [OBSERVED] score deterministe 86/100 = nouveaute 30 + pertinence 15 (cos moyen top-3 0.589, embedder local BGE-M3) + vivant 20 + densite technique 6 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_d373f634a0_model_context_protocol_specification_202_2026-12-02.md@6e1da4c95bc5)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_anatomy_state.py:825)

## GAPS
- mot-cle « synthesis » sans emplacement correspondant dans le code cite
- mot-cle « through » sans emplacement correspondant dans le code cite
- mot-cle « design » sans emplacement correspondant dans le code cite
- mot-cle « LLMs » sans emplacement correspondant dans le code cite
- mot-cle « dynamic » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_d373f634a0_model_context_protocol_specification_202_2026-12-02.md@6e1da4c95bc5), score 86 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_d373f634a0 par la voie deterministe de l'organe
