## PATTERNS
- Réglage WSL2 au niveau de la VM via `.wslconfig` (`memory`, `processors`, `swap`) : sous Docker Desktop, c'est la seule limite qui s'applique vraiment ; les limites par conteneur sont ignorées.
- Récupération de la RAM retenue par `vmmem` : plafond mémoire, `autoMemoryReclaim`, `drop_caches` manuel, puis `wsl --shutdown` en dernier recours.
- `autoMemoryReclaim=gradual` avec systemd peut bloquer la distribution. Écrire dans `memory.reclaim` sans limite de temps est la cause supposée ; il faudrait borner cette écriture ou passer par DAMON_RECLAIM.
- `sparseVhd` ne fait pas rétrécir le VHDX de façon fiable et a été désactivé pour risque de corruption. Le compactage manuel (`fstrim`, puis `Optimize-VHD`) reste la voie pratiquée.
- Le travail sur `/mnt/c` (9P) est lent. Le réseau en NAT pose des problèmes, que le mode `mirrored` règle.

## NOKIDO_EXISTING
- [UNKNOWN] Le keeper relance Docker Desktop dans la session console interactive et refuse si personne n'est connecté (source: tools/forge_docker_keeper.py:1582) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] Docker tourne en VMM (Hyper-V), sans appel `wsl` au démarrage (source: tools/forge_docker_keeper.py:1582) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [OBSERVED] `_distros_wsl_docker_arretees` interroge `wsl --list --running` pour les distributions docker-desktop* et rend None si la lecture échoue (source: tools/forge_docker_keeper.py:1756) (code: C2 @7afd49c0ab06)
- [OBSERVED] `_urgence_ram` normalise la pression RAM entre 0 et 1 et rend None si la mesure est illisible (source: app/forge_resource_manager.py:1818) (code: C3 @7afd49c0ab06)
- [OBSERVED] `docker_surface_ram` expose une surface RAM liée à Docker (source: app/forge_resource_manager.py:3410) (code: C4 @7afd49c0ab06)
- [OBSERVED] `_ram_utilisee_go` mesure la RAM utilisée en Go et rend None si la mesure est indisponible (source: tools/forge_install_acceptance.py:927) (code: C5 @7afd49c0ab06)

## EVIDENCE
- [DECLARED] Avec systemd activé, `autoMemoryReclaim=gradual` fait bloquer les commandes WSL après une courte période (preuve: E1, E11)
- [DECLARED] Le mode gradual écrit dans `memory.reclaim`, et cette écriture bloque jusqu'à la fin de la récupération (preuve: E12)
- [DECLARED] Le correctif proposé borne l'écriture dans `memory.reclaim` à environ 125 ms, ou délègue à DAMON_RECLAIM, limité à 10 ms par défaut (preuve: E14, E15)
- [DECLARED] WSL2 ne rend pas la mémoire à Windows sans plafond `.wslconfig`, `autoMemoryReclaim`, `drop_caches` ou `wsl shutdown` (preuve: E65, E66, E67)
- [DECLARED] Sous Docker Desktop sur WSL2, les limites `deploy.resources` sont ignorées et il faut limiter la VM via `.wslconfig` (preuve: E54, E55)
- [DECLARED] Le support du VHD creux (`sparseVhd`) est désactivé pour cause de corruption potentielle des données (preuve: E46)
## GAPS
- [UNKNOWN] Pas de lecture ni d'audit des plafonds `.wslconfig` (`memory`, `processors`, `autoMemoryReclaim`) (recherche: wslconfig; autoMemoryReclaim dans app/,tools/) (4 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @7afd49c0ab06 : 2729 fichier(s), motifs wslconfig; autoMemoryReclaim)
- [UNKNOWN] Pas de mesure de la RAM retenue par le processus `vmmem` après l'arrêt de Docker (recherche: vmmem; vmmemWSL dans app/,tools/) -- lacune contredite (PARTIALLY_SUPPORTED : jury unanime : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=PARTIALLY_SUPPORTED)
- [UNKNOWN] Pas de suivi de la taille de `ext4.vhdx` ni de procédure de compactage (recherche: ext4.vhdx; Optimize-VHD; fstrim dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)

## MINIMAL_EXPERIMENT
- Sonde en lecture seule : lire `%USERPROFILE%\.wslconfig` et relever le RSS de `vmmem`/`vmmemWSL` avant et après l'arrêt de Docker Desktop, en réutilisant `_urgence_ram` pour la pression.
- Déterminer si Docker (VMM/Hyper-V, owner 25/11) passe encore par une VM WSL, via `_distros_wsl_docker_arretees`. Si non, les réglages `.wslconfig` ne s'appliquent pas à Docker et l'axe RAM tombe.
- Relever la taille de `ext4.vhdx` des distributions docker-desktop*, sans écriture.
- Aucune activation de `autoMemoryReclaim=gradual` ni de `sparseVhd` pendant l'expérience (risque de blocage ou de corruption).
- Critère : au moins 2 Go retenus par `vmmem` une fois Docker arrêté, sinon A_ECARTER.

## NR
- Test : la sonde `.wslconfig` rend None (jamais une valeur par défaut) si le fichier est absent ou illisible.
- Test : la sonde n'écrit jamais dans `.wslconfig` (contrôle du hash avant/après).
- Test : `_urgence_ram` rend toujours None quand psutil échoue.
- Test : `_distros_wsl_docker_arretees` rend toujours True hors win32 et None quand la commande `wsl` échoue.
- Test : `_launch_docker_desktop` lance toujours sans aucun appel `wsl` au démarrage.

## DECISION
valeur: EXPERIENCE
- Source : veille wj_52a63d0f19 (WSL2, `.wslconfig`, récupération de RAM et de disque).
- L'apport est conditionnel : il ne compte que si `vmmem` retient de la RAM mesurable dans le mode VMM actuel de Docker.
- `autoMemoryReclaim=gradual` et `sparseVhd` sont exclus de toute adoption, à cause des blocages avec systemd et du risque de corruption déclarés.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de l'option autoMemoryReclaim (gradual vs dropCache) dans .wslconfig pour restituer la RAM à l'hôte Windows ? (affirmations: 2)
- [PARTIELLE] Quelles sont les conditions requises pour activer et exploiter efficacement le stockage sparseVhd sur WSL2 en 2026 ? (affirmations: 6)
- [PARTIELLE] Quelles sont les limites opérationnelles de la limitation stricte de mémoire (memory limit) sous WSL2 et leur impact sur la stabilité des conteneurs ? (affirmations: 5)
- [NON_COUVERTE] Quel est l'impact chiffré de ces configurations sur la réduction de l'empreinte mémoire du processus vmmemWSL ?
- [NON_COUVERTE] Quelles sont les nouveautés majeures apportées par les versions WSL 2.5 et 2.6 concernant la gestion dynamique des ressources ?
- [NON_COUVERTE] Comment comparer les performances et la consommation RAM du backend WSL2 natif par rapport au nouveau Docker VMM sous Docker Desktop ?

> Manifeste : modele claude-opus-5-5 ; code @7afd49c0ab06 ; preuves 6/6 ; code 4/6, hors sujet 0 ; lacunes 1/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T00:51:42.067203+00:00

> Couverture de la matiere : COMPLETE -- 11/70 fragments cites, 70/70 montres en entier au modele ; non cites : E2, E3, E4, E5, E6, E7, E8, E9, E10, E13, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45
