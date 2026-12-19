Source lue : https://www.researchgate.net/publication/3044727_Efficient_Formulation_for_Optimal_Modulo_Schedulers ; texte intégral : oui

# Fiche Technique : Efficient Formulation for Optimal Modulo Schedulers (ED97)
**Auteurs :** Alexandre E. Eichenberger et Edward S. Davidson (ACM SIGPLAN PLDI 1997)

---

## 1. Problème Traité
Le pipelining logiciel par modulo scheduling est traditionnellement résolu soit par des heuristiques (comme IMS de Rau), soit de manière exacte par Programmation Linéaire en Nombres Entiers (PLNE / ILP). Bien que les heuristiques soient rapides, les formulations exactes ILP sont indispensables pour :
1. Établir une référence absolue d'optimalité afin d'évaluer et de calibrer les heuristiques ;
2. Résoudre les cas complexes à fortes contraintes de récurrence et de ressources où les heuristiques échouent ou gonflent l'intervalle d'initiation $II$.

Cependant, les formulations ILP antérieures (notamment Govindarajan et al.) souffraient d'un espace de recherche combinatoire gigantesque, d'un relâchement linéaire très lâche (*loose LP relaxation*), et d'arbres de *Branch-and-Bound* explosant exponentiellement en temps de calcul.

Eichenberger et Davidson introduisent une reformulation mathématique novatrice du problème d'ordonnancement modulo, dénommée **ED97**, qui resserre considérablement l'enveloppe convexe du polyèdre des solutions et divise le temps de résolution par plusieurs ordres de grandeur.

---

## 2. Formulation Mathématique et Décomposition

### 2.1 Décomposition du Temps d'Exécution
Dans la formulation ED97, pour chaque opération $i \in V$, son instant d'exécution absolu $t_i$ dans la première itération de la boucle est décomposé en deux composantes :
$$t_i = k_i \cdot II + m_i$$
Où :
- $II$ est l'intervalle d'initiation (fixé pour chaque passe de faisabilité) ;
- $k_i \in \mathbb{Z}_{\ge 0}$ est l'indice d'étage ou de strate (*iteration stage*), indiquant dans quelle réplique temporelle l'opération se situe ;
- $m_i \in \{0, 1, \dots, II-1\}$ est la phase modulo, c'est-à-dire l'instant d'émission au sein du cycle de répétition du noyau modulo ($m_i = t_i \pmod{II}$).

Pour les contraintes de ressources, la phase modulo $m_i$ est souvent encodée à l'aide de variables indicatrices binaires $x_{i, p} \in \{0, 1\}$ :
$$x_{i, p} = 1 \iff m_i = p \quad (\forall p \in \{0, \dots, II-1\})$$
Avec la contrainte de complétude unique :
$$\sum_{p=0}^{II-1} x_{i, p} = 1 \quad \forall i \in V$$
Et l'expression de la phase :
$$m_i = \sum_{p=0}^{II-1} p \cdot x_{i, p}$$

### 2.2 Contraintes de Précédence et Propriété 0-1
Pour chaque arc de dépendance de données $(i, j) \in E$ caractérisé par une latence $lat_i$ et une distance d'itération $d_{i,j}$ :
$$t_j - t_i \ge lat_i - d_{i,j} \cdot II$$
En substituant $t = k \cdot II + m$ :
$$(k_j \cdot II + m_j) - (k_i \cdot II + m_i) \ge lat_i - d_{i,j} \cdot II$$
Soit réécrit :
$$k_j - k_i + \frac{m_j - m_i}{II} \ge \frac{lat_i}{II} - d_{i,j}$$

La percée d'Eichenberger & Davidson consiste à linéariser ces contraintes de façon à ce que la matrice des contraintes possède une structure unimodulaire ou semi-totale unimodulaire (coefficients $0$, $1$ ou $-1$). Ils introduisent des variables d'écart d'étage et des bornes dérivées du graphe de dépendance qui empêchent les solutions fractionnaires irréalistes lors de la relaxation continue.

### 2.3 Contraintes de Ressources
Soit $R_k$ un type d'unité fonctionnelle disposant de $C_k$ exemplaires identiques.
Pour chaque unité fonctionnelle $R_k$ et pour chaque cycle de phase modulo $p \in \{0, \dots, II-1\}$ :
$$\sum_{i \in V, \text{type}(i) = R_k} x_{i, p} \le C_k$$
Cette inégalité garantit que le nombre d'opérations exécutées à la phase modulo $p$ ne dépasse jamais la capacité $C_k$ de la ressource.

### 2.4 Espace des Bornes Temporelles (Tight Window Bounds)
Avant de lancer le solveur ILP, un prétraitement calcule pour chaque opération $i$ ses bornes au plus tôt ($ASAP_i$) et au plus tard ($ALAP_i$) conditionnées par les circuits de récurrence élémentaires du graphe, bornant strictement les plages de $k_i$.

