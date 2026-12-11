## PATTERNS
- Croissance de graphes orientés depuis une graine d'un seul nœud par automate cellulaire développemental, guidée par une fitness (veille wj_701f105b7a).
- Entraînement des DGCA pour faire croître des réservoirs, avec des métriques liées à une tâche (NARMA) ou indépendantes de toute tâche.
- Nombreuses classifications concurrentes des automates cellulaires élémentaires : Wolfram, mémoire ECAM, topologique, spectrale, compression, créativité.
- Règles isotropes universelles comparées par la période de leur glider-gun.
- Décidabilité de la théorie du premier ordre de l'espace des phases d'un automate cellulaire 1D, vu comme structure omega-automatique.

## NOKIDO_EXISTING
- [OBSERVED] Nokido dispose d'un objet central d'étude de graphe qui encapsule un networkx Graph/DiGraph avec des méthodes d'analyse et de GNN (source: app/forge_graph_studio.py:236) (code: C1 @eff4ed995d2b)
- [OBSERVED] Les statistiques de graphe couvrent nœuds, arêtes, densité, composantes, clustering, diamètre et communautés (source: app/forge_graph_studio.py:222) (code: C2 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Les DGCA sont un modèle de morphogenèse qui fait croître des graphes orientés à partir d'une graine d'un seul nœud (preuve: E1)
- [DECLARED] Les DGCA peuvent être entraînés à faire croître des réservoirs avec des métriques NARMA ou indépendantes de la tâche (preuve: E1 -- PARTIALLY_SUPPORTED)
- [DECLARED] Les DGCA surpassent statistiquement les réservoirs typiques sur les mêmes tâches de référence (preuve: E1)
- [DECLARED] Les DGCA étendent les Neural Cellular Automata en permettant la croissance de graphes orientés selon une fitness (preuve: E95)
- [DECLARED] Les classifications des automates cellulaires sont indécidables, comme l'ont prouvé Culik II et Yu en 1988 (preuve: E3, E4)
- [DECLARED] La théorie du premier ordre de l'espace des phases d'un automate cellulaire unidimensionnel est décidable (preuve: E50)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune : NO_ACTIONABLE_DELTA. La veille wj_701f105b7a ne fournit ni code, ni API, ni métrique reproductible qui s'appliquerait à l'orchestration, au RAG ou à la CI de Nokido.

## NR
- Aucun test de non-régression à ajouter : la décision ne touche aucun fichier de Nokido.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_701f105b7a porte sur la théorie des automates cellulaires (classifications, décidabilité) et sur la croissance de réservoirs par DGCA. Aucun besoin actuel de Nokido ne correspond, et l'outil d'analyse de graphe existant ne réclame aucune croissance morphogénétique.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes mathématiques de mise à jour locale des règles régissant la croissance de graphes orientés dans les DGCA ?
- [NON_COUVERTE] Quelles sont les conditions topologiques et dynamiques nécessaires pour maintenir la cohérence structurelle du graphe sans autoréférence globale ?
- [PARTIELLE] Quelles sont les limites théoriques de l'expressivité et de l'auto-réplication des automates cellulaires sur graphes dynamiques ? (affirmations: 5, 6)
- [NON_COUVERTE] Quel est le coût computationnel et mémoriel de l'exécution décentralisée des règles locales par rapport à une simulation centralisée ?
- [PARTIELLE] En quoi les DGCA se distinguent-ils des automates cellulaires traditionnels et des réseaux de neurones sur graphes (GNN) en termes de dynamicité et de souveraineté des nœuds ? (affirmations: 1, 4)
- [PARTIELLE] Quelles sont les applications pratiques démontrées ou simulées des DGCA en intelligence artificielle incarnée et en morphogenèse artificielle ? (affirmations: 1, 2, 3)

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 2/3, hors sujet 1 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:50:08.316641+00:00

> Couverture de la matiere : PARTIAL -- 5/95 fragments cites, 46/95 montres en entier au modele ; non cites : E2, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43 ; tronques : E47 ; NON montres au modele : E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86, E87
