"""Test de non-régression A30-3 : gel santé sur toutes les voies d'exposition des personas."""

import yaml

from nokido_agent.app.forge_metier_dispatch import _personas_metier
from nokido_agent.app.forge_persona_engine import PersonaEngine


def _ecrire_yaml(path, data):
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_personas_sante_intrusion_nr(tmp_path):
    """Une persona santé sans bloc gel ni garde_fou ne doit jamais être exposée."""
    _ecrire_yaml(
        tmp_path / "metier_sante_copie.yaml",
        {
            "name": "sante_copie_sans_gel",
            "slug": "sante_copie_sans_gel",
            "kb_domain": "metier_sante_copie_sans_gel",
            "domaine_sensible": "sante",
            "expertise": ["clinique"],
            "capabilities": ["conseil"],
        },
    )
    _ecrire_yaml(
        tmp_path / "metier_non_sante.yaml",
        {
            "name": "expert_reseau",
            "slug": "expert_reseau",
            "kb_domain": "metier_expert_reseau",
            "expertise": ["reseau"],
            "capabilities": ["audit"],
        },
    )

    pe = PersonaEngine(config_dir=tmp_path)
    pe.load_all()

    assert pe.get_persona("sante_copie_sans_gel") is None
    assert "sante_copie_sans_gel" in pe.personas_gelees
    assert pe.get_persona("expert_reseau") is not None

    metiers = _personas_metier(pe)
    noms = {m["name"] for m in metiers}
    assert "sante_copie_sans_gel" not in noms
    assert "expert_reseau" in noms
