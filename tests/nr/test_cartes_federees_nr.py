"""Tests NR pour tools/forge_cartes_federees.py."""

from __future__ import annotations

from tools.forge_cartes_federees import (
    cle_module,
    contradictions,
    depuis_ast_index,
    depuis_census,
    depuis_history,
    depuis_proprioception,
    depuis_signal_atlas,
    federer,
)


def test_cle_module_normalisation_et_rejet():
    assert cle_module("app/forge_ssot.py") == "forge_ssot"
    assert cle_module(r"tools\forge_module_census.py") == "forge_module_census"
    assert cle_module("forge_proprioception.py") == "forge_proprioception"
    assert cle_module("forge_ast_index") == "forge_ast_index"

    assert cle_module("") is None
    assert cle_module(None) is None
    assert cle_module("FORGE_UPPER.py") is None
    assert cle_module("other_module.py") is None
    assert cle_module("tcp://127.0.0.1:8766") is None
    assert cle_module("docs/readme.md") is None


def test_non_joint_preserve_entrees_non_normalisables():
    joint, non_joint = depuis_census({
        "generated_at": "2026-12-13T10:00:00+00:00",
        "module_organ": {
            "forge_ssot.py": "Memoire",
            "inconnu_sans_prefixe.py": "Autre",
        },
    })
    assert "forge_ssot" in joint
    assert len(non_joint) == 1
    assert non_joint[0]["raw"] == "inconnu_sans_prefixe.py"


def test_source_absente_aucune_contradiction():
    c_joint, _ = depuis_census({"module_organ": {"forge_ssot.py": "Memoire"}})
    fed = federer(c_joint)
    assert contradictions(fed) == []


def test_regle_1_census_vs_proprioception_zone_morte():
    c_pos, _ = depuis_census({"module_organ": {"forge_alpha.py": "SNC"}})
    p_pos, _ = depuis_proprioception({
        "atlas": {"SNC": {"modules": [{"name": "forge_alpha", "alive": True, "regulation": "ZONE_MORTE"}]}}
    })
    res_pos = contradictions(federer(c_pos, p_pos))
    assert any(r["regle"] == "census_vs_proprioception_zone_morte" and r["module"] == "forge_alpha" for r in res_pos)

    p_neg, _ = depuis_proprioception({
        "atlas": {"SNC": {"modules": [{"name": "forge_alpha", "alive": True, "regulation": "INNERVE"}]}}
    })
    res_neg = contradictions(federer(c_pos, p_neg))
    assert not any(r["regle"] == "census_vs_proprioception_zone_morte" for r in res_neg)


def test_regle_2_census_vs_proprioception_organe():
    c_pos, _ = depuis_census({"module_organ": {"forge_beta.py": "SNC"}})
    p_pos, _ = depuis_proprioception({
        "atlas": {"Metabolisme": {"modules": [{"name": "forge_beta", "alive": True, "regulation": "INNERVE"}]}}
    })
    res_pos = contradictions(federer(c_pos, p_pos))
    assert any(r["regle"] == "census_vs_proprioception_organe" and r["module"] == "forge_beta" for r in res_pos)

    p_neg, _ = depuis_proprioception({
        "atlas": {"SNC": {"modules": [{"name": "forge_beta", "alive": True, "regulation": "INNERVE"}]}}
    })
    res_neg = contradictions(federer(c_pos, p_neg))
    assert not any(r["regle"] == "census_vs_proprioception_organe" for r in res_neg)


