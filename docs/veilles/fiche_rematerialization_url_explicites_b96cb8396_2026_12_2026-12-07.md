## PATTERNS
- Rematerialization (remat) : au lieu de recharger une valeur depuis la mémoire, le compilateur la recalcule.
- Cette technique est couplée à l'allocation de registres. Elle remplace le spill, c'est-à-dire le déversement d'un registre en mémoire.
- Le choix se fait par arbitrage : on dépense plus de cycles CPU pour réduire la pression sur les registres, et seulement quand un spill aurait lieu sans cela.
- Pour savoir si une valeur peut être recalculée, le compilateur suit l'expression qui la produit à l'aide des expressions disponibles.
- Une valeur n'est recalculée que si son expression reste peu complexe et n'a pas d'effet de bord.

## NOKIDO_EXISTING
- [UNKNOWN] `insert_biblio_raw` regroupe la ligne citée. La fonction valide l'entrée par schéma, l'assainit, calcule un `payload_hash` et la chaîne au `parent_hash` précédent (source: app/forge_biblio_core.py:276) (code: C1 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [OBSERVED] La docstring de `_target_class` indique que la fonction réduit une cible à une classe (IPv4, URL, query…) pour généraliser. La correspondance avec la veille ne porte que sur le mot « URL » (source: app/forge_active_inference.py:197) (code: C2 @eff4ed995d2b)
- [OBSERVED] `_url_login_du_hub` ne renvoie l'URL `/api/login` que pour un hub en loopback. La correspondance avec la veille ne porte que sur le mot « URL » (source: app/forge_agent_credential.py:116) (code: C3 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] La rematerialization est une optimisation de compilateur : elle gagne du temps en recalculant une valeur au lieu de la charger depuis la mémoire (preuve: E1)
- [DECLARED] Elle est intégrée à l'allocation de registres et sert d'alternative au spill des registres en mémoire (preuve: E1)
- [DECLARED] Elle réduit la pression sur les registres en augmentant le calcul CPU, et ne s'applique que lorsqu'un spill aurait lieu sans elle (preuve: E1)
- [DECLARED] Elle suit l'expression qui calcule chaque variable grâce au concept d'expressions disponibles (preuve: E1)
- [DECLARED] L'expression utilisée doit avoir une complexité bornée et, en général, ne pas avoir d'effet de bord (preuve: E1)
- [DECLARED] La technique a été conçue par Chaitin et al. pour le compilateur PL.8 du 801 à la fin des années 1970, puis améliorée par Briggs, Cooper et Torczon en 1992 (preuve: E1)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune expérience proposée. La veille wj_cb2d937a0c traite d'allocation de registres dans un compilateur, et Nokido n'a ni compilateur ni allocateur de registres sur lequel la tester.

## NR
- Aucun test de non-régression requis, car aucune modification de code n'est proposée.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA. La veille wj_cb2d937a0c ne porte que sur une optimisation de compilateur, et les fichiers trouvés dans le code ne lui correspondent que par le mot « URL » ou un identifiant de commit. Elle n'apporte aucun manque ni aucune amélioration exploitable par Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de la rematerialization pour optimiser la consommation mémoire lors de l'inférence ou de l'entraînement des modèles de grands langages ?
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour activer la rematerialization sans dégrader le débit global (throughput) ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de la rematerialization en termes de surcharge de calcul (recompute overhead) ?
- [NON_COUVERTE] Quel est le modèle de coût (compromis calcul vs mémoire) induit par l'utilisation de la rematerialization par rapport au stockage statique des activations ?
- [NON_COUVERTE] Comment la rematerialization se compare-t-elle aux techniques alternatives de gestion de la mémoire (offloading CPU, activation checkpointing standard) ?
- [NON_COUVERTE] Quel est l'impact concret de la rematerialization (commit b96cb8396) sur le déploiement local-first et l'optimisation des tokens ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 2/3, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T04:38:13.880674+00:00

> Couverture de la matiere : COMPLETE -- 1/1 fragments cites, 1/1 montres en entier au modele
