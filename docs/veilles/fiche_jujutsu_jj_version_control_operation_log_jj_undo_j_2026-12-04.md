## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- An essential component to reach this goal is the automatic control system that shall operate the aircraft and the ground station in all the different system and environment conditions, and in all phases: take-off, power generation, and landing. (source: https://arxiv.org/abs/2006.11141v1)
- Finally, the reference angular velocities around each axis, provided as reference signals to the low-level attitude controller (see Figure 11) are computed by means of the following rotation matrix:  P(ref)  0 sin ϕ L cos ϕ L cos θ L   ϕ˙ L  Q(ref)  = 0 cos ϕ L − sin ϕ L cos θ L θ˙ L (36) R(ref) 1 0 sin θ L ψ˙ L 5.2 Ground station control The ground station must control the tether release speed and/or the applied force by means of the electric motor. (source: https://arxiv.org/abs/2006.11141v1)
- Moreover, this article delivers two additional contributions: 1) a study on the links between aircraft/control design and its maneuverability, exploring the minimum steering radius for a given design as a function of the wind speed, and 2) three possible strategies for the retraction (or reentry) phase of the pumping cycle: a “free-flight” one, where the aircraft glides upwind with very low force on the tether, and two alternatives with taut tether and different flight ∗D. (source: https://arxiv.org/abs/2006.11141v1)

## NOKIDO_EXISTING
- `app/forge_mpc.py:42` MPCStep (Cognition/Agentique/Raisonnement)
- `app/forge_mpc_executor.py:134` run_real_mpc (Cognition/Agentique/Raisonnement)

## EVIDENCE
- [OBSERVED] « An essential component to reach this goal is the automatic control system that shall operate the aircraft and the ground station in all the different system and environment conditions, and in all phases: take-off, power  » extrait verbatim des fragments complets (rag_chunks) (source: wj_65e0f415a2)
- [OBSERVED] score deterministe 64/100 = nouveaute 30 + pertinence 0 (cos moyen top-3 0.403, embedder local BGE-M3) + vivant 14 + densite technique 5 + source 15, triage hors_sujet (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_65e0f415a2_jujutsu_jj_version_control_operation_log_2026-12-04.md@329cbb561a69)
- [OBSERVED] 2 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_mpc.py:42)

## GAPS
- mot-cle « control » sans emplacement correspondant dans le code cite
- mot-cle « operation » sans emplacement correspondant dans le code cite
- mot-cle « system » sans emplacement correspondant dans le code cite
- mot-cle « dynamic » sans emplacement correspondant dans le code cite
- mot-cle « mode » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune : matiere hors du theme (cos moyen top-3 0.403, embedder local BGE-M3), relancer la veille sur de meilleures sources plutot que la digerer

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: A_ECARTER
- triage hors_sujet de wj_65e0f415a2 par la voie deterministe de l'organe