def test_regle_3_proprioception_vs_ast_index_zone_morte_avec_imports():
    p_pos, _ = depuis_proprioception({
        "atlas": {"SNC": {"modules": [{"name": "forge_gamma", "alive": True, "regulation": "ZONE_MORTE"}]}}
    })
    a_pos, _ = depuis_ast_index({
        "built_ts": 1700000000.0,
        "imports_from": {"app/forge_gamma.py": ["os", "sys"]},
        "imported_by": {"forge_gamma": ["app/forge_autre.py"]},
        "calls": {},
    })
    res_pos = contradictions(federer(p_pos, a_pos))
    assert any(r["regle"] == "proprioception_vs_ast_index_zone_morte_avec_imports" for r in res_pos)

    a_neg, _ = depuis_ast_index({
        "built_ts": 1700000000.0,
        "imports_from": {"app/forge_gamma.py": ["os", "sys"]},
        "imported_by": {},
        "calls": {},
    })
    res_neg = contradictions(federer(p_pos, a_neg))
    assert not any(r["regle"] == "proprioception_vs_ast_index_zone_morte_avec_imports" for r in res_neg)


def test_regle_4_proprioception_vs_history_mort_mais_vivant():
    p_pos, _ = depuis_proprioception({
        "atlas": {"SNC": {"modules": [{"name": "forge_delta", "alive": True, "regulation": "INNERVE"}]}}
    })
    h_pos, _ = depuis_history({
        "dernier": "2026-12-13",
        "morts_locaux": {"app/forge_delta.py": {"mois": "2026-11"}},
    })
    res_pos = contradictions(federer(p_pos, h_pos))
    assert any(r["regle"] == "proprioception_vs_history_mort_mais_vivant" for r in res_pos)

    h_neg, _ = depuis_history({
        "dernier": "2026-12-13",
        "top_churn": [("app/forge_delta.py", 5)],
    })
    assert "etat" not in h_neg["forge_delta"]["affirmations"]
    res_neg = contradictions(federer(p_pos, h_neg))
    assert not any(r["regle"] == "proprioception_vs_history_mort_mais_vivant" for r in res_neg)


def test_collision_stem_non_joint():
    h_col, non_joint = depuis_history({
        "dernier": "2026-12-13",
        "top_churn": [("app/forge_x.py", 3), ("tools/forge_x.py", 2)],
    })
    assert "forge_x" not in h_col
    assert any(e.get("motif") == "collision_stem" and e.get("cle") == "forge_x" for e in non_joint)


def test_proprioception_fichier_app_present_et_regle_1():
    p, _ = depuis_proprioception({
        "atlas": {"SNC": {"modules": [{"name": "forge_alpha", "alive": True, "regulation": "INNERVE"}]}}
    })
    aff = p["forge_alpha"]["affirmations"]
    assert "fichier_app_present" in aff and aff["fichier_app_present"] is True
    assert "alive" not in aff

    c_pos, _ = depuis_census({"module_organ": {"forge_alpha.py": "SNC"}})
    p_absent, _ = depuis_proprioception({
        "atlas": {"SNC": {"modules": [{"name": "forge_alpha", "alive": False}]}}
    })
    res = contradictions(federer(c_pos, p_absent))
    assert not any(r["regle"] == "census_vs_proprioception_zone_morte" for r in res)


def test_regle_5_signal_atlas_vs_proprioception_zone_morte():
    s_pos, _ = depuis_signal_atlas({
        "signaux": [{"signal": "hb.test", "emetteurs": {"app/forge_eps.py": {}}, "consommateurs": {}}]
    })
    p_pos, _ = depuis_proprioception({
        "atlas": {"SNC": {"modules": [{"name": "forge_eps", "alive": True, "regulation": "ZONE_MORTE"}]}}
    })
    res_pos = contradictions(federer(s_pos, p_pos))
    assert any(r["regle"] == "signal_atlas_vs_proprioception_zone_morte" for r in res_pos)

    p_neg, _ = depuis_proprioception({
        "atlas": {"SNC": {"modules": [{"name": "forge_eps", "alive": True, "regulation": "INNERVE"}]}}
    })
    res_neg = contradictions(federer(s_pos, p_neg))
    assert not any(r["regle"] == "signal_atlas_vs_proprioception_zone_morte" for r in res_neg)
