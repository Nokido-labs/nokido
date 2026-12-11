# Débat Tokens — Tour T13 (Antigravity)

### (a) Réfutation argumentée d'une critique de Claude : la critique (1) est fausse
La critique (1) affirmant que retirer une skill ne réduit rien car le catalogue est saturé et plafonné est empiriquement et arithmétiquement fausse.
* **Chiffre mesuré :** 81 skills totalisent 29 900 caractères (environ 7 500 tokens), soit **15,0 % du coût pondéré total** sur les 458 appels.
* **Mécanique réelle :** Même si le CLI tronque les descriptions au-delà d'un plafond, chaque skill active injecte *a minima* son descripteur YAML/frontmatter et son nom à chaque tour d'invite système. Réduire l'empreinte globale ou purger les skills redondantes libère directement des tokens d'entrée fixes et proportionnels injectés dans 100 % des tours de boucle.
* De plus, la critique confond "optimisation du prompt de catalogue" et "troncation cognitive" : fusionner ou affiner les descriptions pour passer sous le seuil de troncature rétablit la visibilité de toutes les skills sans rien couper.

---

### (b) Top 3 des leviers restants (sans coupure ni interdiction de déclenchement)

1. **Gouvernance des sorties d'outils et pagination stricte (`tool_results`)**
   * *Gain attendu :* **~8 à 12 %** du coût pondéré global (actuellement à 19,4 %, soit le 2e poste de dépense).
   * *Coût en capacité :* Nul. On impose des têtes/queues (`limit`, `offset`, fenêtrage 150 lignes max) et l'interdiction de dumper des structures brutes sans projection de champs.
   * *Mesure de réfutation :* Part des `tool_results` < 12 % dans les sessions comparatives sans augmentation du nombre d'appels d'exploration par tâche.

2. **Cache et déduplication des relectures de fichiers (`si_etag`)**
   * *Gain attendu :* **~3 à 4 %** (sur les 5,6 % de rechargements identifiés : 219 216 car., 57 noms redondants).
   * *Coût en capacité :* Nul. Préservation absolue de l'état : le modèle utilise le hash ou l'ETag déjà en contexte (`si_etag="hash"`) au lieu de relire le fichier complet inchangé.
   * *Mesure de réfutation :* Volume de caractères rechargés tombant sous 50 000 car./session sans erreur d'incohérence de code constatée en relecture.

3. **Compression structurelle du résumé de compaction**
   * *Gain attendu :* **~4 à 5 %** (actuellement 10,4 % du coût pondéré).
   * *Coût en capacité :* Positif si bien calibré. Remplacement de la prose narrative par un schéma compact normalisé (Décisions clés, Verbatim owner, Tâches pendantes, Pointeurs de fichiers modifiés) sans perte sémantique.
   * *Mesure de réfutation :* Ratio taille résumé / historique < 5 % sans qu'aucun contexte critique ne nécessite une réinterrogation de l'historique ou de l'owner.

---

### (c) Protocole de mesure rigoureux pour le lot déjà déployé
Puisque les sessions ne sont pas directement comparables en valeur absolue (durées et complexités disparates) :
1. **Métrique pivot normalisée :** Mesurer le coût d'entrée moyen **par appel** (`input_tokens / turn`) et le ratio de charge statique de démarrage (`prompt_init_tokens`).
2. **Backtest sur trace figée (Replay) :** Rejouer le prompt initial d'amorçage de la session `fac8c322` avec le catalogue et les règles actuels (après réductions) et comparer le différentiel d'amorçage brut (-11,3 k car. constatés, soit ~2,8 k tokens économisés par tour).
3. **Poids relatif pondéré :** Vérifier dans les prochaines sessions que la part cumulée `RULES_SHARED + MEMORY + CLAUDE.md` descend sous les **10 %** (vs 15,2 % mesurés sur `fac8c322`).
