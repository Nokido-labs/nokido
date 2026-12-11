import subprocess

from tools import forge_merge_gate as g


def _git(d, *a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=d, check=True, capture_output=True)


def _sha(d):
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=d, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout.strip()


def _depot(tmp_path):
    _git(tmp_path, "init", "-q")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    pass\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "b")
    return _sha(tmp_path)


def test_violations_nommees(tmp_path):
    base = _depot(tmp_path)
    (tmp_path / "m.py").write_text(
        "def f():\n    try:\n        1\n    except Exception:\n        return True\n"
        "def g(tmp_path):\n    pass  # pour les tests\n"
        "h = f\nk = g\n")
    (tmp_path / "_x.py").write_text("x=1\n")
    (tmp_path / "a.db").write_text("x")
    (tmp_path / "autre.py").write_text("x=1\n")
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    assert 1\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "l")
    r = g.pre_revue(tmp_path, base, _sha(tmp_path), ["m.py"])
    regles = {v["regle"] for v in r["violations"]}
    assert {"except_valeur_saine", "tmp_path_en_production", "commentaire_pour_les_tests_en_prod",
            "alias_en_serie", "script_racine_underscore", "fichier_db", "fichier_hors_contrat",
            "test_existant_modifie"} <= regles
    assert r["verdict"] == "REFUS" and not r["refuse"]
    assert g.pre_revue(tmp_path, base, _sha(tmp_path), ["m.py"], bloquant=True)["refuse"]
    assert all(v["fichier"] and "ligne" in v for v in r["violations"])


def test_motif_preexistant_non_signale_seul_l_ajout_compte(tmp_path):
    """Mesure 26/11 sur les 8 refus : 30/51 violations de contenu etaient PREEXISTANTES (fichier entier scanne).
    Seules les lignes AJOUTEES par la livraison comptent ; un renommage est scanne ; `.dbg.py` n'est pas une base."""
    _depot(tmp_path)
    ancien = "def f():\n    try:\n        1\n    except Exception:\n        return True\n" + "".join(
        "VALEUR_%d = %d\n" % (i, i) for i in range(10))
    (tmp_path / "m.py").write_text(ancien)
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "ancien")
    base = _sha(tmp_path)
    (tmp_path / "m.py").write_text(ancien + "def autre():\n    return 2\n")
    (tmp_path / "outil.dbg.py").write_text("x = 1\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "l")
    r = g.pre_revue(tmp_path, base, _sha(tmp_path), ["m.py", "outil.dbg.py"])
    assert r["verdict"] == "OK", r["violations"]
    _git(tmp_path, "mv", "m.py", "n.py")
    (tmp_path / "n.py").write_text(ancien + "def h():\n    try:\n        1\n    except Exception:\n        return 'OK'\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "renomme")
    r = g.pre_revue(tmp_path, base, _sha(tmp_path), ["n.py", "m.py", "outil.dbg.py"])
    lignes = {v["ligne"] for v in r["violations"] if v["regle"] == "except_valeur_saine"}
    assert lignes == {20}, r["violations"]


def test_alpha_regresse_et_propre(tmp_path):
    base = _depot(tmp_path)
    (tmp_path / "ok.py").write_text("def f():\n    return 1\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "l")
    sha = _sha(tmp_path)
    assert g.pre_revue(tmp_path, base, sha, ["ok.py"])["verdict"] == "OK"
    _git(tmp_path, "checkout", "-q", base)
    (tmp_path / "ok.py").write_text("autre\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "alpha")
    r = g.pre_revue(tmp_path, base, sha, ["ok.py"], alpha=_sha(tmp_path))
    assert any(v["regle"] == "alpha_modifie_depuis_base" for v in r["violations"])
    assert g.pre_revue(tmp_path, "nope", sha)["verdict"] == "UNKNOWN"
