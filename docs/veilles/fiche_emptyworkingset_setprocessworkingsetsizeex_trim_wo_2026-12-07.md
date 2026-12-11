## PATTERNS
- Le working set (WS) d'un processus est la part de son espace virtuel actuellement résidente en RAM. Il ne compte que la mémoire paginable : AWE et large pages en sont exclues.
- Réduire ou vider le WS, que ce soit à la demande du processus ou par trim du memory manager, ne libère pas la mémoire. Les pages passent en transition et restent en cache RAM jusqu'à leur réutilisation.
- Le WS varie donc sous la pression mémoire du système. Il mesure mal une fuite : le privé (commit) et l'USS sont plus stables.
- Le type de page fault indique la pression. Un hard fault relit le backing store, un soft fault se résout en RAM (page partagée, en transition ou demand-zero).
- Une page partagée entre processus compte dans le WS de chacun d'eux. La retirer du WS de l'un ne change rien pour les autres.

## NOKIDO_EXISTING
- [OBSERVED] Nokido lit par pid le privé, le WS et l'USS via psutil. Un champ refusé ou absent vaut None, jamais 0 (source: tools/forge_process_inventory.py:1020) (code: C1 @eff4ed995d2b)
- [UNKNOWN] Nokido a une fonction dédiée à l'identification des processus inventoriés (source: tools/forge_process_inventory.py:580) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] Nokido a un audit des processus actifs (source: tools/forge_audit_processus.py:53) (code: C3 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=CONTRADICTED)

## EVIDENCE
- [DECLARED] Le working set d'un processus est l'ensemble des pages de son espace d'adressage virtuel actuellement résidentes en mémoire physique (preuve: E6, E7)
- [DECLARED] Le working set ne contient que des allocations paginables ; les allocations AWE et large pages en sont exclues (preuve: E7)
- [DECLARED] Un hard page fault est résolu en relisant le backing store, un soft page fault sans y accéder (preuve: E7)
- [DECLARED] Un processus peut réduire ou vider son working set en appelant SetProcessWorkingSetSize, SetProcessWorkingSetSizeEx ou EmptyWorkingSet (preuve: E7, E8)
- [DECLARED] Une page retirée des working sets de tous ses processus devient une page de transition, gardée en cache RAM jusqu'à ce qu'elle soit référencée à nouveau ou réutilisée (preuve: E8, E9)
- [DECLARED] La taille courante du working set s'obtient avec GetProcessMemoryInfo, ses bornes min/max avec GetProcessWorkingSetSizeEx et SetProcessWorkingSetSizeEx (preuve: E8)
## GAPS
- [UNKNOWN] Aucun compteur de page faults par processus pour distinguer pression mémoire et simple trim du WS (recherche: num_page_faults; pagefaults dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (PARTIALLY_SUPPORTED : jury unanime : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Aucun pic de WS relevé pour séparer la variation transitoire d'une croissance réelle (recherche: peak_wset; peak_working_set dans app/,tools/) -- lacune non jugee (DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=CONTRADICTED)

## MINIMAL_EXPERIMENT
- Cible : un processus fils jetable lancé par le test, jamais un organe vivant. Il alloue puis touche environ 200 Mo.
- Relever `_lire_processus(pid)` et `memory_full_info().num_page_faults` à t0.
- Appeler `EmptyWorkingSet` sur ce pid via ctypes (psapi), puis relever à nouveau.
- Attendu : `wset` chute fortement, `prive` et `uss` restent stables (±5 %). Faire relire la mémoire au fils doit faire croître les page faults (soft) sans hausse de `prive`.
- Critère : si `wset` varie de plus de 50 % pendant que `prive` reste stable, `wset` est inapte comme indicateur de fuite. L'inventaire doit alors s'appuyer sur `prive`/`uss` et exposer les page faults.

## NR
- `_lire_processus` doit toujours rendre None, jamais 0, pour un champ refusé, y compris pour un éventuel nouveau champ `page_faults`.
- Pour un pid disparu, `_lire_processus` rend toujours `{}`.
- L'expérience ne doit jamais toucher un processus qu'elle n'a pas lancé : le test vérifie que le pid ciblé est bien le fils créé.

## DECISION
valeur: EXPERIENCE
Veille wj_9d9ab6b8f6 : la doc Win32 Working Set montre que `wset`, déjà lu par Nokido, n'est pas un indicateur fiable de consommation. Il faut le mesurer contre `prive`/`uss` et ajouter un compteur de page faults avant de décider d'un nouveau champ d'inventaire. EmptyWorkingSet n'est pas une piste d'optimisation : vider le WS ne libère pas la mémoire.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de l'appel système SetProcessWorkingSetSizeEx couplé à EmptyWorkingSet pour purger le jeu de travail d'un processus Windows sous forte contrainte mémoire ? (affirmations: 1, 4, 5)
- [NON_COUVERTE] Quelles sont les conditions de privilèges, d'état du processus et de version du noyau Windows requises pour exécuter ces fonctions de trim de manière synchrone et persistante ?
- [PARTIELLE] Quelles sont les limites opérationnelles et les effets de bord de ces purges sur la latence du processus ciblé, notamment en cas de défauts de page massifs (hard page faults) ultérieurs ? (affirmations: 3)
- [NON_COUVERTE] Quel est l'impact mesuré sur les coûts d'utilisation CPU et d'E/S disque lors de la réimportation en mémoire des pages invalidées par rapport au maintien du jeu de travail par défaut ?
- [NON_COUVERTE] Comment cette approche de gestion de mémoire locale se compare-t-elle aux mécanismes modernes de compression de mémoire et de pagination agressive introduits dans les dernières versions de Windows ?
- [PARTIELLE] Comment appliquer cette stratégie de trimming de manière programmatique dans un service système ou un orchestrateur local pour optimiser la densité d'allocation sur un nœud contraint en RAM ? (affirmations: 4, 6)

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 1/3, hors sujet 0 ; lacunes 0/2 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T03:02:59.423553+00:00

> Couverture de la matiere : COMPLETE -- 4/9 fragments cites, 9/9 montres en entier au modele ; non cites : E1, E2, E3, E4, E5
