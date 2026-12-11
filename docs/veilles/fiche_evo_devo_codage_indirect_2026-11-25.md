# Fiche Pipeline B — Evo-devo et codage indirect (2026-11-25)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Veilles : `wj_eb3c65f17c` (40 fragments lus), `wj_d4a6f7687a`, `wj_1e3d9ca1e7`.

## 1. PATTERNS

| Motif | Source |
|---|---|
| HyperNEAT : un CPPN (codage indirect) produit la connectivité ; la régularité du motif se transmet à tout le réseau | arXiv 1312.5355 |
| Revue des variantes (adaptive, ES-HyperNEAT) : le codage indirect gagne quand le problème a de la régularité géométrique | arXiv 2303.04150 |
| Muter le générateur plutôt que l'objet : un changement de règle se propage de façon cohérente | synthèse des deux |

## 2. NOKIDO_EXISTING

- NEAT déjà ingéré en RAG (`CodeReclaimers/neat-python`, 21 sources) ; aucun module Nokido ne l'utilise (balayage 25/11 :
  outils « neat » = correspondances floues).
- La boucle d'évolution du banc privé (`tools/forge_takehome_evolution.py`) mute le TEXTE d'un fichier aplati, pas un
  générateur : codage direct.

## 3. EVIDENCE

| Élément | Niveau |
|---|---|
| Fragments evo-devo lus (40) | MEASURED 2026-11-25 |
| Boucle actuelle en codage direct (patchs SEARCH/REPLACE) | MEASURED (code) |
| Gain d'un codage indirect sur le banc privé | HYPOTHÈSE |

## 4. GAPS

- Le générateur paramétré du meilleur candidat n'est pas dans le dépôt : impossible de muter des règles.
- `attentionagent.github.io` ingéré vide (page JavaScript) : source à marquer [PERIME].

## 5. MINIMAL_EXPERIMENT

- Reconstruire le générateur du meilleur candidat, puis comparer 20 mutations de règles vs 20 patchs texte : taux
  d'application, taux de correction, meilleur score du banc.

## 6. NR

- Le générateur reconstruit reproduit à l'identique le candidat de référence (même empreinte de sortie).

## 7. DECISION

- Proposé : reconstruire le générateur avant toute nouvelle campagne de la boucle. Décision owner en attente.
