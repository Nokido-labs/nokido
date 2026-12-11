## PATTERNS
- Un seul niveau déclaré (la quantité de RAM) fixe toute la politique mémoire (zram/zswap, oomd, sysctl `vm.*`), au lieu de réglages indépendants qui peuvent se contredire.
- Le déclenchement repose sur la PSI (temps de blocage mémoire/CPU), pas sur le pourcentage de swap occupé, avec deux seuils et deux fenêtres pour éviter les oscillations.
- Chaque valeur porte une étiquette de provenance : sourcée, dirigée, extrapolée ou défaut du noyau. Les valeurs mesurées remplacent ensuite les extrapolations.
- Après application, le résultat est vérifié sur l'état réel : sysctl réappliqués, paramètres zswap relus dans `/sys/module`. L'activation échoue avec la correction exacte au lieu d'un faux succès.
- Une capacité absente bloque l'activation : un service est refusé si le cgroup n'expose pas la valeur dont il a besoin.
- Pas d'auto-détection au moment de l'évaluation : un outil de détection est lancé une fois et l'humain recopie la valeur.

## NOKIDO_EXISTING
- [OBSERVED] Nokido inventorie `.wslconfig` et les journaux WSL seulement par leur état de fichier, pas par les valeurs qui s'appliquent dans la VM (source: tools/forge_log_surface.py:169) (code: C1 @971ea38d20d3)
- [OBSERVED] La recette vérifie qu'un réglage GPU proposé est bien livré (`library=Vulkan` dans le journal Ollama) ; un écart donne FAIL (source: tools/forge_install_acceptance.py:576) (code: C2 @971ea38d20d3)
- [OBSERVED] La pression calculée par Nokido est sémantique (vecteurs d'embedding), pas une pression mémoire du système (source: app/forge_semantic_pressure.py:112) (code: C5 @971ea38d20d3)

## EVIDENCE
- [DECLARED] nixram règle zram/zswap, systemd-oomd et les sysctl `vm.*` à partir d'un seul niveau de RAM déclaré (preuve: E1)
- [DECLARED] systemd-oomd est armé sur la PSI plutôt que sur le pourcentage de swap utilisé, car le temps de blocage ne dépend pas du support de swap (preuve: E1)
- [DECLARED] La soupape de swappiness s'enclenche quand la PSI mémoire « some » avg10 atteint 10 % et se relâche quand avg60 passe sous 1 % (preuve: E4)
- [DECLARED] Le pont de réapplication des sysctl corrige un faux succès : l'unité systemd sort en code zéro alors que le noyau garde ses valeurs par défaut (preuve: E5)
- [DECLARED] L'activation relit les paramètres zswap dans `/sys/module/zswap/parameters` et échoue en donnant les paramètres de cmdline exacts s'ils ne correspondent pas (preuve: E13)
- [DECLARED] Les valeurs étiquetées extrapolées sont raisonnées, pas mesurées ; les mesures les font passer à une étiquette plus forte dans `levels.nix` (preuve: E16, E17)
## GAPS
- [UNKNOWN] Aucune relecture, dans la VM WSL, des valeurs mémoire et swap déclarées dans `.wslconfig` pour détecter un faux succès (recherche: verifier_wslconfig; swappiness dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune lecture de la PSI mémoire (`/proc/pressure/memory`) dans la VM WSL de Docker comme signal de pression (recherche: /proc/pressure; psi_ dans app/,tools/) (non trouve dans app/,tools/ @971ea38d20d3 : 2729 fichier(s), motifs /proc/pressure; psi_ ; recherche jugee probante)

## MINIMAL_EXPERIMENT
- Ajouter à `tools/forge_log_surface.py` une sonde en lecture seule : `wsl -e cat /proc/pressure/memory /proc/meminfo /proc/swaps`.
- Comparer `MemTotal` et `SwapTotal` relevés aux clés `memory=` et `swap=` de `.wslconfig`. Si un écart dépasse 5 %, l'état passe à FAIL, comme dans `_reglage_gpu`.
- Relever la PSI « some » avg10/avg60 pendant une recette Docker + Ollama, sans action corrective.
- Critère : écart détecté sur un `.wslconfig` délibérément faussé, et la PSI lisible sur la machine owner.

## NR
- NR 1 : un `.wslconfig` avec `memory=4GB` et une VM qui rapporte 8 Go donnent FAIL avec la clé fautive.
- NR 2 : WSL absent ou `/proc/pressure` illisible donnent NON_TESTE, jamais d'exception.
- NR 3 : la sonde ne modifie ni `.wslconfig` ni l'état de la VM.

## DECISION
valeur: EXPERIENCE
Source : wj_ecf4490c20 (nixram, corbet-nix). On reprend le motif « vérifier l'effet réel au lieu du code de sortie » et le signal PSI, appliqués à la VM WSL. La politique zram/zswap propre à NixOS est écartée : la cible de Nokido est un hôte Windows.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [NON_COUVERTE] Comment le mécanisme d'autoMemoryReclaim et le pilote hv_balloon gèrent-ils dynamiquement la restitution de mémoire vive à l'hyperviseur Hyper-V sous WSL 3 en 2026 ?
- [PARTIELLE] Quelles sont les conditions d'activation et d'interaction entre zram, zswap et les cgroups v2 pour le partitionnement et la compression des pages mémoires dans cette architecture ? (affirmations: 1, 5)
- [PARTIELLE] Quel est l'impact précis de systemd-oomd et des métriques PSI (Pressure Stall Information) sur la détection précoce et l'atténuation des saturations mémoire (OOM) sous WSL 3 ? (affirmations: 2, 3)
- [NON_COUVERTE] Quelles sont les limites opérationnelles et les surcoûts induits (CPU, latence d'E/S) par la paravirtualisation de la mémoire et l'allocation dynamique allouée aux GPU et NPU intégrés ?
- [NON_COUVERTE] Comment les performances de gestion dynamique de la mémoire de WSL 3 se comparent-elles à une virtualisation KVM native avec des mécanismes similaires en termes de débit et de latence ?
- [PARTIELLE] Quelles sont les configurations optimales des paramètres noyau (sysctl) pour appliquer ces technologies dans un environnement de développement local à contraintes strictes de ressources ? (affirmations: 1, 4, 6)

> Manifeste : modele claude-opus-5-5 ; code @971ea38d20d3 ; preuves 6/6 ; code 3/5, hors sujet 2 ; lacunes 1/2 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T00:15:29.804804+00:00

> Couverture de la matiere : COMPLETE -- 6/18 fragments cites, 18/18 montres en entier au modele ; non cites : E2, E3, E6, E7, E8, E9, E10, E11, E12, E14, E15, E18

Completee par [[fiche_wsl_3_windows_subsystem_for_linux_2026_automemoryr_2026-12-06__wj_2284caa3df]] (veille wj_2284caa3df, meme sujet).
