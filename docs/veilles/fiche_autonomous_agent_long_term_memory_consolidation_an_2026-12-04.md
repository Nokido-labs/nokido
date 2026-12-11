## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- The conversation belongs to the User and Assistant. (source: https://arxiv.org/abs/2610.12124)
- Current telos: [<chain>]. (source: https://arxiv.org/abs/2610.12124)
- ## Step 4: Write the memory This memory replaces the original context. (source: https://arxiv.org/abs/2610.12124)
- - NEVER act as the Assistant --- produce only the memory. (source: https://arxiv.org/abs/2610.12124)
- ##### Prefix consolidation versus playbook generation. (source: https://arxiv.org/abs/2610.12124)

## NOKIDO_EXISTING
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))
- `app/forge_llm_router.py:1427` LLMRouter (Metabolisme LLM (routage/backends))
- `app/forge_llm_transport.py:46` LLMTransport (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « The conversation belongs to the User and Assistant. » extrait verbatim des fragments complets (rag_chunks) (source: wj_ffc1a48be0)
- [OBSERVED] score deterministe 86/100 = nouveaute 30 + pertinence 15 (cos moyen top-3 0.584, embedder local BGE-M3) + vivant 20 + densite technique 6 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_ffc1a48be0_autonomous_agent_long_term_memory_consol_2026-12-01.md@6e05b2927080)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_llm_budget.py:234)

## GAPS
- mot-cle « Consolidation » sans emplacement correspondant dans le code cite
- mot-cle « Memory » sans emplacement correspondant dans le code cite
- mot-cle « Use » sans emplacement correspondant dans le code cite
- mot-cle « work » sans emplacement correspondant dans le code cite
- mot-cle « without » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.584, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_ffc1a48be0 par la voie deterministe de l'organe
