## PATTERNS
- **Saturation par nombre fini de récepteurs.** Quand plusieurs ligands se disputent un nombre limité de récepteurs, le pic du signal reçu baisse et sa réponse n'augmente plus proportionnellement à la quantité émise.
- **Clairance du premier ordre.** Le signal s'arrête quand les ligands sont retirés, par capture ou par dégradation. La dégradation est modélisée par une constante de temps : taux × concentration.
- **Mémoire résiduelle.** Les ligands encore présents perturbent l'émission suivante, ce qu'on appelle l'interférence intersymboles (ISI). La saturation réduit cet effet. L'ignorer sous-estime l'ISI.
- **Statistiques dépendantes.** La compétition rend les liaisons dépendantes entre elles. Le modèle hypergéométrique remplace alors le binomial, qui surestime la variance.
- **Calcul borné.** Un modèle à états avec rétroaction coûte autant quel que soit le nombre de particules ou de récepteurs.
- **Bruit dans la veille.** Le corpus contient aussi un article de robotique (saturation moteur, hauteur de pied d'une jambe sauteuse). Il n'a aucun rapport avec les hormones.

## NOKIDO_EXISTING
- [OBSERVED] `receptors_for` renvoie toutes les hormones actives qui ciblent un rôle, sans plafond par récepteur ni compétition entre hormones (source: app/forge_hormones.py:361) (code: C1 @7afd49c0ab06)
- [OBSERVED] `subscribe_event_queue` crée une file d'abonné bornée à `maxsize=200`. C'est la seule capacité finie visible côté diffusion (source: app/forge_hormones.py:104) (code: C2 @7afd49c0ab06)
- [OBSERVED] Côté abonné, `receptors_for` interroge le hub `/api/hormones/receptors/{role}` à travers un cache (`_cached_fetch`) (source: app/forge_hormones_subscriber.py:75) (code: C3 @7afd49c0ab06)
- [OBSERVED] Le listener publie `events_by_hormone` et `last_event_age_s` dans son battement de vie, ce qui fournit une mesure de fraîcheur exploitable (source: tools/forge_hormones_listener.py:67) (code: C4 @7afd49c0ab06)

## EVIDENCE
- [DECLARED] Un nombre fini de récepteurs postsynaptiques mis en compétition par les neurotransmetteurs conduit à leur saturation (preuve: E22, E24)
- [DECLARED] La saturation abaisse le pic attendu du signal et accélère la clairance des neurotransmetteurs (preuve: E22)
- [DECLARED] La dégradation enzymatique est modélisée comme une réaction du premier ordre, avec des enzymes réparties uniformément (preuve: E52)
- [DECLARED] Sous saturation, les pics du signal postsynaptique ne croissent pas linéairement avec N quand il y a plusieurs émissions (preuve: E70)
- [DECLARED] Les modèles binomiaux existants surestiment la variance du signal reçu par rapport au modèle hypergéométrique (preuve: E31, E40)
- [DECLARED] Le coût de calcul ne dépend ni du nombre de particules émises ni du nombre de récepteurs (preuve: E61)
## GAPS
- [UNKNOWN] Aucune décroissance du premier ordre (demi-vie) de l'intensité d'une hormone n'apparaît dans le code montré (recherche: half_life; clearance_rate; decay_intensity dans app/,tools/) -- recherche tronquee (52 occurrences > 40 dans app/,tools/ @7afd49c0ab06 : 2729 fichier(s), motifs half_life; clearance_rate; decay_intensity)
- [UNKNOWN] Aucun plafond de récepteurs par rôle ni arbitrage entre hormones concurrentes dans `receptors_for` (recherche: receptor_capacity; saturate_receptors dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune mesure de l'effet résiduel (ISI) d'une hormone sur l'émission suivante du même type (recherche: residual_hormone; hormone_isi dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter dans `receptors_for` (app/forge_hormones.py) un filtre optionnel, désactivé par défaut. Chaque hormone prend une intensité `I = I0 * exp(-k * age)`. Seules les C hormones les plus intenses sont gardées pour un rôle.
- Rejouer les événements réels du listener (`events_by_hormone`) avec C ∈ {1, 3, ∞} et k ∈ {0, ln2/300 s}.
- Mesures : nombre moyen d'hormones actives par rôle, pic de charge des abonnés, taux de remplissage des files `maxsize=200`.
- Critère de succès : pic de charge réduit d'au moins 30 % sans perdre d'hormone critique, avec C=∞ et k=0 strictement identique au comportement actuel.

## NR
- C=∞ et k=0 : la sortie de `receptors_for` est identique à l'actuelle pour tous les rôles.
- C fini : le résultat ne dépasse jamais C, et une hormone critique n'est jamais évincée.
- Décroissance : une hormone d'âge égal à la demi-vie a une intensité de I0/2, à ±1 % près.
- La file d'abonné reste bornée à 200, et l'absence d'erreur dans `_write_heartbeat` n'est pas dégradée.

## DECISION
valeur: EXPERIENCE
Veille wj_9b309680d8. Deux idées s'appliquent aux hormones Nokido : la saturation par récepteurs finis et la clairance du premier ordre. Elles se testent par un filtre optionnel qui ne change rien au comportement actuel tant qu'il est désactivé. Les volets diffusion de Fick, hypergéométrique et robotique sont écartés.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes biochimiques précis régissant la clairance et la demi-vie des hormones peptidiques et stéroïdiennes in vivo ?
- [NON_COUVERTE] Quelles sont les conditions physiologiques et pharmacologiques déclenchant la saturation des récepteurs hormonaux spécifiques ?
- [NON_COUVERTE] Quelles sont les limites cinétiques et thermodynamiques des modèles actuels de liaison ligand-récepteur à haute concentration ?
- [NON_COUVERTE] Quels sont les coûts métaboliques et énergétiques associés à la surcharge et au renouvellement accéléré des récepteurs saturés ?
- [NON_COUVERTE] Comment les profils de clairance comparatifs diffèrent-ils entre les agonistes naturels et les analogues synthétiques modifiés ?
- [NON_COUVERTE] Quelles sont les applications thérapeutiques directes de la modulation de la demi-vie hormonale dans le traitement des pathologies endocriniennes ?

> Manifeste : modele claude-opus-5-5 ; code @7afd49c0ab06 ; preuves 6/6 ; code 4/5, hors sujet 1 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T00:47:59.313657+00:00

> Couverture de la matiere : PARTIAL -- 7/68 fragments cites, 27/68 montres en entier au modele ; non cites : E1, E2, E8, E9, E10, E11, E12, E13, E14, E15, E19, E20, E21, E23, E25, E26, E27, E28, E29, E30, E32, E33, E34, E35, E36, E37, E38, E39, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E53 ; tronques : E36 ; NON montres au modele : E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76
