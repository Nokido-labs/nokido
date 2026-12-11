# Banc SNN shadow — le SNN predit-il la pression RAM mieux qu'une regle ? (2026-11-15)

Script : `tools/banc_snn_shadow.py` (lecture seule, rejouable ; aucun regulateur ni service touche, pas de RAGEngine, pas de balayage de `embeddings.db`). Sonde des champs : `tools/banc_snn_shadow_probe.py`.

## Donnees et protocole
- Serie : `read_vitals_history` entiere, 14 976 echantillons, pas median 15,2 s, ~5,2 j. ram_max 99,9 %.
- Split TEMPOREL 60/40 : train 8 986 ech. (3,24 j), test 5 990 ech. (1,97 j). Parametres choisis sur le train seul ; chiffres du tableau = TEST seul. Le score 12/12 et les metriques de l'ancien training set ne sont pas reutilises.
- Episode = suite de ram_pct > seuil, fusionnee si trou <= 300 s. « Vu » = alarme dans [debut-H, debut). Avance = debut - premiere alarme. FP = alarme hors episode et sans debut d'episode dans les H s suivantes. Refractaire identique pour tous : 60 s.
- Choix de parametres, identique pour A/B/D-tune : parmi les reglages dont le rappel train >= 90 % du meilleur, celui qui a le moins de FP/j.
- Retro-join (`tools/forge_vitals_retro_join.py`) : NON utilise. La serie vitals contient deja hth/hhd/ln/lp95/swp…, mais je n'ai pas rejoue la jointure ; B ne se sert que de ram_pct, sa pente sur 5 min et ram_free_gb.

## Resultats (TEST)
| Question | Concurrent | Param (choisi sur train) | Episodes vus | Avance moy. | FP/jour |
|---|---|---|---|---|---|
| Q1 >85 % en 30 s (39 ep.) | A seuil statique | ram >= 76 % | 5/39 | 15,3 s | 246,6 |
| | B enrichi (niveau+pente+libre) | 76 %, sans filtre pente/libre | 5/39 | 15,3 s | 246,6 |
| | C regulation_proposer | ILLISIBLE | – | – | – |
| | D SNN prod, gain 32 fige (ref 85 %) | – | 0/39 | – | 0,0 |
| | D SNN LIF regle (gain 64, ref 80 %) | train | 14/39 | 15,6 s | 80,3 |
| Q2 >95 % en 2 min (1 ep. test, 10 train) | A | >= 81 % | 1/1 | 30,4 s | 171,3 |
| | B | 80 %, pente >= 0,5 pt/min | 1/1 | 30,4 s | 107,8 |
| | C | ILLISIBLE | – | – | – |
| | D prod gain 32 | – | 1/1 | 30,4 s | 32,5 |
| | D LIF regle (gain 64, ref 80 %) | train | 1/1 | 30,4 s | 222,7 |
| Q3 eviction llama sure 5 min | A/B/C/D | – | ILLISIBLE | – | – |

Contexte (autre question, non comparable) : seuil statique 16/16, 1 397 s, 6,14 FP/j ; LIF gain 32 16/16, 1 376 s, 4,57 FP/j — detresse `ram_free < 1,5 Go`, horizon 3 600 s.

## Pourquoi C et Q3 sont ILLISIBLES
- C : `tools/forge_regulation_proposer.py` existe mais PROPOSE une politique d'eviction (seuils evict/wake) pour l'etat courant ; il n'emet aucune prediction de pression. Le forcer en predicteur serait lui inventer une sortie.
- Q3 : aucun champ de la serie ne dit « llama evince » (pas de q8091 renseigne, seulement `top` 3 plus gros processus). Sans verite terrain, pas de mesure ; je n'ai pas fabrique de proxy.

## Verdict
- Q1 : sur ce test, le LIF REGLE (gain 64, ref 80 %) voit 14/39 contre 5/39 pour A et B, avec 3x moins de FP/j (80 contre 247). C'est mesurable et dans le sens SNN. Mais : (1) il est regle sur un abaissement de reference (80 % au lieu de 85 %) — on peut dire que c'est « un seuil bas + memoire », pas une prediction ; (2) le SNN prod tel que deploye (gain 32, ref 85 %) ne voit RIEN a ce horizon (0/39), puisqu'il tire apres le franchissement ; (3) B (pente, memoire libre) n'ajoute rien a A sur le train : la regle enrichie degenere en A.
- Ce que le SNN apporte : de la sobriete (hysteresis/duree d'integration), pas de l'avance : toutes les avances sont de 15 a 30 s, soit 1 a 2 pas d'echantillonnage. A l'horizon 30 s, aucun concurrent n'est utilisable pour agir ; 34/39 episodes (A) ou 25/39 (D) arrivent sans signe annonciateur.
- Q2 : un seul episode en test → aucune conclusion statistique. Train : 10 episodes, rappel 9/10 pour A, B et D tune.
- Verdict global : AVANTAGE MESURE mais modeste et non demontre comme predictif (Q1), NON TRANCHE (Q2, Q3, C). Pas de raison d'en faire un regulateur. Recommander : garder le SNN en shadow.

## Limites
- 5,2 j seulement dans `vitals_history` (rotation), 1,97 j de test, 39 episodes correles entre eux (rafales). Intervalles de confiance non calcules ; la difference 14 vs 5 n'est pas testee statistiquement.
- A est regle sur une grille de 40 valeurs, B 285, D 35 : D a plus de degres de liberte que A (gain, ref), ce qui peut flatter D. Pas de validation croisee temporelle multiple.
- Le pas d'echantillonnage (15 s) borne l'avance mesurable pour H = 30 s.
- Le LIF est une reimplementation scalaire de `snn.Leaky` (beta 0,95, seuil 1, reset par soustraction) sur l'entree `max(0, ram/100 - ref) * gain` : ce n'est pas le tenseur torch de prod.
- B n'utilise pas idle/conns/chains/pressure (le retro-join n'a pas ete rejoue) ; le banc ne conclut donc pas sur la regle « enrichie » telle que la consigne la decrivait.
- Le test est sur les 40 % les plus recents ; il n'y a pas d'inversion train/test.

{"intent":"OK_DONE","pointer_ref":"docs/rapports/banc_snn_shadow_20261115.md"}
