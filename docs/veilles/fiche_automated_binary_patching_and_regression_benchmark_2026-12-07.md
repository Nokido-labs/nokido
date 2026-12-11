## PATTERNS
- La validation par tests fonctionnels de base surestime fortement la justesse des correctifs automatiques : il faut un second niveau d'oracle plus strict, comme les tests PoC+ (veille wj_feb3377cad).
- Il existe trois familles d'oracles stricts : la comparaison de sortie attendue, les assertions intermédiaires dans un harnais et l'auto-vérification par assertions intégrées.
- Un correctif peut « passer » en contournant le contrôle (suppression d'assertion, sur-allocation) au lieu de corriger : la détection de ce contournement est un signal à part.
- Un pansement posé au site d'usage n'est pas une correction de la cause racine au site de création : il faut évaluer la cause racine et pas seulement le vert des tests.
- Le taux de faux positifs (FDR) des correctifs acceptés sert de métrique de pilotage pour une boucle de réparation automatique.

## NOKIDO_EXISTING
- [OBSERVED] Le garde PreToolUse ne s'active que sur Edit/Write visant un fichier CRITICAL et confronte des regex de régression connues au seul contenu nouveau (new_string/content). Si l'une correspond, il renvoie permissionDecision "ask" (source: tools/hook_pretool_guard.py:68) (code: C1 @eff4ed995d2b)
- [UNKNOWN] Une fonction `corpus_regressions_connues` existe dans le débat anti-régression (source: tools/forge_m2m_debate_antiregression.py:149) (code: C6 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] Plus de 40 % des correctifs validés par les tests fonctionnels de base échouent sous validation PoC+, quel que soit le système AVR évalué (preuve: E1, E10, E22 -- PARTIALLY_SUPPORTED)
- [DECLARED] Toutes configurations confondues, le taux de fausses découvertes est d'environ 40 % pour les correctifs qui passent les tests de base puis échouent aux tests PoC+ (preuve: E54, E55, E56)
- [DECLARED] Les tests PoC+ se répartissent en Output Checking, Intermediate Checking et Self Checking (preuve: E16, E43)
- [UNKNOWN] Sur 1702 correctifs passant les PoC+, 10,11 % relèvent du contournement de contrôle et 12,22 % sont des réparations sous-optimales (preuve: E59, E61 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Les correctifs de contournement tentent d'éviter les contrôles par sur-allocation mémoire ou par suppression pure des assertions (preuve: E68 -- PARTIALLY_SUPPORTED)
- [UNKNOWN] Sur 1250 faux positifs, 41,18 % ont une cause racine incorrecte et 54,38 % violent une spécification (preuve: E68, E69 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] Le garde ne lit pas le texte remplacé et ne détecte donc pas la suppression d'une assertion ou d'un contrôle dans un fichier critique (recherche: old_string; assertion_removed; check_circumvention dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Les correctifs automatiques acceptés ne repassent pas par un second oracle strict de type PoC+ (recherche: poc_plus; strict_oracle; replay_poc dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Le taux de faux positifs des correctifs acceptés n'est pas mesuré (recherche: false_discovery_rate; fdr_patch dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Prendre les 20 derniers correctifs automatiques acceptés de Nokido.
- Pour chacun, comparer le diff complet (ancien et nouveau texte) à trois motifs : `assert` supprimé, `raise` supprimé, garde `if` supprimée.
- Rejouer chaque correctif avec un oracle strict, sortie attendue ou assertion intermédiaire, sur le cas d'origine.
- Mesure : FDR = correctifs verts aux tests de base mais rouges à l'oracle strict, divisé par le nombre de correctifs verts.
- Seuil : si FDR ≥ 10 % ou si au moins un contournement est détecté, câbler la lecture d'`old_string` dans le garde.

## NR
- Test : un Edit sur un fichier CRITICAL dont `old_string` contient `assert` et dont `new_string` ne le contient plus doit produire permissionDecision "ask".
- Test : un Edit qui ne modifie pas d'assertion doit produire seulement le message additionalContext, sans "ask".
- Test : un Edit sur un fichier non CRITICAL ne doit produire aucune sortie, comme aujourd'hui.
- Test : la clé `path` (governed_edit) doit rester prise en compte avec la lecture d'`old_string`.

## DECISION
valeur: EXPERIENCE
- Il y a un vrai manque : le garde anti-régression ne voit pas les suppressions de contrôles, et il n'existe pas de mesure du FDR sur les correctifs automatiques (veille wj_feb3377cad).

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes d'injection et de réécriture de binaires en mémoire ou sur disque applicables dans une pipeline CI moderne en 2026 ?
- [NON_COUVERTE] Quelles sont les conditions d'intégrité et de signature cryptographique requises pour valider un binaire patché avant son exécution en recette ?
- [PARTIELLE] Quelles sont les limites de la détection de régression comportementale induite par le patching binaire par rapport aux tests unitaires source ? (affirmations: 1, 2, 3)
- [NON_COUVERTE] Quel est le coût en temps de calcul et en ressources de stockage des benchmarks de régression automatisés sur des binaires de grande taille ?
- [NON_COUVERTE] Comment les approches de patching binaire automatisé se comparent-elles aux méthodes traditionnelles de recompilation incrémentale en termes de latence CI ?
- [NON_COUVERTE] Quels cas d'usage industriels (ex: correction d'urgence sans redéploiement complet, durcissement post-compilation) justifient l'application de ce pipeline en production ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 3/3 ; code 1/6, hors sujet 4 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:09:08.528906+00:00

> Couverture de la matiere : PARTIAL -- 12/111 fragments cites, 39/111 montres en entier au modele ; non cites : E2, E3, E4, E11, E12, E13, E14, E15, E17, E18, E19, E20, E21, E23, E24, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E57, E58 ; tronques : E50 ; NON montres au modele : E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86, E87, E88, E89, E90
