# Avis : Fluidifier la vectorisation BGE-M3 (1024D) de ~860 000 chunks CHAUDS

**Date :** 2026-11-17  
**Contexte :** ~860 000 chunks en attente dans le palier CHAUD (`embeddings.db`), contenu **privé** (bloqué au cloud par `masquer_pour_cloud`), RAM machine typique à **75–80 %**, contrainte d'espace vectoriel **BGE-M3 1024D (`cos >= 0,999`)**.  
**Constat de départ :** Modal (quota 5 $ épuisé, nouveaux déploiements GPU bloqués) et Cloudflare Workers AI (10 000 neurons/j épuisés) ne peuvent pas absorber ce volume. Le pilier local `:8099` (`llama.cpp`, `bge-m3-Q8_0.gguf`, iGPU, `-c 2048`, `--parallel 1`) reste la seule voie souveraine viable, mais à ~2–3 chunks/s, un drain linéaire prendrait ~80 à 120 heures.

---

## Synthèse des leviers (classés par ratio gain / coût)

| # | Levier (action) | Gain estimé / mesuré | Coût RAM / CPU | Risque espace vectoriel | Respect du privé | Premier geste mesurable |
|---|---|---|---|---|---|---|
| 1 | **Priorisation par utilité** (chunks consultés/récents d'abord) | **Estimé :** 80 %+ des hits couverts en 8–16 h (vs ~100 h) | **Nul** (tri SQLite) | **Nul** (même `:8099`) | **100 %** (local) | Compter les chunks chauds en attente avec `hits > 0` ou récents |
| 2 | **Recyclage `:8099` + `--flash-attn` + quantif (`Q6_K`/`Q4_K_M`)** | **Estimé :** +15 à +40 % débit + zéro arrêt RAM | **Négatif** (-0,3 à -0,5 Go RSS) | **Faible à modéré** (à vérifier `cos >= 0,999`) | **100 %** (local) | Banc `forge_embed_8099_mesure_bornee.py` (256 chunks) avec `--flash-attn` |
| 3 | **Dédoublonnage exact** (hash contenu avant `:8099`) | **Estimé :** -5 à -25 % de chunks à calculer | **Très faible** (hash SQLite) | **Nul** (copie exacte) | **100 %** (local) | Mesurer `COUNT(DISTINCT hash)` sur les chunks chauds en attente |
| 4 | **Découpage des textes > 2048 jetons** (éviter `-c 4096`) | **Mesuré (indirect) :** évite la chute à 1,6 ch/s et 3,52 Go RSS | **Faible** (+1 appel sur les outliers) | **Faible** (meilleur que troncature) | **100 %** (local) | Compter la part exacte de chunks > 2048 jetons en attente |
| 5 | **NPU / ONNX Runtime + DirectML local** | **Estimé :** +0 à +50 % si sans repli CPU | **Élevé** (+1,2–1,8 Go RAM) | **Faible à modéré** (`cos` FP16/INT8 à valider) | **100 %** (local) | Banc `onnxruntime-directml` sur 100 chunks (`cos` + pic RSS) |
| 6 | **Autres GPU gratuits** (Colab, Kaggle, HF) | **Nul** pour le palier chaud | **Nul** en local | **Nul** | **Incompatible** (egress cloud) | **Aucun — à écarter** |

---

## Détail et verdict par levier

### 1. Priorisation des chunks (les plus consultés / récents d'abord)
- **Pourquoi :** Vectoriser 860 000 chunks dans l'ordre `rowid` traite des archives froides/peu lues au même rythme que les documents actifs.
- **Gain (estimé) :** Couvrir la majorité des requêtes RAG utiles dès les premières 10–20 % du drain (~8–16 h), le reste tournant en tâche de fond sans urgence.
- **Coût / Risque / Privé :** Coût RAM nul, risque vectoriel nul, 100 % local.

### 2. Réglages `llama.cpp` (`--flash-attn`, recyclage périodique, quantification)
- **Pourquoi :** Les bancs de `services.toml` montrent que le goulot sur iGPU est le calcul/bande passante mémoire, et que le RSS croît de ~0,21–0,34 Go / 1 000 chunks même borné à 2048.
- **Actions :**
  - Ajouter `--flash-attn` sur `:8099` (réduit la pression mémoire d'attention à 2048 jetons).
  - Recycler le service `:8099` tous les 5 000 à 10 000 chunks lors des campagnes longues pour éviter le pic à 86–88 % RAM.
  - Tester `bge-m3-Q6_K.gguf` ou `Q4_K_M` uniquement si le `cos >= 0,999` vs `Q8_0` est prouvé sur 100+ chunks.
- **Ce qui ne vaut pas la peine :** Augmenter `--parallel` (déjà prouvé contre-productif le 01/10 : +6–10 % seulement mais RSS en hausse et contention iGPU).

### 3. Dédoublonnage exact avant vectorisation
- **Pourquoi :** Évite de recalculer `:8099` sur des chunks strictement identiques (en-têtes, logs répétés, doublons d'ingestion).
- **Gain (estimé) :** 5 à 25 % d'économie directe selon le taux de redondance du palier chaud, sans aucun risque sur l'espace vectoriel.

### 4. Découpage des chunks > 2048 jetons (au lieu de `-c 4096`)
- **Pourquoi :** Passer à `-c 4096` divise le débit par ~2 (1,6 chunks/s) et monte le RSS à 3,52 Go (86 % RAM machine). Rester à `-c 2048` et découper uniquement les textes dépassant 2048 jetons (max ~2 850) en 2 sous-chunks préserve le débit et la RAM, tout en évitant la troncature sèche.

### 5. NPU ou ONNX / DirectML local — *À n'explorer qu'en dernier recours*
- **Pourquoi :** Avec 75–80 % de RAM déjà occupée, charger un second runtime (`onnxruntime-directml`, ~1,2–1,8 Go) en parallèle de `:8099` risque de déclencher la garde RAM (88 %). De plus, la parité `cos >= 0,999` avec `llama.cpp` Q8_0 n'est pas garantie sans banc.

### 6. Autres GPU gratuits (Colab, Kaggle, HuggingFace) — *Ne vaut pas la peine*
- **Verdict franc :** À écarter. Le palier chaud est **privé** (`masquer_pour_cloud` bloque l'envoi), et ces plateformes imposent un egress cloud incompatible avec la confidentialité du corpus, en plus de quotas/déconnexions inadaptés à 860 000 chunks.
