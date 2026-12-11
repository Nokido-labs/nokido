# ADR-013 : Un slot parallèle = un profil et un client OAuth propres, jamais de jeton cloné

**Date** : 2026-11-07
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis la fiche owner)

## Contexte

Des révocations de la famille OAuth d'un client ont suivi un rejeu de jeton et une course probable entre sessions d'un même profil. Cloner un jeton recrée la collision : le hub voit une seule famille.

## Décision

Le parallélisme d'un CLI = un slot avec son `HOME`, son `TEMP` et son client OAuth sur le hub, autorisé une fois par l'owner. Rien n'est cloné, pas de courtier de jeton. Un slot s'ouvre seulement si la RAM le permet. La règle s'étend à tous les CLI à déclinaisons.

## Conséquences

- Un nouveau profil ne porte ni MCP ni permissions : les poser explicitement.

## Preuve dans le code

- `app/forge_agent_proxy.py:1967` lit `LAFORGE_AGY_HOME` ; `tools/forge_task_executor.py:134` lit `LAFORGE_TASK_PARALLEL`.
- L'extension aux autres CLI : INCONNU.

Source : fiche `decision_un_profil_autorise_par_slot_2026-11-07`
