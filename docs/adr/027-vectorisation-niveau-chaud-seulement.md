# ADR-027 : Vectorisation du niveau chaud seulement, jamais du froid

**Date** : 2026-11-19
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Objectif « savoir servi à 100 % ». Vectoriser tout le froid (surtout les dépôts ingérés) était écarté comme disproportionné ; Modal est payant et exclu.

## Décision

La couverture vectorielle visée est le NIVEAU CHAUD (`hot_tier_clause`) ; le froid reste lexical, « définitivement ». Tout export de vectorisation suit la sélection du drain réel (embedding manquant ET niveau chaud). Calcul externe : gratuit s'il existe, sinon local ; vecteurs compatibles avec l'existant (BGE-M3 1024D) ; Modal exclu (2026-11-19) ; lots Kaggle sur contenu PUBLIC seulement (2026-12-02 ; fiche voisine).

## Conséquences

- Le froid reste cherchable en lexical.

## Preuve dans le code

- `tools/forge_tier_policy.py:133` (`hot_tier_clause`).
- Le pilote Kaggle d'embeddings par lots : INCONNU.

Source : fiches `decision_vecteurs_niveau_chaud_seulement_2026-11-19`, `decision_vectorisation_sans_modal_gratuit_ou_local_2026-11-19`, `decision_kaggle_gpu_lots_publics_2026-12-02`
