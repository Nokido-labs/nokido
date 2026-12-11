# Actionneur `liberer_ram` vs garde d'admission : deux observateurs de la même RAM (20/11/2026)

## Mesure (lecture du code, aucun service arrêté)

| | Garde d'admission (`forge_lane_admission.arbitrer_ram`) | Actionneur (`request_resources` via `liberer_ram_pour_hub`) |
|---|---|---|
| Grandeur | `available` (psutil) | `available` (psutil) |
| Source | live psutil **+ instantané publié du sampler** (`get_snapshot`, avec son âge) | `_free_now()` = psutil live **seul** |
| Règle | refuse si UNE lecture fraîche (< 10 s) est sous la réserve 4 Go | `noop` si le live >= besoin |

Les deux lisent « available » (pas « free ») ; cache et pagefile sont déjà inclus dans `available`. La
divergence tient à **l'âge et à la source** : le sampler publie une photo (3,28 Go) que le live (4,13 Go)
a déjà dépassée, mais le garde refuse sur toute lecture fraîche saturée, alors que l'actionneur ne
regardait que le live. Résultat : l'actionneur croyait n'avoir rien à faire pendant que le garde refusait,
et `noop` ne disait ni ce qui restait ni pourquoi rien n'était endormi.
(Écart annexe noté, non corrigé : le garde convertit en Go décimaux `/1e9`, l'actionneur en Gio `1024**3`.)

## Correctif (`app/forge_resource_manager.py`, `request_resources`)

- Baseline = MIN des lectures fraîches (sampler < 10 s et plus bas que le live) : même critère que le garde.
  Un sampler périmé ne gouverne pas.
- Si rien n'a été endormi et que la mesure du garde reste sous le besoin : `ok False`, `missing_gb`, et
  `raison` « rien endormi : aucun levier n'a agi (...) ; reste X Go à libérer selon la mesure du garde ».

## NR

`tests/nr/test_liberer_ram_meme_observateur_nr.py` : rouge avant correctif (2 échecs sur 3), vert après.
NR RAM existants (`liberer_ram_*`, `executeur_rend_la_ram`, `p1_ram_second_observateur`) verts.
`test_delestage_ram_par_cout_nr::test_le_delestage_epargne_une_intention_fraiche_hors_critique` échoue : il
analyse un fichier JS, que ce diff ne touche pas.
