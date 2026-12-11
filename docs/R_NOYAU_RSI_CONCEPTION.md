# Lot R — noyau RSI générique : conception (28/11, roadmap maîtresse, choix owner)

Critère de clôture (owner) : le MÊME noyau fait évoluer une candidate VLIW puis une politique de routage LLM, sans
modifier le noyau — seuls générateurs, contraintes et évaluateurs changent. Frontière inviolable : le système ne modifie
ni son juge, ni ses protections, ni ses preuves (niveau 2 = stratégies de recherche seulement).

## Existant (recon 28/11) — on ÉTEND, aucun module central neuf
| Rôle | Porteur actuel | Limite pour R |
|---|---|---|
| Registre d'expériences | `forge_autonomous_loops.record_evolution_experience` (+ `_EVOLUTION_LEDGER`) | dict libre, pas de contrat |
| Soumission + porte d'évolution | `forge_autonomous_loops.submit_candidate_to_judge` (porte `evolution_autorisee`, archive intégrale, verdict → statut par liste blanche) | génotype = fichier .py, juge = tests seul |
| Juge protégé | `forge_mutation_judge` (périmètre immuable, `juger_module_avec_gain`) | une seule espèce d'évaluateur |
| Promotion / revert prouvé | `forge_mutation_controller` (`_lire_registre`, `_mesure_tests`) | lit le registre du code seul |
| Archive / rollback | `tools/forge_evolutionary_stack.py` | versions de fichiers |
| Archive d'élites | `tools/forge_takehome_evolution.py` (MAP-Elites F3, 665752dc6) | propre au VLIW |

## Contrats (extension, rétro-compatible)
- **Candidat** : `candidate_id, parent_id, genotype_sha, phenotype_sha, operator, executor_identity, worktree_id,
  baseline_sha, adapter`. Champs absents = `None`, jamais inventés.
- **Évaluation** : `statut ∈ {PASS, FAIL, ERROR, TIMEOUT, UNKNOWN}`, `metriques {nom: (valeur, sens MIN|MAX)}`,
  `bruit` (dispersion mesurée ou None), `juge_empreinte` (sha du code du juge + de sa config). UNKNOWN ≠ FAIL.
- **Adaptateur** (protocole, pas de classe imposée) : `nom`, `phenotype(genotype) -> (phenotype_sha, artefact)`,
  `evaluer(artefact) -> Evaluation`, `descripteur(evaluation) -> tuple` (cellule MAP-Elites), `juge_empreinte()`.
  L'adaptateur ne peut ni écrire le registre ni promouvoir : il rend une Evaluation, le noyau décide.

## Lots
- **R1** contrat candidat + évaluation + `submit_candidate(adapter, candidat)` générique dans forge_autonomous_loops
  (même porte d'évolution, même archive intégrale, statut par LISTE BLANCHE ; `submit_candidate_to_judge` devient
  l'adaptateur « code »). NR : contrat complet journalisé, UNKNOWN jamais classé sain, porte fermée = HALTED consigné,
  adaptateur qui tente d'écrire le registre = refus.
- **R2** archive d'élites générique (descripteur fourni par l'adaptateur) : extraire le MAP-Elites de
  forge_takehome_evolution vers le noyau ; le take-home le consomme. NR : même archive pour 2 adaptateurs jouets.
- **R3** Evidence (apports REA) : extension du Context Ledger — observation ≠ évaluation ≠ interprétation ≠ décision,
  confiance OBSERVED/DERIVED/INFERRED, autorité juge officiel > mesure reproduite > observation d'agent > hypothèse LLM.
- **R4** audit d'oracle : candidats PIÈGES (faux mais prometteurs) contre le juge take-home et contre l'adaptateur
  routage ; un juge qui en promeut un = REFUSÉ. P0 avant tout apprentissage par récompense.
- **Clôture** : adaptateur VLIW (PRIVÉ, sujets_prives) + adaptateur routage LLM (public) tournent sur le même noyau.
