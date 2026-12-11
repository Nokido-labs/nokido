## PATTERNS
- Windows fournit un signal mémoire système : on crée une notification avec `CreateMemoryResourceNotification`, puis on l'interroge avec `QueryMemoryResourceNotification` ou on l'attend avec une fonction d'attente.
- Quand la mémoire baisse, de gros consommateurs (SQLOS, CLR) vident leurs caches ou forcent un GC pour réduire leur working set.
- Une boucle de surveillance interroge l'état toutes les quelques secondes et lance une récupération de mémoire quand l'état vaut au moins 1.
- Le seuil de déclenchement est mal documenté : environ 97 à 99 % de la mémoire physique, selon la RAM installée.
- La « pression mémoire » désigne l'épuisement proche de la mémoire physique ou de l'espace d'adressage, pas un plantage immédiat.

## NOKIDO_EXISTING
- [OBSERVED] Lecture de `SYSTEM_PROCESS_INFORMATION` par processus avec pid, ppid, handles, working set (`ws_gb`) et mémoire privée (`prive_gb`) (source: app/forge_resource_manager.py:713) (code: C1 @eff4ed995d2b)
- [OBSERVED] Inventaire des processus du système exposé par `processus_systeme` (source: app/forge_resource_manager.py:774) (code: C2 @eff4ed995d2b)
- [OBSERVED] Arrêt d'un arbre de processus, enfants puis parent, via psutil, sans lever d'exception (source: tools/ci_local.py:5694) (code: C3 @eff4ed995d2b)
- [OBSERVED] États distincts ABSENT, ILLISIBLE et LU, avec fraîcheur FRESH ou STALE, pour qu'un capteur illisible ne soit pas pris pour une absence (source: tools/ci_local.py:6012) (code: C5 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Le Resource Monitor de SQLOS surveille `QueryMemoryResourceNotification` et, sur notification de mémoire basse, vide ses caches pour réduire le working set et rendre de la mémoire à Windows (preuve: E1)
- [DECLARED] N'importe quel thread du processus peut passer le handle de notification à `QueryMemoryResourceNotification` ou à une fonction d'attente ; l'objet est signalé quand la condition mémoire existe, et l'événement vaut pour tout le système (preuve: E2)
- [DECLARED] Le CLR écoute la notification de mémoire basse et déclenche un GC plus agressif ; selon un commentaire de `PhysicalMemoryMonitor`, le signal part vers 97 à 99 % de mémoire physique occupée (preuve: E10)
- [DECLARED] La pression mémoire désigne l'épuisement proche de la mémoire physique ou de l'espace d'adressage (preuve: E9)
- [DECLARED] Un exemple C# crée une `LowMemoryResourceNotification`, l'interroge toutes les 10 s et lance une récupération quand l'état vaut au moins 1 (preuve: E15)
## GAPS
- [UNKNOWN] Pas de lecture du signal Windows de mémoire basse : Nokido mesure la mémoire par processus mais pas l'état système (recherche: CreateMemoryResourceNotification; QueryMemoryResourceNotification dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (PARTIALLY_SUPPORTED : jury unanime : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Pas de réaction à la mémoire basse, comme réduire ses caches ou refuser d'admettre une tâche lourde (recherche: LowMemoryResourceNotification; WaitForSingleObject dans app/,tools/) (7 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs LowMemoryResourceNotification; WaitForSingleObject)

## MINIMAL_EXPERIMENT
- Écrire une sonde ctypes en lecture seule : `kernel32.CreateMemoryResourceNotification(0)` appelé une seule fois, puis `QueryMemoryResourceNotification` à chaque lecture.
- Elle rend trois états, `BASSE`, `OK` ou `ILLISIBLE`, sur le modèle ABSENT/ILLISIBLE/LU de `_charger_vitalite`.
- Comparer le signal à la somme des `ws_gb` et `prive_gb` lus par `_parser_processus`, sur une seule machine et pendant une charge contrôlée.
- La sonde ne déclenche aucune action, en particulier aucun `_tuer_arbre_processus`. Le seul livrable est la mesure de la corrélation.
- Origine : veille wj_4de2944cce.

## NR
- Si l'appel ctypes échoue, si le handle est nul ou si la plateforme n'est pas Windows, la sonde rend `ILLISIBLE`, jamais `OK`.
- Le handle de notification est créé une seule fois et réutilisé, sans fuite entre les lectures.
- Le résultat de la sonde ne déclenche aucun arrêt de processus.
- `_parser_processus` rend toujours `None` sur un tampon de moins de 208 octets.

## DECISION
valeur: EXPERIENCE
- Nokido mesure la mémoire par processus mais ne lit pas le signal système de mémoire basse. On commence par la sonde passive de MINIMAL_EXPERIMENT avant de brancher une réaction.
- Source : wj_4de2944cce.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de l'API QueryMemoryResourceNotification sous Windows pour détecter la pression mémoire (commit charge, pagefile) en 2026 ? (affirmations: 2, 4)
- [PARTIELLE] Quelles sont les conditions système exactes et les seuils de déclenchement (low memory/high memory) configurés par le gestionnaire de mémoire Windows ? (affirmations: 2, 3)
- [NON_COUVERTE] Quelles sont les limites opérationnelles de cette API face à la fragmentation de la mémoire virtuelle et aux charges de travail conteneurisées ?
- [NON_COUVERTE] Quel est le coût en termes de cycles CPU et d'appels système (overhead) d'une surveillance continue via cette API par rapport aux alternatives (ex: Memory Resource Notification, EmptyWorkingSet) ?
- [NON_COUVERTE] Comment cette API se compare-t-elle aux mécanismes de notification de pression mémoire des autres noyaux (Linux cgroups v2 memory.events) ?
- [NON_COUVERTE] Quelle est la stratégie exacte d'éviction des processus et de purge du working set mise en œuvre par le système d'exploitation lors d'une alerte critique ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 4/5, hors sujet 1 ; lacunes 1/2 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:14:07.902579+00:00

> Couverture de la matiere : COMPLETE -- 5/19 fragments cites, 19/19 montres en entier au modele ; non cites : E3, E4, E5, E6, E7, E8, E11, E12, E13, E14, E16, E17, E18, E19
