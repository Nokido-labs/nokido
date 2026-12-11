"""NR : la publication PyPI ne precede pas une acceptation verte (pack present).

Constat 0.21.0 (run 43002445636) : « Release to PyPI » success, puis « Installation complete »
rouge (pack v0.21.0 en 404). Lecture statique des YAML, aucun reseau.
"""
import re
from pathlib import Path

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release.yml"


def _job(nom: str) -> str:
    texte = WF.read_text(encoding="utf-8")
    m = re.search(r"^  %s:\n(.*?)(?=^  [A-Za-z0-9_-]+:\n|\Z)" % re.escape(nom), texte, re.S | re.M)
    assert m, "job %s absent de release.yml" % nom
    return m.group(1)


def _needs(corps: str) -> list:
    m = re.search(r"^    needs:\s*\[([^\]]*)\]", corps, re.M)
    return [x.strip() for x in m.group(1).split(",")] if m else []


def test_publish_depend_d_un_job_de_garde_du_pack():
    needs = _needs(_job("publish"))
    assert "garde-pack" in needs, "publish ne depend pas de garde-pack : %s" % needs


def test_garde_pack_exige_le_pack_dans_le_brouillon():
    corps = _job("garde-pack")
    assert "nokido_knowledge_pack_v" in corps
    assert "draft" in corps and "exit 1" in corps


def test_garde_pack_ne_peut_pas_etre_saute():
    """Un job saute ne laisse pas publier : pas de `if:` sur la garde, et publish sans always()/skipped."""
    assert not re.search(r"^    if:", _job("garde-pack"), re.M), "garde-pack conditionnel : peut etre SKIPPED"
    pub = _job("publish")
    assert "always()" not in pub and "skipped" not in pub


def test_garde_pack_avant_tout_televersement_testpypi():
    assert "garde-pack" in _needs(_job("publish-testpypi"))
