# ADR-005 : Chaque process du hub porte une identité d'appartenance, jamais nom ni cmdline

**Date** : 2026-08-21
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis la fiche owner)

## Contexte

Identifier les process par nom ou ligne de commande (`ps | grep python`) a fait perdre une soirée : un process fuyard n'était pas identifiable, sa cmdline étant invisible d'un autre compte.

## Décision

Tout process lancé par le hub reçoit `NOKIDO_HUB_RUN_ID`, `NOKIDO_SERVICE_ID` et `NOKIDO_INSTANCE` dans son environnement. Sous Windows, l'autorité est un registre superviseur `(pid, start_time, run_id, service_id)` tenu par le hub ; `pid + start_time` = identité non réutilisable. Phase 2 prévue : Job Objects Windows (appartenance système).

## Conséquences

- Tout nouveau point de spawn doit poser ces variables et s'inscrire au registre.
- La phase 2 (Job Objects) n'est pas vue dans le code : voir Preuve.

## Preuve dans le code

- `app/forge_job_runner.py:425` pose `NOKIDO_HUB_RUN_ID` dans l'environnement du job.
- `app/forge_process_identity.py:6` décrit les trois variables ; `:34` lit le run_id.
- Job Objects (phase 2) : INCONNU, non recherché au-delà de ces fichiers.

Source : fiche `decision_identite_process_hub_2026-08-21`
