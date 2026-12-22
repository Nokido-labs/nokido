"""NR famille path-injection (CodeQL py/path-injection, lot 19-20/12) : les trois derniers sites.

1. app/netcfg : POST /netcfg/preview ouvrait N'IMPORTE QUEL chemin recu en HTTP (oracle
   d'existence par le message d'erreur, lecture d'un zip arbitraire), et lxml lisait la page
   avec le parseur par defaut (entites externes = XXE). Desormais : dossier autorise seul,
   suffixe .vsdx, parseur sans entites ni reseau, page plafonnee, erreur generique.
2. app/forge_edge_node : le nom OTA n'etait reduit que par basename (flux NTFS « a:b », noms
   reserves CON/NUL) ; liste BLANCHE de caracteres + confinement realpath.
3. tools/forge_acp_router.decider : _PID_RE.match laissait passer un « \\n » final ; fullmatch.
"""
import asyncio
import os
import sys
import zipfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


# ---------------------------------------------------------------- netcfg

def _vsdx(chemin: Path, page: bytes) -> Path:
    with zipfile.ZipFile(chemin, "w") as z:
        z.writestr("visio/pages/page1.xml", page)
    return chemin


PAGE_OK = (b'<PageContents xmlns="http://schemas.microsoft.com/office/visio/2012/main">'
           b'<Shapes><Shape ID="1"><Cell N="Prop.IP" V="localhost"/>'
           b'<Cell N="Prop.Hostname" V="sw1"/></Shape></Shapes></PageContents>')


@pytest.fixture
def dossier_visio(tmp_path, monkeypatch):
    base = tmp_path / "visio"
    base.mkdir()
    monkeypatch.setenv("LAFORGE_NETCFG_VISIO_DIR", str(base))
    return base


def test_chemin_visio_admis_dans_le_dossier(dossier_visio):
    from app.netcfg.visio import chemin_visio_admis
    f = _vsdx(dossier_visio / "a.vsdx", PAGE_OK)
    assert Path(chemin_visio_admis(str(f))) == f.resolve()
    assert Path(chemin_visio_admis("a.vsdx")) == f.resolve()  # relatif = contre le dossier


@pytest.mark.parametrize("brut", ["../x.vsdx", "..\\x.vsdx", "a.txt", "", "a.vsdx\x00.txt"])
def test_chemin_visio_refuse_hors_dossier_ou_suffixe(dossier_visio, brut):
    from app.netcfg.visio import chemin_visio_admis
    _vsdx(dossier_visio.parent / "x.vsdx", PAGE_OK)
    with pytest.raises(ValueError):
        chemin_visio_admis(brut)


def test_chemin_visio_absolu_hors_dossier_refuse(dossier_visio, tmp_path):
    from app.netcfg.visio import chemin_visio_admis
    dehors = _vsdx(tmp_path / "dehors.vsdx", PAGE_OK)
    with pytest.raises(ValueError):
        chemin_visio_admis(str(dehors))


def test_parse_sans_entite_externe(dossier_visio, tmp_path):
    from app.netcfg.visio import VisioParser
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET_XXE_42", encoding="utf-8")
    page = ('<?xml version="1.0"?><!DOCTYPE p [<!ENTITY x SYSTEM "%s">]>'
            '<PageContents xmlns="http://schemas.microsoft.com/office/visio/2012/main">'
            '<Shapes><Shape ID="1"><Cell N="Prop.IP" V="localhost"/>'
            '<Cell N="Prop.Hostname" V="&x;"/></Shape></Shapes></PageContents>'
            % secret.as_uri()).encode()
    f = _vsdx(dossier_visio / "xxe.vsdx", page)
    try:
        res = VisioParser(f).parse_minimal()
    except ValueError:
        return  # refus = sur
    assert "SECRET_XXE_42" not in repr(res)


def test_page_trop_grosse_refusee(dossier_visio, monkeypatch):
    import app.netcfg.visio as v
    monkeypatch.setattr(v, "PAGE_MAX_OCTETS", 100)
    f = _vsdx(dossier_visio / "gros.vsdx", PAGE_OK)
    with pytest.raises(ValueError):
        v.VisioParser(f).parse_minimal()


def test_parse_nominal(dossier_visio):
    from app.netcfg.visio import VisioParser
    f = _vsdx(dossier_visio / "ok.vsdx", PAGE_OK)
    res = VisioParser(f).parse_minimal()
    assert res and res[0]["hostname"] == "sw1" and res[0]["ip_mgmt"] == "localhost"


def test_route_preview_refuse_et_ne_rend_pas_le_chemin(dossier_visio, tmp_path):
    fastapi = pytest.importorskip("fastapi")
    from app.netcfg.views import post_preview
    dehors = _vsdx(tmp_path / "dehors.vsdx", PAGE_OK)
    with pytest.raises(fastapi.HTTPException) as e:
        asyncio.run(post_preview(str(dehors)))
    assert e.value.status_code == 400
    assert str(tmp_path) not in str(e.value.detail)
    _vsdx(dossier_visio / "ok.vsdx", PAGE_OK)
    r = asyncio.run(post_preview("ok.vsdx"))
    assert r["equipments_found"] == 1


# ---------------------------------------------------------------- edge_node

@pytest.mark.parametrize("brut,attendu", [
    ("firmware.bin", "firmware.bin"),
    ("dir/../fw-1.2_a.bin", "fw-1.2_a.bin"),
    ("", "ota.bin"),
])
def test_nom_ota_admis(brut, attendu):
    from app.forge_edge_node import nom_ota_admis
    assert nom_ota_admis(brut) == attendu


@pytest.mark.parametrize("brut", ["a:b", "fw.bin:flux", "CON", "nul.txt", "COM1.bin", "..", ".", ".cache",
                                  "a" * 200, "é.bin", "x\x00y"])
def test_nom_ota_refuse(brut):
    from app.forge_edge_node import nom_ota_admis
    assert nom_ota_admis(brut) is None


def test_do_post_ota_passe_par_nom_ota_admis():
    # 20/12 (cliquet CI-HERM-SOURCE-002) : lu sur l'ARBRE syntaxique, plus sur une sous-chaine du texte source.
    import ast

    arbre = ast.parse((RACINE / "app" / "forge_edge_node.py").read_text(encoding="utf-8"))

    def _nom(f):
        return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)

    posts = [n.lineno for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "do_POST"]
    admis = [c for c in ast.walk(arbre) if isinstance(c, ast.Call) and _nom(c.func) == "nom_ota_admis"]
    # meme semantique que l'ancien test : un appel apres `def do_POST`, ou un appel nourri des en-tetes
    assert posts and any(c.lineno > min(posts) or any(isinstance(a, ast.Attribute) and a.attr == "headers"
                                                      for x in c.args for a in ast.walk(x)) for c in admis)
    # le nom de fichier OTA venu des en-tetes ne passe JAMAIS par un simple basename
    for c in ast.walk(arbre):
        if isinstance(c, ast.Call) and _nom(c.func) == "basename":
            assert not any(isinstance(a, ast.Attribute) and a.attr == "headers" for x in c.args for a in ast.walk(x))


# ---------------------------------------------------------------- acp_router

def test_decider_refuse_pid_avec_saut_de_ligne(tmp_path):
    import forge_acp_router as r
    with pytest.raises(ValueError, match="identifiant de demande invalide"):
        r.decider("a" * 32 + "\n", option="x", dossier=tmp_path)
