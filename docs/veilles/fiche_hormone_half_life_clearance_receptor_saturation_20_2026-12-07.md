## PATTERNS

- Modélisation d'un axe de signalisation comme système dynamique du second ordre, sortie dépendant de l'état interne et pas seulement de l'entrée instantanée (wj_3a2115a49b)
- Dérivation des paramètres dynamiques (fréquence propre, amortissement) à partir d'un unique taux de clairance mesurable, sans expérience dédiée
- Typage binaire des signaux : voie rapide « aller » pour l'aigu vs voie lente de maintien stable
- Analyse fréquentielle (diagramme de Bode : fréquence de coupure, marges de gain et de phase) comme critère de stabilité de boucle de rétroaction
- Linéarisation d'un flux saturable autour d'un point de fonctionnement pour rester dans le cadre linéaire, validité seulement locale
- Saturation de récepteurs produisant un lissage temporel et un plancher de fréquence propre imposé par la clairance

## NOKIDO_EXISTING

- [OBSERVED] Hormones actives ciblant un rôle précis (source: app/forge_hormones.py:361 receptors_for) (code: C1 @f532eab637ee)
- [OBSERVED] File d'abonnement aux événements hormonaux (source: app/forge_hormones.py:104 subscribe_event_queue) (code: C2 @f532eab637ee)
- [OBSERVED] Attente bloquante d'une hormone côté abonné (source: app/forge_hormones_subscriber.py:98 wait_for_hormone) (code: C3 @f532eab637ee)
- [OBSERVED] Traitement d'événement côté écouteur (source: tools/forge_hormones_listener.py:105 _process_event) (code: C4 @f532eab637ee)
- [OBSERVED] Compteurs d'événements par hormone et âge du dernier événement dans le heartbeat (source: tools/forge_hormones_listener.py:67 _write_heartbeat) (code: C5 @f532eab637ee)
- [UNKNOWN] Série temporelle de vitales survivant au reboot, instantané signé par son producteur (source: app/forge_resource_manager.py:159 _dump_snapshot_json) (code: C6 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE

- [DECLARED] Les réseaux endocriniens sont modélisés comme cascades de systèmes de rétroaction négative du second ordre dont les paramètres dérivent de valeurs mesurables de taux de clairance (preuve: E3, E4)
- [DECLARED] Deux architectures de fonction de transfert sont définies, G-type pour la signalisation aiguë rapide en aller et H-type pour le maintien stable par rétroaction (preuve: E3, E4, E19)
- [DECLARED] L'analyse en domaine fréquentiel par diagramme de Bode extrait fréquence de coupure, bande passante, marge de phase et marges de stabilité (preuve: E3, E4)
- [DECLARED] Poser omega_n = 2 * zeta * cr permet de caractériser le comportement fréquentiel d'un compartiment à partir du taux de clairance et d'un taux d'amortissement estimé ou assigné, sans expérience cinétique dédiée. (preuve: E47 -- REPAREE)
- [DECLARED] Les signaux à clairance rapide portent les rôles de signalisation aiguë, ceux à demi-vie longue les rôles de maintien (preuve: E41)
- [DECLARED] Une cinétique saturable est intégrable au cadre du second ordre par linéarisation autour d'un point de fonctionnement physiologique, donnant une constante effective (preuve: E53, E58)
## GAPS

- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT

- Aucune. Le domaine de la veille (endocrinologie quantitative, modèles précliniques de radioligands) ne touche le système hormonal de Nokido que par homonymie : les hormones Nokido sont des messages discrets à récepteurs nommés, pas des concentrations continues avec clairance mesurée.
- Transposer fréquence propre, amortissement ou marge de phase exigerait d'abord une grandeur continue analogue à une concentration, qui n'existe pas dans le modèle d'événements actuel — ce serait une refonte, pas un emprunt.

## NR

- NO_ACTIONABLE_DELTA : rien à instrumenter, aucune suite à donner, aucun test de non-régression requis.

## DECISION

valeur: A_ECARTER

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme biochimique exact de la clairance des hormones peptidiques et stéroïdiennes couplée à la saturation des récepteurs membranaires en 2026 ?
- [NON_COUVERTE] Quelles sont les conditions physiologiques et pharmacologiques seuils qui déclenchent la transition d'une clairance linéaire de premier ordre vers une cinétique non linéaire de type Michaelis-Menten ?
- [NON_COUVERTE] Quelles sont les limites cinétiques et thermodynamiques de la réutilisation des récepteurs par rapport à leur internalisation et dégradation lysosomale suite à la liaison hormonale ?
- [NON_COUVERTE] Quels sont les coûts énergétiques cellulaires et métaboliques associés au renouvellement des récepteurs saturés lors d'une exposition hormonale prolongée ?
- [NON_COUVERTE] Comment les profils de clairance et de saturation se comparent-ils entre les agonistes naturels, les analogues pegylés et les formes à libération prolongée ?
- [NON_COUVERTE] Quelles sont les applications directes de la modélisation de la demi-vie pharmacocinétique et de la saturation des récepteurs dans l'optimisation des posologies thérapeutiques ?

> Manifeste : modele claude-opus-5 ; code @f532eab637ee ; preuves 5/5 ; code 5/6, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T17:10:02.228715+00:00

> Couverture de la matiere : PARTIAL -- 7/201 fragments cites, 51/201 montres en entier au modele ; non cites : E1, E2, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E42, E43, E44 ; tronques : E52 ; NON montres au modele : E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86, E87, E88, E89, E90, E91, E92
