## PATTERNS
- Séparer la formulation (raisonnement) du codage (appel d'API) en deux agents distincts : le gain se fait surtout à l'exécution, pas à la formulation.
- Ancrer le codage dans la documentation du solveur via des outils de recherche ciblée (serveur MCP), au lieu de charger toute la doc dans le contexte.
- Les échecs de génération sont bruyants, concentrés sur quelques erreurs récurrentes, et souvent réparables par un correctif littéral minimal, sans nouvel appel au modèle.
- Le coût d'une boucle outillée explose quand les documents récupérés sont renvoyés à chaque tour ; ce coût dépend davantage du modèle que du problème.
- Décomposer un problème contraint multi-mode en phases successives (affectation, ordonnancement, arbitrage des ressources), résolues par CP ou PL selon la phase.
- Trace wj_406c95563e : 4 sources sur 5 retenues ; le fragment HAL (E18–E23, E25–E28) est essentiellement du bruit de page.

## NOKIDO_EXISTING
- [OBSERVED] La sélection `--impacte` utilise testmon comme moteur quand il est présent, se replie sur une heuristique par fichiers sinon, et laisse la CI de référence complète sans `--impacte` (source: tools/ci_local.py:4539) (code: C1 @8f2d0556699a)
- [UNKNOWN] La disponibilité d'un module est testée par import, avec repli sur False en cas d'exception (source: tools/ci_local.py:4531) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Un modèle OpenCode gratuit marqué épuisé renvoie un motif, consolidé entre le registre d'indisponibilité et le census quota ; un census illisible donne None, jamais « épuisé » (source: tools/forge_task_executor.py:1693) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Les modèles Ollama chargés sont enrichis de leur appelant, raison et échéance ; les chargements sans intention sont comptés et journalisés (source: app/forge_resource_manager.py:2527) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] La sélection de canaux écarte explicitement les canaux trop absents ou constants, avec leur motif, au lieu de les jeter en silence (source: tools/forge_tenns_multicanal_bench.py:93) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [UNKNOWN] La part de scripts qui s'exécutent correctement tels que générés passe de 14,8 % (appel LLM direct) à 33,3 % (agent unique) puis à 59,3 % (multi-agent séparant formulation et codage) (preuve: E12 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] La justesse de formulation dépend peu du workflow : 77,8 % pour les deux workflows agentiques contre 68,5 % pour l'appel direct (preuve: E11 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] Le workflow multi-agent coûte en moyenne 370 s et 0,73 million de tokens par exécution, contre 142 s et environ 12 000 tokens en direct, car la documentation récupérée est renvoyée à chaque tour de la boucle d'appels d'outils (preuve: E12 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Sur 104 scripts incorrects, 89 s'arrêtent sur une erreur explicite ou une sortie inutilisable ; un correctif littéral minimal en rend 63 corrects, ce qui fait passer les modèles corrects de 58 à 121 (preuve: E11)
- [DECLARED] Le serveur MCP permet à l'agent de chercher la documentation et les exemples pertinents sans charger toute la documentation de l'API dans le contexte, ce qui réduit l'usage de tokens (preuve: E4)
- [UNKNOWN] Une formulation CP-SAT du MRCPSP reproduit les makespans moyens de référence sur les instances PSPLIB J10–J20, avec un temps moyen d'environ 0,11 à 0,28 s par famille d'instances (preuve: E17 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=CONTRADICTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] Pas de passe de correction littérale déterministe des erreurs récurrentes de génération avant un nouvel appel au modèle (recherche: correctif_litteral; erreurs_recurrentes; catalogue_erreurs_generation dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
- [UNKNOWN] Pas de dédoublonnage des documents d'outil déjà envoyés au modèle dans une boucle multi-tours (recherche: dedup_contexte_outil; doc_deja_envoyee dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
- [UNKNOWN] Pas de mesure séparée du taux « exécutable tel que généré » par modèle et par workflow (recherche: taux_execution_premier_essai; first_attempt_success dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Corpus : rejouer hors ligne les échecs de patchs générés des journaux de l'exécuteur ; lecture seule, aucune modification du code vivant.
- Étape 1 : classer les erreurs par signature (type d'exception et message normalisé), puis retenir les 5 signatures les plus fréquentes.
- Étape 2 : pour chacune, écrire une règle de réécriture littérale déclarée (motif vers remplacement), appliquée uniquement si la signature correspond exactement.
- Mesure : taux d'échecs rendus valides sans nouvel appel au modèle, et tokens économisés face à un re-prompt.
- Critère GO : au moins 30 % de récupération et 0 régression sur la CI complète ; en deçà, abandon.
- Budget : local uniquement, sans appel à un modèle payant.

## NR
- La CI sans `--impacte` reste complète et certifiante ; le correctif littéral ne doit jamais toucher la sélection testmon.
- Un correctif littéral s'applique seulement quand une règle déclarée correspond ; sinon, l'échec reste explicite, jamais masqué.
- Chaque réécriture est journalisée avec sa règle, comme les canaux écartés le sont avec leur motif.
- Un census quota illisible doit toujours donner INCONNU, et non « épuisé ».

## DECISION
valeur: EXPERIENCE
- Delta actionnable de wj_406c95563e : la récupération des échecs par correctif littéral, sans re-prompt, et le coût des documents renvoyés à chaque tour.
- Le volet ordonnancement CP/MRCPSP (E16, E17, E24) n'a pas d'usage direct identifié pour Nokido et n'est pas retenu.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/8 couvertes, 0 partielles, 8 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes clés utilisés dans la programmation par contraintes pour la sélection d'instructions dans les projets MRCPSP ?
- [NON_COUVERTE] Comment les conditions de ressources limitées sont-elles prises en compte dans l'algorithme de programmation par contraintes ?
- [NON_COUVERTE] Quelles sont les limites et les défis associés à l'application de la programmation par contraintes dans les projets MRCPSP ?
- [NON_COUVERTE] Existe-t-il des études de cas ou des exemples concrets démontrant l'efficacité de la programmation par contraintes dans la sélection d'instructions ?
- [NON_COUVERTE] Quels sont les coûts associés à la mise en œuvre de la programmation par contraintes dans les projets MRCPSP ?
- [NON_COUVERTE] Comment la programmation par contraintes peut-elle être comparée à d'autres approches de planification de projets ?
- [NON_COUVERTE] Quelles sont les applications pratiques de la programmation par contraintes dans les projets MRCPSP ?
- [NON_COUVERTE] Y a-t-il des outils ou des logiciels spécifiques disponibles pour faciliter la programmation par contraintes dans ce contexte ?

> Manifeste : modele claude-opus-5-5 ; code @8f2d0556699a ; preuves 2/2 ; code 1/6, hors sujet 1 ; lacunes 0/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-07T15:04:08.218057+00:00

> Couverture de la matiere : SAMPLED -- 4/28 fragments cites, 28/28 montres en entier au modele ; 66 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E5, E6, E7, E8, E9, E10, E13, E14, E15, E16, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28
