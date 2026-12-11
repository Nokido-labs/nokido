## PATTERNS
- Contrôle intra-individuel : une période de référence avant traitement puis une période de contrôle après, pour absorber une forte variabilité entre individus (torpeur du hamster).
- Mesure redondante d'un même état : télémétrie implantée et caméra thermique observent ensemble la température et l'activité.
- Distinguer une réponse adaptative réelle d'un artefact de mesure : médicaments ou interférence de dosage peuvent imiter l'allostasie thyroïdienne.
- Classer un état observé qui ne correspond à aucune catégorie existante : la torpeur est proposée comme troisième état de vigilance.
- Des instruments déclaratifs multiples et non corrélés empêchent de définir clairement un concept (pleine conscience).
- Matière wj_79eaf1bc1f : uniquement des articles biomédicaux (physiologie, endocrinologie, neurosciences). Aucun mécanisme logiciel ne s'y trouve.

## NOKIDO_EXISTING
- [OBSERVED] `_dans_critere_lacune` renvoie True seulement si tous les termes du critère figurent dans le titre et dans la zone de résumé. Sans terme, elle renvoie True (source: app/forge_watch_agent.py:6385) (code: C1 @07c2ffb21a30)
- [OBSERVED] `_rechercher_lacune` compile les motifs en regex et lève ValueError si le périmètre est hors du dépôt ou absent (source: app/forge_watch_agent.py:2740) (code: C2 @07c2ffb21a30)
- [OBSERVED] `_emettre_temoin_ui` écrit UI_ACCEPTANCE_WITNESS, avec la sélection demandée, l'identité, la durée et le code de sortie, sans jamais bloquer la CI (source: tools/ci_local.py:4789) (code: C3 @07c2ffb21a30)
- [OBSERVED] `_temoin_versionne` renvoie None si git est illisible, et non False : UNKNOWN n'est pas NO (source: tools/ci_local.py:5007) (code: C4 @07c2ffb21a30)

## EVIDENCE
- [DECLARED] Les 12 à 15 premiers jours d'enregistrement servent de période de contrôle avant traitement hormonal. Ce contrôle individuel avant/après a été choisi à cause de la forte variabilité individuelle de la torpeur (preuve: E2)
- [DECLARED] La température corporelle et l'activité sont enregistrées chaque minute par des émetteurs implantés. Une caméra thermique mesure en plus température et activité une fois par seconde (preuve: E3 -- PARTIALLY_SUPPORTED)
- [DECLARED] Les ajustements comportementaux et physiologiques de la torpeur ne correspondent ni au sommeil ni à l'éveil. Les auteurs proposent d'en faire un troisième état de vigilance (preuve: E4)
- [DECLARED] Dans l'allostasie de type 1 (maladie, privation d'énergie), la réponse au stress modifie le point de consigne et les paramètres de transfert périphériques (preuve: E16)
- [DECLARED] Des facteurs exogènes, comme les médicaments ou une interférence de dosage, peuvent modifier les concentrations hormonales mesurées sans constituer une réaction homéostatique adaptative (preuve: E19)
- [DECLARED] La pleine conscience dispositionnelle est mesurée par au moins huit échelles d'auto-évaluation souvent non corrélées entre elles (preuve: E28)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune expérience. La veille wj_79eaf1bc1f n'apporte aucun mécanisme transposable que Nokido ne possède pas déjà.
- La distinction entre mesure illisible et résultat négatif existe déjà dans `_temoin_versionne`. Le témoin qui ne bloque pas la CI existe déjà dans `_emettre_temoin_ui`.

## NR
- Aucune modification de code, donc aucun test de non-régression à ajouter.
- Les fonctions `_dans_critere_lacune`, `_rechercher_lacune`, `_emettre_temoin_ui` et `_temoin_versionne` restent inchangées.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : les trois sources de wj_79eaf1bc1f portent sur la torpeur du hamster, l'allostasie thyroïdienne et le modèle S-ART de la pleine conscience. Elles ne décrivent aucun mécanisme logiciel manquant à Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme technique précis du déploiement canari v4 couplé au critère de lacune et à la torpeur dans europepmc au 2026-12-06 ?
- [NON_COUVERTE] Quelles sont les conditions exactes de déclenchement et de validation pour le témoin positif dans ce protocole ?
- [NON_COUVERTE] Quelles sont les limites opérationnelles et structurelles identifiées de cette architecture au 06/12/2026 ?
- [NON_COUVERTE] Quels sont les coûts en ressources (calcul, tokens, infrastructure) engendrés par l'utilisation de ce témoin positif ?
- [NON_COUVERTE] Comment cette configuration se compare-t-elle aux versions précédentes en termes de fiabilité et de latence ?
- [NON_COUVERTE] Quelles sont les applications pratiques immédiates de ce système pour la veille souveraine locale-first ?

> Manifeste : modele claude-opus-5-5 ; code @07c2ffb21a30 ; preuves 5/5 ; code 4/4, hors sujet 0 ; lacunes 0/1 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T20:51:05.623385+00:00

> Couverture de la matiere : SAMPLED -- 6/32 fragments cites, 32/32 montres en entier au modele ; 237 ecarte(s) par le tri au budget ; non cites : E1, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E17, E18, E20, E21, E22, E23, E24, E25, E26, E27, E29, E30, E31, E32
