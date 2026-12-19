Source lue : https://www.hpl.hp.com/techreports/94/HPL-94-115.pdf ; texte intégral : oui

# Fiche Technique : Iterative Modulo Scheduling (IMS)
**Auteur :** B. Ramakrishna Rau (Hewlett-Packard Laboratories, HPL-94-115, MICRO-27 1994 / IJPP 1996)

---

## 1. Problème Traité
L'ordonnancement modulo (*Modulo Scheduling*) est la technique fondamentale de pipelining logiciel (*Software Pipelining*) pour boucles les plus internes (*innermost loops*). L'objectif est d'exploiter le parallélisme au niveau des instructions (ILP) en entrelaçant l'exécution de cycles d'itérations successives espacées d'un intervalle fixe d'initiation $II$ (*Initiation Interval*).

Avant ce travail, le modulo scheduling était réputé :
- Soit impraticable en production en raison de sa complexité d'exploration combinatoire (recherche exhaustive par retour sur trace / *backtracking* ou formulations entières lentes) ;
- Soit sous-optimal à cause d'heuristiques rigides sans retour arrière (*one-pass list schedulers*) qui échouent fréquemment à trouver un ordonnancement au $II$ minimal ($MII$) dès qu'une ressource est saturée.

Rau introduit une méthode heuristique itérative robuste capable de traiter des graphes de dépendance avec récurrences et des contraintes matérielles réalistes (ressources non pipelinées, réservations complexes) tout en affichant un temps de compilation quasi linéaire.

---

## 2. Formulation Mathématique et Bornes

### 2.1 Bornes Inférieures de l'Intervalle d'Initiation (MII)
Le Minimum Initiation Interval ($MII$) est la borne inférieure absolue :
$$MII = \max(ResMII, RecMII)$$

1. **Borne liée aux ressources ($ResMII$)** :
   Pour chaque type de ressource matérielle $r \in R$, soit $N_r$ le nombre d'unités disponibles et $U_r$ le nombre total de cycles d'utilisation de cette ressource requis par une seule itération de la boucle :
   $$ResMII = \max_{r \in R} \left\lceil \frac{U_r}{N_r} \right\rceil$$

2. **Borne liée aux récurrences ($RecMII$)** :
   Dans le graphe de dépendance de données (DDG) $G=(V, E)$, chaque arc $e = (u, v)$ porte une latence $lat(e)$ et une distance d'itération $dist(e)$ (le nombre d'itérations séparant la production et la consommation). Pour tout circuit élémentaire $C$ dans le DDG :
   $$RecMII = \max_{C \in \text{Circuits}} \left\lceil \frac{\sum_{e \in C} lat(e)}{\sum_{e \in C} dist(e)} \right\rceil$$

### 2.2 Table de Réservation Modulo (MRT - Modulo Reservation Table)
L'espace des ressources est modulo $II$. Une opération placée au cycle absolu $t$ consomme la ressource $r$ au cycle modulo :
$$m = t \pmod{II}$$
Une collision modulo survient si deux opérations utilisent la même unité physique au même cycle de phase modulo $m$.

### 2.3 Contraintes de Précédence Temporelle
Pour tout arc de dépendance $(u, v) \in E$ :
$$t(v) - t(u) \ge lat(u) - dist(u, v) \cdot II$$

---

## 3. Algorithme Pas à Pas (Pseudo-code)

Le framework se compose d'un pilote externe (`ModuloSchedule`) qui incrémente $II$ et d'un ordonnanceur itératif interne (`IterativeSchedule`).

### 3.1 Pilote Externe
```pascal
procedure ModuloSchedule (BudgetRatio: real);
var
  II, Budget, N: integer;
  Scheduled: boolean;
begin
  N := NumberOfOperations();
  ResMII := ComputeResMII();
  RecMII := ComputeRecMII();
  II := max(ResMII, RecMII);
  Budget := trunc(BudgetRatio * N);
  
  Scheduled := false;
  while not Scheduled do
  begin
    Scheduled := IterativeSchedule(II, Budget);
    if not Scheduled then
      II := II + 1;
  end;
  ReconstructLoopCode(); // Prologue, Kernel modulo, Epilogue
end;
```

### 3.2 Ordonnanceur Itératif avec Déplacement de Conflit (Ripping-up)
Le point clé réside dans le calcul de la fenêtre $[MinTime(u), MaxTime(u)]$ pour une opération candidate $u$ :
- $MinTime(u) = \max_{(p, u) \in E, p \text{ scheduled}} (t(p) + lat(p) - dist(p, u) \cdot II)$
- Si $MinTime$ n'a pas de contrainte (pas de prédécesseur ordonné), $MinTime(u) = 0$.

