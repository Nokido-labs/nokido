# Fiche Pipeline B — Automates cellulaires rapides : HashLife, bit-packing, réaction-diffusion (2026-11-25)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Veille : `wj_f4b82db1df` (bibliographie owner, 5 URL, 2 retenues, 17 fragments lus).

## 1. PATTERNS

| Motif | Source |
|---|---|
| Simulation réaction-diffusion rapide sur grilles et maillages (OpenCL) | GollyGang/ready |
| Automates continus multi-canaux à noyaux FFT | Chakazul/Lenia |
| HashLife (quadtree canonisé + mémoïsation), bit-packing SIMD | Golly, lifelib (références owner, non retenues au crawl) |

## 2. NOKIDO_EXISTING

- « cellular_automat » ABSENT de toutes les surfaces Nokido (balayage 25/11) : aucun code ni fiche.
- Mémoïsation et caches présents ailleurs (`app/forge_cache.py`), sans lien avec les automates.

## 3. EVIDENCE

| Élément | Niveau |
|---|---|
| 2 sources sur 5 retenues ; golly, lifelib (gitlab) et betse (gitlab) non retenus | MEASURED 2026-11-25 |
| Extraits GitHub réduits à des balises (README peu exploitable) | MEASURED (17 fragments) |
| Utilité pour Nokido ou le banc privé | NON DÉMONTRÉE |

## 4. GAPS

- Les dépôts gitlab ne passent pas au crawl ; les README GitHub rendent peu de texte.

## 5. MINIMAL_EXPERIMENT

- Aucune : pas de besoin identifié dans Nokido. Garder comme connaissance.

## 6. NR

- Aucun (pas de chantier ouvert).

## 7. DECISION

- Proposé : classer en connaissance, sans chantier ; mesurer pourquoi gitlab échoue au crawl avant une prochaine veille. Décision owner en attente.
