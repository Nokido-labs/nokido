"""NR 27/11 : sous le compte bac HORS LIGNE, « Docker Desktop is not running » n'est pas un sommeil.

Mesure : job_705f4e4694b2 (online=false) -> DOCKER_ENDORMI alors que le backend Desktop tournait ;
job_83f18900d292 (online=true, lane gordon) -> MESURE_PAR_OUTILS. Le verdict doit nommer la bonne forme.
"""
import importlib.util
import inspect
from pathlib import Path
from types import SimpleNamespace

_SRC = Path(__file__).resolve().parents[2] / "tools" / "forge_gordon.py"


def _module():
    spec = importlib.util.spec_from_file_location("forge_gordon_nr_hl", _SRC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_compte_hors_ligne_detecte(monkeypatch):
    m = _module()
    monkeypatch.setattr(m.getpass, "getuser", lambda: "LaForgeSbxOffline")
    assert m._hors_ligne() is True
    monkeypatch.setattr(m.getpass, "getuser", lambda: "LaForgeSbxOnline")
    assert m._hors_ligne() is False


def test_compte_illisible_garde_le_sommeil(monkeypatch):
    m = _module()

    def boom():
        raise OSError("illisible")
    monkeypatch.setattr(m.getpass, "getuser", boom)
    assert m._hors_ligne() is False


def test_les_deux_sites_testent_le_compte_avant_le_sommeil():
    m = _module()
    sites = [f for _, f in inspect.getmembers(m, inspect.isfunction)
             if f.__module__ == m.__name__ and '"DOCKER_ENDORMI"' in inspect.getsource(f)]
    assert len(sites) >= 2, [f.__name__ for f in sites]
    for fn in sites:
        src = inspect.getsource(fn)
        assert "_hors_ligne()" in src and src.index("_hors_ligne()") < src.index('"DOCKER_ENDORMI"'), fn.__name__
    assert "online=true" in m._FORME_GORDON and "lane=gordon" in m._FORME_GORDON


def test_demander_hors_ligne_rend_mauvaise_forme(tmp_path, monkeypatch):
    """Chemin reel `demander` (meme montage que test_docker_endormi_est_nomme), compte hors ligne."""
    spec = importlib.util.spec_from_file_location(
        "nr_conseiller_lecture_hl", Path(__file__).with_name("test_gordon_conseiller_lecture_nr.py"))
    voisin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(voisin)
    G = voisin.G

    def _lanceur(cmd, **k):
        return SimpleNamespace(returncode=1, stdout="", stderr="Docker Desktop is not running\n")

    monkeypatch.setattr(G, "_hors_ligne", lambda: True)
    voisin._prouver(tmp_path)
    r = G.demander("crawl4ai token ?", home=tmp_path, firewall=voisin._FwOk(), lanceur=_lanceur,
                   sujets={"mots": []})
    assert r["verdict"] == "MAUVAISE_FORME" and "online=true" in r["motif"]
