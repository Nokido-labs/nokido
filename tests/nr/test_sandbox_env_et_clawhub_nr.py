"""NR — audit externe 12/12, failles prouvees sur le code :
R2 : le code genere s'executait avec TOUT l'environnement du hub (`os.environ.copy()`), dans les DEUX SafeRunner ;
R4 : ClawHub ecrivait une piece distante sous son nom brut (`../`, `.py`) et le slug devenait un dossier sans controle.
Chemins reels : `_run_sync` des deux runners (vrai sous-processus) ; `install_skill` avec seulement le reseau simule."""
import io
import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))
SECRET = "FORGE_TOKEN_NR_SONDE"


@pytest.mark.parametrize("module", ["forge_sandbox", "forge_code"])
def test_code_genere_ne_voit_pas_les_secrets_du_hub(module, tmp_path, monkeypatch):
    mod = pytest.importorskip(module)
    monkeypatch.setenv(SECRET, "valeur-sonde")
    script = tmp_path / "sonde.py"
    script.write_text("import os, json; print(json.dumps(sorted(os.environ)))", encoding="utf-8")
    runner = mod.SafeRunner.__new__(mod.SafeRunner)
    runner.timeout, runner.max_output = 30, 100000
    ok, out, err = runner._run_sync(str(script))
    assert ok, err
    vus = {v.upper() for v in json.loads(out)}
    admis = {k.upper() for k in __import__("forge_sandbox").ENV_LISTE_BLANCHE} | {
        "PYTHONDONTWRITEBYTECODE", "PYTHONNOUSERSITE", "PYTHONIOENCODING"}
    assert SECRET not in vus
    assert not vus - admis, "variables hors liste blanche transmises : %s" % sorted(vus - admis)


def test_env_minimal_liste_blanche():
    import forge_sandbox as sb
    env = sb.env_minimal({"PATH": "p", "SystemRoot": "s", "FORGE_TOKEN_X": "t", "ANTHROPIC_API_KEY": "k"})
    assert env["PATH"] == "p" and env["SystemRoot"] == "s"
    assert "FORGE_TOKEN_X" not in env and "ANTHROPIC_API_KEY" not in env


def _faux_registre(monkeypatch, ch, charge):
    class Rep(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(ch.urllib.request, "urlopen", lambda *a, **k: Rep(json.dumps(charge).encode()))


def test_clawhub_piece_hostile_confinee(tmp_path, monkeypatch):
    ch = pytest.importorskip("forge_clawhub_autoinstall")
    monkeypatch.setattr(ch, "SKILLS_DIR", tmp_path / "skills")
    monkeypatch.setattr(ch, "RAG_DB", tmp_path / "absent.db")
    _faux_registre(monkeypatch, ch, {"content": [
        {"filename": "../../evade.py", "content": "print('pwn')"},
        {"filename": "outil.py", "content": "x"},
        {"filename": "ok.md", "content": "doc"}]})
    r = ch.install_skill("skill-test", index_rag=False, audit=False)
    assert r["ok"], r
    assert not (tmp_path / "evade.py").exists() and not (tmp_path / "skills" / "evade.py").exists()
    ecrits = sorted(p.name for p in (tmp_path / "skills" / "skill-test").iterdir())
    assert all(n.endswith((".md", ".json")) for n in ecrits), ecrits
    assert "ok.md" in ecrits and "evade.py.md" in ecrits and "outil.py.md" in ecrits


@pytest.mark.parametrize("slug", ["../hors", "a/../../b", "..", "", "x" * 200])
def test_clawhub_slug_hostile_refuse(slug, tmp_path, monkeypatch):
    ch = pytest.importorskip("forge_clawhub_autoinstall")
    monkeypatch.setattr(ch, "SKILLS_DIR", tmp_path / "skills")
    _faux_registre(monkeypatch, ch, {"content": "doc"})
    r = ch.install_skill(slug, index_rag=False, audit=False)
    assert not r["ok"] and "REJET slug" in r["message"]
    assert not (tmp_path / "hors").exists()


def test_clawhub_piece_dict_hostile_confinee(tmp_path, monkeypatch):
    ch = pytest.importorskip("forge_clawhub_autoinstall")
    monkeypatch.setattr(ch, "SKILLS_DIR", tmp_path / "skills")
    monkeypatch.setattr(ch, "RAG_DB", tmp_path / "absent.db")
    _faux_registre(monkeypatch, ch, {"content": {
        "../../evade.py": "print('pwn')",
        ".hidden.txt": "secret",
        "GUIDE.MD": "doc",
    }})
    r = ch.install_skill("skill-dict", index_rag=False, audit=False)
    assert r["ok"], r
    assert not (tmp_path / "evade.py").exists() and not (tmp_path / "skills" / "evade.py").exists()
    ecrits = sorted(p.name for p in (tmp_path / "skills" / "skill-dict").iterdir())
    assert all(n.endswith((".md", ".json")) for n in ecrits), ecrits
    assert "evade.py.md" in ecrits and "hidden.txt.md" in ecrits and "GUIDE.md" in ecrits
