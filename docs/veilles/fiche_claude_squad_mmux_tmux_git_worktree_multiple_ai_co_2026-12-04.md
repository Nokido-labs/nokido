## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- your current tmux session by default; outside tmux they fall back to a detached `atria` session. (source: https://github.com/sethdeckard/atria)
- **Requirements** (`kitty.conf`): ``` allow_remote_control yes listen_on unix:/tmp/kitty-{kitty_pid} ``` **Config:** ```toml integrations = ["kitty"] # kitten_path = "kitten" ``` ### tmux Agent sessions are discovered across all tmux sessions. (source: https://github.com/sethdeckard/atria)
- New launches go into your current tmux session by default; outside tmux they fall back to a detached `atria` session. (source: https://github.com/sethdeckard/atria)
- - \*\*0.27.5: prompts grouped by session\*\* — `sidekick dump --prompts` prints every prompt you typed in Claude Code and Codex sessions, grouped by session: the most recent session with prompts by default, one session with `--session `, or every session of the project and its git worktrees with `--all` (narrowed by `--since` and `--limit`). (source: https://github.com/cesarandreslopez/sidekick-agent-hub)
- - \*\*0.27.0: human prompt history and Opus 5.5\*\* — `sidekick-shared` adds `collectPromptHistory()`, a Node-only API that extracts the prompts you typed in Claude Code and Codex sessions for a set of workspace roots, with fail-closed scoping, stable ordinals, a resume cursor, and bounds, plus `isHumanPrompt()` for classifying any transcript message. (source: https://github.com/cesarandreslopez/sidekick-agent-hub)

## NOKIDO_EXISTING
- `tools/forge_claude_desktop_sync.py:46` chemin_config_claude_desktop (Reseau/Distribue/Sync)
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))
- `tools/forge_gemini_mcp_proxy.py:287` GeminiMCPProxy (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « your current tmux session by default; outside tmux they fall back to a detached `atria` session. » extrait verbatim des fragments complets (rag_chunks) (source: wj_9893a2042e)
- [OBSERVED] score deterministe 90/100 = nouveaute 30 + pertinence 13 (cos moyen top-3 0.565, embedder local BGE-M3) + vivant 20 + densite technique 13 + source 14, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_9893a2042e_claude_squad_mmux_tmux_git_worktree_mult_2026-12-04.md@1c9a8bd2e3e4)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: tools/forge_claude_desktop_sync.py:46)

## GAPS
- mot-cle « session » sans emplacement correspondant dans le code cite
- mot-cle « Codex » sans emplacement correspondant dans le code cite
- mot-cle « sessions » sans emplacement correspondant dans le code cite
- mot-cle « Sidekick » sans emplacement correspondant dans le code cite
- mot-cle « Claude Code » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.565, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_9893a2042e par la voie deterministe de l'organe
