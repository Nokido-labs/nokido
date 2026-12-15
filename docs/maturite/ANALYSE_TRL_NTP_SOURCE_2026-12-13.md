# Source : analyse TRL / NTP (ChatGPT web, collée par l'owner le 2026-12-13)

Résumé fidèle des deux textes collés ; décision owner : « il faut mettre ça en place ». Contrat qui en découle :
[CONTRAT_MATURITE_NTP_TRL.md](CONTRAT_MATURITE_NTP_TRL.md). Base alpha relue par l'auteur : `a42e49a32cfa`.

## Texte 1 — jugement TRL

- Ambition de Nokido : **TRL 9** (organisme logiciel durable : coordonner plusieurs intelligences, mémoire et état
  cohérents, percevoir les effets de ses actions, détecter ses défaillances, s'adapter, produire ses propres preuves).
- Maturité démontrable estimée : **TRL 4** (organes isolés TRL 3–5 selon les preuves ; intégration TRL 4).
  Raison : pas encore de démonstration consolidée, reproductible et mesurée de bout en bout ; difficultés de CI,
  intégration incomplète, reproduction externe absente.
- Définitions NASA (logiciel) : TRL 4 = composants critiques intégrés et validés en laboratoire ; TRL 5 = bout en
  bout en environnement pertinent, performances mesurées ; TRL 6 = prototype sur problèmes réalistes ;
  TRL 7 = installation indépendante sans intervention permanente du concepteur ; TRL 8 = qualifié (V&V, doc
  d'exploitation, chaîne de confiance) ; TRL 9 = éprouvé dans la durée.
- Prochain saut : démontrer que les organes existants forment un organisme cohérent, pas en ajouter.
  Jalon intermédiaire proposé : **TRL 5** reproductible par un tiers.

## Texte 2 — échelle NTP et trajectoire

- Trois dimensions liées mais non interchangeables : **TRL/MLTRL** (maturité technologique), **tenue de promesse**
  (capacité annoncée effectivement fournie), **preuve** (quoi, sur quelle version, dans quelles conditions, avec
  quelle indépendance).
- MLTRL (Lavin et al., Nature Communications) : niveaux 0–9, phases RESEARCH / PROTO / PRODUCT, revues à portes,
  TRL Cards, retours en arrière autorisés ; règle du maillon faible (NASA : produit → sous-système → composant).
  Le `mltrl_gate.py` proposé ailleurs est une adaptation Nokido, non normative.
- Briques existantes recensées : `forge_module_census`, `forge_compte_capabilites` (droits des comptes, PAS un
  inventaire de capacités), `forge_capability_contracts`, `forge_reachability_ledger`, `forge_capability_crosswalk`
  (mention de tests ≠ preuve d'exécution), `forge_ui_manifest` (`cap=None` ne prouve pas la capacité métier),
  `forge_runtime_observer`, `forge_harness_contract`, `forge_effect_surface` (`Preuve3Roles`),
  `forge_swarm_evidence`, `forge_ci_proof` (JSON non signé), `forge_roadmap_keeper`.
  Diagnostic : **un problème de raccordement, pas de modules manquants**.
- Échelle NTP 0–9 : ENVISAGÉE, DÉCLARÉE, SPÉCIFIÉE, IMPLÉMENTÉE, ATTEIGNABLE, OBSERVÉE, VÉRIFIÉE, VALIDÉE,
  EFFET DÉMONTRÉ, FIABLE ET DURABLE ; reprend le Capability Graph J2 (EXPOSED → … → RELIABLE) en y ajoutant
  intention, déclaration, contrat testable. Ne pas créer un second graphe.
- Unité évaluée : la **capacité** (promesse fonctionnelle), pas les 1 923 modules.
- Fiche : `capability_id`, `promise_ref`, `owner_organ`, `runtime_dependencies` ≠ `evidence_dependencies`,
  `profiles`, `preconditions`, `expected_effect`, `acceptance_criteria`, `evidence_refs`, `verified_ntp`, `target_ntp`.
- TRL et NTP jamais fusionnés ; TRL par profil = min des composants critiques ; NTP jamais une moyenne.
- Trois corrections au texte joint d'origine : `file_exists` ne prouve pas un TRL 1 ; une empreinte de code ne suffit
  pas (arbre, plan, contrat, environnement, poids, corpus) ; observer un changement ≠ prouver l'effet attendu
  (`forge_harness_contract` ne compare pas postcondition attendue / observée ; prédicat d'acceptation exécutable ;
  trois rôles producteur / observateur / vérificateur). `EFFECT_BLOCKED` / `PROTECTED` = sécurité, pas promesse tenue.
- Trajectoire : **A** carte en lecture seule depuis les registres vivants ; **B** trois capacités transversales
  vérifiées (mémoire/RAG, collaboration multi-agents, modification gouvernée) ; **C** automatisation non bloquante,
  portes CI ensuite. `UNKNOWN`, `STALE`, `DISABLED_BY_POLICY`, `BLOQUE_PAR_DEPENDANCE`, `FAILED` restent distincts.
- Verdict de l'auteur : « un TRL 4 global ne doit pas être traité comme une valeur certifiée » ; prochaine étape la plus
  rentable = la carte, sans nouveau magasin ni nouveau système de verdicts.
