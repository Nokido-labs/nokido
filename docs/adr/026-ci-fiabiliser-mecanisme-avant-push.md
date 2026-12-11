# ADR-026 : Fiabiliser le mécanisme CI local avant tout nouveau push

**Date** : 2026-12-09
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Plusieurs runs CI aveugles en peu de temps ; corriger un test après l'autre faisait perdre une journée. L'owner : fiabiliser le mécanisme qui exécute et juge avant de relancer la suite.

## Décision

Stop aux correctifs test par test. Avant tout push : un NR de crawl sans réveil de Docker ; `_suite_avec_reprise` exploite systématiquement les preuves de vol (diagnostic des workers morts) ; shards pytest par processus isolés ; ensuite JUnit/preuve par shard, `cancel-in-progress` false, durées. Chantier de convergence CI/CD et chaîne de confiance après le rejeu complet : matrice de conformité et étude d'écart d'abord, jamais de deuxième architecture CI. Un cliquet déterministe de vulnérabilités au pre-push (non bloquant d'abord) et un hunt asynchrone post-push, validateur d'une autre famille que le hunter.

## Conséquences

- Un push suppose la garde pure soldée ; une garde rouge ne se contourne pas.

## Preuve dans le code

- `tools/ci_local.py:6494` (`_suite_avec_reprise`).
- L'inversion du diagnostic des workers morts, les shards isolés et le cliquet vulnérabilités : INCONNU, non vérifiés.

Source : fiches `decision_ci_fiabiliser_mecanisme_avant_push_2026-12-09`, `decision_convergence_cicd_chaine_confiance_2026-12-09`, `decision_harness_vuln_prepush_2026-12-09`, `decision_push_solder_garde_pure_2026-12-08`
