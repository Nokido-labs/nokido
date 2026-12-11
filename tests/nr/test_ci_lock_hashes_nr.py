"""NR C3 — empreintes --hash=sha256 des locks et --require-hashes en mode certifiant (CI-LOCK-HASH-001).

Sans reseau : reponses PyPI / index PyTorch FACTICES."""
import importlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
fcl = importlib.import_module("forge_ci_lock")

H = {c: c * 64 for c in "abcdef0123"}


def _pypi(files):
    return json.dumps({"urls": [{"filename": f, "digests": {"sha256": h}} for f, h in files]})


def _fetch_factice(url):
    if url == "https://pypi.org/pypi/alpha/1.0/json":
        return _pypi([("alpha-1.0-py3-none-any.whl", H["a"]),
                      ("alpha-1.0.tar.gz", H["b"]),
                      ("alpha-1.0-cp314-cp314-macosx_11_0_arm64.whl", H["f"])])
    if url == "https://pypi.org/pypi/beta/2.0/json":
        return _pypi([("beta-2.0-cp39-abi3-win_amd64.whl", H["c"])])
    if url == "https://pypi.org/pypi/gamma/3.0/json":
        return _pypi([("gamma-3.0-py2.py3-none-any.whl", H["d"])])
    if url == "https://pypi.org/pypi/vide/1.0/json":
        return _pypi([])
    if url == "https://idx.test/cpu/torch/":
        return ('<a href="/whl/cpu/torch-2.13.0%2Bcpu-cp314-cp314-win_amd64.whl#sha256=' + H["e"] + '">x</a>'
                '<a href="/whl/cpu/torch-2.12.0%2Bcpu-cp314-cp314-win_amd64.whl#sha256=' + H["f"] + '">y</a>')
    raise OSError("404 " + url)


def test_trois_paquets_empreintes_exactes(tmp_path):
    sortie, echecs = fcl.ajouter_hashes("alpha==1.0\nbeta==2.0\ngamma==3.0\n", _fetch_factice)
    assert echecs == []
    for k in "abcd":
        assert "--hash=sha256:" + H[k] in sortie
    assert H["f"] not in sortie   # macOS : hors plateformes declarees
    f = tmp_path / "l.lock"
    f.write_text(sortie, encoding="utf-8")
    lock, _ = fcl.lire_lock(f)
    assert lock["paquets"] == {"alpha": "1.0", "beta": "2.0", "gamma": "3.0"}
    assert sorted(lock["hashes"]["alpha"]) == sorted([H["a"], H["b"]])


def test_etiquette_locale_prise_a_l_index_declare():
    texte = "--extra-index-url https://idx.test/cpu\ntorch==2.13.0+cpu\n"
    sortie, echecs = fcl.ajouter_hashes(texte, _fetch_factice)
    assert echecs == []
    assert "--hash=sha256:" + H["e"] in sortie
    assert H["f"] not in sortie
    assert "--extra-index-url https://idx.test/cpu" in sortie


def test_empreinte_introuvable_nomme_le_paquet_et_rc_non_nul(tmp_path):
    texte = "alpha==1.0\nvide==1.0\ninconnu==9\n"
    _, echecs = fcl.ajouter_hashes(texte, _fetch_factice)
    assert sorted(n for n, _ in echecs) == ["inconnu", "vide"]
    src = tmp_path / "in.lock"
    src.write_text(texte, encoding="utf-8")
    out = tmp_path / "out.lock"
    rc = fcl._main(["--hashes", "--fichier", str(src), "--sortie", str(out)], fetch=_fetch_factice)
    assert rc != 0
    assert not out.exists()   # jamais un lock partiel


def test_lire_lock_lignes_continuees_et_commentaires(tmp_path):
    f = tmp_path / "c.lock"
    f.write_text("# role: outillage-qualite\nalpha==1.0 \\\n    --hash=sha256:%s \\\n    --hash=sha256:%s\n"
                 "beta==2.0 \\\n    --hash=sha256:%s\n" % (H["a"], H["b"], H["c"]), encoding="utf-8")
    lock, _ = fcl.lire_lock(f)
    assert lock["paquets"] == {"alpha": "1.0", "beta": "2.0"}
    assert sorted(lock["hashes"]["alpha"]) == sorted([H["a"], H["b"]])
    assert lock["hashes"]["beta"] == [H["c"]]


def test_main_hashes_ecrit_sortie(tmp_path):
    src = tmp_path / "in.lock"
    src.write_text("gamma==3.0\n", encoding="utf-8")
    out = tmp_path / "out.lock"
    assert fcl._main(["--hashes", "--fichier", str(src), "--sortie", str(out)], fetch=_fetch_factice) == 0
    assert H["d"] in out.read_text(encoding="utf-8")


