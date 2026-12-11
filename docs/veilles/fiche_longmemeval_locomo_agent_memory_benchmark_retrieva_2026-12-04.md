## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

## NOKIDO_EXISTING
- `app/forge_agents.py:2631` score_agents (Cognition/Agentique/Raisonnement)
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))
- `app/forge_llm_router.py:1427` LLMRouter (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « | ID | Configuration | Inputs served | | --- | --- | --- | | C1 | Retrieval (Controlled) | Top-k facts returned by the system for the question (controlled fact pool) | | C3 | Retrieval (Controlled) + Spec | Top-k retriev » extrait verbatim des fragments complets (rag_chunks) (source: wj_99570aa89a)
- [OBSERVED] score deterministe 83/100 = nouveaute 30 + pertinence 12 (cos moyen top-3 0.550, embedder local BGE-M3) + vivant 20 + densite technique 6 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_99570aa89a_longmemeval_locomo_agent_memory_benchmar_2026-12-04.md@edf6dcac7892)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_agents.py:2631)

## GAPS
- mot-cle « memory » sans emplacement correspondant dans le code cite
- mot-cle « system » sans emplacement correspondant dans le code cite
- mot-cle « recall » sans emplacement correspondant dans le code cite
- mot-cle « Specification » sans emplacement correspondant dans le code cite
- mot-cle « Retrieval » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.550, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_99570aa89a par la voie deterministe de l'organe
