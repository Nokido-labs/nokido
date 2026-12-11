# ADR-024 : Les items de roadmap parlent un schéma M2M unique (`roadmap_item`)

**Date** : 2026-10-24
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis la fiche owner)

## Contexte

Les items étaient en prose libre ; le « reste » s'écrivait de cinq façons, et l'arbre de reste rendait vide sur des items à reste réel.

## Décision

Un canal `roadmap_item` (état, prio, titre, fait[], reste[], preuve{sha,nr}, bloque_par, decision_owner) dans `config/m2m_intents.json`, validé à l'écriture par le protocole M2M existant (pas de système parallèle). Validation d'abord en observation, puis `NOKIDO_ROADMAP_SCHEMA=enforce` sur décision owner. Migration tolérante : le texte d'origine est conservé, l'illisible n'est jamais deviné.

## Conséquences

- Le keeper lit d'abord les champs structurés.

## Preuve dans le code

- `config/m2m_intents.json:18` déclare `roadmap_item`.
- La validation dans `apply_fact` et le mode enforce : INCONNU, non vérifiés.

Source : fiche `decision_schema_roadmap_item_2026-10-24`