---

## 3. Algorithme Pas à Pas du Solveur Optimal

1. **Calcul des bornes de départ :**
   - Calculer $ResMII$ et $RecMII$. Fixer $II = \max(ResMII, RecMII)$.
2. **Construction du modèle ILP pour le $II$ courant :**
   - Générer les variables binaires de phase $x_{i, p}$ et les variables d'étage $k_i$.
   - Instancier les équations de dépendance resserrées (ED97).
   - Instancier les contraintes de capacité par ressource et par phase modulo.
3. **Résolution par Programmation Linéaire :**
   - Résoudre la relaxation linéaire (LP). Si la relaxation est infaisable, le $II$ est mathématiquement irréalisable $\rightarrow$ incrémenter $II$ et recommencer.
   - Si la relaxation est réalisable, démarrer le *Branch-and-Bound* en branchant prioritairement sur les variables de phase modulo $x_{i, p}$ des opérations appartenant aux cycles de récurrence les plus tendus.
4. **Optimisation secondaire (pression de registres) :**
   - Une fois le $II$ optimal minimal prouvé, réinjecter une fonction objectif minimisant la durée de vie totale des variables ($\sum Lifetimes$) ou le nombre maximal de variables vivantes simultanément (*MaxLive* / *buffers modulo*).

---

## 4. Heuristiques, Paramètres et Améliorations
- **Ordre de branchement :** Brancher d'abord sur l'attribution de phase modulo ($x_{i,p}$) plutôt que sur les indices d'étage ($k_i$). Dès que les phases modulo sont fixées, le sous-problème résiduel pour trouver les $k_i$ devient un problème d'ordonnancement sans modulo (de type chemin le plus long / simplexe pour réseaux), résoluble en temps polynomial !
- **Élimination de symétrie :** Fixer $t_{\text{racine}} = 0$ pour une opération pivot d'un cycle de récurrence majeur pour éliminer les permutations circulaires triviales modulo $II$.

---

## 5. Résultats Chiffrés et Limites
- **Résultats de l'article :**
  - Sur les 1 327 boucles testées issues de benchmarks réels (Perfect Club, SPEC), la formulation ED97 résout l'optimalité en quelques fractions de seconde par boucle, alors que les formulations précédentes dépassaient le timeout sur plus de 15 % des cas.
  - La relaxation continue fournit une borne inférieure exacte dans la quasi-totalité des boucles, réduisant le parcours d'arborescence *branch-and-bound* à quelques nœuds.
- **Limites :**
  - Pour des graphes de boucles très larges ($> 200$ instructions) avec un $II$ élevé, le nombre de variables binaires $x_{i, p}$ ($N \times II$) croît quadratiquement.
  - La gestion directe de ressources non pipelinées multi-cycles complique l'écriture des contraintes de phase.

---

## 6. Application à une Machine VLIW à Unités Hétérogènes
**Configuration cible :**
- 12 ALU, 6 VALU, 2 LOAD, 2 STORE, 1 FLOW par cycle.
- Mémoire scratchpad de 1 536 mots.

### 6.1 Formulation des Contraintes de Ressources
Pour la machine VLIW cible, les contraintes de capacité de ressources par phase $p \in \{0, \dots, II-1\}$ s'écrivent :
$$\sum_{i \in V_{\text{ALU}}} x_{i, p} \le 12$$
$$\sum_{i \in V_{\text{VALU}}} x_{i, p} \le 6$$
$$\sum_{i \in V_{\text{LOAD}}} x_{i, p} \le 2$$
$$\sum_{i \in V_{\text{STORE}}} x_{i, p} \le 2$$
$$\sum_{i \in V_{\text{FLOW}}} x_{i, p} \le 1$$

### 6.2 Avantage Décisif de la Décomposition ED97 sur cette Architecture
Sur une architecture VLIW aussi large (paquet de 23 unités fonctionnelles par cycle) :
1. **Saturation sélective :** Si un noyau est borné par les transferts scratchpad ($N_{\text{LOAD}} + N_{\text{STORE}}$ élevé), seules les contraintes de capacité LOAD/STORE sont serrées. Le solveur ED97 attribue quasi-instantanément les phases des ALU et VALU sans multiplier les branches de décision grâce à la relaxation LP.
2. **Gestion de l'empreinte Scratchpad (1 536 mots) :**
   Dans une seconde étape d'optimisation (MinLive), on ajoute la contrainte sur le nombre maximum de valeurs actives en scratchpad à tout cycle $\tau$ :
   $$\text{ActiveScratch}(\tau) \le 1536 \quad \forall \tau \in [0, II-1]$$
   Ceci permet de trouver le débit maximal sans provoquer de dépassement de la mémoire locale dédiée.
