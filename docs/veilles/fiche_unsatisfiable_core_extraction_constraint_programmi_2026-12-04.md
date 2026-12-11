## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- 1, pp. (source: https://arxiv.org/abs/2608.08127)
- Hoos, F. (source: https://arxiv.org/abs/2608.08127)
- Bessiere, “Active constraint acquisition using large language models,” _Journal of Artificial Intelligence Research_ , vol. (source: https://arxiv.org/abs/2608.08127)
- * [13] F. (source: https://arxiv.org/abs/2608.08127)
- ACM, 2026, pp. (source: https://arxiv.org/abs/2608.08127)

## NOKIDO_EXISTING
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))
- `app/forge_llm_router.py:1427` LLMRouter (Metabolisme LLM (routage/backends))
- `app/forge_llm_transport.py:46` LLMTransport (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « 1, pp. » extrait verbatim des fragments complets (rag_chunks) (source: wj_167f1e2e41)
- [OBSERVED] score deterministe 78/100 = nouveaute 30 + pertinence 10 (cos moyen top-3 0.521, embedder local BGE-M3) + vivant 20 + densite technique 3 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_167f1e2e41_unsatisfiable_core_extraction_constraint_2026-12-04.md@9b47dbc0eb84)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_llm_budget.py:234)

## GAPS
- mot-cle « model » sans emplacement correspondant dans le code cite
- mot-cle « agent » sans emplacement correspondant dans le code cite
- mot-cle « models » sans emplacement correspondant dans le code cite
- mot-cle « constraint » sans emplacement correspondant dans le code cite
- mot-cle « instances » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.521, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_167f1e2e41 par la voie deterministe de l'organe
