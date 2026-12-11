## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

## NOKIDO_EXISTING
- `tools/forge_dist_publish.py:554` GitLab
- `tools/forge_install_acceptance.py:230` GitLab

## EVIDENCE
- [OBSERVED] « ### II-E Automated Pipeline with GitLab and Docker CubeTesterAI aims at integrating the test generation system directly into the developer’s workflow. Since GitLab is a common repository where developers maintain their u » extrait verbatim des fragments complets (rag_chunks) (source: wj_84f1ec5aa4)
- [OBSERVED] score deterministe 74/100 = nouveaute 30 + pertinence 10 (cos moyen top-3 0.531, embedder local BGE-M3) + vivant 14 + densite technique 5 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_84f1ec5aa4_gitlab_ci_runner_privileged_docker_execu_2026-12-04.md@be6f392288b1)
- [OBSERVED] 2 emplacement(s) du code relie(s) par introspect, existence verifiee sur disque (source: tools/forge_dist_publish.py:554)

## GAPS
- mot-cle « test » sans emplacement correspondant dans le code cite
- mot-cle « model » sans emplacement correspondant dans le code cite
- mot-cle « CubeTesterAI » sans emplacement correspondant dans le code cite
- mot-cle « LLaMA » sans emplacement correspondant dans le code cite
- mot-cle « tests » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.531, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_84f1ec5aa4 par la voie deterministe de l'organe
