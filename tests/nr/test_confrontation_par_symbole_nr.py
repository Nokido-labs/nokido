"""NR 05/12 (promotion colonies v3) : INCOMPLET « aucune confrontation au vivant » alors que le candidat cite 12
`chemin.py:fonction` LUS dans le code -- le garde n'acceptait que fichier:ligne. Un symbole se verifie aussi bien
(def/class present ou non) et ne derive pas avec les lignes. Meme rigueur : symbole absent = manque."""
from nokido_agent.app import forge_watch_agent as W


def _racine(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "m.py").write_text("class Cadence:\n    pass\n\ndef tick():\n    return 1\n", encoding="utf-8")
    return tmp_path


def test_symbole_existant_vaut_confrontation(tmp_path):
    m = W._controles_promotion("## 2. NOKIDO_EXISTING\n- `app/m.py:Cadence` lu\n", _racine(tmp_path))
    assert not [x for x in m if x.startswith("(1)")], m


def test_symbole_absent_refuse(tmp_path):
    m = W._controles_promotion("## 2. NOKIDO_EXISTING\n- `app/m.py:invente` lu\n", _racine(tmp_path))
    assert any("symbole" in x and "invente" in x for x in m), m


def test_fichier_cite_absent_refuse(tmp_path):
    m = W._controles_promotion("## 2. NOKIDO_EXISTING\n- `app/absent.py:Cadence` lu\n", _racine(tmp_path))
    assert any("fichier cite absent" in x and "app/absent.py" in x for x in m), m


def test_sans_aucune_citation_toujours_refuse(tmp_path):
    m = W._controles_promotion("## 2. NOKIDO_EXISTING\n- rien\n", _racine(tmp_path))
    assert any("aucune confrontation" in x for x in m), m
