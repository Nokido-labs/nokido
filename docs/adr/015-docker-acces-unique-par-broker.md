# ADR-015 : Docker et MCP Toolkit : un seul accès gouverné, le broker `docker_action`

**Date** : 2026-11-02
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Des clients (Cline, LM Studio) étaient branchés en direct sur le MCP Toolkit. Des analyses externes proposaient un pont séparé, et Gordon (assistant Docker cloud) n'a ni API ni serveur MCP.

## Décision

- Un seul accès gouverné passe par Nokido ; aucun client en direct sur les serveurs du catalogue (2026-11-02).
- Profil propre partout (broker et Gateway) sous un répertoire du dépôt ; la base du Toolkit de l'owner n'est jamais touchée ; ne pas exposer Nokido via le Gateway (2026-11-16).
- Gordon = conseiller en lecture : questions publiques, aucune action, HOME/XDG redirigés (2026-11-10).
- Étendre le broker (default-deny, ring ≤ 1, catalogue fermé de workflows, Docker Agent local sur Model Runner sans egress), jamais un pont séparé (2026-12-01, 2026-12-03).

## Conséquences

- Garde « MAJ Docker Desktop en cours » dans le keeper : ni kill ni `wsl --shutdown` (2026-12-03).

## Preuve dans le code

- `app/forge_docker_agent.py:366` (`_build_mcp_env`, profil propre), `:436` (`run_docker`), `:275` (`_decide_update`).
- `tools/forge_gordon.py` existe (pilote Gordon) ; la garde MAJ Docker Desktop : INCONNU.

Source : fiches `decision_mcp_docker_acces_unique_nokido_2026-11-02`, `decision_mcp_docker_profil_propre_2026-11-16`, fiche de décision Gordon conseiller du 2026-11-10, `decision_docker_agent_etendre_broker_2026-12-01`, `decision_docker_agent_m2m_et_garde_maj_docker_2026-12-03`
