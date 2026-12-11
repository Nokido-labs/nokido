## PATTERNS
- Sous Windows, on peut plafonner la mémoire « committed » d'un processus Python avec un Job object, piloté par PyWin32 ou ctypes.
- Avant Windows 8, un processus ne peut appartenir qu'à un seul Job : c'est une contrainte d'imbrication.
- On peut mesurer soi-même le pic RSS du processus (`resource.getrusage(...).ru_maxrss`) avant et après une allocation ou un `gc` forcé.
- Les autres fragments (arXiv : graphe/vecteurs, average-atom, réseaux sociaux) sont hors sujet. Veille wj_3574a30848.

## NOKIDO_EXISTING
- [OBSERVED] Lecture des grandeurs mémoire brutes d'un pid via psutil : `prive`, `wset`, `uss`, avec `None` si l'OS refuse (source: tools/forge_process_inventory.py:1020) (code: C1 @eff4ed995d2b)
- [UNKNOWN] Identification des runtimes vivants par cascade de preuves : superviseur, job, battement, parenté (source: tools/forge_process_inventory.py:580) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [OBSERVED] Lancement de sous-processus Python centralisé (source: app/forge_python_bin.py:30) (code: C3 @eff4ed995d2b)
- [OBSERVED] Variante Popen du lancement Python (source: app/forge_python_bin.py:58) (code: C4 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Sous Windows, un Job object permet de limiter la mémoire committed d'un processus, via PyWin32 ou ctypes (preuve: E2)
- [DECLARED] `resource.getrusage(resource.RUSAGE_SELF).ru_maxrss` mesure le pic de consommation mémoire RSS du processus Python (preuve: E54 -- PARTIALLY_SUPPORTED)
- [OBSERVED] Nokido observe déjà la mémoire privée, le working set et l'USS par pid (source: tools/forge_process_inventory.py:1020)
- [OBSERVED] Les lancements Python passent par un point d'entrée unique, où un plafond pourrait s'insérer (source: app/forge_python_bin.py:30)

## GAPS
- [UNKNOWN] Aucun plafond mémoire appliqué par l'OS aux sous-processus Python lancés par Nokido (Job object Windows) (recherche: SetInformationJobObject; AssignProcessToJobObject; JOBOBJECT_EXTENDED_LIMIT_INFORMATION dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Pas de mesure du pic mémoire par processus : l'inventaire lit des valeurs instantanées (recherche: peak_wset; ru_maxrss; PeakWorkingSetSize dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)

## MINIMAL_EXPERIMENT
- Créer un Job object par ctypes avec `JOB_OBJECT_LIMIT_PROCESS_MEMORY` (par exemple 256 Mo), y assigner un enfant lancé par `popen_python`, et faire allouer cet enfant au-delà de la limite.
- Résultat attendu : l'allocation échoue (`MemoryError`) dans l'enfant, et ni le hub ni les autres runtimes ne sont touchés.
- Mesure : `_lire_processus` avant et après, et `peak_wset` de psutil comparé à la limite.
- Cas témoin : même enfant sans Job, pour confirmer que la limite est bien la cause de l'échec.
- Durée bornée, hors boucle du hub, sans aucune modification de `forge_python_bin` tant que l'expérience n'est pas concluante.

## NR
- L'enfant d'un Job plafonné reçoit `MemoryError` au-delà de la limite, sans tuer le parent.
- Si la création du Job échoue (OS refuse, processus déjà dans un Job avant Windows 8), l'échec est signalé par un retour explicite et non avalé.
- `_lire_processus` continue de rendre `None`, jamais 0, pour un champ refusé quand le processus est dans un Job.
- `identifier_processus` identifie toujours un enfant placé dans un Job, par battement ou par parenté.

## DECISION
valeur: EXPERIENCE
- Source : veille wj_3574a30848, brouillon sha d92165c331bd.
- Seul E2 est actionnable : il ouvre la piste du plafond mémoire par Job object sur le chemin `popen_python`.
- E54 est un apport faible : psutil couvre déjà la mesure RSS sous Windows, mais pas le pic.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 0 partielles, 7 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes exacts par lesquels gc.freeze() et gc.unfreeze() réduisent l'empreinte mémoire RSS des objets de longue durée en évitant les scans de générations par le garbage collector ?
- [NON_COUVERTE] Dans quelles conditions d'architecture (charge, type d'objets, version de Python) l'utilisation conjointe de mimalloc et malloc_trim est-elle efficace pour limiter la fragmentation mémoire sous Linux ?
- [NON_COUVERTE] Quelles sont les limitations techniques et les risques de surcoût CPU induits par des appels fréquents à ctypes.CDLL.malloc_trim() dans une application Python hautement concurrente ?
- [NON_COUVERTE] Comment la gestion de la mémoire heap sous Windows diffère-t-elle de Linux concernant l'impact de malloc_trim et des allocateurs alternatifs comme mimalloc ?
- [NON_COUVERTE] Quel est le coût en cycles CPU et en latence induit par le remplacement de l'allocateur par défaut de la glibc par mimalloc dans un processus Python intensif ?
- [NON_COUVERTE] Comment comparer l'efficacité de la libération de mémoire vers l'OS entre un processus utilisant gc.freeze() + mimalloc et un processus standard avec le garbage collector par défaut ?
- [NON_COUVERTE] Quelle est la méthodologie pour appliquer ces stratégies d'optimisation mémoire dans un environnement de production contraint (conteneurisé, limites cgroups strictes) sans provoquer de fuites latentes ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 1/1 ; code 3/6, hors sujet 2 ; lacunes 0/2 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:04:23.875670+00:00

> Couverture de la matiere : PARTIAL -- 2/52 fragments cites, 29/52 montres en entier au modele ; non cites : E1, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41 ; tronques : E30 ; NON montres au modele : E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E52, E53, E54
