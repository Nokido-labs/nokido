## PATTERNS
- Le modèle Roofline borne la performance atteignable d'un noyau par le débit de calcul crête ou par la bande passante mémoire, selon son intensité arithmétique (veille wj_1ec56276aa).
- Une mesure en deux passes (exécution de référence non instrumentée, puis exécution instrumentée sur des régions ciblées) fournit les points à placer face aux plafonds matériels.
- Une instrumentation au niveau de l'IR compilateur (passe LLVM, clonage de fonction, sélection à l'exécution) permet de collecter des métriques par nid de boucles.
- Les compteurs PMU (cycles, instructions retirées, FLOPS, trafic mémoire via les PMU de contrôleur mémoire) alimentent le modèle, mais leur support varie fortement selon le matériel.
- Les outils de profilage divergent entre eux (miniperf contre Intel Advisor, ROCProfiler contre outils NVIDIA), ce qui rend les comparaisons inter-architectures fragiles.
- L'ordonnancement sous contraintes de ressources (RCPSP) traité par réseaux neuronaux sans données reste un thème connexe de la veille, sans protocole exploitable ici.

## NOKIDO_EXISTING
- [OBSERVED] Nokido interroge `GET /api/ps` d'Ollama et renvoie les modèles chargés avec taille mémoire, processeur, contexte et échéance, triés par échéance (source: app/forge_resource_manager.py:3856) (code: C1 @f532eab637ee)
- [OBSERVED] Nokido enrichit chaque modèle chargé avec l'appelant, la raison et l'échéance déclarées, et compte les chargements sans intention (source: app/forge_resource_manager.py:2527) (code: C2 @f532eab637ee)
- [OBSERVED] La sélection `--impacte` de la CI locale utilise testmon comme moteur quand il est présent, sinon une heuristique par fichiers (source: tools/ci_local.py:4539) (code: C3 @f532eab637ee)
- [OBSERVED] Les boucles autonomes sont décrites par un `Pattern` doté d'un intervalle, d'un drapeau `requires_local_llm` et d'une fenêtre horaire préférée (source: app/forge_autonomous_loops.py:119) (code: C4 @f532eab637ee)

## EVIDENCE
- [DECLARED] Le modèle Roofline met en relation la performance atteinte et l'intensité arithmétique (preuve: E54)
- [DECLARED] La construction du Roofline passe par une exécution sans instrumentation pour la référence, puis une exécution instrumentée des régions ciblées (preuve: E49)
- [DECLARED] Une passe LLVM personnalisée identifie les nids de boucles, clone la fonction extraite et sélectionne à l'exécution la version instrumentée qui collecte les métriques (preuve: E46, E47)
- [UNKNOWN] Miniperf a mesuré 34,06 GFLOP/s sur le noyau là où Intel Advisor a mesuré 47,72 GFLOP/s (preuve: E55 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Les différences entre outils de profilage rendent difficile la comparaison des performances entre GPU AMD et NVIDIA (preuve: E61)
- [DECLARED] Le trafic mémoire est difficile à déterminer à cause du préchargeur, et les PMU du contrôleur mémoire servent à le compter (preuve: E98, E99)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune expérience retenue : la veille porte sur le profilage matériel de noyaux HPC, CPU, RISC-V et GPU, sans protocole transposable aux organes observés.

## NR
- Aucun test de non-régression requis : aucune modification du code Nokido n'est proposée.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_1ec56276aa décrit une instrumentation par compilateur et par compteurs PMU de noyaux de calcul. Les organes Nokido cités gèrent la résidence des modèles Ollama, la sélection des tests et la planification des boucles, et aucun fragment ne fournit de méthode directement applicable à ces organes.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Comment le modèle Roofline s'applique-t-il mathématiquement au RCPSP (Resource-Constrained Project Scheduling) sous charges hétérogènes en 2026 ?
- [NON_COUVERTE] Quelles sont les conditions exactes de saturation des goulots d'étranglement mémoire versus calcul dans ce couplage ?
- [NON_COUVERTE] Quelles sont les limites théoriques de l'ordonnancement lorsque la variance des ressources hétérogènes dépasse 50 % ?
- [NON_COUVERTE] Quel est le coût calculatoire de la mise à l'échelle des algorithmes d'équilibrage de charge pour ce type de contraintes ?
- [NON_COUVERTE] En quoi cette approche surpasse-t-elle les heuristiques d'ordonnancement traditionnelles en termes de borne de performance ?
- [NON_COUVERTE] Quel est le cas d'usage industriel concret le plus contraignant validant ce modèle à cette échéance ?

> Manifeste : modele claude-opus-5-5 ; code @f532eab637ee ; preuves 5/5 ; code 4/4, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T17:15:15.556973+00:00

> Couverture de la matiere : PARTIAL -- 8/124 fragments cites, 42/124 montres en entier au modele ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40 ; tronques : E43 ; NON montres au modele : E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84