def test_refigeage_conserve_hashes_versions_inchangees():
    ancien, _ = fcl.ajouter_hashes("alpha==1.0\n", _fetch_factice)

    def sans_reseau(url):
        raise OSError("reseau interdit")
    sortie, echecs = fcl.ajouter_hashes("alpha==1.0\n", sans_reseau, ancien=ancien)
    assert echecs == [] and H["a"] in sortie
    _, echecs2 = fcl.ajouter_hashes("alpha==1.1\n", sans_reseau, ancien=ancien)
    assert [n for n, _ in echecs2] == ["alpha"]


def _lanceur(appels):
    def run(argv, **kw):
        appels.append(list(argv))
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")
    return run


def _lock(tmp_path, texte, nom="l.lock"):
    f = tmp_path / nom
    f.write_text(texte, encoding="utf-8")
    return fcl.lire_lock(f)[0], f


def test_require_hashes_present_quand_hashes(tmp_path):
    sortie, _ = fcl.ajouter_hashes("gamma==3.0\n", _fetch_factice)
    lock, f = _lock(tmp_path, sortie)
    appels = []
    fcl.assurer_env(lock, f, tmp_path / "r", python="x", lanceur=_lanceur(appels))
    pip = [a for a in appels if "pip" in a]
    assert pip and "--require-hashes" in pip[0]


def test_lock_sans_hash_mode_certifiant_echec(tmp_path):
    lock, f = _lock(tmp_path, "gamma==3.0\n")
    appels = []
    r = fcl.assurer_env(lock, f, tmp_path / "r", python="x", lanceur=_lanceur(appels), certifiant=True)
    assert r["etat"] == "ECHEC" and "hash" in r["details"]["motif"].lower()
    assert appels == []
    appels2 = []   # hors certifiant : inchange
    fcl.assurer_env(lock, f, tmp_path / "r2", python="x", lanceur=_lanceur(appels2))
    pip = [a for a in appels2 if "pip" in a]
    assert pip and "--require-hashes" not in pip[0]


def test_lock_partiel_certifiant_echec_nomme(tmp_path):
    texte = "gamma==3.0 \\\n    --hash=sha256:%s\nalpha==1.0\n" % H["d"]
    lock, f = _lock(tmp_path, texte)
    r = fcl.assurer_env(lock, f, tmp_path / "r", python="x", lanceur=_lanceur([]), certifiant=True)
    assert r["etat"] == "ECHEC" and "alpha" in r["details"]["motif"]


def test_env_existant_non_reutilise_si_lock_sans_hash_certifiant(tmp_path):
    lock, f = _lock(tmp_path, "gamma==3.0\n")
    cle = fcl.cle_env(lock, "x")
    exe = tmp_path / "r" / cle / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    r = fcl.assurer_env(lock, f, tmp_path / "r", python="x", lanceur=_lanceur([]), certifiant=True)
    assert r["etat"] == "ECHEC"


def _lanceur_echec(appels, rc_venv=0, rc_pip=0, stdout="", stderr=""):
    def run(argv, **kw):
        appels.append(list(argv))
        if "venv" in argv:
            return SimpleNamespace(returncode=rc_venv, stdout=stdout if rc_venv else "",
                                   stderr=stderr if rc_venv else "")
        if "pip" in argv:
            return SimpleNamespace(returncode=rc_pip, stdout=stdout, stderr=stderr)
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")
    return run


def _construire(tmp_path, appels, **kw):
    lock, f = _lock(tmp_path, "gamma==3.0\n")
    return fcl.assurer_env(lock, f, tmp_path / "r", python="x", lanceur=_lanceur_echec(appels, **kw))


def test_echec_pip_publie_etape_et_ligne_error_en_tete(tmp_path):
    stderr = "ERROR: THESE PACKAGES DO NOT MATCH THE HASHES\n" + "bruit de pip\n" * 400 + "FIN-PIP\n"
    r = _construire(tmp_path, [], rc_pip=1, stderr=stderr)
    d = r["details"]
    assert r["etat"] == "ECHEC" and d["etape"] == "pip" and "rc=1" in d["motif"]
    assert "ERROR: THESE PACKAGES DO NOT MATCH THE HASHES" in d["sortie"]
    assert "FIN-PIP" in d["sortie"] and len(d["sortie"]) <= 2000


def test_echec_pip_sans_stderr_prend_stdout(tmp_path):
    r = _construire(tmp_path, [], rc_pip=1, stdout="ERROR: texte sur stdout\n", stderr="")
    assert "texte sur stdout" in r["details"]["sortie"]


