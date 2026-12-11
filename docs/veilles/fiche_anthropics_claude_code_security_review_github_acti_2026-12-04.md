## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- - **Language Agnostic**: Works with any programming language - **False Positive Filtering**: Advanced filtering to reduce noise and focus on real vulnerabilities ## Quick Start: Agent Skill The primary way to use this tool is as an AI Agent Skill within the Tessl ecosystem. (source: https://github.com/LeonMelamud/claude-code-security-review)
- Install it globally: ```bash npx skills add LeonMelamud/claude-code-security-review -a claude-code -y ``` Once installed, you can ask Claude Code to perform a security review of your changes, or use the `/security-review` command directly in your development environment. (source: https://github.com/LeonMelamud/claude-code-security-review)
- - **Code Execution**: RCE via deserialization, pickle injection, eval injection - **Cross-Site Scripting (XSS)**: Reflected, stored, and DOM-based XSS ### False Positive Filtering The tool automatically excludes a variety of low-impact and false positive prone findings to focus on high-impact vulnerabilities: - Denial of Service vulnerabilities - Rate limiting concerns - Memory/CPU exhaustion issues - Generic input validation without proven impact - Open redirect vulnerabilities The false positive filtering can also be tuned as needed for a given project's security goals. (source: https://github.com/LeonMelamud/claude-code-security-review)
- A distinctive feature of GHSA is that only a fraction of advisories are _reviewed_ by GitHub, while the mechanisms associated with this review process remain poorly understood. (source: https://arxiv.org/abs/2602.06009v2)
- directly. (source: https://github.com/This-HW/claude-code-kit)

## NOKIDO_EXISTING
- `tools/forge_cve_nvd_download.py:31` _nvd_request (Graph/Connaissances)

## EVIDENCE
- [OBSERVED] « - **Language Agnostic**: Works with any programming language - **False Positive Filtering**: Advanced filtering to reduce noise and focus on real vulnerabilities ## Quick Start: Agent Skill The primary way to use this to » extrait verbatim des fragments complets (rag_chunks) (source: wj_13b1b71c62)
- [OBSERVED] score deterministe 74/100 = nouveaute 30 + pertinence 12 (cos moyen top-3 0.552, embedder local BGE-M3) + vivant 7 + densite technique 10 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_13b1b71c62_anthropics_claude_code_security_review_g_2026-12-04.md@77dacf066f1a)
- [OBSERVED] 1 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: tools/forge_cve_nvd_download.py:31)

## GAPS
- mot-cle « claude-code-kit » sans emplacement correspondant dans le code cite
- mot-cle « codex plugin » sans emplacement correspondant dans le code cite
- mot-cle « review » sans emplacement correspondant dans le code cite
- mot-cle « Install » sans emplacement correspondant dans le code cite
- mot-cle « claude-code-kit-marketplace » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.552, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_13b1b71c62 par la voie deterministe de l'organe
