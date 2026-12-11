## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- The agent’s view of the merged mount path is stable; the underlying state is fresh. (source: https://arxiv.org/abs/2607.10569)
- No session-persistence files, no cross-run state. (source: https://arxiv.org/abs/2607.10569)
- ### Files your worktree needs A worktree holds only tracked files — no `.env`, no certs, so the agent lands somewhere that cannot run your app. (source: https://github.com/mindsers/ohmyharness)
- ```toml carry\_in = [".env.local", "certs/"] ``` An explicit allowlist, because \*\*this is the only path by which a secret reaches the agent\*\*. (source: https://github.com/mindsers/ohmyharness)
- It is for files git does \*\*not\*\* track. (source: https://github.com/mindsers/ohmyharness)

## NOKIDO_EXISTING
- `app/forge_agents.py:2631` score_agents (Cognition/Agentique/Raisonnement)
- `tools/forge_claude_desktop_sync.py:46` chemin_config_claude_desktop (Reseau/Distribue/Sync)
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « The agent’s view of the merged mount path is stable; the underlying state is fresh. » extrait verbatim des fragments complets (rag_chunks) (source: wj_568a0b05f9)
- [OBSERVED] score deterministe 91/100 = nouveaute 30 + pertinence 13 (cos moyen top-3 0.560, embedder local BGE-M3) + vivant 20 + densite technique 13 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_568a0b05f9_git_worktree_isolation_ai_coding_agents_2026-12-04.md@0092a925c29b)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_agents.py:2631)

## GAPS
- mot-cle « omh » sans emplacement correspondant dans le code cite
- mot-cle « one » sans emplacement correspondant dans le code cite
- mot-cle « dsh » sans emplacement correspondant dans le code cite
- mot-cle « every » sans emplacement correspondant dans le code cite
- mot-cle « skills » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.560, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_568a0b05f9 par la voie deterministe de l'organe
