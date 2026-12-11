# Fiche Pipeline B — Saturation d'égalité (e-graph) et superoptimisation (2026-11-25)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Veilles : `wj_fbbc32d7ad` (e-graph, 546 ingérés, 40 fragments lus), `wj_134ac3e6ad`, `wj_17bccd8548` ;
superoptimisation `wj_2c0273df95`, `wj_4b94ad3280`, `wj_10876b7e27` (sources déjà en base, rien de neuf au 2e passage).

## 1. PATTERNS

| Motif | Source |
|---|---|
| EqSat : représenter de façon compacte tous les programmes équivalents dans un e-graph, n'engager le choix qu'à l'extraction par coût minimal | arXiv 2604.17364 |
| Ruler : INFÉRER automatiquement un petit jeu de règles de réécriture générales à partir d'une grammaire et d'un interpréteur, par e-graph | arXiv 2108.10436 |
| Explosion de l'e-graph : la saturation doit être bornée et guidée (« foresight ») pour rester exploitable | CC 2026, jonathanvdc.github.io |

## 2. NOKIDO_EXISTING

- Aucun moteur e-graph dans le code : la reconnaissance du 25/11 (`forge_deep_explore`, motif egraph|EGraph) ne rend que
  `app/forge_graph_*` (graphe de CODE, PPR, Graph-RAG), sans rapport.
- Superoptimisation : instrument de soif `app/forge_soif_instruments_prives.py::z3_superopt` (lit TROUVE / IMPOSSIBLE /
  INCONNU par fenêtre) ; preuves Lean `formel/` ; aucun générateur de règles.
- Une recherche Z3 par fenêtres (délégation AGY du 25/11, banc privé) a prouvé des fenêtres serrées : le gain ne peut venir
  que d'une restructuration multi-étages, exactement le terrain de l'EqSat.

## 3. EVIDENCE

| Élément | Niveau |
|---|---|
| Fragments EqSat/Ruler lus par le digest (40) | MEASURED 2026-11-25 |
| Absence de moteur e-graph dans Nokido | MEASURED (reconnaissance locale) |
| Gain réel de l'EqSat sur un noyau VLIW | HYPOTHÈSE |

## 4. GAPS

- Pas de moteur EqSat ; pas d'inférence de règles ; pas de modèle de coût par moteur matériel pour l'extraction.

## 5. MINIMAL_EXPERIMENT

- egglog (Python) dans le bac, sur une fonction pure UInt32 de 10-15 ops : règles écrites à la main puis règles inférées à
  la Ruler ; mesurer ops avant/après et prouver chaque règle par Z3. Banc privé, aucun envoi externe du noyau.

## 6. NR

- Toute forme extraite annoncée plus courte porte sa preuve Z3 d'équivalence ; une règle non prouvée est refusée.

## 7. DECISION

- Proposé : piste EqSat + inférence de règles (Ruler) pour le banc privé, via la tâche e-graph en cours ; aucune adoption
  d'egglog en dépendance du dépôt sans revue de sécurité. Décision owner en attente.
