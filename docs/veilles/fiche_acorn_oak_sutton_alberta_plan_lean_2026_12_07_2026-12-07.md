## PATTERNS
- Apprentissage continu en ligne : l'agent apprend une observation à la fois, sur un flux unique, sans buffer de rejeu ni corpus d'entraînement préparé.
- Architecture OaK : apprentissage par renforcement avec modèle, options (comportement plus condition d'arrêt), modèles d'options et planification à grain plus large.
- Un pas d'apprentissage propre à chaque poids, méta-appris en ligne par validation croisée.
- Contributions en « missions » : une issue fige un énoncé exact, et c'est le noyau Lean avec un script de vérification qui tranche, pas un score.
- Lean sert à la fois de langage d'implémentation et d'assistant de preuve : les preuves portent sur le code exécuté.
- Checkpoint de l'état complet de l'agent, avec reprise, arrêt et redémarrage à neuf depuis un viewer navigateur.

## NOKIDO_EXISTING
- [OBSERVED] La sélection de tests `--impacte` s'appuie sur testmon, et la CI sans `--impacte` reste complète et certifiante (source: tools/ci_local.py:4539) (code: C1 @7afd49c0ab06)

## EVIDENCE
- [DECLARED] Acorn développe et vérifie en Lean des algorithmes d'apprentissage continu et de planification ; l'agent apprend une observation à la fois, sans buffer de rejeu (preuve: E1)
- [DECLARED] Les problèmes ouverts sont publiés comme missions, des issues GitHub qui figent un énoncé, et sont tranchés par le noyau Lean et un script de vérification, pas par un score (preuve: E2)
- [DECLARED] OaK est un apprentissage par renforcement avec modèle où chaque composant apprend en continu et chaque poids a son propre pas, méta-appris par validation croisée en ligne (preuve: E4)
- [DECLARED] Sutton considère comme non résolus l'apprentissage continu fiable dans les réseaux profonds et la génération de nouvelles features (preuve: E4)
- [DECLARED] Un checkpoint contient l'état complet de l'agent pour le profil supporté, et le monde redémarre quand le cœur redémarre (preuve: E9)
- [DECLARED] Lean est à la fois le langage d'implémentation et l'assistant de preuve (preuve: E10)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La source est un agent d'apprentissage par renforcement continu écrit et prouvé en Lean, pour des mondes en tuiles, ARC-AGI-3 et Microduck. Nokido est un orchestrateur LLM avec RAG et devops ; ce domaine n'y est pas transposable.
- Le seul motif voisin, une vérification exécutable qui tranche à la place d'un score, existe déjà côté Nokido avec la CI certifiante.

## NR
- Aucun test de non-régression requis : aucune modification de code n'est proposée.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA. La veille wj_67ee737b18 (Acorn, plan Alberta, architecture OaK) porte sur l'apprentissage par renforcement continu et la vérification formelle en Lean, un domaine hors du périmètre de Nokido. Aucun manque actionnable n'a été identifié.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes exacts du plan Lean d'Acorn Oak Sutton en Alberta prévu pour décembre 2026 ? (affirmations: 1)
- [PARTIELLE] Quelles sont les conditions préalables et opérationnelles requises pour son déploiement ? (affirmations: 5)
- [PARTIELLE] Quelles sont les limites structurelles et réglementaires identifiées de ce modèle ? (affirmations: 4)
- [NON_COUVERTE] Quels sont les coûts estimés d'implémentation et les gains de productivité attendus ?
- [NON_COUVERTE] En quoi ce plan se compare-t-il aux méthodologies Lean standard appliquées dans la même juridiction ?
- [NON_COUVERTE] Quelles sont les applications pratiques directes pour l'optimisation des flux locaux ?

> Manifeste : modele claude-opus-5-5 ; code @7afd49c0ab06 ; preuves 6/6 ; code 1/5, hors sujet 4 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T01:05:21.840443+00:00

> Couverture de la matiere : COMPLETE -- 5/12 fragments cites, 12/12 montres en entier au modele ; non cites : E3, E5, E6, E7, E8, E11, E12
