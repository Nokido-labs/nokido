## PATTERNS
- Les métriques de taille, de couplage et de maintenabilité (LC, FanOut, MI, effort de Halstead) repèrent assez bien les méthodes boguées, mais elles n'estiment pas la sévérité des bugs.
- Les analyseurs statiques à règles fixes (SpotBugs, Infer) ont une précision et un rappel très faibles. Ils manquent les bugs graves qui ne correspondent à aucun motif prédéfini.
- La sévérité dépend de la nature du bug : un défaut de sécurité dans une méthode simple est souvent grave, alors qu'un défaut de bord dans une méthode complexe l'est rarement. Les défauts d'intégration exigent d'analyser aussi les modules appelés, pas seulement la méthode qui appelle.
- Des métriques tirées de l'historique git mesurent le couplage et la dette mieux que la complexité statique : facteur d'amplification des changements (CAF), concentration des auteurs, churn sémantique, regroupement des défauts entre modules voisins.
- La source recommande de combiner analyse statique et métriques de code, parce que les deux couvrent des aspects différents de la sévérité (veille wj_b292bcf36f).

## NOKIDO_EXISTING
- [OBSERVED] Le hub transmet la chronologie du boot au système d'analyse automatique : les phases lentes y sont marquées en erreur, puis ancrées comme leçons dans logs/lessons_learned.md, que la boucle d'auto-évolution analyse pour proposer des correctifs. Ce mécanisme ne mesure pas le code (source: tools/nokido_hub.py:7612) (code: C1 @eff4ed995d2b)
- [UNKNOWN] Le hub horodate chaque phase de boot dans _BOOT_MARKS et dans un journal ajouté au fil de l'eau (source: tools/nokido_hub.py:39) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] LC, MI, FanOut et l'effort de Halstead aident à prédire le code bogué, mais n'estiment pas la sévérité des bugs (preuve: E1, E2, E25)
- [UNKNOWN] SpotBugs et Infer obtiennent un F1 de 3,1 % à 7,1 % pour prédire les bugs et un F1 inférieur à 2 % pour prédire leur sévérité (preuve: E1, E2 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Les défauts de sécurité surviennent surtout dans des méthodes simples mais ont une sévérité élevée dans la plupart des cas (preuve: E89, E96, E97, E99)
- [DECLARED] Le Change Amplification Factor mesure le nombre moyen de fichiers modifiés par fonctionnalité ou correctif et sert d'indicateur du couplage architectural (preuve: E119)
- [DECLARED] La concentration des auteurs mesure la part du code d'un module écrite par son développeur le plus connaisseur, ce qui révèle le facteur bus (preuve: E122)
- [DECLARED] La complexité cyclomatique et le nombre de lignes de code corrèlent faiblement avec les coûts réels de maintenance (preuve: E116 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] Aucun calcul du facteur d'amplification des changements sur l'historique git de Nokido (recherche: change_amplification_factor; compute_caf; git_log_name_only dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune mesure de la concentration des auteurs ni du facteur bus par module (recherche: author_concentration; bus_factor dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune métrique de code par fonction (MI, effort de Halstead, FanOut) transmise à la boucle d'auto-évolution (recherche: maintainability_index; halstead_effort; radon dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun calcul du regroupement des défauts entre modules voisins à partir des leçons ancrées (recherche: defect_clustering; co_change_matrix dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Créer un script autonome en lecture seule dans tools/ (nom proposé : `forge_churn_metrics.py`). Il lit `git log --name-only` sur les 500 derniers commits et calcule le CAF par commit, ainsi que la concentration des auteurs et le churn par module de app/ et tools/.
- Croiser le résultat avec logs/lessons_learned.md : nombre de leçons ancrées par module, comparé au CAF et au churn de ce module.
- Ajouter un calcul de MI et d'effort de Halstead par fonction, via `radon` si le paquet est disponible localement, sinon le sauter et le signaler.
- Critère de réussite : rang de Spearman ≥ 0,3 entre CAF ou churn et le nombre de leçons par module. En dessous, abandonner l'expérience.
- Sortie : un rapport JSON dans docs/veilles/. Ni le thymus ni la boucle d'évolution ne sont modifiés.

## NR
- Le script ne fait aucune écriture dans le dépôt git (lecture seule de `git log`) et n'appelle aucun réseau.
- Sur un dépôt git fixture de trois commits, le CAF attendu est vérifié à l'unité près.
- Si `radon` est absent, le script ne plante pas : le champ vaut null et une raison explicite est fournie.
- Aucun import n'est ajouté au chemin de boot de `tools/nokido_hub.py`, donc le temps de boot reste inchangé.

## DECISION
valeur: EXPERIENCE
- Les métriques d'historique git (CAF, concentration des auteurs) sont peu coûteuses, locales et absentes du contexte observé. Elles peuvent alimenter la boucle d'auto-évolution comme indicateur de fragilité, avec un seuil de validation chiffré (veille wj_b292bcf36f).
- On écarte la piste de l'analyse statique à règles fixes (type SpotBugs) pour estimer la sévérité, car son F1 est trop faible.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les algorithmes standard en 2024 pour corréler les métriques d'analyse statique (complexité cyclomatique, maintenabilité) avec le taux de rotation du code (code churn) ?
- [NON_COUVERTE] Quelles sont les conditions d'infrastructure et de granularité des commits (lignes modifiées vs fichiers touchés) requises pour exploiter le code churn sans faux positifs dus aux refactorisations massives ?
- [NON_COUVERTE] Quelles sont les limites actuelles des modèles de prédiction des défauts basés sur le code churn dans les pipelines CI/CD à haute fréquence ?
- [NON_COUVERTE] Quel est le coût en temps de calcul et en stockage pour l'indexation continue de l'historique Git par rapport au gain de détection précoce des zones à risque ?
- [NON_COUVERTE] Comment les métriques de churn couplées à l'analyse statique se comparent-elles aux approches prédictives basées uniquement sur l'analyse de réseau social de code (code ownership) ?
- [NON_COUVERTE] Quelle est la méthodologie pour appliquer ces indicateurs combinés à l'évaluation automatisée de la dette technique dans un système d'IA souverain local-first ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 4/4 ; code 1/5, hors sujet 3 ; lacunes 0/4 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:52:47.278225+00:00

> Couverture de la matiere : PARTIAL -- 10/124 fragments cites, 42/124 montres en entier au modele ; non cites : E3, E9, E10, E11, E12, E13, E14, E16, E22, E24, E26, E28, E29, E31, E32, E33, E35, E36, E37, E38, E43, E44, E45, E47, E48, E49, E50, E52, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66 ; tronques : E66 ; NON montres au modele : E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86, E87, E88, E89, E90, E91, E92, E93, E94, E95, E96, E97, E98, E99, E100, E101, E102, E103, E104, E105, E106
