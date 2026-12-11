## PATTERNS
- Libération mémoire par TTL d'inactivité : le minuteur repart à chaque requête et le modèle est déchargé quand il expire.
- Éviction automatique des modèles déjà chargés avant d'en charger un nouveau, en complément du chargement à la demande (JIT).
- Le cache KV grossit linéairement avec le contexte. En contexte long, il peut dépasser le poids des poids du modèle.
- Quantification du cache KV, indépendante de celle des poids et cumulable avec elle : Q8_0 par défaut, Q4_0 si la mémoire est très contrainte.
- Côté runtime, la quantification KV s'active par des flags llama-server ou par une variable d'environnement Ollama. Elle dépend de flash attention.
- Choix du runtime local : llama.cpp est efficace en flux unique, Ollama est plus ergonomique mais plus lent en débit et en TTFT.

## NOKIDO_EXISTING
- [OBSERVED] Inventaire des modèles Ollama résidents via `GET /api/ps`, triés par expiration la plus proche, de type LRU (source: app/forge_resource_manager.py:3856) (code: C1 @c2801f6670da)
- [OBSERVED] Déchargement ciblé d'un modèle par l'API `/api/generate` avec `keep_alive=0`, puis repli sur `ollama stop` en CLI (source: app/forge_resource_manager.py:3924) (code: C2 @c2801f6670da)
- [OBSERVED] Appel chat à llama.cpp sur :8080 compatible OpenAI, avec repli sur Ollama :11434 si :8080 ne répond pas (source: app/forge_autonomous_loops.py:355) (code: C3 @c2801f6670da)
- [OBSERVED] Gestionnaire mémoire Ollama dédié (source: app/forge_ollama_memory.py:23) (code: C4 @c2801f6670da)
- [OBSERVED] Accès au gestionnaire mémoire Ollama (source: app/forge_ollama_memory.py:284) (code: C5 @c2801f6670da)

## EVIDENCE
- [DECLARED] Dans LM Studio, un TTL d'inactivité dont le minuteur repart à chaque requête décharge automatiquement le modèle de la mémoire à son expiration (preuve: E2)
- [DECLARED] LM Studio 0.3.9 permet d'évincer automatiquement les modèles déjà chargés avant d'en charger un nouveau (preuve: E33)
- [DECLARED] Un cache KV Q8_0 divise environ par deux la mémoire du cache sans perte de qualité mesurable dans la plupart des tâches ; Q4_0 la divise environ par quatre, avec une légère baisse de qualité (preuve: E3, E15)
- [DECLARED] Le cache KV d'un modèle 7B en FP16 occupe environ 1 Go par tranche de 10K tokens de contexte (preuve: E16)
- [DECLARED] llama-server accepte `cache-type-k q8_0 cache-type-v q8_0` ou l'ancienne syntaxe `-ctk q8_0 -ctv q8_0` pour quantifier le cache KV (preuve: E9)
- [DECLARED] Côté Ollama, `OLLAMA_KV_CACHE_TYPE` fixe la précision du cache KV, et la quantification ne s'active pas tant que flash attention n'est pas activé (preuve: E10, E23 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] Aucun réglage de précision du cache KV pour Ollama (recherche: OLLAMA_KV_CACHE_TYPE; OLLAMA_FLASH_ATTENTION dans app/,tools/) (non trouve dans app/,tools/ @c2801f6670da : 2728 fichier(s), motifs OLLAMA_KV_CACHE_TYPE; OLLAMA_FLASH_ATTENTION ; recherche jugee probante)
- [UNKNOWN] Aucun flag de quantification KV au lancement de llama-server :8080 (recherche: cache-type-k; ctk; flash_attn dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Aucune estimation de l'empreinte du cache KV selon le contexte avant chargement (recherche: kv_cache_bytes; estimate_kv_cache dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Cible : le llama-server :8080 appelé par `_llamacpp_chat` (modèle `qwen2.5-coder`), avec un contexte fixe de 32768.
- Bras A : configuration actuelle. Bras B : `-fa -ctk q8_0 -ctv q8_0`. Rien d'autre ne change.
- Mesures : RSS du processus après chargement et après un prompt de 20K tokens ; débit en tokens/s ; TTFT.
- Qualité : même lot fixe de prompts via `_llamacpp_chat` (temperature 0.2), sorties comparées entre A et B.
- Critère : au moins 30 % de RSS en moins sur B, sans régression de qualité observable ni hausse de TTFT supérieure à 10 %. Sinon, on revient à A.
- Ollama ensuite seulement : `OLLAMA_FLASH_ATTENTION=1` et `OLLAMA_KV_CACHE_TYPE=q8_0`, mesurés par `size_gb` de `ollama_loaded_models`.

## NR
- `ollama_unload` renvoie toujours un booléen sans lever d'exception, et garde son repli CLI.
- `ollama_loaded_models` renvoie `[]` quand :11434 est injoignable, et conserve le tri par `until`.
- `_llamacpp_chat` bascule toujours sur Ollama quand :8080 ne répond pas, et renvoie `""` en cas d'échec.
- Si le modèle refuse flash attention, le démarrage repasse en FP16 avec une trace dans le log, sans crash au boot.
- Les tests existants du gestionnaire mémoire Ollama passent sans modification.

## DECISION
valeur: EXPERIENCE
- Source : wj_85270bf503. Les TTL et l'éviction LRU sont déjà couverts : `keep_alive=0` et le tri par `expires_at`, donc pas de nouveauté de ce côté.
- Le delta actionnable est la quantification du cache KV (q8_0 avec flash attention) sur llama-server puis sur Ollama. Elle reste conditionnée au résultat de MINIMAL_EXPERIMENT.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de la libération en mémoire (unload) et de l'éviction par inactivité (idle eviction) dans llama.cpp, Ollama et LM Studio à l'horizon 2026 ? (affirmations: 1, 2)
- [PARTIELLE] Quelles sont les conditions de déclenchement du TTL (Time To Live) et des paramètres keep_alive pour la persistance du contexte en RAM/VRAM ? (affirmations: 1)
- [PARTIELLE] Comment la gestion du cache KV et le mappage mémoire (mmap) interagissent-ils avec la quantification dynamique et la compilation JIT pour optimiser l'empreinte mémoire ? (affirmations: 3, 4, 5, 6)
- [NON_COUVERTE] Quels sont les coûts de latence induits par le rechargement à chaud (reload) par rapport au maintien permanent du modèle en mémoire ?
- [NON_COUVERTE] Comment les stratégies de gestion de la mémoire de llama.cpp, Ollama et LM Studio se comparent-elles en termes de granularité et d'overhead système ?
- [NON_COUVERTE] Quelles sont les limites actuelles de ces mécanismes face à des contextes ultra-larges (>128k tokens) sur architecture locale-first ?

> Manifeste : modele claude-opus-5-5 ; code @c2801f6670da ; preuves 5/5 ; code 5/5, hors sujet 0 ; lacunes 1/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-06T06:43:24.833763+00:00

> Couverture de la matiere : COMPLETE -- 8/33 fragments cites, 33/33 montres en entier au modele ; non cites : E1, E4, E5, E6, E7, E8, E11, E12, E13, E14, E17, E18, E19, E20, E21, E22, E24, E25, E26, E27, E28, E29, E30, E31, E32
