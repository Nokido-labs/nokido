## PATTERNS
- On utilise les prédictions d'un modèle déjà entraîné pour estimer les défauts d'un jeu de données, sans modifier le code de modélisation.
- Les labels suspects sont détectés à partir de deux entrées seulement, les données et leurs labels, avec n'importe quel classifieur.
- Le cycle data-centric suit quatre étapes : entraîner, diagnostiquer le jeu, le corriger, réentraîner le même modèle, puis évaluer sur des données nettoyées.
- Un score global de santé du jeu agrège les problèmes de chaque classe.
- La méthode est la même pour plusieurs tâches : classification, régression, détection d'outliers et labels venant de plusieurs annotateurs.
- Les labels bruités sont détectés par confident learning.

## NOKIDO_EXISTING
- [OBSERVED] Nokido évalue la qualité du code par un score heuristique de 0 à 100 : syntaxe, docstrings, blocs except et marqueurs TODO/FIXME. Il ne note pas la qualité des données ni des labels (source: app/forge_code.py:1157) (code: C1 @eff4ed995d2b)
- [OBSERVED] La porte qualité est définie par la classe QualityGate (source: app/forge_quality_gate.py:50) (code: C2 @eff4ed995d2b)
- [UNKNOWN] Un échec de la porte qualité lève l'exception QualityGateError (source: app/forge_quality_gate.py:46) (code: C3 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [OBSERVED] La synchronisation des jeux de données est portée par la classe DatasetSync (source: app/forge_dataset_sync.py:653) (code: C4 @eff4ed995d2b)
- [UNKNOWN] Chaque source synchronisée est identifiée par une empreinte calculée dans _src_hash (source: app/forge_dataset_sync.py:67) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [OBSERVED] Le niveau de confiance d'une ingestion RAG dépend de son IntegrityRing (sovereign, gold, verified, draft ou raw), pas d'une mesure sur son contenu (source: app/forge_integrity.py:102) (code: C6 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] cleanlab utilise les modèles existants pour estimer les problèmes d'un jeu de données (preuve: E1)
- [DECLARED] find_label_issues trouve les problèmes de labels à partir des données et des labels (preuve: E6)
- [DECLARED] cl.fit entraîne une version du modèle plus fiable sur des données bruitées (preuve: E7)
- [DECLARED] health_summary quantifie les problèmes par classe et la qualité globale du jeu (preuve: E9)
- [DECLARED] Le flux recommandé : entraîner, diagnostiquer et améliorer le jeu, réentraîner le même modèle (preuve: E2)
- [DECLARED] cleanlab s'appuie sur le confident learning, publié au JAIR en 2021 (preuve: E9, E10)
## GAPS
- [UNKNOWN] Pas de détection de labels erronés dans les jeux synchronisés (recherche: find_label_issues; label_quality_score dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de score de santé par classe pour un jeu de données (recherche: health_summary; confident_joint dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de détection d'exemples hors distribution dans les ingestions (recherche: OutOfDistribution; ood_score dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Écrire un script hors ligne en lecture seule, `tools/forge_label_audit_probe.py`. Il exporte un échantillon labellisé produit par DatasetSync, en s'arrêtant si aucun champ de label n'existe.
- Calculer les probabilités prédites par validation croisée avec un classifieur local léger (scikit-learn), puis appeler `cleanlab.filter.find_label_issues`.
- Mesures : taux d'exemples signalés et précision obtenue en relisant à la main 20 exemples signalés.
- Seuil : si la précision manuelle est d'au moins 50 %, proposer un contrôle consultatif dans QualityGate. En dessous, classer A_ECARTER.
- Aucune écriture dans les jeux, aucun appel réseau, dépendance cleanlab isolée dans un environnement à part.

## NR
- Le script ne modifie ni les fichiers sources de DatasetSync ni les empreintes `_src_hash` : comparer les empreintes avant et après exécution.
- QualityGate garde le même comportement tant que le contrôle reste consultatif : les tests existants de la porte qualité doivent passer sans changement.
- Si aucun label n'existe, le script s'arrête proprement avec un code explicite, sans exception non gérée.

## DECISION
valeur: EXPERIENCE
- Veille wj_47329ccad5 (cleanlab, qualité des labels data-centric). Nokido note la qualité du code et la confiance par ring, mais rien ne mesure la qualité des labels de ses jeux de données.
- On ne sait pas si les jeux de DatasetSync contiennent des labels exploitables. L'expérience minimale tranche avant toute intégration.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme mathématique sous-jacent de Cleanlab pour détecter et corriger automatiquement les erreurs d'étiquetage à grande échelle ? (affirmations: 1, 6)
- [NON_COUVERTE] Quelles sont les conditions requises en termes de volume de données, de type de modèle et de qualité des prédictions probabilistes pour garantir l'efficacité de Cleanlab ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de Cleanlab face à des bruits d'étiquetage non aléatoires ou à forte ambiguïté sémantique ?
- [NON_COUVERTE] Quel est le coût de calcul induit (complexité temporelle et spatiale) par l'utilisation de Cleanlab sur un pipeline d'entraînement existant ?
- [NON_COUVERTE] Comment Cleanlab se compare-t-il aux autres approches de nettoyage de données (apprentissage actif, rejection sampling, réseaux de correction de bruit) ?
- [NON_COUVERTE] Dans quel scénario d'application industrielle (NLP, vision par ordinateur, séries temporelles) l'intégration de Cleanlab offre-t-elle le meilleur retour sur investissement opérationnel ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 4/6, hors sujet 0 ; lacunes 0/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:02:43.764872+00:00

> Couverture de la matiere : COMPLETE -- 6/14 fragments cites, 14/14 montres en entier au modele ; non cites : E3, E4, E5, E8, E11, E12, E13, E14
