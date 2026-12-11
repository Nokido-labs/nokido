## PATTERNS
- Par défaut, WSL2 réserve une grande part des ressources de l'hôte. Le fichier `.wslconfig` permet de plafonner le nombre de processeurs, la mémoire et le swap de la VM.
- Le paramètre `autoMemoryReclaim=gradual` récupère la mémoire inutilisée pendant que la VM tourne, sans attendre la libération du cache.
- La nouvelle configuration ne s'applique qu'après redémarrage : `wsl list running` puis `wsl shutdown`.
- Admission multi-ressource : la mémoire est protégée, le CPU est partagé selon la pression mesurée, et la mémoire GPU est prévue dans le même modèle.
- La paravirtualisation GPU (GPU-PV) de Hyper-V utilise la même technologie que WSL2. Le rendu Vulkan y est indisponible.
- Veille wj_2284caa3df : seule la partie WSL et mémoire concerne l'hôte Nokido. La partie VM Hyper-V GPU-PV relève du poste de travail et non du runtime.

## NOKIDO_EXISTING
- [OBSERVED] `_famille_wsl` vérifie seulement l'état du fichier `.wslconfig` et des journaux `wsl.log` et `wslservice.log` via `_etat_fichier`. Il ne lit pas son contenu (source: tools/forge_log_surface.py:169) (code: C1 @15547c5d1141)

## EVIDENCE
- [DECLARED] Par défaut, les VM WSL peuvent prendre 100 % des cœurs CPU et 50 % de la RAM (preuve: E19)
- [DECLARED] Le fichier `.wslconfig` du profil utilisateur fixe processors, memory et swap dans `[wsl2]`, et `autoMemoryReclaim=gradual` dans `[experimental]` (preuve: E12)
- [DECLARED] Par défaut, Windows ne récupère la mémoire des partitions qu'à la libération du cache. Une fonction expérimentale la récupère pendant que les VM tournent (preuve: E23)
- [DECLARED] Pour appliquer la configuration, on liste les distributions actives avec `wsl list running`, puis on arrête WSL avec `wsl shutdown` (preuve: E26)
- [DECLARED] Le ticket loadslot propose une admission multi-ressource : mémoire protégée, part de CPU fondée sur la pression (PSI cpu.some), place réservée à la mémoire GPU (preuve: E1 -- PARTIALLY_SUPPORTED)
- [DECLARED] GPU-PV utilise la même technologie que WSL2, et le rendu Vulkan n'y est pas disponible (preuve: E3, E9 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] Le contenu de `.wslconfig` (memory, processors, autoMemoryReclaim) n'est pas lu, donc la consommation de `vmmemWSL` reste inexpliquée (recherche: autoMemoryReclaim; _lire_wslconfig dans app/,tools/) -- lacune non jugee (DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
- [UNKNOWN] Le plafond mémoire WSL n'est pas déduit de la RAM disponible pour Ollama (recherche: wsl2_memory_cap; _budget_ram_wsl dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Dans `tools/forge_log_surface.py`, ajouter un lecteur en lecture seule de `.wslconfig` (configparser) qui renvoie memory, processors, swap et autoMemoryReclaim, avec `None` si une clé est absente.
- Intégrer ce résultat dans `_famille_wsl` sous une clé `wsl_config_cles`. Les clés existantes ne changent pas.
- Mesure : sur l'hôte, comparer le plafond déclaré à l'occupation réelle de `vmmemWSL` avec et sans `autoMemoryReclaim`.
- Aucune écriture dans `.wslconfig` et aucun `wsl shutdown` automatique.

## NR
- Fixture `.wslconfig` temporaire contenant les 4 clés : chaque valeur doit être extraite.
- Fichier absent ou illisible : résultat `None` sans exception, et les clés existantes de `_famille_wsl` restent inchangées.
- Section `[experimental]` absente : `autoMemoryReclaim` vaut `None`.

## DECISION
valeur: EXPERIENCE
Justification : `_famille_wsl` sait déjà localiser `.wslconfig` mais n'en lit pas le contenu. La partie GPU-PV et VM Hyper-V est écartée parce qu'elle ne concerne pas le runtime Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/5 couvertes, 2 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de l'autoMemoryReclaim et du pilote hv_balloon sous WSL 3 en 2026 pour la restitution de la mémoire à l'hôte Windows ? (affirmations: 2, 3)
- [NON_COUVERTE] Comment s'articulent zram, zswap et les cgroups v2 pour la gestion locale de la mémoire RAM et swap au sein de l'environnement WSL 3 ?
- [NON_COUVERTE] Quels sont les seuils de déclenchement et l'efficacité opérationnelle de systemd-oomd couplé aux métriques PSI (Pressure Stall Information) sous WSL 3 ?
- [PARTIELLE] Quel est l'impact de la paravirtualisation et du partage des ressources GPU/NPU sur l'empreinte mémoire et la latence sous WSL 3 en 2026 ? (affirmations: 6)
- [NON_COUVERTE] Quels sont les coûts de calcul, overheads CPU et limites de performance mesurés lors des pics de pression mémoire (memory pressure) sous WSL 3 par rapport à une exécution Linux bare-metal ?

> Manifeste : modele claude-opus-5-5 ; code @15547c5d1141 ; preuves 5/5 ; code 1/4, hors sujet 3 ; lacunes 0/2 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T11:40:26.704220+00:00

> Couverture de la matiere : COMPLETE -- 7/40 fragments cites, 40/40 montres en entier au modele ; non cites : E2, E4, E5, E6, E7, E8, E10, E11, E13, E14, E15, E16, E17, E18, E20, E21, E22, E24, E25, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40

Complete [[fiche_wsl_3_windows_subsystem_for_linux_2026_automemoryr_2026-12-06]] (veille wj_ecf4490c20, meme sujet) : fiche versionnee de la veille wj_2284caa3df.
