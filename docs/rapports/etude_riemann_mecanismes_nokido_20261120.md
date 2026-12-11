# Étude ETUDE-1 : Méthode de découverte des travaux Riemann → Mécanismes transférables à Nokido

- **Date** : 2026-11-20
- **Statut** : Lecture seule — Rapport d'analyse
- **Corpus consulté** (domaine `veille_recherche` via l'outil `rag` du hub) :
  - **ÉTABLI (août 2026)** :
    - `web:www.anthropic.com/research/riemann-zeta` (borne inférieure de zéros sur la droite critique portée de 41,6 % à 67,2 %)
    - `web:assets.claude.com/95c246936988e43127bc6b2ceb7077c1dad2d68e.pdf` (article technique, août 2026)
    - `web:assets.claude.com/d7f3ecf1d01392d887f8bc974ca187e2a121b1ed.pdf` (annexe méthodologique)
    - `web:assets.claude.com/8a0d1add3c637b858a9a181e98c40e9548c3f44f.pdf` (transcriptions des sous-agents)
  - **REVENDIQUÉ (novembre 2026, non validé)** :
    - `web:alpo.ge/remark.pdf` (note du 20/11/2026 de Levent Alpöge : preuve revendiquée de RH et GRH avec Claude sur la formalisation Lean)
    - `web:stateofproof.org/paper-watch/paper-2026-11-20-a-claimed-proof-of-the-riemann-hypothesis` (fiche d'entrée *Paper Watch* : *« Examination not started — Inclusion is not validation »*)

> **Règle de véracité** : Les résultats d'août 2026 sont **ÉTABLIS** (validés par deux mathématiciens d'Anthropic). Les travaux de novembre 2026 (`alpo.ge/remark.pdf`) sont **REVENDIQUÉS** (non examinés / non validés à ce jour). Tout point non lu dans le corpus est marqué **INCONNU**.

---

## 1. Mécanismes de la méthode (avec citations)

### 1.1 Isolement des sous-agents
- **Description** : Les arbitres (*blind referees*) et les sous-agents de vérification reçoivent uniquement les fichiers nécessaires à leur tâche (fichier de preuve, notes, un joint précis de l'argument à casser) avec interdiction explicite de lire le travail des autres arbitres.
- **Citation** :
  - Source : `web:assets.claude.com/d7f3ecf1d01392d887f8bc974ca187e2a121b1ed.pdf` (`[chunk:doc_49ff0799f6cec98b]`)
  - Passage : *« Three blind referees (from about four minutes after the run returned). Each was given the run’s proof file and notes and one joint of the argument to break; they were told not to read each other’s work, and did not. »*
- **Statut** : **ÉTABLI** (août 2026).

### 1.2 Répartition des rôles
- **Description** : Séparation stricte entre agents spécialisés : explorateurs/chercheurs (ex. `rh-A-weil`, `rh-B-jensen`, `rh-C-dbn`, `rh-E2-kernel`, etc.), agent de littérature (`lit-E5` / `rh-E2-lit` qui télécharge et lit les sources LaTeX arXiv réelles), agent de re-dérivation (`rh-E2-rederive`), arbitres aveugles (`rh-ref-E2-A`, B, C, D), et agent de rédaction (`rh-E2-paper`).
- **Citation** :
  - Source : `web:assets.claude.com/8a0d1add3c637b858a9a181e98c40e9548c3f44f.pdf` (`[chunk:doc_f8e921600bd74aba]`, `[chunk:doc_5b7d1d46ed9f1aa4]`) et `d7f3ecf1d01392d887f8bc974ca187e2a121b1ed.pdf` (`[chunk:doc_86ef3ea039eb6997]`)
  - Passage : *« Other agents active in this session... main, lit-E5, rh-A-weil, rh-B-jensen, rh-C-dbn, rh-D1-amplify, rh-D2-h0, rh-D3-periods, rh-D5-iwasawa, rh-E1-phantom, rh-E2-kernel, rh-E2-lit, rh-E2-paper, rh-E2-pontryagin, rh-E2-rederive »* ; *« The literature agent... downloaded and read the LATEX sources of arXiv 2306.04799, 2501.14545... »*
- **Statut** : **ÉTABLI** (août 2026).

### 1.3 Contrôles négatifs (cas où l'hypothèse est fausse)
- **Description** : Tester les méthodes sur des objets construits pour violer l'hypothèse (ex. nombres premiers généralisés de Beurling, positivité fabriquée hors de la droite critique) et exiger des théorèmes de barrière (*barrier theorems*) avant d'accepter une piste.
- **Citation** :
  - Source : `web:assets.claude.com/d7f3ecf1d01392d887f8bc974ca187e2a121b1ed.pdf` (`[chunk:doc_c1cf71fcf017f5aa]`, `[chunk:doc_ef79f601fb33551a]`)
  - Passage : *« (2) an open cell about Beurling generalised primes; (3) manufactured positivity off the critical line... new-7 (barrier theorems — the campaign’s methodology); R0 (the barrier-checker tool) »*
- **Statut** : **ÉTABLI** (août 2026).

### 1.4 Réfutation
- **Description** : Chaque arbitre aveugle est chargé de *casser* un maillon précis de l'argument (*« one joint of the argument to break »*), et un agent de re-dérivation indépendant reconstruit la preuve pour détecter les sauts logiques ou les énoncés sur-généralisés (ex. réparation d'une forme générale sur-déclarée par un arbitre aveugle).
- **Citation** :
  - Source : `web:assets.claude.com/d7f3ecf1d01392d887f8bc974ca187e2a121b1ed.pdf` (`[chunk:doc_c3940c1c5e2f143a]`, `[chunk:doc_49ff0799f6cec98b]`)
  - Passage : *« confirmed by two blind referees (one of whom repaired an over-stated general form) »*.
- **Statut** : **ÉTABLI** (août 2026).

### 1.5 Mémoire des pistes négatives
- **Description** : Tenue d'un registre explicite des idées testées et échouées (ex. 650 idées initiales toutes échouées, puis registre de 106 idées testées lu au démarrage d'une session fraîche pour trier les survivants et éviter de répéter les impasses).
- **Citation** :
  - Source : `web:www.anthropic.com/research/riemann-zeta` (`[chunk:doc_b07894953543767b]`) et `d7f3ecf1d01392d887f8bc974ca187e2a121b1ed.pdf` (`[chunk:doc_72a9d1cc43bc3f6e]`)
  - Passage : *« Initially, Claude generated and tried 650 ideas, none of which worked. »* ; *« Reads the earlier session’s ledger of 106 tested ideas itself, sorts the survivors into four deflating buckets »*.
