## PATTERNS
- Quand un cgroup dépasse sa limite, le noyau tente d'abord de récupérer de la mémoire dans ce cgroup. Il ne tue la tâche la plus lourde qu'en dernier recours.
- Avec Docker Desktop sur WSL2, la mémoire de la VM (vmmem) n'est pas rendue à Windows quand les conteneurs s'arrêtent. La fuite s'aggrave à chaque build d'image.
- Plafonner la mémoire dans `.wslconfig` limite le volume perdu mais ne supprime pas la fuite. La syntaxe y est stricte et une erreur est ignorée sans prévenir.
- `autoMemoryReclaim` (option expérimentale) réduit la VM en récupérant la mémoire de cache.
- Leviers de dernier recours : arrêter Docker Desktop, tuer le service WSL, redémarrer la machine. Selon un témoignage, une VM Hyper-V équivalente ne fuit pas.
- Veille wj_37435241e3.

## NOKIDO_EXISTING
- [OBSERVED] Le keeper relance Docker Desktop dans la session de l'utilisateur. Docker y tourne en VMM (Hyper-V), sans appel wsl au démarrage (source: tools/forge_docker_keeper.py:1582) (code: C1 @eff4ed995d2b)
- [OBSERVED] Le keeper lit le journal backend `com.docker.backend.exe.log` le plus récent parmi les profils. S'il est introuvable, le heartbeat affiche `integration_wsl: ILLISIBLE` (source: tools/forge_docker_keeper.py:2122) (code: C2 @eff4ed995d2b)
- [OBSERVED] `register_reclaimer` déclare une RAM récupérable : `fn()` libère de la mémoire et renvoie les Go libérés. L'appel est idempotent par nom (source: app/forge_resource_manager.py:1571) (code: C3 @eff4ed995d2b)
- [UNKNOWN] `reclaimers_declares` liste ce que le corps sait rendre sans arrêter un organe. Une liste vide signifie qu'il n'existe aucun levier (source: app/forge_resource_manager.py:1580) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] `desktop_reglages_lire` lit les réglages de Docker Desktop : les clés hors liste sont masquées et les clés inconnues sont nommées (source: app/forge_docker_agent.py:697) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=SUPPORTED)

## EVIDENCE
- [DECLARED] Un cgroup qui dépasse sa limite déclenche d'abord une récupération de mémoire. En cas d'échec, une routine OOM tue la tâche la plus lourde (preuve: E1)
- [DECLARED] Construire plusieurs fois des images Docker sous WSL2 sature la mémoire physique, même sans aucun conteneur actif (preuve: E7 -- PARTIALLY_SUPPORTED)
- [DECLARED] Seul l'arrêt de Docker Desktop libère la mémoire accumulée par quelques images en cours d'exécution (preuve: E10 -- PARTIALLY_SUPPORTED)
- [DECLARED] Plafonner la mémoire dans `.wslconfig` aide, mais n'élimine pas la saturation (preuve: E13)
- [DECLARED] Mettre `autoMemoryReclaim=gradual` dans la section `[experimental]` de `.wslconfig` réduit la VM WSL en récupérant la mémoire de cache (preuve: E46)
- [DECLARED] Une VM Ubuntu sous Hyper-V, avec un montage identique, ne présente pas la fuite (preuve: E24)
## GAPS
- [UNKNOWN] Aucun reclaimer déclaré pour la mémoire retenue par la VM Docker (recherche: register_reclaimer; reclaim_docker_vm dans app/,tools/) (7 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs register_reclaimer; reclaim_docker_vm)
- [UNKNOWN] Aucune mesure de la mémoire que la VM Docker garde côté hôte après l'arrêt des conteneurs (recherche: vmmem; VmmemWSL dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Aucun contrôle de la récupération de cache dans la VM Docker (recherche: autoMemoryReclaim; drop_caches dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)

## MINIMAL_EXPERIMENT
- Sur le backend VMM actuel, relever la mémoire engagée par le processus de la VM Docker côté hôte. Faire un premier relevé à vide.
- Lancer 5 builds d'image successifs, arrêter tous les conteneurs, puis faire un second relevé après 10 minutes.
- Seuil : si l'écart dépasse 1 Go, prototyper un reclaimer `docker_vm` enregistré via `register_reclaimer`. Il exécute `docker builder prune -f` puis un vidage de cache dans la VM, sans arrêter Docker.
- Le reclaimer renvoie les Go réellement rendus à l'hôte, mesurés avant et après, et non les Go annoncés par Docker.
- Si l'écart reste sous le seuil, le backend VMM ne reproduit pas la fuite constatée sous WSL2 : clore la piste.

## NR
- `reclaimers_declares()` contient `docker_vm` une fois le reclaimer enregistré. Le ré-enregistrer ne crée pas de doublon.
- Le reclaimer renvoie un float positif ou nul. Il n'arrête et ne relance jamais Docker Desktop.
- `_launch_docker_desktop` n'appelle toujours pas wsl au démarrage sous win32.
- Si Docker est absent ou injoignable, le reclaimer renvoie 0.0 et nomme l'échec dans le journal, sans exception.

## DECISION
valeur: EXPERIENCE
- La veille wj_37435241e3 décrit une fuite propre au backend WSL2. Nokido tourne en VMM : la fuite n'y est donc pas démontrée.
- Une mesure côté hôte tranche entre NOUVEAU (créer le reclaimer `docker_vm`) et A_ECARTER.
- Les trois lacunes de GAPS n'ont pas été vérifiées dans le code : l'outil de recherche Nokido (`chercher_code`) a été refusé faute de permission.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de l'autoMemoryReclaim et du ballooning dans le VMM WSL2 de Docker Desktop pour restituer la mémoire à l'hôte? (affirmations: 5)
- [PARTIELLE] Quelles sont les conditions système et de configuration requises pour déclencher la libération automatique de la mémoire par le processus vmmem? (affirmations: 5)
- [PARTIELLE] Quelles sont les limites actuelles de la gestion des limites de mémoire des conteneurs via les cgroups dans cette architecture? (affirmations: 1, 4)
- [NON_COUVERTE] Quel est l'impact chiffré de ces mécanismes sur les coûts de performance CPU et les latences d'E/S sous charge?
- [NON_COUVERTE] Comment cette approche de restitution mémoire se compare-t-elle à la gestion native des conteneurs sous Linux brut (sans WSL2) ?
- [NON_COUVERTE] Quels sont les cas d'usage industriels concrets où l'autoMemoryReclaim échoue ou provoque des OOM kills en environnement de développement en 2026 ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 3/5, hors sujet 0 ; lacunes 1/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:59:13.420037+00:00

> Couverture de la matiere : COMPLETE -- 6/50 fragments cites, 50/50 montres en entier au modele ; non cites : E2, E3, E4, E5, E6, E8, E9, E11, E12, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45
