## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- mansooreh.zahedi@unimelb.edu.au ###### Abstract AI coding agents increasingly rely on _skills_ : structured context bundles, typically a SKILL.md file with a YAML header and Markdown body, loaded on demand for domain knowledge, workflows, and scripts. (source: https://arxiv.org/abs/2607.00911)
- Public registries such as skills.sh now host tens of thousands of skills, making them an emerging unit of reuse in agent-based software engineering. (source: https://arxiv.org/abs/2607.00911)
- Yet skills have largely been viewed as agent capabilities rather than software artefacts whose content and evolution shape agent behaviour. (source: https://arxiv.org/abs/2607.00911)
- We present the first empirical study of AI agent skills as engineered artefacts that are authored, reused, customised and maintained, across public registries and personal-use repositories. (source: https://arxiv.org/abs/2607.00911)
- We mined 18,463 skills from skills.sh and 23,199 personal-use skills from 5,876 GitHub repositories, identifying 3,709 reuse links. (source: https://arxiv.org/abs/2607.00911)

## NOKIDO_EXISTING
- `app/forge_handler_skill.py:32` handle_skill (Cognition/Agentique/Raisonnement)
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))
- `app/forge_llm_router.py:1427` LLMRouter (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « mansooreh.zahedi@unimelb.edu.au ###### Abstract AI coding agents increasingly rely on _skills_ : structured context bundles, typically a SKILL.md file with a YAML header and Markdown body, loaded on demand for domain kno » extrait verbatim des fragments complets (rag_chunks) (source: wj_402622f91d)
- [OBSERVED] score deterministe 82/100 = nouveaute 30 + pertinence 14 (cos moyen top-3 0.570, embedder local BGE-M3) + vivant 20 + densite technique 3 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_402622f91d_vercel_labs_skills_cli_skills_sh_agent_s_2026-12-04.md@a2af30e6b0f2)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_handler_skill.py:32)

## GAPS
- mot-cle « skills » sans emplacement correspondant dans le code cite
- mot-cle « registry » sans emplacement correspondant dans le code cite
- mot-cle « evolution » sans emplacement correspondant dans le code cite
- mot-cle « reuse » sans emplacement correspondant dans le code cite
- mot-cle « customisation » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.570, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_402622f91d par la voie deterministe de l'organe
