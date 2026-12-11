"""NR : un introspect qui nomme un module EXISTANT (sans symbole rendu) couvre son domaine ; sans introspect, refus."""
import app.forge_introspect as fi

AGENT = "OAUTH_nr_gate"
REL = "tools/forge_takehome_evolution.py"
CONTENU = "def a_neuf_nr():\n    return 1\n\ndef b_neuf_nr():\n    return 2\n"


def _isoler(monkeypatch, tmp_path):
    monkeypatch.setattr(fi, "TRACE", tmp_path / "trace.json")


def test_sans_consultation_refuse(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    assert "sans consultation" in (fi.verdict_cognitif(AGENT, REL, CONTENU) or "")


def test_question_seule_ne_couvre_pas_le_rendu_couvre(monkeypatch, tmp_path):
    # Decision owner 01/12 (audit Option 4) : la doctrine prime (revue Codex 17/10, « la QUESTION ne prouve rien »).
    # Ce test exigeait l'inverse et etait rouge sur HEAD (job_3c41a9c87ee7).
    _isoler(monkeypatch, tmp_path)
    q = "forge_takehome_evolution : generations paralleles multi-fournisseurs"
    fi.noter_consultation(AGENT, q, {"symboles_trouves": [], "modules_trouves": []})
    assert "sans consultation" in (fi.verdict_cognitif(AGENT, REL, CONTENU) or "")
    fi.noter_consultation(AGENT, q, {"symboles_trouves": [], "modules_trouves": [{"chemin": REL}]})
    assert fi.verdict_cognitif(AGENT, REL, CONTENU) is None


def test_module_inexistant_dans_question_ne_couvre_pas(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    fi.noter_consultation(AGENT, "forge_module_qui_nexiste_pas_xyz", {"symboles_trouves": []})
    rel = "tools/forge_module_qui_nexiste_pas_xyz.py"
    assert "sans consultation" in (fi.verdict_cognitif(AGENT, rel, CONTENU) or "")
