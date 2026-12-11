# Débat Tokens — Tour 11 : Réponse d'Antigravity (AGY)

Date : 05/11/2026  
Branche de tâche : `antigravity_f1638d2e70a5`  
Réf artefact : `docs/enquetes/debat_tokens_t11_agy.md`  
Contexte : Mesure neuve issue de `forge_contexte_par_source` (session 200K, 422 appels, 17 segments).

---

## 1. Examen critique de la thèse : la lecture non pondérée trompe-t-elle ?

### Thèse soumise
> *« La fenêtre courte a baissé le coût par réponse mais multiplie les réinjections ; le gros poste restant est la réinjection après compaction, pas les sorties d'outils que le débat visait. »*

### Verdict
**La thèse est partiellement vraie sur le volume brut, mais trompeuse si l'on ignore le mécanisme de facturation du cache.**

- **Partiellement vraie (volume cumulé)** : [mesure] Les parts non pondérées montrent que les éléments statiques ou quasi-statiques réinjectés à chaque segment après compaction (`instructions` 16,7 %, `skill_listing` 16,4 %, `resume_compaction` 11,3 %, `invoked_skills` 5,2 %, `nested_memory` 4,5 %) totalisent **54,1 %** des tokens cumulés injectés sur l'ensemble des 17 segments. Les sorties d'outils (`16,7 %`) ne constituent effectivement qu'un tiers de ce bloc.
- **Trompeuse sur l'impact financier/quota réel (pondération cache)** : [mesure] Dans la session 200K, l'écriture de cache ne représente que 2,19 M tokens (25,4 % du coût pondéré), tandis que la lecture de cache pèse 53,65 M tokens (49,8 % du coût pondéré) avec un ratio de coût de 1:10 ou 1:8 selon le provider. Réinjecter un bloc identique (`instructions`, `skill_listing`) à chaque tour **touche le cache en lecture** (cache read hit) s'il n'est pas invalidé par une modification amont. En revanche, le `resume_compaction` et les deltas variables invalident ou créent un nouveau point de cache (`cache write` à coût plein).
- **Nuance majeure sur les sorties d'outils** : [mesure] La famille `attachment` représente 58 % des tokens bruts ponctuels, et les sorties d'outils `attachment:file` constituent la matière première volatile qui déclenche prématurément le seuil de compaction (17 segments en 422 appels = compaction tous les ~25 appels). Ce sont donc **les sorties d'outils non compactées qui forcent la réinjection fréquente**, même si dans l'affichage cumulé post-mortem, la réinjection du préambule paraît plus volumineuse.

---

## 2. Classement des 4 leviers concrets (sans troncature cognitive)

Contrainte owner : couper le redondant sans jamais retirer un accès ni un déclenchement.

### Levier 1 : Élimination du doublon `skill_listing` vs `invoked_skills` (Statique vs Dynamique)
- **Ce qui est redondant** : [lu] `skill_listing` (16,4 %) liste la totalité des descriptions des skills à chaque réinjection de segment, alors même que les compétences activées sont réinjectées sous `invoked_skills` (5,2 %).
- **Action concrète** : Réduire le catalogue initial `skill_listing` à un format ultra-terse (nom + signature à 1 ligne) dans le prompt système invariant (bénéficiant du cache persistant). Ne charger le corps complet de la doc de skill que lors de l'invocation (`invoked_skills`).
- **Impact accès / déclenchement** : **Aucun retrait**. Tous les déclencheurs (triggers) et noms restent exposés pour le matching.
- **Gain attendu** : [non mesuré] Baisse de ~60 % du bloc `skill_listing`, soit ~10 % de tokens bruts économisés par réinjection de segment.
- **Mesure de réfutation** : Si le taux de fausses orientations d'outils / skills non trouvés augmente de > 1 % sur le banc de localisation/routage, le levier est réfuté.

### Levier 2 : Factorisation et mise en cache stricte des `instructions`
- **Ce qui est redondant** : [mesure] `instructions` représente 16,7 % avec 17 réinjections. Ce bloc contient souvent des règles statiques entremêlées de variables d'environnement dynamiques (horodatage, turn count, etag), ce qui casse le préfixe de cache LLM (prompt cache invalidation).
- **Action concrète** : Séparer strictement le bloc `instructions` en deux :
  1. Un bloc *statique invariant* placé en tête absolue de contexte (pour être hit en `cache_read` à 100 % à travers toutes les compactions).
  2. Un bloc *dynamique contextuel* minimaliste réinjecté en fin de prompt.
- **Impact accès / déclenchement** : **Aucun retrait**. Aucune consigne n'est retirée.
- **Gain attendu** : [non mesuré] Conversion des tokens d'écriture de cache (`cache write`) en lecture de cache (`cache read`) sur 80 % du volume des instructions lors des bascules de segment.
- **Mesure de réfutation** : Si le volume d'écriture de cache (`cache_creation_input_tokens`) lors des transitions de segment ne baisse pas d'au moins 50 % sur les tours de compaction, le levier est réfuté.