def test_echec_venv_nomme_son_etape_et_ne_lance_pas_pip(tmp_path):
    appels = []
    r = _construire(tmp_path, appels, rc_venv=1, stderr="Error: venv casse")
    assert r["etat"] == "ECHEC" and r["details"]["etape"] == "venv"
    assert "venv casse" in r["details"]["sortie"]
    assert not [a for a in appels if "pip" in a]


def test_echec_masque_le_dossier_utilisateur(tmp_path):
    chemin = str(Path.home() / "AppData" / "x.whl")
    r = _construire(tmp_path, [], rc_pip=1,
                    stderr="ERROR: %s et %s" % (chemin, chemin.replace("\\", "/")))
    s = r["details"]["sortie"]
    assert str(Path.home()) not in s and Path.home().as_posix() not in s and "x.whl" in s


def test_echec_masque_aussi_le_dossier_d_un_autre_compte(tmp_path):
    # le job tourne sous un compte de bac : Path.home() n'y est pas le compte dont pip cite les chemins
    r = _construire(tmp_path, [], rc_pip=1,
                    stderr=r"ERROR: C:\Users\Autre\depot\a.whl C:/Users/Autre/b.whl c:\\users\\Autre\\c.whl")
    s = r["details"]["sortie"]
    assert "autre" not in s.lower() and "a.whl" in s and "b.whl" in s and "c.whl" in s


def test_echec_masque_les_comptes_et_sid_cites_par_git(tmp_path):
    stderr = ("owned by:\n  PC-X/Alice (S-1-5-21-31-35-40-1001)\nbut the current user is:\n"
              "  PC-X/BacOnline (S-1-5-21-31-35-40-1008)\nfatal: dubious ownership")
    s = _construire(tmp_path, [], rc_pip=1, stderr=stderr)["details"]["sortie"]
    assert not any(x in s for x in ("PC-X", "Alice", "BacOnline", "S-1-5-21"))
    assert "dubious ownership" in s and "owned by" in s


def test_pip_ne_remonte_pas_au_depot_qui_contient_son_tmp(tmp_path, monkeypatch):
    """TMP sous le depot (compte de bac) : le build d'un sdist lancait git sur ce depot d'autrui et echouait."""
    depot = tmp_path / "depot"
    tmp = depot / "sandbox" / "tmp"
    build = tmp / "pip-install-x" / "paquet"
    build.mkdir(parents=True)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path / "deja"))
    monkeypatch.delenv("GIT_DIR", raising=False)
    envs = {}

    def run(argv, **kw):
        envs["venv" if "venv" in argv else "pip" if "pip" in argv else "sonde"] = kw.get("env")
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")
    lock, f = _lock(tmp_path, "gamma==3.0\n")
    fcl.assurer_env(lock, f, tmp_path / "r", python="x", lanceur=run)
    plafonds = envs["pip"]["GIT_CEILING_DIRECTORIES"].split(os.pathsep)
    assert plafonds == [str(tmp_path / "deja"), str(tmp)]
    assert envs["pip"]["PATH"] == os.environ["PATH"]   # le reste de l'environnement est herite

    # effet reel sur git : sans plafond il trouve le depot parent, avec il ne le voit plus
    sh = lambda args, env: subprocess.run(["git", *args], cwd=str(build), env=env, capture_output=True, text=True)
    assert subprocess.run(["git", "init", "-q", str(depot)], capture_output=True).returncode == 0
    sans = {k: v for k, v in os.environ.items() if k != "GIT_CEILING_DIRECTORIES"}
    assert sh(["rev-parse", "--git-dir"], sans).returncode == 0
    assert sh(["rev-parse", "--git-dir"], envs["pip"]).returncode != 0


def test_pip_n_ecrit_ni_ne_relit_le_cache_du_profil(tmp_path):
    """Compte de bac : le cache pip tombe dans le profil Default (WinError 5), la wheel de scalene echoue."""
    appels = []
    _construire(tmp_path, appels)
    pip = [a for a in appels if "pip" in a][0]
    assert "--no-cache-dir" in pip
    assert not [a for a in appels if "venv" in a and "--no-cache-dir" in a]


def test_succes_sans_champ_de_sortie(tmp_path):
    r = _construire(tmp_path, [], stdout="bavardage pip", stderr="WARNING: x")
    assert r["etat"] == "CONSTRUIT"
    assert "sortie" not in r["details"] and "etape" not in r["details"]


def test_cle_env_distingue_lock_avec_et_sans_hash(tmp_path):
    sans, _ = _lock(tmp_path, "gamma==3.0\n")
    avec, _ = _lock(tmp_path, "gamma==3.0 \\\n    --hash=sha256:%s\n" % H["d"], "b.lock")
    assert fcl.cle_env(sans, "x") != fcl.cle_env(avec, "x")
