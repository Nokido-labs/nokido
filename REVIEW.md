# Revue Nokido

Ce fichier ne porte aucune règle : avant de juger un diff, ouvrir et lire les sections pointées qui le concernent.

## À chercher en priorité

- UNKNOWN lu comme NO, et les autres distinctions écrasées : `RULES_SHARED.md` › `CONSTITUTION SÉMANTIQUE`
- Classement par liste noire au lieu de liste blanche : `RULES_SHARED.md` › `CONSTITUTION SÉMANTIQUE`
- Conclusion tirée d'un `rc` : `CLAUDE.md` › `6.ter Consignes owner PERMANENTES`
- Conclusion tirée d'une source muette : `RULES_SHARED.md` › `Ne jamais conclure d'une source qui se tait`
- Requête de balayage sur la base RAG, `RAGEngine` instancié : `RULES_SHARED.md` › `JAMAIS de balayage massif de la base RAG`
- Valeur de secret affichée ou journalisée, secret lu hors de la voie prévue : `RULES_SHARED.md` › `DÉJÀ EN PLACE`
- Écriture dans le dépôt hors `governed_edit` : `RULES_SHARED.md` › `Routes gouvernées`
- NR absent, ou jamais vu rouge avant le correctif : `docs/PROTOCOLE_MESURE_METHODES_DEV.md` › `Couche 1`

## Ensuite

- Autres règles d'or : `CLAUDE.md` › `7. Regles d or`
- Système parallèle ou doublon d'un module existant : `RULES_SHARED.md` › `Anti-dup préfiltrant`
- Intégration d'une branche de tâche (merge gate) : `RULES_SHARED.md` › `Coordination multi-agents`
