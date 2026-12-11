# Mesure — droits de LaForgeTrusted sur le dépôt (19/11)

**Constat** : `forge_merge_gate reconcilier`, lancé par `run trusted_script` (compte LaForgeTrusted),
a refusé d'intégrer le rendu AGY `fa21360a0` : `unable to unlink old 'app/forge_critical_events.py': Invalid argument`.
Le même chemin avait intégré sans faute deux rapports sous `docs/` (cf9ac8859, c33a8a075).

**Mesure (icacls, 18/11 ~23 h 55)** :

| Chemin | LaForgeTrusted |
|---|---|
| `app/` (hérité `(OI)(CI)`) | `RX` — lecture + exécution seules |
| `app/forge_critical_events.py` | `(I)(RX)` |
| `docs/rapports/*.md` | `(I)(M)` — modification |

**Lecture** : ce n'est pas une panne, c'est une POLITIQUE de droits (DISABLED_BY_POLICY ≠ RESOURCE_UNAVAILABLE).
Le compte privilégié exécute le code revu mais ne le réécrit pas. Conséquence : `reconcilier` par `trusted_script`
n'intègre que des livrables hors code (`docs/`) ; un livrable de code s'intègre par cherry-pick sous le compte owner.
Changer cette ACL est un geste système réservé à l'owner.

**Défaut annexe** : le motif rendu par `forge_merge_gate` (« Invalid argument ») ne dit pas qu'il s'agit d'un refus de droits.
