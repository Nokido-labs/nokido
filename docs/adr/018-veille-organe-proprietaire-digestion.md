# ADR-018 : L'organe de veille possède tout le cycle de digestion, du tri déterministe à la promotion

**Date** : 2026-11-30
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Des brouillons n'étaient promus par aucun acteur ; `_step_digest` ne produisait qu'une trame ; la validation de fiche ne contrôlait que la forme ; les fiches promues par rattrapage étaient des extraits verbatim bruités.

## Décision

- L'organe de veille possède le cycle de l'ingestion à la promotion ; les délégués ne produisent que des CANDIDATS bornés par un brouillon identifié, jamais une promotion ; jamais `completed` sur un simple retour LLM (2026-11-30).
- Toute veille est digérée : étage SANS LLM d'abord (dédoublonnage MinHash, mots-clés, score face aux organes et à la roadmap, rien tronqué), le LLM seulement au-dessus du seuil (2026-12-04).
- Dossier de preuves + code réel vers un grand modèle ; le tri mécanique organise mais ne promeut jamais seul ; pas de nouveau moteur (2026-12-04).
- Gros corpus : extraction étagée bornée par lots puis une seule rédaction (2026-12-06). Rédaction au palier L par défaut, chaîne gratuite en repli (2026-12-06).

## Conséquences

- Le jury vérifie les affirmations contre la matière réelle, jamais contre l'extrait seul.

## Preuve dans le code

- `app/forge_watch_agent.py:3362` (`GATE_DIGESTION_REFUSE`), `:3152` (`candidat_depuis_brouillon`), `:4673` (`_step_digest`), `:2029` (`_GRANDS_REDACTION`, chaîne gratuite).
- Le palier L par défaut et le plafond de lots : INCONNU (la chaîne à `:2029` est encore la chaîne gratuite).

Source : fiches `decision_digestion_veille_organe_proprietaire_2026-11-30`, `decision_digestion_tri_deterministe_puis_llm_2026-12-04`, `decision_moelle_veilles_p0_dossier_preuves_2026-12-04`, `decision_digestion_gros_corpus_extraction_etagee_2026-12-06`, `decision_redaction_veille_palier_l_defaut_2026-12-06`
