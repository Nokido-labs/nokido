## PATTERNS
- Le contexte d'un agent est un playbook structuré, découpé en items avec métadonnées. Il évolue par petites mises à jour (deltas) et non par réécriture complète.
- Trois rôles séparés font évoluer ce contexte : un générateur, un réflecteur qui critique et un curateur qui intègre.
- Une phase « grow-and-refine » ajoute des items, puis retire les doublons par comparaison d'embeddings sémantiques, avec un seuil de taille pour déclencher l'élagage.
- Le playbook est versionné dans git. Une branche de référence et une branche candidate sont mises en concurrence, avec une porte de révision qui limite le nombre de réparations.
- L'apprentissage se fait sans étiquettes : les signaux viennent des retours d'exécution, et un évaluateur reste séparé du réviseur.
- Un playbook appris par un modèle « professeur » peut être transmis à un modèle « étudiant » plus petit et moins cher (référence wj_00ac6c92d0).

## NOKIDO_EXISTING
- [OBSERVED] Le terme ACE désigne ici une entrée de contrôle d'accès Windows (ACL) : le commentaire de `_git` explique que l'ACE de `LaForgeTrusted` n'est pas héritée à la racine du superrepo. Il s'agit d'un homonyme, sans lien avec Agentic Context Engineering (source: app/forge_delivery_integrity.py:119) (code: C1 @eff4ed995d2b)
- [OBSERVED] `poser_ace_cle_tpm` ajoute une seule ACE à la DACL (liste des droits d'accès) d'une clé TPM, en dry-run par défaut. Elle n'a aucun rapport avec l'ingénierie de contexte d'un agent (source: app/forge_persona_tpm.py:307) (code: C2 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] ACE représente le contexte comme un playbook découpé en items avec métadonnées et contenu, et non comme un prompt monolithique (preuve: E151)
- [UNKNOWN] Sur AppWorld avec DeepSeek-V3.1, ACE atteint 70,3 % de précision moyenne avec les mises à jour incrémentales, contre 56,9 % sans (preuve: E134 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Réécrire tout le contexte d'un coup peut provoquer un effondrement du contexte : le savoir accumulé est effacé au profit de résumés courts et la précision chute (preuve: E147)
- [DECLARED] Le mécanisme grow-and-refine compare et déduplique les items par embeddings sémantiques et élague la redondance (preuve: E137, E152)
- [DECLARED] EvoHunt stocke ses playbooks dans un dépôt git de fichiers texte versionnés plutôt que dans une seule chaîne de prompt (preuve: E51)
- [UNKNOWN] Pendant la phase d'adaptation sur AppWorld, ACE consomme 80,8 % de tokens d'entrée et 83,6 % de tokens de sortie de moins que GEPA (preuve: E124 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] Aucune mise à jour incrémentale par deltas du contexte persona ou prompt n'a été repérée (recherche: delta_update; grow_and_refine dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun pipeline réflecteur/curateur de playbook n'a été repéré (recherche: reflector; playbook_curator dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun duel versionné entre playbook de référence et playbook candidat n'a été repéré (recherche: branch_tournament; pbest_pcand dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Choisir un seul organe consommateur de prompt et lui donner un playbook découpé en items (JSONL avec id, compteurs utile/nuisible et contenu), hors suivi git.
- Variante A : réécriture complète par LLM à chaque cycle. Variante B : deltas ajoutés, puis déduplication par embeddings locaux.
- Mesurer sur N tâches rejouées : taux de succès, taille du contexte en tokens et nombre d'items perdus d'un cycle à l'autre (indicateur d'effondrement).
- Budget : inférence locale uniquement, 2 epochs, élagage déclenché au-delà d'un seuil de tokens fixe.

## NR
- Test de non-régression : une mise à jour par delta ne retire jamais un item existant sans passer explicitement par l'élagage. L'ensemble des ids après la mise à jour contient l'ensemble avant, sauf les ids élagués et journalisés.
- Test de non-régression : la recherche de cette lacune ne doit plus remonter les ACE Windows (`forge_delivery_integrity`, `forge_persona_tpm`) comme correspondances.

## DECISION
valeur: EXPERIENCE
- Les seuls résultats « ACE » remontés dans Nokido sont des homonymes (ACL Windows). Aucun équivalent d'Agentic Context Engineering n'est observé, et l'expérience ci-dessus doit mesurer le gain avant d'intégrer quoi que ce soit (wj_00ac6c92d0).

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de calcul et d'application des context deltas dans ACE ?
- [PARTIELLE] Quelles sont les conditions requises pour maintenir la cohérence de l'evolving playbook au fil des itérations ? (affirmations: 2)
- [NON_COUVERTE] Quelles sont les limites opérationnelles de l'agentic context engineering sous forte pression de tokens ?
- [NON_COUVERTE] Quels sont les coûts de calcul et de stockage induits par la mise à jour dynamique du contexte ?
- [NON_COUVERTE] Comment ACE se compare-t-il aux approches RAG traditionnelles en termes de latence et de pertinence ?
- [NON_COUVERTE] Quel est le cas d'application concret le plus efficace pour un système local-first exploitant ACE ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 4/4 ; code 2/2, hors sujet 0 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T02:12:22.710960+00:00

> Couverture de la matiere : PARTIAL -- 7/184 fragments cites, 29/184 montres en entier au modele ; 33 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40 ; tronques : E30 ; NON montres au modele : E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70
