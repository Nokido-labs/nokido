Source lue : https://pldi26.sigplan.org/details/egraphs-2026-papers/4/A-Joint-Approach-to-Instruction-Scheduling-and-Algebraic-Rewriting-with-E-Graphs ; texte intégral : oui

# Fiche Technique : Scheduling Modulo Equality (SME)
**Auteurs :** Qiantan Hong, Rupanshu Soi, Alex Aiken (Stanford University, EGRAPHS @ PLDI 2026)

---

## 1. Problème Traité
Dans les compilateurs optimisateurs traditionnels, deux phases cruciales pour la performance sont exécutées de manière complètement disjointe et séquentielle :
1. **La réécriture algébrique** : simplifie les expressions arithmétiques, factorise les calculs et applique des identités mathématiques (associativité, commutativité, distributivité, FMAs). Aujourd'hui, l'état de l'art utilise la saturation d'égalité (*Equality Saturation*) sur des graphes d'équivalence (*e-graphs*).
2. **L'ordonnancement des instructions (*Instruction Scheduling*)** : prend un graphe de dépendance figé et place les opérations dans le temps pour maximiser l'utilisation des unités d'exécution et respecter les latences.

**Le dilemme de la séparation séquentielle :**
- Si la réécriture algébrique a lieu en premier, elle choisit une forme canonique (souvent celle minimisant le nombre total d'opérations, comme la règle de Horner pour les polynômes) sans avoir conscience du parallélisme d'instructions (ILP) ou du nombre d'unités de calcul physiques disponibles.
- L'ordonnanceur d'instructions en aval est alors prisonnier d'un graphe dont le chemin critique peut être inutilement long ou inadapté à la largeur VLIW/SIMD de la machine.
- À l'inverse, ordonnancer avant de réécrire prive l'ordonnanceur des nombreuses variantes algébriques équivalentes (ex. factorisations parallèles vs séquentielles).

SME résout ce problème en formulant **conjointement l'extraction de l'e-graphe et l'ordonnancement d'instructions** au sein d'un modèle d'optimisation unifié par Programmation Linéaire en Nombres Entiers (PLNE / ILP).

---

## 2. Formulation Mathématique et Couplage E-Graphe + Ordonnancement

### 2.1 Modèle E-Graphe
Un e-graphe est un graphe orienté composé de :
- Classes d'équivalence d'expressions appelées **e-classes** $C \in \mathcal{C}$ ;
- Nœuds d'opérations concrètes appelés **e-nodes** $n \in \mathcal{N}$. Un e-node $n = f(c_1, c_2, \dots, c_k)$ représente un opérateur $f$ dont les enfants sont des e-classes $c_i \in \mathcal{C}$. Chaque e-node appartient à une e-classe unique $\text{class}(n)$.

### 2.2 Variables de Décision du Modèle ILP Conjoint
Pour lier l'extraction algébrique et l'ordonnancement dans le temps $t \in \{0, 1, \dots, T-1\}$ (où $T$ est un horizon temporel borné) :
1. **Sélection de nœud et de cycle :**
   $X_{n, t} \in \{0, 1\}$ vaut $1$ si l'e-node $n$ est sélectionné pour être extrait **et** commence son exécution au cycle $t$.
2. **Activation de nœud :**
   $x_n = \sum_{t=0}^{T-1} X_{n, t} \in \{0, 1\}$ indique si le nœud $n$ fait partie du programme final extrait.
3. **Disponibilité temporelle d'une e-classe :**
   $A_{c, t} \in \{0, 1\}$ vaut $1$ si la valeur de l'e-classe $c$ a été calculée et est disponible au plus tard au cycle $t$.

### 2.3 Contraintes Structurelles d'Extraction d'E-Graphe
1. **Complétude des e-classes sélectionnées :**
   Si une e-classe $c$ est requise (notamment les e-classes racines représentant les sorties du bloc de base), exactement un e-node appartenant à $c$ doit être activé :
   $$\sum_{n \in \text{nodes}(c)} x_n = 1 \quad \forall c \in \text{Roots}$$
   Et pour toute e-classe interne requise par un nœud parent sélectionné :
   $$x_n \le \sum_{n' \in \text{nodes}(c_i)} x_{n'} \quad \forall n, \forall c_i \in \text{children}(n)$$
2. **Acyclicité d'extraction :**
   Afin d'éviter les cycles vicieux d'équivalence ($a = b$ et $b = a$), des contraintes de rang topologique ou de flux garantissent que le sous-graphe extrait est un DAG strict.

### 2.4 Contraintes Conjointes d'Ordonnancement et de Latence
1. **Disponibilité des opérandes :**
   Un e-node $n$ ne peut démarrer au cycle $t$ que si toutes ses classes d'entrée $c_i \in \text{children}(n)$ sont déjà disponibles à l'instant $t$ :
   $$X_{n, t} \le A_{c_i, t} \quad \forall c_i \in \text{children}(n), \forall t$$
2. **Propagation de latence :**
   Soit $\delta(n)$ la latence d'exécution de l'opérateur de $n$. Lorsqu'un nœud $n \in \text{nodes}(c)$ termine, il rend disponible sa classe $c$ pour les cycles ultérieurs :
   $$A_{c, t + \delta(n)} \ge X_{n, t}$$
   Avec monotonicité temporelle : $A_{c, t} \le A_{c, t+1}$.

### 2.5 Contraintes de Ressources Matérielles
Pour chaque type d'unité fonctionnelle $r \in \mathcal{R}$ ayant une capacité de $K_r$ unités disponibles par cycle :
$$\sum_{n \in \mathcal{N}, \text{unit}(n) = r} X_{n, t} \le K_r \quad \forall t \in \{0, \dots, T-1\}$$

### 2.6 Fonction Objectif
Le modèle cherche à minimiser la latence totale d'achèvement (*makespan*) ou le coût pondéré des cycles :
$$\min \max_{c \in \text{Roots}} \min \{ t \mid A_{c, t} = 1 \}$$
(Linéarisé classiquement sous la forme $\min T_{\text{total}}$ avec $T_{\text{total}} \ge t \cdot X_{n, t} + \delta(n)$ pour tout nœud racine extrait).

---

## 3. Algorithme Pas à Pas (Architecture SME)

1. **Phase d'Égalité et de Saturation (Front-end E-Graph) :**
   - Prendre l'AST du bloc ou du corps de boucle ;
   - Insérer les expressions dans l'e-graphe ;
   - Appliquer les règles de réécriture algébrique (associativité, distributivité, factorisations, substitutions d'opérations de même coût ou de coûts différents) jusqu'à saturation ou quota d'itérations.
2. **Génération du Modèle ILP Conjoint :**
   - Calculer les bornes temporelles d'accessibilité au plus tôt ($t_{\min}(n)$) et au plus tard ($t_{\max}(n)$) par e-node pour limiter le nombre de variables $X_{n, t}$.
   - Émettre les contraintes d'extraction et les contraintes d'occupation des unités d'exécution.
3. **Résolution ILP & Extraction :**
   - Donner le modèle à un solveur ILP (Gurobi, HiGHS ou CBC) ;
   - Le solveur explore simultanément le choix de la variante algébrique optimale et l'alignement des instructions dans les créneaux machine.
4. **Génération de Code Machine :**
   - L'assignation $X_{n, t} = 1$ donne directement à la fois l'instruction à émettre et son cycle exact dans le flux VLIW.

---

## 4. Heuristiques et Paramètres
- **Élagage de l'E-Graphe (*E-graph Pruning*)** : Avant la génération ILP, filtrer les e-nodes redondants ou manifestement dominés par d'autres en nombre d'opérations et profondeur de dépendance.
- **Horizon Temporel Estimé ($T$)** : Fixer la borne supérieure $T$ via une heuristique de liste standard sur la variante la plus simple, puis resserrer $T$ au cours de la recherche.
- **Contraintes de Symétrie** : Briser les symétries induites par les opérations commutatives ($a+b$ vs $b+a$) pour accélérer le solveur.

---

## 5. Résultats Chiffrés et Limites
- **Résultats expérimentaux (Hong, Soi, Aiken) :**
  - Sur des micro-noyaux de calcul intensif (évaluation de polynômes de degrés variés, sommes préfixes / *prefix sums*, filtres FIR/IIR) sur CPU superscalaire et architectures GPU :
  - SME découvre automatiquement des formes algébriques hybrides (mélange de méthode de Horner pour économiser les multiplicateurs et d'arbres de réduction pour maximiser le parallélisme) ;
  - Gains de performance : **jusqu'à 2,15× de speedup** par rapport aux compilateurs de pointe conventionnels (qui appliquent réécriture puis ordonnancement de manière étanche).
- **Limites :**
  - Temps de compilation élevé : l'explosion combinatoire de la saturation combinée à la taille du modèle ILP restreint actuellement l'utilisation de SME aux blocs de base critiques et aux boucles de calcul intensif (*hot loops*).

---

## 6. Application à une Machine VLIW à Unités Hétérogènes
**Configuration cible :**
- 12 ALU, 6 VALU, 2 LOAD, 2 STORE, 1 FLOW par cycle.
- Mémoire scratchpad : 1 536 mots.

### 6.1 Avantage Majeur du Couplage SME sur VLIW Asymétrique
Sur une machine comportant 12 ALU scalaires mais seulement 6 VALU vectorielles et un goulot de 2 LOAD / 2 STORE par cycle :
1. **Arbitrage Scalaire vs Vectoriel :**
   L'e-graphe peut contenir simultanément la forme scalaire déroulée d'une expression (utilisant jusqu'à 12 ALU par cycle) et sa forme vectorisée compacte (utilisant les 6 VALU). SME choisit automatiquement la variante qui comble les slots d'instructions sous-utilisés à chaque cycle sans saturer les 6 VALU.
2. **Couplage Mémoire Scratchpad / Calcul :**
   Dans une architecture limitée à 2 LOAD / 2 STORE par cycle et 1 536 mots de scratchpad :
   - Les règles de réécriture algébrique permettent de réordonner les factorisations pour réutiliser immédiatement une valeur présente en registre plutôt que de déclencher un stockage / rechargement en scratchpad.
   - SME évite les factorisations algébriques qui augmenteraient artificiellement le nombre de valeurs temporaires vivantes au-delà de la capacité de registres/scratchpad de 1 536 mots.
3. **Formulation des Contraintes de Ressources Machine :**
   Pour chaque cycle $t$ :
   $$\sum_{n \in \mathcal{N}_{\text{ALU}}} X_{n, t} \le 12, \quad \sum_{n \in \mathcal{N}_{\text{VALU}}} X_{n, t} \le 6$$
   $$\sum_{n \in \mathcal{N}_{\text{LOAD}}} X_{n, t} \le 2, \quad \sum_{n \in \mathcal{N}_{\text{STORE}}} X_{n, t} \le 2, \quad \sum_{n \in \mathcal{N}_{\text{FLOW}}} X_{n, t} \le 1$$
   L'extraction conjointe garantit un remplissage quasi parfait des très larges paquets VLIW (23 opérations par cycle).
