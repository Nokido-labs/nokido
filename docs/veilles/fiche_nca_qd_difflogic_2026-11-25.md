# Fiche Pipeline B — NCA, qualité-diversité, portes logiques différentiables (2026-11-25)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Veille : `wj_cd5142b8a3` (bibliographie owner, 13 URL, 9 retenues, 40 fragments lus).

## 1. PATTERNS

| Motif | Source |
|---|---|
| MAP-Elites : illuminer l'espace des solutions par une grille de caractéristiques plutôt qu'un optimum unique | arXiv 1504.04909 |
| Portes logiques différentiables : apprendre par gradient puis compiler en opérations bit à bit | arXiv 2210.08277, Felix-Petersen/difflogic |
| NCA : règles locales apprises qui croissent et se régénèrent | distill.pub growing-ca, google-research/self-organising-systems |

## 2. NOKIDO_EXISTING

- En base : pycma (13 sources), difflogic (15), MAP-Elites via OpenEvolve (39) ; aucun module Nokido ne les utilise.
- La boucle du banc privé n'a ni grille de diversité ni archive (voir `fiche_recherche_evolutive_llm_2026-11-25.md`).

## 3. EVIDENCE

| Élément | Niveau |
|---|---|
| 9 sources retenues sur 13 | MEASURED 2026-11-25 |
| arXiv 1504.04909 ingéré avec le gabarit de page (« Report GitHub Issue ») | MEASURED (bruit) |
| Pertinence de difflogic pour un noyau entier (non différentiable en cycles) | HYPOTHÈSE faible |

## 4. GAPS

- Pas d'archive qualité-diversité ; difflogic non applicable directement au compte de cycles (discret).

## 5. MINIMAL_EXPERIMENT

- Mutualisé avec l'archive MAP-Elites de la fiche recherche évolutive (une seule expérience, pas deux systèmes).

## 6. NR

- Le gabarit arXiv (« Report GitHub Issue », « Skip to main content ») est retiré avant découpage.

## 7. DECISION

- Proposé : MAP-Elites oui (mutualisé), NCA et difflogic gardés en connaissance, sans chantier. Décision owner en attente.
