## PATTERNS
- Compliance-as-code en trois couches : la politique, les preuves et l'application des contrôles sont séparées.
- Chaque contrôle a un mode d'application gradué : journaliser (`monitor`), alerter (`warn`) ou interrompre le pipeline (`block`).
- Les résultats d'évaluation sont produits dans un format d'échange normalisé (OSCAL), validés contre un schéma et stockés localement.
- Chaque échec de contrôle donne lieu à un plan d'action correctif (POA&M).
- Le déploiement est classé en états discrets selon le niveau d'assurance (Deployable → Blocked). Ce n'est pas un simple tableau de bord de surveillance.
- Les métriques sont branchées dans un registre extensible de fonctions, évalué contrôle par contrôle.

## NOKIDO_EXISTING
- [OBSERVED] L'audit RFC affiche sa progression sans jamais casser l'audit si l'observabilité échoue (source: tools/audit_rfc_compliance.py:141) (code: C1 @eff4ed995d2b)
- [OBSERVED] Le chemin de la base RAG est demandé à forge_db_path, sans être codé en dur ; s'il est illisible, la vérification de la base est désactivée avec un avertissement (source: tools/audit_rfc_compliance.py:153) (code: C2 @eff4ed995d2b)
- [OBSERVED] Le verdict de portée a trois états : applicable True/False/None, et None quand l'exposition est illisible (source: app/forge_pair_local.py:67) (code: C3 @eff4ed995d2b)
- [OBSERVED] La politique par défaut est vide et se remplit d'appelants observés : on observe, puis on décide (source: app/forge_pair_local.py:55) (code: C4 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Une architecture Compliance-as-Code à trois couches (politique, preuves, application) produit des résultats OSCAL validés contre le schéma JSON NIST v1.2.1 (preuve: E70, E74, E80)
- [DECLARED] Le mode `enforcement_mode` règle la réaction à un échec : journalisation (`monitor`), alerte (`warn`) ou interruption du pipeline (`block`) (preuve: E85, E87)
- [DECLARED] Le moteur `vl.enforce()` évalue chaque contrôle via un registre extensible de fonctions de métriques et génère des résultats OSCAL avec risques et POA&M (preuve: E84, E86, E87)
- [DECLARED] Les documents de résultats d'évaluation OSCAL sont validés contre le schéma JSON NIST v1.2.1 et stockés localement (preuve: E86)
- [DECLARED] Seize propriétés OSCAL sont proposées, dont metric_key, operator, threshold, severity, lifecycle_phase et enforcement_mode (preuve: E78, E79)
- [DECLARED] Les classes de préparation au déploiement d'OADA sont Deployable, Restricted, Reassessment Required, Escalated Governance et Blocked Deployment (preuve: E42)
## GAPS
- [UNKNOWN] Aucun mode d'application gradué monitor/warn/block par contrôle d'audit (recherche: enforcement_mode; _enforce_control dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun export des résultats d'audit au format OSCAL Assessment Results (recherche: oscal; assessment_results dans app/,tools/) (non trouve dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs oscal; assessment_results ; recherche jugee probante)
- [UNKNOWN] Aucun plan d'action correctif généré à partir des contrôles échoués (recherche: poam; plan_of_action dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Périmètre : `tools/audit_rfc_compliance.py` uniquement, sans nouvelle dépendance.
- Ajouter à chaque contrôle un champ `enforcement_mode` qui vaut `monitor` par défaut. Le comportement actuel ne change pas.
- `warn` émet un avertissement via `logging.warning`. `block` est le seul mode qui rend un code de sortie non nul.
- Un mode inconnu ou illisible donne un verdict `ILLISIBLE`, jamais une réussite, sur le modèle des trois états de `portee`.
- Mesure : nombre de contrôles par mode et code de sortie sur un audit de référence, avant et après le changement.
- L'export OSCAL est reporté ; on l'évaluera seulement si l'expérience montre l'utilité du mode gradué.

## NR
- Si aucun mode n'est déclaré (`monitor` par défaut), le code de sortie et la sortie de l'audit sont identiques à ceux d'avant.
- Un contrôle `block` qui échoue donne un code de sortie non nul.
- Un contrôle `warn` qui échoue émet un avertissement et donne un code de sortie nul.
- Un mode inconnu donne `ILLISIBLE` et n'est pas compté comme réussi.
- Si `_emit_progres` échoue, l'audit continue (cas déjà existant, conservé).

## DECISION
valeur: EXPERIENCE
Source : veille wj_a324a02a4e. Seul l'apport compliance-as-code est retenu (mode gradué par contrôle, puis éventuellement l'export OSCAL). Les métriques d'équité OADA et les scores DAS/TSZ sont écartés : ils ne s'appliquent pas à un agent local souverain.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels mécanismes cryptographiques et matériels garantissent la conformité des frameworks de gouvernance IA sur les architectures edge souveraines en 2026 ?
- [PARTIELLE] Quelles sont les conditions réglementaires et techniques requises pour auditer un modèle déployé en local-first sans compromettre sa souveraineté ? (affirmations: 3, 4)
- [NON_COUVERTE] Quelles sont les limites actuelles des politiques de gouvernance automatisée face à la dérive des modèles (model drift) en milieu déconnecté ?
- [NON_COUVERTE] Quels sont les coûts de calcul, de stockage et de latence induits par l'application de ces frameworks de conformité sur le hardware edge ?
- [NON_COUVERTE] Comment les approches de gouvernance décentralisée se comparent-elles aux architectures de contrôle centralisé en termes de résilience et de sécurité ?
- [NON_COUVERTE] Quelles applications industrielles directes bénéficient de ces standards de conformité edge-native à échéance décembre 2026 ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 4/5, hors sujet 1 ; lacunes 1/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:10:19.499386+00:00

> Couverture de la matiere : PARTIAL -- 10/115 fragments cites, 26/115 montres en entier au modele ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40 ; tronques : E27 ; NON montres au modele : E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67
