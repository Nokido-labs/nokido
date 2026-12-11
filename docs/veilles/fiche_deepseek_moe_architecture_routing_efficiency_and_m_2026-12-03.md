## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- However, scaling up MoE in LLM training introduces system-level challenges on training, where non-uniform token routing can lead to highly imbalanced workloads across experts and devices, further destabilizing the training process. (source: https://arxiv.org/abs/2610.05744)
- In this paper, we propose a novel Ada-K routing strategy that dynamically adjusts the number of activated experts for each token, thereby improving the balance between computational efficiency and model performance. (source: https://proceedings.iclr.cc/paper_files/paper/2025/hash/df22a19686a558e74f038e6277a51f68-Abstract-Conference.html)
- In this work, we propose CIPHER-MoE, a plug-and-play algorithm for stable-and-efficient trillion-parameter MoE model training. (source: https://arxiv.org/abs/2610.05744)
- Hand-crafted modality specialization (hard/hybrid routing) appears intuitive but inevitably mismatches the complex expert capacity and dynamic data distributions across layers. (source: http://arxiv.org/abs/2604.23996v2)
- Hand-crafted modality specialization (hard/hybrid routing) appears intuitive but inevitably mismatches the complex expert capacity and dynamic data distributions across layers. (source: http://arxiv.org/abs/2604.23996v2)

## NOKIDO_EXISTING
- `app/forge_agent_roles.py:803` MoE
- `app/forge_agents.py:826` MoE

## EVIDENCE
- [OBSERVED] « However, scaling up MoE in LLM training introduces system-level challenges on training, where non-uniform token routing can lead to highly imbalanced workloads across experts and devices, further destabilizing the traini » extrait verbatim des fragments complets (rag_chunks) (source: wj_ef6f14809e)
- [OBSERVED] score deterministe 84/100 = nouveaute 30 + pertinence 20 (cos moyen top-3 0.648, embedder local BGE-M3) + vivant 14 + densite technique 5 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_ef6f14809e_deepseek_moe_architecture_routing_effici_2026-12-01.md@eaf1a13c0e99)
- [OBSERVED] 2 emplacement(s) du code relie(s) par introspect, existence verifiee sur disque (source: app/forge_agent_roles.py:803)

## GAPS
- mot-cle « training » sans emplacement correspondant dans le code cite
- mot-cle « expert » sans emplacement correspondant dans le code cite
- mot-cle « routing » sans emplacement correspondant dans le code cite
- mot-cle « CIPHER-MoE » sans emplacement correspondant dans le code cite
- mot-cle « specialization » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_ef6f14809e_deepseek_moe_architecture_routing_effici_2026-12-01.md@eaf1a13c0e99), score 84 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_ef6f14809e par la voie deterministe de l'organe
