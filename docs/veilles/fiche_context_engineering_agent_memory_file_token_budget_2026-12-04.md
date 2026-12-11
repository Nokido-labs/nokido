## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- for weeks: a script registry, a token profiler, an output bounder, (0.3) a noise-floor gate for measurements, and (0.4) a hook cost report. (source: https://github.com/Thrifthunter4you/claude-Autopilot-Kit)
- Evaluated on 600 skills and the SkillsBench benchmark, \textsc{SkillReducer} achieves 48\% description compression and 39\% body compression while improving functional quality by 2.8\%, revealing a \emph{less-is-more} effect where removing non-essential content reduces distraction in the context window. (source: https://arxiv.org/pdf/2603.29919.pdf)
- This study proposes an interruptible MAD framework that enables early error correction through sentence-level disclosure and urgency-based turn-taking under a shared public-token budget. (source: https://pdfs.semanticscholar.org/0ac6/8ee55f4b88f5aac915ec6d1b73cbc8307e6f.pdf)
- Each non-speaking agent continuously generates an action plan including its current assessment, action choice, urgency, and supported answer. (source: https://pdfs.semanticscholar.org/0ac6/8ee55f4b88f5aac915ec6d1b73cbc8307e6f.pdf)
- Predictors estimate the adjudication-quality gain and token cost of an optional top-5 call, and the allocator prioritizes calls by predicted gain per token. (source: http://arxiv.org/abs/2610.07760v2)

## NOKIDO_EXISTING
- `app/forge_mcp_safe.py:53` safe_exec (SNC (cerveau/moelle/SNP))
- `app/mcp_server_tools.py:1133` github_mcp_tools (SNC (cerveau/moelle/SNP))
- `tools/_run_python_new.py:3` sync_run_python (Infra/Bootstrap/Config)

## EVIDENCE
- [OBSERVED] « for weeks: a script registry, a token profiler, an output bounder, (0.3) a noise-floor gate for measurements, and (0.4) a hook cost report. » extrait verbatim des fragments complets (rag_chunks) (source: wj_46288d1b6e)
- [OBSERVED] score deterministe 88/100 = nouveaute 30 + pertinence 12 (cos moyen top-3 0.554, embedder local BGE-M3) + vivant 20 + densite technique 11 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_46288d1b6e_context_engineering_agent_memory_file_to_2026-12-04.md@a09b876ef026)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_mcp_safe.py:53)

## GAPS
- mot-cle « given » sans emplacement correspondant dans le code cite
- mot-cle « harnessy » sans emplacement correspondant dans le code cite
- mot-cle « Exercise » sans emplacement correspondant dans le code cite
- mot-cle « scripts » sans emplacement correspondant dans le code cite
- mot-cle « Week » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.554, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_46288d1b6e par la voie deterministe de l'organe
