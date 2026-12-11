## PATTERNS
- Une fuite du pool noyau non paginé (tags `NtFC`, `File`, `IoFE`, `WCsc`/`WCfc`) vient de minifiltres (`bindflt.sys`, `wcifs.sys`, `fltmgr`) quand des ouvertures de fichiers traversent des jonctions ou des points de reparsage. Les postes de développement Windows 11 récents sont touchés (veille wj_0bf65d4002).
- La fuite reste invisible dans la mémoire des processus : fermer l'application ne rend rien, seul un vrai redémarrage libère le pool. Fast Startup conserve la fuite.
- Des charges outillées longues aggravent la fuite : rafales de `git.exe`/`powershell.exe` éphémères, parcours récursifs, cache de shaders GPU.
- On la détecte sans outil noyau en échantillonnant `PoolNonpagedBytes` et en suivant le taux de croissance en Mo/min.
- Mitigations côté utilisateur : remplacer les jonctions par de vrais dossiers, utiliser un binaire Win32 natif plutôt que MSIX, exclure les dossiers de Defender, passer le flag `disable-gpu-shader-disk-cache`.
- `fltmc.exe` renvoie le code de sortie 0 même en cas d'échec : seule la lecture de sa sortie texte permet de savoir s'il a réussi.

## NOKIDO_EXISTING
- [OBSERVED] `_sys_metrics` collecte via psutil le CPU, la RAM, le disque, le réseau et les ports, sans aucune métrique de pool noyau (source: app/forge_inspector.py:135) (code: C1 @eff4ed995d2b)
- [OBSERVED] `_log` envoie les évènements de l'inspecteur à `net_log` et prévient qu'un évènement non journalisé laisse un trou qui se lit comme une période sans anomalie (source: app/forge_inspector.py:55) (code: C2 @eff4ed995d2b)

## EVIDENCE
- [UNKNOWN] Après de longues sessions Codex, le pool non paginé atteint environ 7,6 Go et seul un redémarrage le récupère (preuve: E4 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Fermer Codex libère la mémoire ordinaire du processus mais laisse intact le pool noyau accumulé (preuve: E8)
- [DECLARED] La découverte d'espace de travail de Codex peut lancer des milliers de processus `git.exe` et `powershell.exe` éphémères via des sondes `rev-parse` répétées (preuve: E18, E26 -- PARTIALLY_SUPPORTED)
- [DECLARED] Les applications de bureau MSIX font fuir le pool non paginé `NtFC` à 150-212 Mo/min quand les chemins AppData passent par des jonctions (preuve: E130, E139 -- PARTIALLY_SUPPORTED)
- [DECLARED] La commande `(Get-CimInstance Win32_PerfRawData_PerfOS_Memory).PoolNonpagedBytes / 1GB` permet de suivre la consommation du pool non paginé (preuve: E141)
- [DECLARED] Fast Startup restaure la session noyau hibernée sans libérer le pool retenu, et seul un vrai redémarrage le vide (preuve: E99)
## GAPS
- [UNKNOWN] Aucune mesure du pool noyau non paginé dans les métriques système de l'inspecteur (recherche: PoolNonpagedBytes; Win32_PerfRawData_PerfOS_Memory; GetPerformanceInfo dans app/,tools/) -- lacune non jugee (DESACCORD : jury en desaccord : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Aucune alerte sur le taux de croissance du pool, ni recommandation de vrai redémarrage (recherche: pool_nonpaged; HiberbootEnabled dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun garde-fou contre les rafales de sous-processus git qui sondent la racine du dépôt (recherche: show-toplevel; rev-parse dans app/,tools/) -- recherche tronquee (193 occurrences > 40 dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs show-toplevel; rev-parse)

## MINIMAL_EXPERIMENT
- Ajouter à `_sys_metrics` la clé `pool_nonpaged_mb`, lue par `ctypes` avec `GetPerformanceInfo` (`KernelNonpaged` × `PageSize`). Pas de PowerShell ni de sous-processus à chaque cycle, en fail-open, et seulement sur win32.
- Garder la dernière valeur en mémoire pour calculer un delta en Mo/min. Au-delà de 150 Mo/min sur 3 cycles consécutifs, émettre `_log(..., status="WARN")`, seuil tiré de E130.
- Mesurer sur 24 h, sur l'hôte réel (build 26300), la série `pool_nonpaged_mb` en parallèle de l'activité de l'agent et de la CI locale.
- Critère de succès : la courbe est stable, ou bien une fuite est détectée et rattachée à une activité de Nokido, avec un surcoût par cycle inférieur à 1 ms.

## NR
- `_sys_metrics` garde toutes ses clés actuelles (`cpu_pct`, `ram_pct`, `disk_pct`, `net_*`, ports) quand psutil est absent et quand on n'est pas sur Windows.
- Si l'appel `GetPerformanceInfo` échoue, l'erreur est absorbée : la clé est absente, rien n'est levé, et le reste du dictionnaire est inchangé.
- Aucun sous-processus n'est créé pendant la collecte : on vérifie par monkeypatch que `subprocess.Popen` n'est pas appelé.
- L'alerte WARN ne se déclenche pas sur un seul pic, il faut 3 cycles consécutifs. Test sur une série synthétique.
- Le filtre de `_log` qui rend muets les INFO `inspector.cycle` reste en place.

## DECISION
valeur: EXPERIENCE
Veille wj_0bf65d4002 : le build de l'hôte, 26300, fait partie de ceux touchés. L'inspecteur ne voit pas le pool noyau, alors qu'une fuite de ce type ne se voit dans aucune mémoire de processus. La seule action justifiée est l'expérience de mesure ci-dessus. Il ne faut ni mitigation système ni action `fltmc` sans données observées.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes exacts d'allocation et de persistance des handle leaks nonpaged pool attribués à FltMgr ou SearchIndexer sous Windows?
- [NON_COUVERTE] Quelles sont les conditions déclenchantes menant à la saturation du pool nonpaginé par Firefox lors de la gestion du paramètre processCount?
- [NON_COUVERTE] Quelles sont les limites des outils natifs (poolmon, RAMMap) pour identifier l'origine exacte des fuites de mémoire nonpaginée liées aux minifiltres?
- [NON_COUVERTE] Quel est le coût en ressources et en performances des méthodes de diagnostic en temps réel sur le noyau Windows pour ce type de fuite?
- [NON_COUVERTE] Comment comparer l'efficacité du suivi des handles via Resource Monitor par rapport à l'analyse de crash-dumps avec WinDbg sur ce scénario?
- [PARTIELLE] Quelle méthodologie appliquer pour automatiser la détection et l'atténuation de ces fuites en environnement de production local-first? (affirmations: 4)

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 3/3 ; code 2/4, hors sujet 2 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:00:21.724447+00:00

> Couverture de la matiere : PARTIAL -- 8/157 fragments cites, 54/157 montres en entier au modele ; non cites : E1, E2, E3, E5, E6, E7, E9, E10, E11, E12, E13, E14, E15, E16, E17, E19, E20, E21, E22, E23, E24, E25, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44 ; tronques : E55 ; NON montres au modele : E56, E57, E58, E59, E60, E61, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86, E87, E88, E89, E90, E91, E92, E93, E94, E95, E96
