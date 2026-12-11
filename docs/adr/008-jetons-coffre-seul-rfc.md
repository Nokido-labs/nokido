# ADR-008 : Jetons clients au coffre seul, conformes aux RFC OAuth

**Date** : 2026-10-24
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Un exécutant a lu des configs de clients en clair (jetons Bearer partis chez un fournisseur). Une copie de jeton entre surfaces a ensuite été constatée (2026-11-21). Un jeton non lié à sa surface se copie ; un consentement sans échéance vaut indéfiniment.

## Décision

- Plus aucun jeton ni clé en clair dans les configs clients : schéma hybride (injection depuis le coffre au lancement + trousseau pour l'usage direct d'un CLI par l'owner) ; ne jamais casser cet usage direct (2026-10-24).
- Conformité RFC : 6750, 8693 (échange de jeton), 9449 (DPoP), 9700 ; toute évolution OAuth/MCP cite ses RFC et un test par exigence (2026-11-21).
- Identité de service des jobs du bac : RFC 8693 + DPoP, portées minimales mesurées par appelant, `trusted_script` jamais accordé depuis le bac (2026-10-30).
- Ponts inter-LLM : certifiés seulement.

## Conséquences

- Les portées sont contrôlées dans la garde du hub.
- La rotation des jetons reste un geste de l'owner.

## Preuve dans le code

- `app/forge_token_exchange.py:140` : contextvar `PORTEES_REQUETE` partagé entre les noms d'import.
- `app/forge_hub_gate.py:174` : lecture des portées par la garde.
- `app/forge_secrets.py:5` : priorité coffre machine (DPAPI) avant WCM, `Nokido.env` pour les réglages seuls.
- DPoP et ponts certifiés : INCONNU, non recherchés.

Source : fiches `decision_jetons_coffre_seul_rfc_cloisonnement_2026-10-24`, `decision_cle_vibe_hybride_2026-10-24`, `decision_option_b_rfc8693_portees_2026-10-30`, `decision_secu_oauth_rfc_quatre_lots_2026-11-21`