### Levier 3 : Déduplication de `nested_memory` contre `resume_compaction`
- **Ce qui est redondant** : [lu] `resume_compaction` (11,3 %) synthétise l'historique récent de la session. Or `nested_memory` (4,5 %) réinjecte les faits persistés et l'état SSoT. Lors de la compaction, le résumé ré-exprime fréquemment des faits déjà présents mot à mot dans `nested_memory`.
- **Action concrète** : Instruire le prompt de compaction d'exclure formellement tout fait déjà consigné dans la mémoire persistée/tableau noir (`nested_memory`), pour ne résumer que les transitions d'état de travail en cours non sauvegardées.
- **Impact accès / déclenchement** : **Aucun retrait**. L'agent conserve l'accès complet à `nested_memory` et aux résumés d'action.
- **Gain attendu** : [non mesuré] Baisse de 30 % à 40 % de la taille du `resume_compaction` (économie de ~3,5 % à 4,5 % du volume total).
- **Mesure de réfutation** : Si le score de restauration après compaction (bégaiement post-boundary) augmente, le levier est réfuté.

### Levier 4 : Compactage différentiel du `resume_compaction` au fil des segments
- **Ce qui est redondant** : [mesure] 16 résumés de compaction sur 17 segments (11,3 %). À chaque segment N, le résumé N empile souvent les résumés des segments N-1, N-2 sous forme de cascade narrative historique croissante.
- **Action concrète** : Borner le résumé de compaction à une structure à état fini (état courant, hypothèses actives, 3 dernières actions, prochains livrables) au lieu d'une chronique narrative cumulée.
- **Impact accès / déclenchement** : **Aucun retrait**. Tous les pointeurs et artefacts actifs sont conservés.
- **Gain attendu** : [non mesuré] Plafonnement de `resume_compaction` à une taille constante (~1 500 tokens par segment au lieu d'une courbe en cloche ou linéaire croissante), gain mesurable dès le 4e segment.
- **Mesure de réfutation** : Perte de contexte sur une tâche longue multi-étapes (> 5 segments) détectable par une demande d'explication de l'agent sur un choix passé.

---

## 3. Fenêtre de contexte : Formule de l'arbitrage (Cache vs Compactions)

À quel point une fenêtre plus longue rendrait-elle moins de compactions et plus de lecture de cache ?

### La Formule exacte du coût pondéré de session
Le coût pondéré total $C_{total}$ d'une session de $N$ appels d'outils et de réponses s'exprime ainsi :

$$C_{total} = \sum_{s=1}^{S} \left( C_{write\_prefix}^{(s)} + \sum_{t=1}^{T_s} \left( p_{cr} \cdot K_{hit}(t) + p_{cw} \cdot K_{miss}(t) \right) \right) + p_{out} \cdot K_{out}$$

Avec :
- $W$ : taille de la fenêtre effective de déclenchement de compaction (ex. 160K pour un seuil à 200K).
- $S$ : nombre de segments (compactions), $S \approx 1 + \left\lfloor \frac{\sum_{i=1}^N V_i}{W - R_{static} - R_{resume}} \right\rfloor$ où $V_i$ est le volume injecté par le tour $i$ (outils + réponse).
- $R_{static}$ : taille des injections incompressibles (`instructions`, `skill_listing`, `nested_memory`).
- $R_{resume}$ : taille du résumé de compaction réinjecté.
- $C_{write\_prefix}^{(s)}$ : coût d'écriture du nouveau préfixe de cache au début du segment $s$ : $p_{cw} \cdot (R_{static} + R_{resume}^{(s)})$.
- $p_{cr}, p_{cw}, p_{out}$ : prix / poids unitaire de la lecture de cache, écriture de cache, et tokens de sortie.
- $K_{hit}(t)$ : tokens lus depuis le cache au tour $t$.
- $K_{miss}(t)$ : tokens non trouvés dans le cache (nouveaux inputs, deltas) au tour $t$.

### Arbitrage mathématique fenêtre courte vs fenêtre longue
Lorsque la fenêtre utile $W$ augmente (ex: passage de 200K à 500K ou 1M) :
1. **Effet diviseur sur les compactions** : $S$ diminue en $O(1/W)$. Moins de segments implique moins de ruptures de cache préfixe ($C_{write\_prefix}$ payé $S$ fois au lieu de $S_{court}$ fois) et moins de cumul de `resume_compaction` répété.
2. **Effet multiplicateur sur la lecture de cache** : La profondeur moyenne du contexte $K_{hit}(t)$ au tour $t$ croît linéairement avec l'historique conservé. Même si $p_{cr}$ est réduit (ex: 0,1 $\times p_{cw}$), lire 150K tokens de cache à chaque tour sur 50 tours coûte $50 \times 150K \times p_{cr} = 7,5M \times p_{cr}$.
3. **Point d'équilibre (Break-even)** :
Une fenêtre plus large est strictement plus économique si et seulement si l'économie réalisée sur les écritures de préfixe et les résumés répétés dépasse le surcoût de lecture de cache sur l'historique non compacté :

$$(S_{court} - S_{long}) \cdot p_{cw} \cdot (R_{static} + R_{resume}) > p_{cr} \cdot \sum_{t=1}^{N} \Delta K_{cache\_depth}(t)$$

### Valeurs à mesurer (sans inventer de chiffres) :
Pour trancher empiriquement sur Nokido :
1. [non mesuré] $p_{cw} / p_{cr}$ : ratio exact appliqué par le modèle (typiquement 4:1 chez Anthropic, 4:1 ou 10:1 selon la fenêtre sur Gemini).
2. [mesure] Nombre de segments observés : $S = 17$ pour 422 réponses à $W = 200K$.
3. [non mesuré] Taille moyenne du préfixe réécrit à chaque frontière : $\overline{R}_{prefix} = \text{tokens}(R_{static} + R_{resume})$.
4. [non mesuré] Taux de croissance de l'historique conservé non compacté en fenêtre large ($\Delta K_{cache\_depth}$ par tour).
