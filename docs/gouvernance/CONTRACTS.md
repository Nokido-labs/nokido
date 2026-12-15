# Contrats de gouvernance Nokido

## Tableau de bord des contrats

| Contrat | Spécification associée | Statut |
|---|---|---|
| `SPEC_CONSEIL_MULTI_ROLES` | [SPEC_CONSEIL_MULTI_ROLES_2026-12-13.md](SPEC_CONSEIL_MULTI_ROLES_2026-12-13.md) | Phase 1 — Spécification vérifiable |

---

## Contract: SPEC_CONSEIL_MULTI_ROLES

- **Spécification** : `docs/gouvernance/SPEC_CONSEIL_MULTI_ROLES_2026-12-13.md`
- **Organes porteurs** : `app/forge_llm_router.py` (`conseiller`), `app/forge_resolver.py` (`resolve_provider_panel`), `app/forge_persona_engine.py` (`PersonaEngine`), `app/forge_metier_dispatch.py` (`_personas_metier`), `tools/nokido_hub.py`, `app/forge_mcp_registry.py`
- **Exigences couvertes** : `EX-ADV-01` à `EX-ADV-06`
- **Critères de vérification** : `tests/test_conseil_multi_roles.py`
