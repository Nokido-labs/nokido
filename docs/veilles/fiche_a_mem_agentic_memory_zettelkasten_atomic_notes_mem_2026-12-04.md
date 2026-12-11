## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Zhanyu Shen Affiliation: College of Computer Science and Software Engineering, Shenzhen University Affiliation: RayNeo.AI Email: zhanyushen.s@gmail.com Sijie Cheng ††thanks: Corresponding authors. (source: https://arxiv.org/abs/2604.17377)
- Affiliation: RayNeo.AI Affiliation: Tsinghua University Email: csj23@mails.tsinghua.edu.cn Zhicheng Guo Affiliation: RayNeo.AI Affiliation: Tsinghua University Email: wangyile@szu.edu.cn Weiqin Wang Affiliation: College of Computer Science and Software Engineering, Shenzhen University Yile Wang11footnotemark: 1 , Hui Huang Affiliation: College of Computer Science and Software Engineering, Shenzhen University ###### Abstract While large language models have achieved remarkable performance in complex tasks, they still need a memory system to utilize historical experience in long-term interactions. (source: https://arxiv.org/abs/2604.17377)
- We propose a method that decouples the retrieval unit from the generation context. (source: https://arxiv.org/abs/2604.17377)
- AnchorMem extracts atomic facts from interaction history to serve as retrieval anchors, while preserving the original context as the immutable context. (source: https://arxiv.org/abs/2604.17377)
- Our method reconciles fine-grained retrieval with the contextual integrity of interactions. (source: https://arxiv.org/abs/2604.17377)

## NOKIDO_EXISTING
- `tools/forge_gemini_mcp_connector.py:76` _fetch_mcp_tools (SNC (cerveau/moelle/SNP))
- `tools/forge_gemini_mcp_proxy.py:287` GeminiMCPProxy (SNC (cerveau/moelle/SNP))
- `app/forge_github_mcp_connector.py:104` _mcp_headers (SNC (cerveau/moelle/SNP))

## EVIDENCE
- [OBSERVED] « Zhanyu Shen Affiliation: College of Computer Science and Software Engineering, Shenzhen University Affiliation: RayNeo.AI Email: zhanyushen.s@gmail.com Sijie Cheng ††thanks: Corresponding authors. » extrait verbatim des fragments complets (rag_chunks) (source: wj_6eca16b2f0)
- [OBSERVED] score deterministe 86/100 = nouveaute 30 + pertinence 12 (cos moyen top-3 0.550, embedder local BGE-M3) + vivant 20 + densite technique 9 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_6eca16b2f0_a_mem_agentic_memory_zettelkasten_atomic_2026-12-04.md@f726206ef14a)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: tools/forge_gemini_mcp_connector.py:76)

## GAPS
- mot-cle « AnchorMem » sans emplacement correspondant dans le code cite
- mot-cle « Memory » sans emplacement correspondant dans le code cite
- mot-cle « notes » sans emplacement correspondant dans le code cite
- mot-cle « event » sans emplacement correspondant dans le code cite
- mot-cle « Affiliation » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.550, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_6eca16b2f0 par la voie deterministe de l'organe
