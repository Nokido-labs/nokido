# ADR-023 : Le banc d'optimisation privé est piloté par une mission ; aucun outil ne lance seul une campagne

**Date** : 2026-11-29
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Des campagnes de réglages s'enchaînaient parce qu'une méthode était disponible. Le banc d'optimisation privé devient aussi un test de recherche autonome de Nokido.

## Décision

- Aucun outil, algorithme ou modèle ne déclenche seul une campagne ; chaque expérience est choisie par un pilote de mission composé des organes existants (état épistémique, résultats précédents, capacités, utilité attendue). Disponibilité d'une méthode ≠ raison de l'utiliser (2026-11-29).
- Règle ferme (2026-11-30) : aucune consigne, aucun débat ni prompt ne porte un score cible tiré d'une solution extérieure. Une découverte exige provenance, transformation explicitée, équivalence prouvée, mesure officielle, gain reproduit et reproduction par un autre exécutant.
- La mesure officielle seule fait foi ; les résultats ne sont pas publiés.

## Conséquences

- La fermeture de la boucle cognitive compose l'existant, sans nouveau moteur.

## Preuve dans le code

- Pilote de mission : module privé, hors de la distribution publique.
- Le blocage de lancement automatique d'une campagne et la règle « pas de score cible dans les consignes » : INCONNU, non vérifiés.

Source : fiches de décision owner du 2026-11-29 (pilote de mission) et du 2026-11-30 (recherche indépendante).
