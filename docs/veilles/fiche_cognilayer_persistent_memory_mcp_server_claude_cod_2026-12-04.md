## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- First-class integration with **Claude Code**, **Codex**, and **GitHub Copilot**. (source: https://github.com/eunsanMountain/atlassian-skills)
- A single `atls setup` wizard configures URLs, tokens, and the auto-loaded Skill for all three agents in one pass. (source: https://github.com/eunsanMountain/atlassian-skills)
- | | mcp-atlassian (MCP) | atlassian-skills (CLI) | |---|---|---| | Interface | MCP protocol (JSON-RPC) | Shell CLI (`atls`) | | Schema overhead per session | ~15,000 tokens | <400 tokens | | Response payload size | Full JSON | 7–34% of MCP | | Full workflow (end-to-end) | Baseline | 91% reduction | | Confluence markup round-trip | Lossy (XHTML re-serialization) | Source-bound proof + informed loss consent via cfxmark | | Jira body preservation | Drops special chars | Byte-preserving | | Server/DC support | Partial | Full (primary target) | | AI agent setup | Manual MCP config | One interactive wizard (`atls setup`) for Claude Code + Codex + GitHub Copilot | | Bitbucket Server | Not supported | Full (0.2.0) — PR workflow, comments, tasks, build status | | Bamboo | Not supported | Not supported | (source: https://github.com/eunsanMountain/atlassian-skills)
- ## Roadmap - **0.1.x** — Jira + Confluence read/write, md push/md pull/md diff, benchmarks, GitHub Actions CI/release - **0.2.x** — Bitbucket Server/DC PR workflow + Skill-first Claude/Codex integration - **0.2.7** — `atls setup` interactive wizard + `atls doctor`; `setup all/codex/claude/paths/status` deprecated - **0.4.0** — portable Markdown-first Confluence workflow, source-bound informed consent, exact EOF-append preservation, state-free asset/body recovery, readable view/inspect, and smart asset synchronization - **0.4.1** — an explicit, two-step approval for a deliberate whole-page rewrite; `attachment upload-batch --if-exists` actually implemented - **0.4.4 (current)** — `jira issue create --parent` for Sub-task issue types; an issue type the server refuses by name is retried once by its id from the project's create-meta - **0.4.3** — publishing a document with a picture a second time no longer fails on its first image; a stored filename gets a new attachment version instead of a refused create - **0.4.2** — a full-replacement refusal prints the approval command it tells you to run, and only the command shape the CLI actually produces - **0.4.0+** — typed table-style editing, Async client, caching, non-interactive `atls setup`, fish shell support, multi-profile wizard (source: https://github.com/eunsanMountain/atlassian-skills)
- Works with [Claude Code](https://claude.com/claude-code), GitHub Copilot, and other AI coding assistants that support skill/instruction files. (source: https://github.com/anyvm-org/anyvm-skill)

## NOKIDO_EXISTING
- `app/forge_agents.py:2631` score_agents (Cognition/Agentique/Raisonnement)
- `tools/forge_ci_quand_ram_dispo.py:61` _ram (Qualite/Build/Spec)
- `tools/forge_claude_desktop_sync.py:46` chemin_config_claude_desktop (Reseau/Distribue/Sync)

## EVIDENCE
- [OBSERVED] « First-class integration with **Claude Code**, **Codex**, and **GitHub Copilot**. » extrait verbatim des fragments complets (rag_chunks) (source: wj_7b43240ae7)
- [OBSERVED] score deterministe 89/100 = nouveaute 30 + pertinence 12 (cos moyen top-3 0.554, embedder local BGE-M3) + vivant 20 + densite technique 13 + source 14, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_7b43240ae7_cognilayer_persistent_memory_mcp_server_2026-12-04.md@fe7b75010a1d)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_agents.py:2631)

## GAPS
- mot-cle « setup » sans emplacement correspondant dans le code cite
- mot-cle « MCP » sans emplacement correspondant dans le code cite
- mot-cle « page » sans emplacement correspondant dans le code cite
- mot-cle « atls » sans emplacement correspondant dans le code cite
- mot-cle « keyring » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.554, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_7b43240ae7 par la voie deterministe de l'organe
