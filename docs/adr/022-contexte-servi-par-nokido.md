# ADR-022 : Nokido sert à chaque requête la seule matière utile, par pointeurs ; les pairs lisent le vivant

**Date** : 2026-11-08
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Le sujet de l'économie de contexte a été débattu sans aboutir ; « seuil de compaction + meilleur résumé » a été refusé comme traitant le symptôme côté client. Les pairs web voyaient un code périmé ou aucune architecture, et proposaient des modules parallèles.

## Décision

- Nokido capte et agrège les contextes distants et ne sert, par requête, que la matière utile, de façon déterministe, par payloads pointant vers la matière locale (2026-11-08). Ne plus proposer seuil ou résumé seuls.
- Le savoir ingéré doit servir la cognition : contexte servi aux délégués, soif → pistes RAG, digestion des veilles (2026-11-30).
- Pairs ring 2 : outil `lire_vivant` (fichiers suivis d'alpha hors exclusions, DLP, pages, audit, lecture seule) (2026-10-17) ; ils reçoivent doctrine + carte des organes + squelettes, jamais de corps de fonction (2026-11-18).

## Conséquences

- Les exclusions (coffre, `.env`, secrets, clés, RAG) et le filtre sujets privés s'appliquent aux pairs.

## Preuve dans le code

- `tools/forge_pair_mcp.py:935` (`lire_vivant`) et `:1021` (`carte_organes`).
- Le magasin à pointeurs stables et la sélection déterministe par requête : INCONNU, non vérifiés.

Source : fiches `decision_contexte_servi_par_nokido_2026-11-08`, `decision_savoir_ingere_sert_la_cognition_2026-11-30`, `decision_pairs_lire_vivant_tout_2026-10-17`, `decision_pair_ring2_doctrine_carte_squelettes_2026-11-18`
