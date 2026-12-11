## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Five topologies over 100,000 MS MARCO passages in PostgreSQL/pgvector were probed from five regions with 30,000 requests and per-stage server timing: a centralized server, the same server behind an edge TLS proxy, and a Cloudflare Worker that embeds at the edge and reaches the database unpooled, pooled, or pooled to a copy near the user. (source: https://doi.org/10.5281/zenodo.24447712)
- Five topologies over 100,000 MS MARCO passages in PostgreSQL/pgvector were probed from five regions with 30,000 requests and per-stage server timing: a centralized server, the same server behind an edge TLS proxy, and a Cloudflare Worker that embeds at the edge and reaches the database unpooled, pooled, or pooled to a copy near the user. (source: https://doi.org/10.5281/zenodo.24447712)
- | API key | Native dim | Notes | |---|---|---| | `embeddinggemma` | 768 | Canonical model (300M, multilingual, Matryoshka: 512/256/128). (source: https://github.com/kylebrodeur/modal-embedding-server)
- | | `bge-m3` | 1024 | Multilingual, long-context (8k). (source: https://github.com/kylebrodeur/modal-embedding-server)
- `{"torch_dtype": "bf16"}`) and `config_kwargs` (forwarded as SentenceTransformer's `config_kwargs=`, e.g. (source: https://github.com/kylebrodeur/modal-embedding-server)

## NOKIDO_EXISTING
- `tools/deploy_modal_bge_m3.py:59` BgeM3Embedder (Infra/Bootstrap/Config)
- `app/forge_graph_rag.py:89` GraphRAG (Memoire (hippocampe/RAG))
- `app/forge_graph_rag_hops.py:156` graph_rag_search (Memoire (hippocampe/RAG))

## EVIDENCE
- [OBSERVED] « Five topologies over 100,000 MS MARCO passages in PostgreSQL/pgvector were probed from five regions with 30,000 requests and per-stage server timing: a centralized server, the same server behind an edge TLS proxy, and a  » extrait verbatim des fragments complets (rag_chunks) (source: wj_9a38abb284)
- [OBSERVED] score deterministe 90/100 = nouveaute 30 + pertinence 14 (cos moyen top-3 0.575, embedder local BGE-M3) + vivant 20 + densite technique 11 + source 15, triage pertinence_incertaine (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_9a38abb284_cloudflare_workers_ai_serverless_embeddi_2026-12-01.md@a2277a783024)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: tools/deploy_modal_bge_m3.py:59)

## GAPS
- mot-cle « server » sans emplacement correspondant dans le code cite
- mot-cle « MS » sans emplacement correspondant dans le code cite
- mot-cle « edge » sans emplacement correspondant dans le code cite
- mot-cle « model » sans emplacement correspondant dans le code cite
- mot-cle « pooled » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- aucune escalade automatique : pertinence INCERTAINE (cos moyen 0.575, bande 0.52-0.585) ; sous-sujet a juger par la voie 2 sur decision

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: EXPERIENCE
- triage pertinence_incertaine de wj_9a38abb284 par la voie deterministe de l'organe
