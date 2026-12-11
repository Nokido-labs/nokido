## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- It is of considerable translational importance whether depression is a form or a consequence of sickness behavior. (source: https://doi.org/10.1186/1741-7015-10-66)
- There are considerable phenomenological similarities between sickness behavior and depression, for example, behavioral inhibition, anorexia and weight loss, and melancholic (anhedonia), physio-somatic (fatigue, hyperalgesia, malaise), anxiety and neurocognitive symptoms. (source: https://doi.org/10.1186/1741-7015-10-66)
- Thus, shared immuno-inflammatory pathways underpin the physiology of sickness behavior and the pathophysiology of clinical depression explaining their partially overlapping phenomenology. (source: https://doi.org/10.1186/1741-7015-10-66)

## NOKIDO_EXISTING
- `app/__init__.py:16` API
- `app/agent_sre_observabilit/agent_core.py:53` API

## EVIDENCE
- [OBSERVED] « It is of considerable translational importance whether depression is a form or a consequence of sickness behavior. » extrait verbatim des fragments complets (rag_chunks) (source: wj_f1e5c4b28e)
- [OBSERVED] score deterministe 76/100 = nouveaute 30 + pertinence 10 (cos moyen top-3 0.519, embedder local BGE-M3) + vivant 14 + densite technique 8 + source 14, triage hors_sujet (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_f1e5c4b28e_sickness_behavior_review_full_text_pmc_o_2026-12-04.md@d4133ecf7269)
- [OBSERVED] 2 emplacement(s) du code relie(s) par introspect, existence verifiee sur disque (source: app/__init__.py:16)

## GAPS
- mot-cle « Annotations » sans emplacement correspondant dans le code cite
- mot-cle « depression » sans emplacement correspondant dans le code cite
- mot-cle « sickness behavior » sans emplacement correspondant dans le code cite
- mot-cle « mcp » sans emplacement correspondant dans le code cite
- mot-cle « catalog » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune : matiere hors du theme (cos moyen top-3 0.519, embedder local BGE-M3), relancer la veille sur de meilleures sources plutot que la digerer

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: A_ECARTER
- triage hors_sujet de wj_f1e5c4b28e par la voie deterministe de l'organe