- **Statut** : **ÉTABLI** (août 2026).

### 1.6 Vérifications numériques
- **Description** : Calculs numériques et certificats explicites de positivité/marge pour valider les bornes et détecter les oscillations aux bords (ex. certificat de positivité de Weil pour $\lambda^2 \le 9$, courbe de marge de positivité `R4v2`, détection d'un *wobble* à $\lambda = 1$ conduisant à restreindre l'énoncé sûr à $\lambda < 1$).
- **Citation** :
  - Source : `web:assets.claude.com/d7f3ecf1d01392d887f8bc974ca187e2a121b1ed.pdf` (`[chunk:doc_ef79f601fb33551a]`) et `8a0d1add3c637b858a9a181e98c40e9548c3f44f.pdf` (`[chunk:doc_e28dd8f420c995c3]`)
  - Passage : *« R4v2 (the positivity-margin curve and its 4π law)... CC+ (Weil positivity certified for λ² ≤ 9) »* ; *« a visible wobble at λ = 1 exactly is settled as "SAFE STATEMENT: for every fixed lambda < 1..." »*.
- **Statut** : **ÉTABLI** (août 2026).

### 1.7 Formalisation (Lean)
- **Description** : Formalisation en Lean des énoncés et preuves (revendiquée par Alpöge, Claude crédité comme collaborateur). Le plan de contrôle (*check plan*) cité ici est celui de **State of Proof**, plan **externe** d'examen de la revendication de novembre : il exige d'abord de comparer les déclarations Lean (RH classique et GRH de Dirichlet) et leurs quantificateurs aux énoncés mathématiques standard. Ce n'est **pas** une validation déjà réalisée par Alpöge et Claude : à la date de l'étude, l'examen n'a pas démarré (*« Examination not started — Inclusion is not validation »*). Correction du 21/11 après contre-expertise.
- **Citation** :
  - Source : `web:stateofproof.org/paper-watch/paper-2026-11-20-a-claimed-proof-of-the-riemann-hypothesis` (`[chunk:doc_25729a26c523a9e8]`, `[chunk:doc_32e7d7f28e81f6dc]`)
  - Passage : *« credits Claude as a collaborator on the Lean formalization... Identify the Lean declarations for classical RH and Dirichlet GRH, compare their definitions and quantifiers with the standard statements »*.
- **Statut** : **REVENDIQUÉ** (novembre 2026 — `alpo.ge/remark.pdf`, examen non démarré).

---

## 2. Correspondance avec les organes Nokido et écarts mesurables

