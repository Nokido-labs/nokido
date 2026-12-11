# Fiche Pipeline B — Fondations de l'ingénierie morphogénétique (2026-11-25)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Veilles : `wj_57d1b3c25d` (bibliographie owner, 6 URL, 3 retenues, 40 fragments lus) ; Levin `wj_beb8d1c3a6`,
`wj_486ad738a6` (recherche thématique : 1 puis 0 source retenue).

## 1. PATTERNS

| Motif | Source |
|---|---|
| Morphogenèse = règles locales + forme cible ; la régénération ramène vers le point de consigne anatomique | Doursat et al. 2013 ; Levin TAME 2022 (références owner) |
| Réaction-diffusion : motifs stables issus de deux morphogènes (activateur/inhibiteur) | Turing 1952 |
| Développement génératif (L-systèmes) : un génome compact déroule une forme complexe | Prusinkiewicz & Lindenmayer, algorithmicbotany.org |

## 2. NOKIDO_EXISTING

- Fiche antérieure : mémoire `veille_lessons_morphogenese_autopoiese_2026-06-25`.
- Activateurs/inhibiteurs déjà présents : hormones (`app/forge_endocrine.py`), porte d'intention (`app/forge_intention_gate.py`),
  admission par lourdeur (`app/forge_lane_admission.py`).
- Forme cible partielle : census `sandbox/workspace/organ_map_full.json` (20,9 j), `tools/hook_integrity_check.py`.
- Constat mesuré 25/11 : 85 `app/agent_*` dont 4 fichiers sur 6 identiques (préformationnisme).

## 3. EVIDENCE

| Élément | Niveau |
|---|---|
| Duplication app/agent_* | MEASURED 2026-11-25 (git ls-tree) |
| Page Royal Society ingérée = page « Performing security verification » (captcha), pas l'article | MEASURED (pollution) |
| Apport d'un calcul d'écart forme cible / forme observée | HYPOTHÈSE |

## 4. GAPS

- Pas de calcul d'écart à la forme cible ; census périmé ; pages captcha ingérées comme contenu.

## 5. MINIMAL_EXPERIMENT

- Chantiers phase 1 lancés le 25/11 (choix owner) : blastème, morphologie cible, canalisation — rapports de mesure sous
  `docs/morphogenese/`.

## 6. NR

- Une page de vérification anti-robot n'est jamais ingérée comme contenu (signature « Performing security verification »).

## 7. DECISION

- Choisi par l'owner le 25/11 : ouvrir blastème + morphologie cible + canalisation en mesure d'abord. Proposé : marquer
  [PERIME] les fragments captcha (`tools/forge_veille_depollute.py`) et poser le NR anti-captcha.
