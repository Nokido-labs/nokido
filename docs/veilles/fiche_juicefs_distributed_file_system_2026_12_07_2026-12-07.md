## PATTERNS
- Données et métadonnées séparées : les blocs de données vont dans un stockage objet, les métadonnées dans un moteur transactionnel interchangeable (Redis, MySQL, SQLite, TiKV).
- Chaque fichier est découpé en Chunk, puis Slice, puis Block, et c'est le moteur de métadonnées qui reconstitue le fichier.
- La cohérence est de type close-to-open, et les opérations de métadonnées sont rendues atomiques par les transactions du moteur.
- La compatibilité POSIX est prouvée par une suite de conformité externe (pjdfstest), pas simplement affirmée.
- La télémétrie anonyme est active par défaut et se coupe par une option de ligne de commande.

## NOKIDO_EXISTING
- [OBSERVED] Une base SQLite locale est ouverte en mode WAL avec un timeout de 10 s (source: app/forge_endocrine_system.py:144) (code: C1 @eff4ed995d2b)
- [UNKNOWN] Des primitives de lecture et d'écriture de fichier existent dans le module patch (source: app/patch.py:357) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=PARTIALLY_SUPPORTED)

## EVIDENCE
- [DECLARED] JuiceFS stocke les données dans un stockage objet et les métadonnées dans des moteurs de base de données comme Redis, MySQL ou TiKV (preuve: E1)
- [DECLARED] L'architecture comprend un client, un stockage de données et un moteur de métadonnées, SQLite étant l'un des moteurs pris en charge (preuve: E4)
- [DECLARED] Les fichiers sont découpés en Chunks de 64 MiB au plus, composés de Slices, elles-mêmes faites de Blocks de 4 MiB par défaut (preuve: E4)
- [DECLARED] JuiceFS a passé les 8813 tests de compatibilité de pjdfstest (preuve: E11)
- [DECLARED] Le renommage et les autres opérations de métadonnées sont atomiques, garantis par les transactions du moteur de métadonnées (preuve: E11)
- [DECLARED] Des données d'usage anonymes sont collectées par défaut et l'option no-usage-report désactive cette collecte (preuve: E23, E24)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
Aucune. Nokido est local-first et mono-machine : un système de fichiers distribué au-dessus d'un stockage objet ne répond à aucun besoin mesuré. Le seul parallèle, SQLite en WAL comme stockage de métadonnées, existe déjà (app/forge_endocrine_system.py:144).

## NR
Aucun test NR à créer, puisqu'aucun code n'est modifié.

## DECISION
valeur: A_ECARTER
NO_ACTIONABLE_DELTA : la veille wj_42faa5f4de décrit un système de fichiers POSIX distribué pensé pour le cloud (stockage objet, Kubernetes, Hadoop, S3). Rien dans ce périmètre n'est transposable à Nokido, local-first et mono-poste, sans en sortir.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 1/6 couvertes, 1 partielles, 4 non couvertes, 0 illisibles.

- [COUVERTE] Quel est le mécanisme d'architecture découplant les métadonnées (moteur SQL/Redis) et les données (stockage objet) dans JuiceFS ? (affirmations: 1, 2)
- [PARTIELLE] Quelles sont les conditions de cohérence des données et de verrouillage (file locking) sous forte concurrence POSIX ? (affirmations: 5)
- [NON_COUVERTE] Quelles sont les limites de performances en latence et en IOPS induites par la couche de stockage objet par rapport à un stockage NVMe local ?
- [NON_COUVERTE] Quel est le modèle de coûts global (stockage brut, requêtes API objet, transferts réseau, stockage des métadonnées) en production à grande échelle ?
- [NON_COUVERTE] Comment JuiceFS se compare-t-il à des alternatives directes comme Lustre, GlusterFS ou CephFS en termes de complexité opérationnelle et de débit ?
- [NON_COUVERTE] Quels sont les cas d'usage applicatifs optimaux (IA, Big Data, CI/CD) et les scénarios de défaillance critique à anticiper ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 1/6, hors sujet 4 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:05:40.992877+00:00

> Couverture de la matiere : COMPLETE -- 5/29 fragments cites, 29/29 montres en entier au modele ; non cites : E2, E3, E5, E6, E7, E8, E9, E10, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E25, E26, E27, E28, E29
