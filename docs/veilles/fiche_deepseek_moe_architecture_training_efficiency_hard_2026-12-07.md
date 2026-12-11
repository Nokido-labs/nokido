## PATTERNS
- Placement co-conçu algorithme/matériel des MoE : attention et experts sur des chiplets spécialisés, avec experts regroupés selon leur co-activation (wj_836baeeb62).
- Réduction de la mémoire et du calcul pour les longs contextes : attention compressée hybride (CSA/HCA), cache KV en précision mixte et quantification FP4 des experts.
- Équilibrage de charge des experts : filtrage expert-vers-token avec capacité explicite, pour éviter l'OOM sans passer au routage fixe.
- Recouvrement calcul/communication en expert-parallel : noyaux fusionnés, EP hiérarchique, ordonnancement 1F1B entrelacé.
- Réglage du système à grande échelle : isolation CPU, seuil firmware d'économie d'énergie, IOMMU passthrough, recherche de parallélisme par solveur ILP.
- Fiabilité de l'entraînement : déterminisme par invariance au batch, et journal WAL au niveau du token pour les rollouts préemptibles.

## NOKIDO_EXISTING
- [OBSERVED] Nokido mesure la latence du premier token et le débit tokens/s d'un modèle Ollama local, en inférence et non en entraînement (source: app/forge_agent_hardware.py:154) (code: C1 @eff4ed995d2b)
- [UNKNOWN] La qualité d'une réponse du banc est notée par une heuristique de mots-clés sécurité, plafonnée à 10 (source: app/forge_agent_hardware.py:200) (code: C2 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [OBSERVED] Une définition DeepSeek existe dans le proxy d'agents (source: app/forge_agent_proxy.py:1341) (code: C3 @eff4ed995d2b)
- [UNKNOWN] Le proxy journalise les tools non transmis (source: app/forge_agent_proxy.py:55) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=SUPPORTED)

## EVIDENCE
- [UNKNOWN] Mozart obtient une accélération de plus de 1,9× sur trois MoE-LLM open-source de tailles différentes (preuve: E3 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] DeepSeek-V4 combine une attention hybride Compressed Sparse Attention et Heavily Compressed Attention (preuve: E48, E66)
- [DECLARED] Le cache KV de DeepSeek-V4 descend à environ 2 % de la base BF16 GQA8 en contexte de 1M tokens (preuve: E67)
- [DECLARED] DeepSeek-V4 remplace cuBLAS par DeepGEMM et abandonne split-k dans la plupart des cas, pour obtenir invariance au batch et déterminisme (preuve: E70, E71 -- PARTIALLY_SUPPORTED)
- [UNKNOWN] CIPHER-MoE accélère l'entraînement de 1,10× à 1,94× sur des MoE de 284B à 1.6T (preuve: E100, E121 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] L'entraînement MXFP4 d'un MoE 671B sur GPU Hopper réduit la mémoire d'activation de pointe de 14,8 % et augmente le débit de 12,5 % par rapport au FP8 (preuve: E184, E187 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. Toutes les techniques visent l'entraînement distribué sur des centaines à des milliers d'accélérateurs, ou du matériel dédié (chiplets, NPU Ascend, Hopper). Elles sortent du périmètre d'un orchestrateur local-first qui consomme des modèles en inférence.

## NR
- Aucun test de non-régression à ajouter, puisqu'aucune modification de code n'est proposée.

## DECISION
valeur: A_ECARTER
NO_ACTIONABLE_DELTA : la veille wj_836baeeb62 porte sur l'architecture et l'infrastructure d'entraînement des MoE (Mozart, DeepSeek-V4, CIPHER-MoE, TeleChat3, MXFP4). Ces leviers ne sont pas transposables au banc d'inférence ni au proxy de Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes exacts de routage dynamique par token et d'équilibrage de charge au niveau du kernel GPU utilisés dans l'architecture MoE de DeepSeek ?
- [NON_COUVERTE] Quelles sont les conditions matérielles minimales (bande passante interconnect, topologie NVLink/NVSwitch) requises pour maintenir l'efficacité d'entraînement de ce modèle MoE ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques du taux d'activation des experts (sparse activation) lors de la montée en charge sur des clusters hétérogènes ?
- [PARTIELLE] Quels sont les coûts chiffrés en FLOPs effectifs, en empreinte mémoire par GPU et en overhead de communication par rapport à un modèle dense équivalent ? (affirmations: 2)
- [NON_COUVERTE] Comment l'approche d'optimisation matérielle de DeepSeek se compare-t-elle aux stratégies de parallélisme de Megatron-LM et DeepSpeed sur des infrastructures similaires ?
- [NON_COUVERTE] Quelles sont les méthodes d'application directe de ces optimisations d'entraînement pour un déploiement souverain sur des architectures locales contraintes en budget ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 2/2 ; code 2/5, hors sujet 1 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:08:21.650602+00:00

> Couverture de la matiere : PARTIAL -- 10/196 fragments cites, 44/196 montres en entier au modele ; 110 ecarte(s) par le tri au budget ; non cites : E1, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43 ; tronques : E47 ; NON montres au modele : E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86, E87
