"""NR -- le detecteur de tests instables NOMME un test dont le verdict change (veille lot_C_01b).

Quatre niveaux : comparaison pure, illisible compte, lecture d'un vrai JUnit, et CHEMIN REEL
(`main` lance pytest N fois sur un test qui alterne rouge/vert) -- un detecteur dont seule la
fonction est testee peut mourir sur son point d'entree sans que rien ne le voie.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_nr_instables as fni  # noqa: E402


def test_comparaison_trois_etats():
    r = fni.comparer([{"a": "passed", "b": "failed", "c": "passed"},
                      {"a": "failed", "b": "failed", "c": "passed"},
                      {"a": "passed", "b": "failed", "c": "passed"}])
    assert list(r["instables"]) == ["a"] and r["instables"]["a"] == "INSTABLE passed/failed/passed"
    assert r["stables_rouges"] == ["b"] and r["tests"] == 3


def test_une_passe_illisible_est_comptee_pas_ignoree():
    r = fni.comparer([{"a": "passed"}, None, {"a": "passed"}])
    assert r["passes_illisibles"] == 1 and not r["instables"]


def test_un_test_absent_d_une_passe_est_non_concluant():
    # 11/12 (rejeu 8) : « passed/absent » accusait un test stable. Invariant garde : il n'est pas lu STABLE non plus.
    r = fni.comparer([{"a": "passed", "b": "passed"}, {"b": "failed"}])
    assert list(r["instables"]) == ["b"] and list(r["non_concluants"]) == ["a"]


def test_une_seule_passe_exploitable_ne_prouve_aucune_stabilite():
    r = fni.comparer([{"a": "passed", "b": "failed"}, None])
    assert set(r["non_concluants"]) == {"a", "b"} and not r["stables_rouges"] and not r["instables"]


def _faux_pytest(monkeypatch, passes):
    """Doublure du sous-processus : collecte de t.py::a et t.py::b, puis une passe par (rc, {test: etat})."""
    import types
    file = iter(passes)

    def run(cmd, **_k):
        if "--collect-only" in cmd:
            return types.SimpleNamespace(returncode=0, stdout="d/t.py::a\nd/t.py::b[x]\n\n2 tests collected\n", stderr="")
        rc, etats = next(file)
        cas = "".join('<testcase classname="d.t" name="%s">%s</testcase>' % (n, "<failure/>" if e == "failed" else "")
                      for n, e in etats.items())
        Path(cmd[cmd.index("--junitxml") + 1]).write_text("<testsuites><testsuite>%s</testsuite></testsuites>" % cas,
                                                          encoding="utf-8")
        return types.SimpleNamespace(returncode=rc, stdout="FIN DE SORTIE rc=%s" % rc, stderr="")

    monkeypatch.setattr(fni.subprocess, "run", run)


@pytest.mark.parametrize("rc, etats, cause", [
    (2, {"a": "passed"}, "rc=2"),
    (2, {"a": "passed", "b[x]": "passed"}, "rc=2"),
    (1, {"a": "failed"}, "perimetre different : 1 manquant(s) ['d.t::b[x]']"),
    (0, {"a": "passed", "b[x]": "passed", "c": "passed"}, "1 en trop ['d.t::c']"),
])
def test_passe_interrompue_ou_partielle_est_ecartee_et_dit_sa_cause(monkeypatch, capsys, rc, etats, cause):
    _faux_pytest(monkeypatch, [(0, {"a": "passed", "b[x]": "passed"}), (rc, etats)])
    assert fni.main(["--passes", "2", "d/t.py"]) == 2
    sortie = capsys.readouterr().out
    assert "passe 2/2 ECARTEE" in sortie and cause in sortie and "FIN DE SORTIE rc=%s" % rc in sortie
    assert "  INSTABLE  " not in sortie and "NON_CONCLUANT  d.t::b[x]" in sortie


def test_alternance_sur_passes_exactes_reste_instable(monkeypatch, capsys):
    _faux_pytest(monkeypatch, [(0, {"a": "passed", "b[x]": "passed"}), (1, {"a": "failed", "b[x]": "passed"})])
    assert fni.main(["--passes", "2", "d/t.py"]) == 1
    sortie = capsys.readouterr().out
    assert "INSTABLE  d.t::a  (passed/failed)" in sortie and "b[x]" not in sortie


def test_une_passe_pendue_est_bornee_et_comptee_illisible(monkeypatch, capsys):
    # 2026-10-14 (sonde passive de la CI turbo) : le pytest imbrique etait le seul sous-processus sans delai.
    import subprocess as sp
    vus = []

    def _pendu(cmd, **kw):
        vus.append(kw.get("timeout"))
        raise sp.TimeoutExpired(cmd, kw.get("timeout"))

    monkeypatch.setattr(fni.subprocess, "run", _pendu)
    r = fni.rejouer(["tests/nr/test_inexistant_nr.py"], 2)
    assert vus == [fni.DELAI_PASSE_S] * 2 and fni.DELAI_PASSE_S > 0
    assert r["passes"] == 2 and r["passes_illisibles"] == 2
    assert capsys.readouterr().out.count("DELAI DEPASSE") == 2


def test_lecture_junit(tmp_path):
    x = tmp_path / "j.xml"
    x.write_text('<testsuites><testsuite><testcase classname="m" name="ok"/>'
                 '<testcase classname="m" name="ko"><failure message="x"/></testcase>'
                 '<testcase classname="m" name="saut"><skipped/></testcase></testsuite></testsuites>',
                 encoding="utf-8")
    assert fni.issues_junit(x) == {"m::ok": "passed", "m::ko": "failed", "m::saut": "skipped"}
    assert fni.issues_junit(tmp_path / "absent.xml") is None


# Borne DEDIEE : ce test lance DEUX vraies sessions pytest en sous-processus (tous plugins,
# conftest racine) -- 15 s seul, mesure 2026-09-27. Sous la charge de la suite pure il franchissait
# la borne globale de 30 s ; pytest-timeout en methode `thread` arrete alors le PROCESSUS entier,
# et tout le bloc sortait sans preuve (SUITE_INCOMPLETE, 0 echec) : CI GitHub 36335602193 et
# ci_local du meme jour. 120 s couvre la charge, un vrai blocage reste attrape.
# Releve a 300 s le 2026-10-06 : CI de reference bc0f4d8b5 coupee (SUITE_INCOMPLETE, 0 echec) sur ce test
# au-dela de 120 s, alors qu'il prend 10,4 s SEUL le meme jour (mesure, aucune regression) : sous la charge
# de la suite complete, le demarrage de ses deux pytest imbriques (tous plugins) est plus de 12x plus lent.
@pytest.mark.timeout(300)
def test_chemin_reel_nomme_le_test_qui_alterne(tmp_path, monkeypatch, capsys):
    compteur = tmp_path / "compteur.txt"
    t = tmp_path / "test_alterne_temoin.py"
    t.write_text(
        "import os, pathlib\n"
        "def test_alterne():\n"
        "    p = pathlib.Path(os.environ['NR_INSTABLES_COMPTEUR'])\n"
        "    n = int(p.read_text()) if p.exists() else 0\n"
        "    p.write_text(str(n + 1))\n"
        "    assert n % 2 == 0\n"
        "def test_toujours_vert():\n"
        "    assert True\n", encoding="utf-8")
    monkeypatch.setenv("NR_INSTABLES_COMPTEUR", str(compteur))
    rc = fni.main(["--passes", "2", str(t)])
    sortie = capsys.readouterr().out
    assert rc == 1, sortie
    assert "INSTABLE" in sortie and "test_alterne" in sortie
    assert "test_toujours_vert" not in sortie.split("BILAN")[0], "un test stable ne doit pas etre accuse"
