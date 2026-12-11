## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Section 4 presents the TileFuse design, including the key challenges, weight pre-tiling strategy, mixed-precision microkernels, GEMV dataflow, and analysis on reconfigurability. (source: http://arxiv.org/abs/2606.11357v2)
- This makes the CPU and GPU much faster alternatives, simply due to the availability of weight compression. (source: http://arxiv.org/abs/2412.11053)
- Finally, the NPU’s scaling being comparable to the CPU may suggest that the NPU may simply not be large enough to handle larger models, such as Llama-3-70B, compared to a traditional GPU. (source: http://arxiv.org/abs/2412.11053)
- Specifically, it fuses unpacking, dequantization, and GEMM/GEMV execution into a single kernel flow, introduces an interleaved pre-tiling layout that supports GEMM dimensions up to 32K, and redesigns GEMV dataflow to utilize the full 4×84\times 8 AIE array. (source: http://arxiv.org/abs/2606.11357v2)
- Section 4 presents the TileFuse design, including the key challenges, weight pre-tiling strategy, mixed-precision microkernels, GEMV dataflow, and analysis on reconfigurability. (source: http://arxiv.org/abs/2606.11357v2)

## NOKIDO_EXISTING
- `app/agent_concepteur_micro_lectronique_fpga_asic/agent_core.py:7` NPU
- `app/agent_concepteur_micro_lectronique_fpga_asic/agent_core.py:11` NPU
- `app/Nokido.py:3` LLM
- `app/Nokido.py:1366` LLM
- `app/agent_sp_cialiste_optimisation_mat_rielle_acc_l_ration_igpu_npu/agent_core.py:5` GPU
- `app/agent_sp_cialiste_optimisation_mat_rielle_acc_l_ration_igpu_npu/agent_core.py:11` GPU

## EVIDENCE
- [OBSERVED] « Section 4 presents the TileFuse design, including the key challenges, weight pre-tiling strategy, mixed-precision microkernels, GEMV dataflow, and analysis on reconfigurability. » extrait verbatim des fragments complets (rag_chunks) (source: wj_fe5596299d)
- [OBSERVED] score deterministe 91/100 = nouveaute 30 + pertinence 18 (cos moyen top-3 0.620, embedder local BGE-M3) + vivant 20 + densite technique 8 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_fe5596299d_local_first_llm_quantization_performance_2026-12-01.md@79188e8f24c9)
- [OBSERVED] 6 emplacement(s) du code relie(s) par introspect, existence verifiee sur disque (source: app/agent_concepteur_micro_lectronique_fpga_asic/agent_core.py:7)

## GAPS
- mot-cle « ms » sans emplacement correspondant dans le code cite
- mot-cle « inference » sans emplacement correspondant dans le code cite
- mot-cle « GEMM » sans emplacement correspondant dans le code cite
- mot-cle « performance » sans emplacement correspondant dans le code cite
- mot-cle « weight » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_fe5596299d_local_first_llm_quantization_performance_2026-12-01.md@79188e8f24c9), score 91 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_fe5596299d par la voie deterministe de l'organe
