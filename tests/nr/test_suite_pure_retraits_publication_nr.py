# -*- coding: utf-8 -*-
"""NR : la suite pure PUBLIQUE distingue un test retire par la publication (DIT, avec raison) d'un test absent sans
raison. Run public 49577664939 (15/12) : absents=29 -> SUITE_INCOMPLETE par construction, la suite ne pouvait jamais
etre verte sur le depot public. Le dist ecrit `tests/nr/_retraits_publication.txt` ; le lanceur ne tient pour
incomplete que la suite dont un absent n'a PAS de raison prouvee.
"""
from __future__ import annotations

import ast
import importlib.util
import inspect
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _charger(nom):
    spec = importlib.util.spec_from_file_location(nom, ROOT / "tools" / ("%s.py" % nom))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_classer_absents_dits_et_non_dits():
    m = _charger("forge_suite_pure_portable")
    dits, non_dits = m.classer_absents(["a", "b", "c"], {"a": "prive", "z": "ailleurs"})
    assert dits == {"a": "prive"}
    assert non_dits == ["b", "c"]


def _junit_vert(_tests, junit, *_a, **_k):
    Path(junit).write_text('<testsuite tests="1" failures="0" errors="0" skipped="0"/>', encoding="utf-8")
    return 0


def test_suite_publique_verte_seulement_si_chaque_absent_est_dit(tmp_path, monkeypatch, capsys):
    m = _charger("forge_suite_pure_portable")
    (tmp_path / "tests" / "nr").mkdir(parents=True)
    (tmp_path / "tests" / "nr" / "test_present_nr.py").write_text("def test_x():\n    pass\n", encoding="utf-8")
    pure = ["tests/nr/test_present_nr.py", "tests/nr/test_banc_prive_nr.py", "tests/nr/test_disparu_nr.py"]
    retraits = tmp_path / "tests" / "nr" / "_retraits_publication.txt"
    retraits.write_text("tests/nr/test_banc_prive_nr.py  # blocked_paths\n", encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "RETRAITS_PUBLICATION", retraits)
    monkeypatch.setattr(m, "lire_listes", lambda *a, **k: (list(pure), []))
    monkeypatch.setattr(m, "lancer", _junit_vert)

    assert m.main(["--sortie", str(tmp_path / "s1")]) == 1          # un absent SANS raison : jamais vert
    sortie = capsys.readouterr().out
    assert "ABSENT SANS RAISON : tests/nr/test_disparu_nr.py" in sortie
    assert "test_banc_prive_nr.py" not in sortie.split("ABSENT SANS RAISON")[-1]

    retraits.write_text("tests/nr/test_banc_prive_nr.py  # blocked_paths\n"
                        "tests/nr/test_disparu_nr.py  # module prive\n", encoding="utf-8")
    assert m.main(["--sortie", str(tmp_path / "s2")]) == 0
    assert "etat=SUITE_COMPLETE" in capsys.readouterr().out


def test_retrait_sans_raison_refuse(tmp_path, monkeypatch):
    m = _charger("forge_suite_pure_portable")
    f = tmp_path / "r.txt"
    f.write_text("tests/nr/test_x_nr.py\n", encoding="utf-8")
    monkeypatch.setattr(m, "RETRAITS_PUBLICATION", f)
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "lire_listes", lambda *a, **k: (["tests/nr/test_x_nr.py"], []))
    import pytest
    with pytest.raises(SystemExit):
        m.main(["--sortie", str(tmp_path / "s")])


class _FauxEgress:
    @staticmethod
    def _path_blocked(chemin, motifs, degages):
        return chemin.startswith("tests/nr/test_banc_")


def test_dist_declare_les_retraits_avec_raison_et_tait_l_inexplique(tmp_path):
    D = _charger("forge_dist_publish")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tests" / "nr").mkdir(parents=True)
    pure = ["tests/nr/test_present_nr.py", "tests/nr/test_banc_x_nr.py", "tests/nr/test_orphelin_nr.py",
            "tests/nr/test_inexplique_nr.py"]
    (tmp_path / "tools" / "ci_local.py").write_text("PURE_TESTS = %r\nBLOCS_ISOLES = []\n" % pure, encoding="utf-8")
    (tmp_path / "tests" / "nr" / "test_present_nr.py").write_text("", encoding="utf-8")
    r = D._declarer_retraits_suite_pure(tmp_path, ["tests/nr/test_orphelin_nr.py"], motifs=[], degages=set(),
                                        _eg=_FauxEgress)
    assert set(r) == {"tests/nr/test_banc_x_nr.py", "tests/nr/test_orphelin_nr.py"}
    texte = (tmp_path / "tests" / "nr" / "_retraits_publication.txt").read_text(encoding="utf-8")
    assert "test_banc_x_nr.py  # retire par la politique publique" in texte
    assert "test_orphelin_nr.py  # importe un module prive" in texte
    assert "test_inexplique_nr.py" not in texte and "test_present_nr.py" not in texte
    P = _charger("forge_suite_pure_portable")
    assert set(P.lire_poste_requis(tmp_path / "tests" / "nr" / "_retraits_publication.txt")) == set(r)


def test_orphelin_retire_par_un_appel_anterieur_reste_dit(tmp_path):
    """Essai a blanc 19/12 : `_appliquer_politique_publique` retire deja les orphelins ; l'appel de `sync_snapshot`
    rendait [] et 6 tests restaient « absents sans raison ». Le cumul de la construction doit les declarer."""
    D = _charger("forge_dist_publish")
    D._ORPHELINS_RETIRES.clear()
    (tmp_path / "tools").mkdir()
    (tmp_path / "tests" / "nr").mkdir(parents=True)
    t = "tests/nr/test_orphelin_tot_nr.py"
    (tmp_path / "tools" / "ci_local.py").write_text("PURE_TESTS = %r\nBLOCS_ISOLES = []\n" % [t], encoding="utf-8")
    (tmp_path / t).write_text("from tools.forge_module_prive_absent import f\n", encoding="utf-8")
    assert D._retirer_tests_orphelins(tmp_path, motifs=[], degages=set(), _eg=_FauxEgress) == [t]
    assert D._retirer_tests_orphelins(tmp_path, motifs=[], degages=set(), _eg=_FauxEgress) == []   # 2e appel : vide
    r = D._declarer_retraits_suite_pure(tmp_path, [], motifs=[], degages=set(), _eg=_FauxEgress)
    assert t in r and "REL-DIST-IMPORT-001" in r[t]


def test_sync_snapshot_declare_apres_les_orphelins():
    D = _charger("forge_dist_publish")
    src = inspect.getsource(D.sync_snapshot)
    arbre = ast.parse(src.lstrip())
    appels = [n.func.id for n in ast.walk(arbre) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert "_declarer_retraits_suite_pure" in appels
    assert appels.index("_retirer_tests_orphelins") < appels.index("_declarer_retraits_suite_pure")
