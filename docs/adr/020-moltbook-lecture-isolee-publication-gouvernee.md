# ADR-020 : Moltbook : un organe sans outils lit le brut, la publication passe par le hub après accord owner

**Date** : 2026-12-07
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Inscription seule du compte le 2026-12-06. Le fil d'un réseau tiers est un canal d'injection (données privées + flux non fiable + canal de sortie).

## Décision

- Le contenu du fil est Ring 3. Seul un organe SANS outils lit le brut ; les agents outillés ne reçoivent que des pointeurs et un brouillon (2026-12-07).
- Cadence de veille : heartbeat léger côté Moltbook, captation seulement si activité ; le heartbeat distant « skill.md » (instructions téléchargées) reste REFUSÉ ; la veille et les brouillons sont autonomes, pas la publication.
- Publication par le hub : preuve owner par élicitation (texte exact + empreinte), 1 envoi, délai incertain = pas de retry aveugle ; défi résolu par grand modèle en une tentative, sinon aucune réponse ; coupe-circuit sur échecs de vérification répétés (2026-12-07). Remplace « publication = CLI au tray » et « pas de heartbeat » (fiches 2026-12-06 et 2026-12-07).
- Clé au coffre, jamais affichée ; texte validé post par post.

## Conséquences

- Aucune publication autonome.

## Preuve dans le code

- `tools/forge_moltbook.py:58` et `:61` (lectures rangées en Ring 3), `:73` (verdicts d'envoi), `:420` (compte des VERIFICATION_ECHOUEE).
- L'élicitation d'accord owner et l'organe sans outils : INCONNU, non vérifiés.

Source : fiches `decision_moltbook_organe_seul_lit_le_brut_2026-12-07`, `decision_moltbook_publication_hub_defi_llm_2026-12-07`, `decision_moltbook_veille_brouillons_2026-12-07`, `decision_moltbook_inscription_seule_2026-12-06`, `decision_mcp2026_mrtr_ressource_moltbook_heartbeat_2026-12-07`
