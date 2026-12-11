## PATTERNS
- Régulation à deux boucles imbriquées : une boucle locale rapide et une boucle plus lente qui module la fréquence et l'amplitude de la première, produisant un signal bimodal.
- Le signal de la boucle lente se propage par un réseau purement résistif, sans relais régénératif : atténuation graduée au lieu de tout-ou-rien.
- Le capteur qui pilote l'actionneur est placé en aval du point protégé, et non sur la grandeur protégée elle-même.
- Régime nominal en chaos faible : exposants de Lyapunov légèrement positifs, prédictibilité courte mais stabilité globale tenue sur l'heure.
- Métrologie du couplage par information mutuelle entre séries, pour classer quel signal d'entrée gouverne réellement l'état interne.
- Robustesse évaluée sous forçage de bruit en 1/f de l'entrée, pas sous paliers constants.

## NOKIDO_EXISTING
- [OBSERVED] L'instantané de ressources est publié en se nommant (pid, proc, reclaimers) puis une ligne est ajoutée à la série historique (source: app/forge_resource_manager.py:159 _dump_snapshot_json) (code: C1 @7afd49c0ab06)
- [OBSERVED] L'échec d'écriture de la série des vitaux est dit une fois par type, en signalant le trou d'historique (source: app/forge_resource_manager.py:200 _dire_echec_vitaux) (code: C2 @7afd49c0ab06)

## EVIDENCE
- [DECLARED] Le signal de la boucle lente module la fréquence et l'amplitude de l'oscillation de la boucle rapide (preuve: E5)
- [DECLARED] L'interaction des deux boucles génère un signal bimodal sur des segments électriquement conductifs (preuve: E5)
- [DECLARED] La transmission du signal se fait par un réseau résistif sans potentiel d'action régénératif (preuve: E12)
- [DECLARED] Le classement du couplage entre signaux est obtenu par information mutuelle estimée avec sklearn.feature_selection (preuve: E22 -- PARTIALLY_SUPPORTED)
- [DECLARED] Le couplage avec la variable interne est systématiquement plus fort qu'avec la variable d'entrée amont (preuve: E27 -- PARTIALLY_SUPPORTED)
- [DECLARED] Sous forçage de bruit en 1/f, la régulation est maintenue avec un pic spectral à la fréquence de la boucle lente et une stabilité d'au moins 1 h (preuve: E36, E37, E38)
## GAPS
- [UNKNOWN] Aucune métrologie de couplage entre séries de vitaux pour désigner le signal qui gouverne réellement l'éviction (recherche: `_information_mutuelle; _couplage_vitaux` dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune boucle lente modulant le seuil ou la cadence de l'éviction en fonction de la série historique (recherche: `_moduler_seuil_eviction; _boucle_lente_ressources` dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune évaluation de la régulation sous forçage de charge en 1/f plutôt qu'à paliers constants (recherche: `_forcage_bruit_rose; _charge_1surf` dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun indicateur de divergence/chaos faible sur la série des vitaux (recherche: `_exposant_lyapunov; _divergence_vitaux` dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Sur la série déjà écrite par `_append_vitals_history`, calculer hors ligne l'information mutuelle entre chaque signal d'entrée (RAM %, charge) et l'état interne (caches reclaimables), pour voir lequel gouverne l'éviction.
- Critère de réussite : un classement stable des signaux sur au moins 1 h de série, sans modifier le code de l'échantillonneur.
- Si le signal d'entrée amont n'est pas le plus couplé, prototyper une modulation lente du seuil d'éviction pilotée par le signal le plus couplé, derrière un drapeau explicite.
- Coût : lecture seule de l'historique, aucun organe touché à l'étape 1.

## NR
- La veille est médicale/physiologique ; seul le schéma de contrôle est transposé, aucune affirmation clinique n'est reprise comme guide d'action.
- Les gains annoncés par la source ne sont valides que dans son modèle simulé : aucun transfert quantitatif vers Nokido.
- Expérience en lecture seule à l'étape 1 : pas de régression possible sur l'échantillonneur unique.
- Veille wj_d24fa0f92f.

## DECISION
valeur: EXPERIENCE

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 0 partielles, 7 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes biophysiques précis de la vasoconstriction artériolaire afférente induite par l'étirement myogénique dans le rein ?
- [NON_COUVERTE] Comment le signal tubuloglomérulaire (feedback TG) détecte-t-il précisément les variations de concentration en NaCl au niveau de la macula densa ?
- [NON_COUVERTE] Quels sont les médiateurs biochimiques exacts (adénosine, ATP, monoxyde d'azote) impliqués dans la communication paracrine entre la macula densa et les cellules mésangiales/musculaires lisses ?
- [NON_COUVERTE] Quelles sont les limites opérationnelles de la pression de perfusion rénale (fourchette d'autorégulation) en dehors de laquelle le débit sanguin rénal et le débit de filtration glomérulaire ne sont plus stabilisés ?
- [NON_COUVERTE] Quel est l'impact métabolique et énergétique de l'activation conjointe du mécanisme myogénique et du feedback TG sur la consommation d'oxygène du néphron ?
- [NON_COUVERTE] Comment ces deux mécanismes interagissent-ils quantitativement et se comparent-ils en termes de vitesse de réponse face à une variation brutale de pression artérielle systémique ?
- [NON_COUVERTE] Quelles sont les applications cliniques ou pharmacologiques majeures (ex: blocage du SRAA, inhibiteurs SGLT2) modifiant l'efficacité de l'autorégulation rénale dans les pathologies ischémiques ou diabétiques ?

> Manifeste : modele claude-opus-5 ; code @7afd49c0ab06 ; preuves 5/5 ; code 2/6, hors sujet 4 ; lacunes 0/4 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T00:53:15.231787+00:00

> Couverture de la matiere : PARTIAL -- 7/152 fragments cites, 26/152 montres en entier au modele ; 39 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E6, E7, E13, E14, E15, E16, E17, E18, E19, E20, E21, E23, E25, E26, E28, E35, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58 ; tronques : E38 ; NON montres au modele : E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78
