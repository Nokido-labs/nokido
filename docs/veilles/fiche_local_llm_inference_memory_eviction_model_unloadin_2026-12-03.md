## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Physical blocks within that designated cache pool are allocated dynamically via PagedAttention lookup tables, avoiding virtual memory fragmentation. (source: https://techexample.net/ollama-vs-vllm-vs-llama-cpp)
- * **llama-server Unified KV Buffer:** Employs a shared KV buffer model designed to service multiple concurrent slots (`--parallel`) with continuous batching. (source: https://techexample.net/ollama-vs-vllm-vs-llama-cpp)
- Rather than relying on PagedAttention or allocating ad-hoc per request, `llama-server` manages attention state in a unified pool. (source: https://techexample.net/ollama-vs-vllm-vs-llama-cpp)
- The parameter `--kv-unified-per-slot N` sets the context limit per parallel slot; when specified without an explicit `-c` / `--ctx-size`, the runtime automatically sizes the shared KV pool to `n_parallel * N`, allowing the server to batch active slot tokens dynamically within a predictable memory buffer. (source: https://techexample.net/ollama-vs-vllm-vs-llama-cpp)
- * **Ollama Context Slot Scaling:** By default, Ollama configures `OLLAMA_NUM_PARALLEL = 1`. (source: https://techexample.net/ollama-vs-vllm-vs-llama-cpp)

## NOKIDO_EXISTING
- `app/forge_ollama_memory.py:23` OllamaMemoryManager (Memoire (hippocampe/RAG))
- `tools/forge_ci_quand_ram_dispo.py:61` _ram (Qualite/Build/Spec)
- `app/forge_llm_budget.py:234` wrap_llm_call (Metabolisme LLM (routage/backends))

## EVIDENCE
- [OBSERVED] « Physical blocks within that designated cache pool are allocated dynamically via PagedAttention lookup tables, avoiding virtual memory fragmentation. » extrait verbatim des fragments complets (rag_chunks) (source: wj_240cdcfd9a)
- [OBSERVED] score deterministe 87/100 = nouveaute 30 + pertinence 16 (cos moyen top-3 0.606, embedder local BGE-M3) + vivant 20 + densite technique 6 + source 15, triage escalade_llm (source: deterministe_v1, docs/veilles/brouillons/brouillon_wj_240cdcfd9a_local_llm_inference_memory_eviction_mode_2026-12-03.md@51f54cf491d3)
- [OBSERVED] 3 emplacement(s) du code relie(s) par la carte des organes (definition portant le jeton, AST), existence verifiee sur disque (source: app/forge_ollama_memory.py:23)

## GAPS
- mot-cle « model » sans emplacement correspondant dans le code cite
- mot-cle « GB » sans emplacement correspondant dans le code cite
- mot-cle « GPU » sans emplacement correspondant dans le code cite
- mot-cle « models » sans emplacement correspondant dans le code cite
- mot-cle « VRAM » sans emplacement correspondant dans le code cite

## MINIMAL_EXPERIMENT
- escalade voie 2 : lecture abstractive deleguee, bornee par ce candidat (docs/veilles/brouillons/brouillon_wj_240cdcfd9a_local_llm_inference_memory_eviction_mode_2026-12-03.md@51f54cf491d3), score 87 >= 70

## NR
- deux digestions du meme brouillon rendent la meme fiche (tests/nr/test_candidat_deterministe_nr.py)

## DECISION
- valeur: NOUVEAU
- triage escalade_llm de wj_240cdcfd9a par la voie deterministe de l'organe
