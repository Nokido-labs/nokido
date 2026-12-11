## PATTERNS
- Deux types de charge allostatique opposés sur un même axe de régulation : un type 1 (déficit énergétique) qui abaisse le signal effecteur, un type 2 (demande anticipée) qui l'élève.
- Un point de consigne mobile : le système de rétrocontrôle déplace sa cible selon l'état de ressources, au lieu de ramener vers une valeur fixe.
- Les intervalles de référence « sains » ne sont valides que sous conditions de repos et d'apport — l'état mesuré dépend du régime, pas seulement du capteur.
- En état critique, la mesure elle-même se dégrade (protéines de liaison effondrées, interférences de dosage) : le signal devient non interprétable au moment où il compte le plus.
- Activation coûteuse : la conversion du signal actif consomme un stock réducteur (glutathion/NAD(P)H), donc l'activation est budgétée et non gratuite.
- Dérivation du flux vers la dégradation : des signaux périphériques (NPY) détournent l'effecteur vers la clairance au lieu de l'inactivation régulée.

## NOKIDO_EXISTING
- [OBSERVED] L'embedder tente un backend NPU/DirectML puis retombe sur CPU sentence-transformers en cas d'échec (source: app/brain_worker.py:196) (code: C1 @7afd49c0ab06)
- [OBSERVED] Le chargement embedder renvoie un booléen d'état prêt et journalise le backend retenu (source: app/brain_worker.py:196) (code: C1 @7afd49c0ab06)
- [OBSERVED] Le generator refuse délibérément le chemin GPU/DirectML pour cause d'instabilité iGPU partagé et ne charge que le modèle CPU (source: app/brain_worker.py:286) (code: C2 @7afd49c0ab06)
- [OBSERVED] L'absence de Phi-3.5 est traitée comme optionnelle : retour False sans erreur (source: app/brain_worker.py:286) (code: C2 @7afd49c0ab06)
- [OBSERVED] Le backend effectif est déduit du chemin du modèle et stocké après chargement (source: app/brain_worker.py:286) (code: C2 @7afd49c0ab06)

## EVIDENCE
- [DECLARED] La charge allostatique de type 1 survient quand la demande énergétique dépasse la somme de l'apport et des réserves mobilisables (preuve: E63)
- [DECLARED] La charge allostatique de type 2 résulte d'une hausse attendue de la demande malgré un bilan énergétique cumulé actuellement suffisant (preuve: E63)
- [DECLARED] Contrairement à l'axe HPA qui répond de façon invariante, l'axe HPT produit deux types phénotypiquement distincts de charge allostatique, T3 abaissée en type 1 et élevée en type 2 (preuve: E64)
- [DECLARED] En maladie sévère, le point de consigne est déplacé vers le bas avec une TSH paradoxalement basse malgré une FT4 normale ou basse (preuve: E54)
- [DECLARED] L'activation hormonale est couplée à la déplétion du glutathion réduit impliqué dans la régénération de NADH et NADPH, cofacteurs des déiodinases (preuve: E64)
- [DECLARED] Les dosages de FT3 et FT4 souffrent d'interférences dues à la réduction de l'albumine et des protéines de liaison en maladie critique (preuve: E82)
## GAPS
- [UNKNOWN] Pas de distinction entre pénurie de ressource constatée et demande anticipée dans la bascule de backend (recherche: `allostatic_load_type; _budget_forecast` dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun point de consigne mobile : les seuils de choix de backend ne se déplacent pas selon l'état de ressources (recherche: `_setpoint_shift; adaptive_threshold` dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de comptabilisation du coût d'activation d'un backend (stock consommé par le chargement) (recherche: `_activation_cost; cofactor_pool` dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun marquage d'illisibilité de la mesure quand les conditions de mesure sont dégradées (recherche: `measurement_unreliable; _assay_interference` dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de notion de conditions de référence (repos/nourri) attachées aux seuils de santé des organes (recherche: `reference_conditions; _rest_fed_baseline` dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
Ajouter à la sélection de backend de `brain_worker` un état de charge à deux types : type 1 déclenché par une pénurie constatée (échec de chargement, mémoire insuffisante) qui abaisse la cible vers CPU, type 2 déclenché par une demande anticipée (file de requêtes en hausse) qui relève la cible vers NPU avant saturation. Mesure : sur un jeu de 50 chargements/requêtes simulés alternant pénurie et montée en charge, comparer le nombre de bascules et d'échecs de chargement contre la logique actuelle (tentative NPU puis fallback inconditionnel). Critère de réussite : moins d'échecs de chargement en pénurie sans perte de débit en montée en charge.

## NR
Le cadre allostatique à deux types est transposable sans dépendance au domaine biologique : la bascule de backend existante (app/brain_worker.py:196) est déjà un fallback réactif sans anticipation ni point de consigne mobile, ce qui rend l'écart testable localement. Risque : complexité ajoutée pour un gain nul si la charge réelle ne présente jamais de phase anticipable — d'où l'expérience mesurée avant adoption. Les affirmations sur la mindfulness, la kétamine et la neuroinflammation du brouillon n'ont pas de contrepartie actionnable dans l'architecture Nokido et sont écartées. Veille citée : wj_828503796c.

## DECISION
valeur: EXPERIENCE

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 0 partielles, 7 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes biochimiques et neuroendocriniens exacts régulant l'entrée et la sortie de la torpeur et de la dépression métabolique ?
- [NON_COUVERTE] Quelles conditions environnementales (température, photopériode, disponibilité des ressources) déclenchent le basculement vers la conservation énergétique ?
- [NON_COUVERTE] Quelles sont les limites physiologiques et les seuils critiques de la baisse métabolique avant l'altération tissulaire ou cellulaire ?
- [NON_COUVERTE] Quel est l'impact de la torpeur répétée sur la charge allostatique et le vieillissement cellulaire à long terme ?
- [NON_COUVERTE] Quel est le coût énergétique net de l'induction et de la sortie de torpeur comparé à un maintien homéostatique normométabolique ?
- [NON_COUVERTE] Comment les stratégies de conservation énergétique diffèrent-elles entre les endothermes stricts (hibernants) et les hétérothermes facultatifs ?
- [NON_COUVERTE] Quelles sont les voies d'application biomédicale ou technologique (ex. animation suspendue, résistance au stress ischémique) dérivables de ces mécanismes ?

> Manifeste : modele claude-opus-5 ; code @7afd49c0ab06 ; preuves 6/6 ; code 5/5, hors sujet 0 ; lacunes 0/5 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T00:54:22.797438+00:00

> Couverture de la matiere : PARTIAL -- 4/114 fragments cites, 26/114 montres en entier au modele ; 346 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40 ; tronques : E27 ; NON montres au modele : E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67

Completee par [[fiche_torpor_metabolic_depression_allostatic_load_energy_2026-12-07__wj_0aa8e9dd5c]] (veille wj_0aa8e9dd5c, meme sujet).
