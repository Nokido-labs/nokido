# ADR-006 : La GUI n'affiche jamais une donnée inventée (live-only, tranche verticale)

**Date** : 2026-08-21
**Statut** : Acceptée — non câblée
**Auteur** : Claude (rattrapage depuis la fiche owner)

## Contexte

Doctrine collée par l'owner : la GUI ne doit jamais pouvoir afficher une donnée inventée. La fiche porte la date en texte (2026-08-21), son en-tête n'en a pas.

## Décision

- Zéro mock implicite : une tuile est `LIVE | DEGRADED | OFFLINE | ERROR`, jamais `catch → demoData` ; la détection statique de `demo/mock/fake/fixture/fallbackData/staticData` en chemin de prod fait échouer la CI.
- Une tuile n'est fonctionnelle que si le parcours UI → API → superviseur → service réel → UI est démontré.
- Contrat machine-readable par tuile ; gate « zéro tuile orpheline » (un ❌ bloque, pas de seuil) ; enveloppe de traçabilité par valeur affichée (value, source, timestamp, request_id, status).

## Conséquences

- Aucune tuile en mode démo ; la certification se fait par tranche verticale.

## Preuve dans le code

INCONNU — une recherche de `demoData|fallbackData` dans `app/` et `tools/` ne rend rien, mais aucun gate « tuile orpheline » n'a été trouvé non plus.

Source : fiche `decision_gui_live_only_certification_verticale`