L'algorithme explore les cycles $t \in [MinTime(u), MinTime(u) + II - 1]$ :
1. Si un créneau sans conflit de ressource existe dans cette fenêtre, $u$ y est placée.
2. Si aucun créneau libre n'existe, $u$ est forcée au cycle $t = MinTime(u)$ (ou selon une heuristique de conflit minimal). **Toutes les opérations préalablement ordonnées en conflit de ressource ou de dépendance avec ce placement sont éjectées (un-scheduled)** et remises dans la file des candidats.
3. Le compteur d'opérations ordonnancées décrémente `Budget`. Si `Budget` s'épuise avant convergence vers un ordonnancement complet et valide, l'essai échoue pour ce $II$.

---

## 4. Heuristiques et Paramètres
- **BudgetRatio** : Contrôle le compromis entre effort de compilation et qualité. Expérimentalement, Rau démontre qu'un `BudgetRatio` compris entre 2 et 4 suffit pour ordonnancer la grande majorité des boucles au $MII$ optimal.
- **Priorité de Sélection** : Les opérations appartenant à des cycles de récurrence (déterminés par les composantes fortement connexes du DDG) sont priorisées. À l'intérieur d'un composant, la priorité repose sur la hauteur de chemin critique (*Height-Based Priority*).
- **Gestion des Éjections** : Pour éviter les cycles infinis d'éjection mutuelle (ping-pong), des pénalités ou un historique de placement peuvent biaiser le choix des créneaux de remplacement.

---

## 5. Résultats Chiffrés et Limites
- **Résultats** : Sur la suite de benchmarks de HP Labs (Fortran Perfect Club, SPEC89, boucles vectorielles), l'IMS trouve un ordonnancement au $MII$ théorique pour plus de 96 % des boucles avec `BudgetRatio = 2.5`. Moins de 1 % des boucles nécessitent un $II > MII + 1$.
- **Limites** :
  - Sensibilité à la pression de registres : l'IMS minimise $II$ sans se préoccuper directement de la durée de vie des variables (*live ranges*). Cela peut entraîner un débordement des registres (*register spilling*) nécessitant l'insertion de stores/loads parasites.
  - Dépendances conditionnelles : requiert une conversion if-conversion / exécution prédictive (*predication*).

---

## 6. Application à une Machine VLIW à Unités Hétérogènes
**Configuration cible :**
- Largeur de paquet VLIW hétérogène : 12 ALU, 6 VALU (vectorielles), 2 LOAD, 2 STORE, 1 FLOW (saut/branchement) par cycle.
- Mémoire locale / Scratchpad : 1 536 mots.

### 6.1 Calcul du ResMII
Pour une boucle vectorielle/scalaire intensifiée, le $ResMII$ est calculé par sous-système :
$$ResMII = \max \left( \left\lceil \frac{N_{\text{ALU}}}{12} \right\rceil, \left\lceil \frac{N_{\text{VALU}}}{6} \right\rceil, \left\lceil \frac{N_{\text{LOAD}}}{2} \right\rceil, \left\lceil \frac{N_{\text{STORE}}}{2} \right\rceil, \left\lceil \frac{N_{\text{FLOW}}}{1} \right\rceil \right)$$
Dans les noyaux de calcul d'algèbre linéaire ou de transformation de tenseurs, le goulet d'étranglement est systématiquement la mémoire locale (2 LOAD / 2 STORE, soit au plus 4 transferts scratchpad par cycle) ou les 6 VALU.

### 6.2 Table de Réservation Modulo VLIW
La table MRT doit comporter 5 dimensions de vecteurs de réservation pour chaque cycle $m \in [0, II-1]$ :
- Masque de 12 bits pour les ALU scalaires,
- Masque de 6 bits pour les VALU,
- Masques de 2 bits chacun pour les ports LOAD et STORE du scratchpad,
- Masque de 1 bit pour le slot FLOW.

### 6.3 Gestion du Scratchpad (1 536 mots)
Dans une machine VLIW avec scratchpad limité à 1 536 mots :
1. Tout dépassement de registre nécessite un spilling direct dans le scratchpad, ce qui consomme des créneaux critiques de LOAD/STORE et augmente mécaniquement $ResMII$.
2. L'algorithme IMS doit être combiné avec une phase de déroulage partiel (*loop unrolling*) contrainte par la taille du scratchpad pour garantir que les tampons tournants (*modulo variable expansion*) ne dépassent pas les 1 536 mots disponibles.