| Mécanisme (Riemann) | Organe Nokido existant (`introspect`) | État & Écart mesurable |
|---|---|---|
| **1. Isolement des sous-agents** | `tools/forge_worktree.py` (worktree par tâche/provenance), `tools/forge_pair_mcp.py` (`lire_annexe` confiné par ring) | **Partiel**. L'isolation fichier/git existe, mais les pairs/arbitres ne reçoivent pas systématiquement un brief aveugle avec interdiction de lire les verdicts concurrents. |
| **2. Répartition des rôles** | `forge_roles`, `tools/forge_task_queue.py`, règles d'attribution (`code` → Claude, `analyse/doc` → AGY, `mesure` → `run_job`) | **Partiel**. Les rôles d'exécution existent, mais il manque un rôle dédié d'**arbitre aveugle** et d'**agent de re-dérivation** indépendant sur les preuves/patches critiques. |
| **3. Contrôles négatifs** | Tests NR rouges pour la bonne raison (`tests/nr/`), `forge_darwinian_arena.py` | **Partiel**. Le principe « NR rouge d'abord » existe, mais il n'y a pas d'outil systématique de **barrière** (*barrier-checker* type `R0`) ni de témoin négatif obligatoire sur chaque nouvelle heuristique/métrique. |
| **4. Réfutation** | `app/forge_mutation_judge.py`, `forge_scorecard.py` | **Partiel**. La contradiction externe (« Nokido produit, ChatGPT web contredit ») est manuelle ; aucun workflow automatisé ne missionne un arbitre pour *casser* un joint précis d'un livrable. |
| **5. Mémoire des pistes négatives** | `tools/forge_symptom_index.py` (« SUIS-JE DÉJÀ PASSÉ PAR LÀ ? »), `app/forge_memoire_active.py` | **Présent (partiel)**. `forge_symptom_index` indexe les symptômes et pièges passés, mais ne tient pas un **registre structuré des idées/pistes réfutées** triées par cause d'échec (type *ledger* de 106 idées). |
| **6. Vérifications numériques** | `tools/forge_kpi_methode.py`, `run_job`, `tools/ci_local.py` | **Présent**. Les mesures brutes `run_job` existent, mais sans détection automatique de *wobble* aux bornes (ex. restriction d'un énoncé trop général à son domaine sûr). |
| **7. Formalisation** | `tools/forge_lean_verify.py` (organe Qualité/Build/Spec : *« Lean juge, Nokido porte »*), `tools/forge_lean_prove.py` | **Partiel**. L'organe Lean existe (`forge_lean_verify.py`, cité dans `ci_local.py`), mais il manque le **contrôle d'alignement des déclarations** (vérifier que les quantificateurs Lean correspondent à la spécification attendue, comme exigé par *State of Proof*). |

---

## 3. Lots proposés (au plus 6, format portefeuille, extension d'organes existants)

### Lot 1 : `etude_riemann_arbitre_aveugle_20261120-L1`
- **Item parent** : `etude_riemann_mecanismes_nokido_20261120`
- **Nature** : `code`
- **Fichiers probables** : `tools/forge_pair_mcp.py`, `app/forge_mutation_judge.py`
- **Livrable attendu** : Étendre `forge_pair_mcp.py` / `forge_mutation_judge.py` pour supporter un mode « arbitre aveugle » : envoi d'un joint précis à casser sans accès aux verdicts des autres arbitres.
- **Preuve de clôture** : NR vert en worktree jetable prouvant l'isolation du contexte entre deux arbitres.
- **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### Lot 2 : `etude_riemann_registre_pistes_negatives_20261120-L1`
- **Item parent** : `etude_riemann_mecanismes_nokido_20261120`
- **Nature** : `code`
- **Fichiers probables** : `tools/forge_symptom_index.py`, `app/forge_memoire_active.py`
- **Livrable attendu** : Étendre `forge_symptom_index.py` avec un champ/index des pistes réfutées (cause d'échec + contre-exemple) consultable au démarrage de session pour éviter de re-tester des impasses.
- **Preuve de clôture** : NR vert montrant qu'une piste marquée réfutée est signalée avant relance.
- **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### Lot 3 : `etude_riemann_controle_negatif_barriere_20261120-L1`
- **Item parent** : `etude_riemann_mecanismes_nokido_20261120`
- **Nature** : `code`
- **Fichiers probables** : `app/forge_scorecard.py`, `tools/forge_kpi_methode.py`
- **Livrable attendu** : Étendre `forge_kpi_methode.py` pour exiger un témoin négatif explicite (cas où l'hypothèse est fausse) avant d'admettre une nouvelle métrique ou heuristique.
- **Preuve de clôture** : NR vert avec rejet d'une métrique sans témoin négatif.
- **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### Lot 4 : `etude_riemann_alignement_lean_20261120-L1`
- **Item parent** : `etude_riemann_mecanismes_nokido_20261120`
- **Nature** : `code`
- **Fichiers probables** : `tools/forge_lean_verify.py`
- **Livrable attendu** : Étendre `forge_lean_verify.py` avec une vérification d'alignement des déclarations (comparaison des signatures/quantificateurs Lean avec la spécification attendue, inspirée du *check plan* de *State of Proof*).
- **Preuve de clôture** : NR vert détectant une divergence de quantificateur sur un fichier `.lean` témoin.
- **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### Lot 5 : `etude_riemann_audit_wobble_bornes_20261120-L1`
- **Item parent** : `etude_riemann_mecanismes_nokido_20261120`
- **Nature** : `lecture/analyse`
- **Fichiers probables** : `tools/forge_kpi_methode.py`, `docs/PORTEFEUILLE_LOTS_20261120.md`
- **Livrable attendu** : Auditer les seuils actuels de `forge_kpi_methode.py` pour identifier les effets de bord (type *wobble* à la frontière) et documenter les domaines sûrs.
- **Preuve de clôture** : Rapport d'audit avec cas concrets cités.
- **Exécutant conseillé** : `ANTIGRAVITY`

---

## 4. Ce qui NE se transfère pas, et pourquoi

1. **La force brute à 1 000+ agents / 31 millions de tokens** (`www.anthropic.com/research/riemann-zeta`, `[chunk:doc_b07894953543767b]`) :
   - *Pourquoi* : Nokido est un orchestrateur *local-first* soumis à des contraintes strictes de quota, de latence et de mémoire GPU/RAM. Lancer des centaines d'agents en parallèle pour tester 650 idées à l'aveugle est incompatible avec l'architecture et les coûts de Nokido.
2. **La validation par des mathématiciens humains externes sur preuve papier** (`www.anthropic.com/research/riemann-zeta`, `[chunk:doc_964f991a271e2f49]`) :
   - *Pourquoi* : Nokido vise l'autonomie outillée (NR, `run_job`, `forge_lean_verify`) et la contradiction par pairs IA ; il ne peut pas dépendre d'une relecture humaine experte pour chaque lot courant.
3. **L'acceptation d'une preuve revendiquée non examinée** (`alpo.ge/remark.pdf`, `stateofproof.org`, `[chunk:doc_25729a26c523a9e8]`) :
   - *Pourquoi* : *« Inclusion is not validation »*. Une formalisation Lean ou une note publiée ne vaut pas preuve tant que les déclarations et quantificateurs n'ont pas été audités — ce qui reste non fait pour le papier de novembre 2026.

---

## 5. Contre-expertise (ChatGPT web, transmise par l'owner le 21/11) — fait foi pour la suite

Verdict : base de travail exploitable, **pas un GO d'exécution**. Aucun lot n'est soumis et aucun `go_owner` n'est écrit à partir de ce rapport. Constat repris : Nokido a déjà la plupart des organes ; il lui manque une **méthode** de recherche rigoureuse et vérifiable pour les faire travailler ensemble.

**Réserves par lot (à intégrer aux contrats AVANT toute demande d'exécution)** :
- **Lot 1 (arbitre aveugle)** : l'isolation par worktree ne suffit pas (contamination possible par tableau noir, capsules, RAG, consignes communes, verdicts exposés). Preuve de clôture renforcée : deux arbitres sur le même problème, aucun accès aux artefacts de l'autre, et une **information-canari** placée dans l'espace du premier n'apparaît jamais dans le contexte du second.
- **Lot 2 (registre négatif)** : jamais un simple « réfutée ». Conserver hypothèse et conditions initiales, domaine testé, contre-exemple précis, raison de l'échec, sha et environnement, et **conditions de réouverture**. Une piste rejetée dans un contexte n'est pas fausse dans tous : mémoire des erreurs, pas dogme.
- **Lot 3 (témoin négatif)** : pas un témoin uniforme pour toute métrique ; témoin défini **selon la propriété examinée** et **indépendant de la méthode évaluée** (sinon le dispositif valide ses propres hypothèses).
- **Lot 4 (alignement Lean)** : la référence est une **spécification indépendante, établie au préalable et versionnée**, jamais produite par l'agent qui écrit la preuve ; vérifier la proposition réellement exprimée, ses dépendances et ses **axiomes**, pas seulement la compilation.
- **Lot 5 (wobble aux frontières)** : **lecture seule**, aucune modification de seuil pendant l'audit ; les faits d'abord, les corrections ensuite.

**Lacune de l'étude** : le mécanisme intellectuel de la revendication de novembre est peu analysé — le **transfert d'une structure d'un domaine à l'autre** et ce qui reste invariant. Complément à produire : (1) rôle du problème simplifié sur les corps finis comme point d'appui de la construction générale ; (2) étapes du transfert méthodes de Stepanov → analyse de Fourier → constructions automorphes ; (3) correspondances démontrées vs analogies suggérées par le récit. Le contenu de novembre reste **REVENDIQUÉ**.

**Séquence retenue** : (1) audit des raccords précédents (décisions `INTEGREE`, diagnostic de `sandbox/motivation_resultats.jsonl`) ; (2) ordre tray `go_owner` avec demande d'autorisation explicite et NR interdisant à tout agent d'écrire `go_owner` ; (3) complément documentaire ci-dessus ; (4) lot 5 en lecture seule ; (5) lots 1 à 4 : contrats et preuves de clôture d'abord.

**Lecture physiologique** : registre négatif = mémoire immunitaire ; arbitre aveugle = défense contre l'auto-confirmation ; contrôles négatifs = reconnaissance des faux signaux ; reconstitution indépendante = vérification de cohérence interne. Quatre fonctions à faire **émerger des organes existants**, pas quatre outils à empiler.

---

## 6. Implications de la RÉSOLUTION elle-même pour Nokido (21/11, analyse de l'intégrateur, validée par l'owner)

Les sections 1 à 5 traitent de la **méthode** ; celle-ci, de ce que la résolution changerait si elle tient. Le contenu
de novembre reste **REVENDIQUÉ** (examen State of Proof non démarré).

**Effet technique direct : quasi nul.** RSA, ECC, ed25519 (clés d'agents), TLS, DPAPI, OAuth reposent sur la difficulté
de la factorisation et du logarithme discret ; RH ne donne aucun algorithme contre elles. En mathématiques, les
résultats conditionnels deviennent inconditionnels : avec GRH de Dirichlet (dans la revendication), Miller-Rabin à
bases <= 2·ln²(n) devient un test de primalité déterministe sans hypothèse. Nokido n'implémente aucune primitive de
théorie des nombres : rien à modifier.

**Implications réelles** (statut : ANALOGIE argumentée, sauf mention) :

- **(a) Propagation du statut épistémique conditionnel.** Une hypothèse prouvée fait changer de statut d'un coup tout
  ce qui en dépend. Nokido a les pièces sans le circuit : `retraction_status` / `superseded_by` dans `rag_chunks`,
  `superseder` (`app/forge_rag_truth.py:191`), un propagateur sur graphe (`app/forge_graph_cve_propagation.py:8`) ;
  la dette ouverte `supersession_sans_emetteur` dit que personne n'émet le changement. → **contrat a**.
- **(b) Alignement de l'énoncé.** Le plan de contrôle externe vérifie d'abord que l'énoncé Lean dit bien RH. Équivalent
  mesuré le 21/11 : des NR verts qui encodaient un défaut (audit LOT-5, S4 et S5a) et une garde satisfaite par une
  négation (« pas de RED observé ») ; la consigne `consigne:<nom>@sha12` est déjà une spécification indépendante et
  versionnée, il manque le contrôle automatique « le NR exprime la consigne ».
- **(c) Le « cadre simplifié » de Nokido est la physiologie.** Registre « correspondance démontrée / analogie suggérée »
  par organe, avec l'invariant à tester (hormone = sensibilité bornée qui décroît, jamais un ordre) ; la décision PPR
  du 20/11 (4 fausses analogies) en est le premier exemplaire ; `reward_salience` lue par son émetteur (PPR-2) en
  est un cas limite à mesurer.
- **(d) La vérification devient la ressource rare.** Si produire des preuves avec une IA se banalise, la valeur passe
  à « qui a fait quoi, vérifié comment » : worktree par provenance, ring, décision d'intégrateur, contradicteur
  interchangeable — l'argument du banc public.
- **(e) La revendication est un cas test pour le RAG.** Les fragments de novembre sont ingérés ; servis un jour comme
  faits, ils deviendraient un faux savoir. → **contrat e** : veille State of Proof qui fait passer leur statut à
  ÉTABLI ou RÉFUTÉ, avec propagation par (a).

**Selon l'issue** : preuve validée → (a) et (d) prioritaires ; réfutée → (b) et (e). (a), (b) et (e) valent dans les
deux cas. Contrats a et e : `sandbox/consignes/riemann_a_propagation_statut.md`,
`sandbox/consignes/riemann_e_veille_revendication.md`, soumis à l'owner AVANT exécution.
