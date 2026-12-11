# Complément ETUDE-1-C : Le transfert structurel (novembre 2026)

- **Date** : 2026-11-21
- **Statut** : Lecture seule — Complément documentaire à [etude_riemann_mecanismes_nokido_20261120.md](etude_riemann_mecanismes_nokido_20261120.md) (suite à la contre-expertise du 21/11, section 5).
- **Règle de véracité** : Chaque affirmation porte sa citation (`[chunk:...]` ou `web:...`) et un statut (**ÉTABLI** / **REVENDIQUÉ** / **ANALOGIE** / **ILLISIBLE**). Le contenu de novembre 2026 reste **REVENDIQUÉ** (examen non démarré par *State of Proof* : *« Examination not started — Inclusion is not validation »*, `[chunk:doc_25729a26c523a9e8]`). Ce que les sources ingérées ne disent pas est marqué **ILLISIBLE** sans complétion mathématique inventée.

---

## 1. Rôle du problème simplifié sur les corps finis comme point d'appui

- **Ce que disent les sources** :
  - Dans sa note du 20/11/2026 (`web:alpo.ge/remark.pdf`, `[chunk:doc_15603c65334b4161]`), Levent Alpöge décrit une démarche consistant à partir d'un cadre simplifié (*« a toy setting »*) combinant deux idées distinctes, dont l'une était déjà nouvelle et surprenante, rendant très simple l'une des *« ombres de Riemann »* (*« one of the shadows of Riemann over which we mathematicians felt most triumph »*), puis à guider le travail vers *« la bonne situation analogue à ce cadre simplifié »* (*« I guided us to the right situation analogous to that toy setting »*). **Statut : REVENDIQUÉ**.
  - Le même texte évoque l'étonnement devant l'ampleur des mathématiques mobilisées (*« seeing all of number theory’s beauty brought together »*, `web:alpo.ge/remark.pdf`, `[chunk:doc_d073d5803c06ce1d]`). **Statut : REVENDIQUÉ**.
- **Ce que les sources ne disent pas** :
  - L'identification explicite du *« toy setting »* aux **corps finis** (ou aux courbes sur les corps finis / analogue de Weil), ainsi que le détail technique de la manière dont ce problème simplifié sert de point d'appui à la construction générale pour $\zeta(s)$ et les fonctions $L$ de Dirichlet, ne figurent pas dans les extraits disponibles de `veille_recherche`. **Statut : ILLISIBLE**.

---

## 2. Étapes du transfert : méthodes de Stepanov → analyse de Fourier → constructions automorphes

- **Méthodes de Stepanov** : **ILLISIBLE** dans le corpus `veille_recherche` (aucun chunk récupéré pour `alpo.ge/remark.pdf` ou `stateofproof.org` ne mentionne Stepanov ni ne détaille ses étapes).
- **Analyse de Fourier** :
  - **ÉTABLI (août 2026, autre campagne)** : dans les travaux d'août 2026 (`web:assets.claude.com/d7f3ecf1d01392d887f8bc974ca187e2a121b1ed.pdf`, `[chunk:doc_4e5899c79d4359d6]`, `[chunk:doc_190bc008be88fb99]`), l'analyse de Fourier intervient via la transformée de Fourier $w := \hat{k}$ du noyau de Gram $k(z, z') = \sum_j h_j(z)\overline{h_j(z')}$ (positivité de Bochner, support dans $[-L/2, L/2]$) et la formule explicite de Weil.
  - **REVENDIQUÉ (novembre 2026)** : le rôle précis de l'analyse de Fourier dans la preuve revendiquée par Alpöge (`alpo.ge/remark.pdf`) est **ILLISIBLE** dans les chunks disponibles.
- **Constructions automorphes** : **ILLISIBLE** dans le corpus `veille_recherche` (aucun chunk récupéré pour novembre 2026 ne décrit de constructions automorphes ni leur articulation avec Stepanov ou Fourier).

---

## 3. Correspondances démontrées vs analogies suggérées

| Élément | Statut | Citation |
|---|---|---|
| Passage d'un *« toy setting »* (où une « ombre de Riemann » devient très simple) à une *« situation analogue »* pour RH et GRH | **ANALOGIE** (et **REVENDIQUÉ**) | `web:alpo.ge/remark.pdf` (`[chunk:doc_15603c65334b4161]`) : *« I guided us to the right situation analogous to that toy setting »* |
| Formalisation en Lean de RH classique et GRH de Dirichlet avec Claude comme collaborateur | **REVENDIQUÉ** (non examiné) | `web:stateofproof.org/paper-watch/paper-2026-11-20-a-claimed-proof-of-the-riemann-hypothesis` (`[chunk:doc_25729a26c523a9e8]`) |
| Plan de contrôle externe : comparer les déclarations Lean et leurs quantificateurs aux énoncés standard | **ÉTABLI** (comme protocole d'examen, non exécuté) | `web:stateofproof.org/paper-watch/paper-2026-11-20-a-claimed-proof-of-the-riemann-hypothesis` (`[chunk:doc_25729a26c523a9e8]`, `[chunk:doc_32e7d7f28e81f6dc]`) |
| Correspondances techniques démontrées entre corps finis, Stepanov, Fourier et formes automorphes dans `remark.pdf` | **ILLISIBLE** | Non présent dans les chunks `veille_recherche` |

---

## 4. Transposition à Nokido : transférer une structure et identifier ce qui reste invariant

Dans le contexte des organes existants recensés dans [etude_riemann_mecanismes_nokido_20261120.md](etude_riemann_mecanismes_nokido_20261120.md) (section 2 et section 5), « transférer une structure d'un domaine à un autre, puis identifier ce qui reste invariant » correspond à des pistes **ANALOGIE** sur les organes suivants (aucun lot de code proposé ici) :

1. **Spécification Lean indépendante vs implémentation (`tools/forge_lean_verify.py`)** :
   - *Transfert* : passer d'une exigence en langage naturel / contrat de lot à une proposition Lean formelle.
   - *Invariant à préserver* : les quantificateurs, dépendances et axiomes de la spécification (vérifiés par un contrôle d'alignement préalable, comme le *check plan* de *State of Proof*, section 5, Lot 4). **Statut : ANALOGIE**.
2. **Mémoire des pistes négatives (`tools/forge_symptom_index.py`, `app/forge_memoire_active.py`)** :
   - *Transfert* : transposer un échec constaté dans un contexte (sha, environnement, domaine testé) vers une nouvelle session ou un autre module.
   - *Invariant à préserver* : l'hypothèse, le contre-exemple précis et les **conditions de réouverture** (section 5, Lot 2), afin de ne pas figer un échec local en dogme global. **Statut : ANALOGIE**.
3. **Contrôles négatifs et barrières (`tools/forge_kpi_methode.py`, `app/forge_scorecard.py`)** :
   - *Transfert* : appliquer une métrique ou heuristique d'un domaine de test à un domaine de production.
   - *Invariant à préserver* : un témoin négatif indépendant de la méthode évaluée, défini selon la propriété examinée (section 5, Lot 3). **Statut : ANALOGIE**.
4. **Isolement des arbitres aveugles (`tools/forge_pair_mcp.py`, `app/forge_mutation_judge.py`, `tools/forge_worktree.py`)** :
   - *Transfert* : déléguer la vérification d'un même joint d'argument à deux arbitres isolés.
   - *Invariant à préserver* : l'étanchéité du contexte (absence de fuite via tableau noir, capsules, RAG ou consignes communes, vérifiable par information-canari, section 5, Lot 1). **Statut : ANALOGIE**.
