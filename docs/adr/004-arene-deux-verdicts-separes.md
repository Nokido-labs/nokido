# ADR-004 : L'arène adversariale rend deux verdicts séparés, jamais fusionnés

**Date** : 2026-08-18
**Statut** : Acceptée — non câblée
**Auteur** : Claude (rattrapage depuis la fiche owner)

## Contexte

`forge_scorecard` porte des références LLM, dont un juge Ollama explicite. Trois issues existaient : tout basculer en symbolique seul, assumer l'hybride, ou séparer.

## Décision

Un rapport d'arène affiche deux blocs côte à côte : le verdict symbolique d'abord (tests, cliquets, backtest git), l'avis LLM ensuite. Jamais de moyenne ni de score composé. Le verdict symbolique doit rester reproductible bit à bit (aucune dépendance à un modèle, un quota, un réseau). L'avis LLM commente ; il ne promeut ni ne bloque seul.

## Conséquences

- Le lecteur voit quelle part est exécutable et quelle part est un avis.
- Toute évolution de l'arène ou du scorecard doit garder deux sorties distinctes.

## Preuve dans le code

INCONNU — `app/forge_darwinian_arena.py` existe mais une recherche de « verdict » n'y rend aucune ligne ; la séparation en deux blocs n'a pas été vue.

Source : fiche `decision_arene_deux_verdicts_separes_2026-08-18`
