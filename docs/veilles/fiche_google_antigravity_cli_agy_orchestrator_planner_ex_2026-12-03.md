## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- We built AnovaX to fill exactly that gap. (source: https://arxiv.org/abs/2607.15367)
- Its earlier revision was a straight-line executor: the LLM produced a plan, a Python function walked the plan step by step, and that was it. (source: https://arxiv.org/abs/2607.15367)
- This paper describes the current revision, which replaces the linear executor with a small multi-agent orchestrator. (source: https://arxiv.org/abs/2607.15367)
- Its earlier revision was a straight-line executor: the LLM produced a plan, a Python function walked the plan step by step, and that was it. (source: https://arxiv.org/abs/2607.15367)
- This paper describes the current revision, which replaces the linear executor with a small multi-agent orchestrator. (source: https://arxiv.org/abs/2607.15367)

## NOKIDO_EXISTING
- `app/forge_auto_pilot.py:170` AutoPilot (Cognition/Agentique/Raisonnement)
- `app/forge_dep_manager_auto.py:77` auto_deps (Qualite/Build/Spec)
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « We built AnovaX to fill exactly that gap. » extrait verbatim des fragments complets (rag_chunks) (source: wj_0f63f45ca6)
- [OBSERVED] score deterministe 75/100 = nouveaute 30 + pertinence 10 (cos moyen top-3 0.525, embedder local BGE-M3) + vivant 20 + densite technique 0 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_0f63f45ca6_google_antigravity_cli_agy_orchestrator_2026-12-01.md@6ddfbe7fbca8)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_auto_pilot.py:170)

## GAPS
- mot-cle « plan » sans emplacement correspondant dans le code cite
- mot-cle « orchestrator » sans emplacement correspondant dans le code cite
- mot-cle « tool » sans emplacement correspondant dans le code cite
- mot-cle « step » sans emplacement correspondant dans le code cite
- mot-cle « Gemini » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.525, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_0f63f45ca6 par la voie deterministe de l'organe
