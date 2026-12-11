# Fiche de sortie — Veille V21 « Compilation, superoptimisation, sémantique d'ISA » (2026-11-30)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

> Digestion par Claude Code (owner 30/11 « charges-toi de l'ingestion »). Matière : 1er fragment actif de chaque
> source retenue + README/fiche des dépôts (`C:/tmp/condense_veilles_30_11.py`, lecture indexée par source).
> Veilles : wj_b1fbc3c5f0, wj_091ca64bd1, wj_9bfaeb8056, wj_8f200e3008, wj_1eb633baba, wj_e84bccc1f0, wj_35edfc4e95,
> wj_2784019e7e, wj_c2cf1ca2bf, wj_87b487b947, wj_6a3258b94f ; domaine `veille_compilation_vliw`.
> Take-home : littérature générale seulement, aucune solution du défi.

## 1. PATTERNS
- Ordonnancement ET allocation de registres résolus ENSEMBLE par optimisation combinatoire (Unison, SLOTHY).
- Briseurs de symétrie pour élaguer un espace de génération de code exact (DP intégrée pour DSP).
- Superoptimisation en trois familles : SMT peephole (Souper), synthèse vectorielle vérifiée (Minotaur),
  recherche stochastique + vérification (STOKE).
- Saturation d'égalité pour vectoriser sous contraintes de cible (Diospyros) ; support d'une cible généré depuis
  sa spécification (Hydride, règles de sélection prouvées de Buchwald).
- ISA formelle EXÉCUTABLE = simulateur + juge SMT + base de preuve (x86-64 dans K, Sail).
- Validation de traduction par SMT (Alive2) et par LLM + Lean (arXiv 2609.19583).

## 2. NOKIDO_EXISTING
- `tools/forge_lean_prove.py` (un modèle propose, Lean juge) ; `tools/forge_lean_verify.py`.
- `formel/Formel/VLIW.lean`, `VLIWEval.lean` : banc différentiel 241 cas (P1b).
- CP-SAT : `tools/forge_route_solver.py`, `tools/forge_ordo_demarrage.py` ; consigne D17-B (blastème) en file.
- `app/forge_watch_agent.py` (RefineAgent, store) ; `app/forge_crawl_tool.py`.

## 3. EVIDENCE
- arXiv 1409.7628 (survey RA+IS combinatoires), arXiv 1804.02452 (Unison), dépôts `unison-code/unison`,
  `slothy-optimizer/slothy` ; semanticscholar 3a8a37a95cb514fe370d88bd836345fb13c59132 (symétries, DSP).
- `google/souper` (arXiv 1711.04422), `minotaur-toolkit/minotaur` (arXiv 2306.00229), `StanfordPL/stoke` (intégral).
- `egraphs-good/egglog` (intégral), `cucapra/diospyros`, `akothen/Hydride` ; doi 10.1145/3168821 (Buchwald).
- doi 10.1145/3314221.3314601 (x86-64 K : 3 155 variantes, 7 000 cas), doi 10.1145/3290384 (Sail), arXiv 2404.04132.
- doi 10.1007/978-3-030-81688-9_35 (Alive2 mémoire), arXiv 2609.19583 (validation LLVM par LLM + Lean).
- `patmorin/arraylayout` (arXiv 1509.05053) ; arXiv 2110.08221, 2009.05257 (roofline par instructions / hiérarchique).

## 4. GAPS
- Aucune comparaison entre notre boucle `forge_lean_prove` et arXiv 2609.19583.
- Le blastème D17-B n'intègre ni registres ni briseurs de symétrie.
- Pipeline de veille : pertinence mal notée (hors-sujets notés 8-9 : NAS par LLM pour « tree search », code bengali
  pour « instruction scheduling », InstructLayout/SEARS pour « instruction selection ») ; 1er fragment = NAVIGATION
  du site (Wikipédia « Jump to content », arXiv HTML « Report GitHub Issue ») ; page TVM retenue sans fragment actif.

## 5. MINIMAL_EXPERIMENT
Lire arXiv 2609.19583 en entier (rag ciblé) et écrire la comparaison de boucle avec `forge_lean_prove` : où
s'arrête leur boucle, que renvoient-ils au modèle, quel taux de preuve. Aucun code.

## 6. NR
- Notation RefineAgent : les 4 faux positifs ci-dessus notés < 6 une fois corrigée.
- Découpage : le 1er fragment d'une page Wikipédia ne commence plus par « Jump to content ».

## 7. DECISION
PROPOSÉ (owner) : (1) l'expérience minimale ci-dessus ; (2) amender D17-B avec registres + symétries ;
(3) consigne « qualité de veille » : notation sur termes techniques + nettoyage de navigation + source sans
fragment (TVM). Rien d'appliqué.
