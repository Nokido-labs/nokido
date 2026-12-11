"""C2 (owner 10/12 « Lock runtime py314 ») : --env-lock certifie avec le lock runtime, roles des locks.

CI-LOCK-ROLE-001, CI-ENV-SUITE-001, CI-LOCK-REF-001. Hermetique : lanceur factice, aucun venv ni pip reel."""
import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
fcl = importlib.import_module("forge_ci_lock")
cil = importlib.import_module("ci_local")

PY314 = "requirements.nokido_py314.lock"


def _ecrire(tmp_path, nom, role, corps="fastapi==0.165.0\npytest==9.0.3\n"):
    p = tmp_path / nom
    p.write_text(("# role: %s\n" % role if role else "# sans role\n") + "\n" + corps, encoding="utf-8")
    return p


class _Lanceur:
    def __init__(self):
        self.pip_argv = None
        self.lock_recu = None
        self.etat = {}

    def __call__(self, args, **kw):
        a = [str(x) for x in args]
        if a[1:3] == ["-m", "venv"]:
            d = Path(a[3])
            for rel in ("Scripts/python.exe", "bin/python"):
                (d / rel).parent.mkdir(parents=True, exist_ok=True)
                (d / rel).write_text("x")
            return SimpleNamespace(returncode=0, stdout="")
        if "pip" in a:
            self.pip_argv = a
            self.lock_recu = Path(a[a.index("-r") + 1]).read_text(encoding="utf-8")
            lock, _ = fcl.lire_lock(a[a.index("-r") + 1])
            self.etat[a[0]] = dict(lock["paquets"])
            return SimpleNamespace(returncode=0, stdout="")
        return SimpleNamespace(returncode=0, stdout=json.dumps(self.etat.get(a[0], {})))


def test_env_lock_nu_vise_le_lock_runtime_py314():
    assert cil._chemin_lock_env(cil.LOCK_ENV_DEFAUT).name == PY314
    assert cil._chemin_lock_env(None).name == "requirements-ci.lock"
    assert cil._chemin_lock_env("autre.lock").name == "autre.lock"


def test_lock_py314_construit_un_env_qui_recoit_fastapi(tmp_path, monkeypatch):
    for nom in ("PY", "_ENV_LOCK", "_LOCK_JUGE"):
        monkeypatch.setattr(cil, nom, getattr(cil, nom))
    lock = _ecrire(tmp_path, PY314, fcl.ROLE_SUITE)
    lanceur = _Lanceur()

    def assurer(l, f, r):
        return fcl.assurer_env(l, f, r, lanceur=lanceur)
    r = cil._poser_env_lock(racine=tmp_path / "envs", assurer=assurer, fichier=lock, certifiant=True)
    assert r["etat"] == "CONSTRUIT" and r["match"] == "CONFORME"
    assert str(lock) in lanceur.pip_argv and "fastapi==0.165.0" in lanceur.lock_recu


@pytest.mark.parametrize("certifiant", [True, False])
def test_mode_certifiant_atteint_assurer_env(tmp_path, monkeypatch, certifiant):
    """Revue C3 (10/12) : --reference doit passer certifiant=True a forge_ci_lock.assurer_env (lock sans hash =
    ECHEC, --require-hashes) ; hors reference, False. Avant le correctif, l'appel l'omettait."""
    for nom in ("PY", "_ENV_LOCK", "_LOCK_JUGE"):
        monkeypatch.setattr(cil, nom, getattr(cil, nom))
    recu = {}

    def faux(lock, fichier, racine, **kw):
        recu.update(kw)
        return {"etat": "ECHEC", "cle": "x", "match": "ILLISIBLE", "duree": 0.0, "python": None}
    monkeypatch.setattr(fcl, "assurer_env", faux)
    lock = _ecrire(tmp_path, PY314, fcl.ROLE_SUITE)
    try:
        cil._poser_env_lock(racine=tmp_path / "envs", fichier=lock, certifiant=certifiant)
    except SystemExit:
        pass
    assert recu.get("certifiant") is certifiant


@pytest.mark.parametrize("etat", ["ECHEC", "CONSTRUIT"])
def test_echec_de_construction_dit_son_motif_dans_le_journal(tmp_path, monkeypatch, capsys, etat):
    """P0-3a : le journal ne disait que `ECHEC ... match=ILLISIBLE` ; en echec il porte motif, etape et sortie."""
    for nom in ("PY", "_ENV_LOCK", "_LOCK_JUGE"):
        monkeypatch.setattr(cil, nom, getattr(cil, nom))
    det = {"motif": "construction rc=1", "etape": "pip", "sortie": "ERROR: Failed to build 'scalene'"}
    r = {"etat": etat, "cle": "x", "match": "ILLISIBLE", "duree": 0.0, "python": "py", "details": det}
    cil._poser_env_lock(racine=tmp_path, assurer=lambda *a: r, fichier=_ecrire(tmp_path, PY314, fcl.ROLE_SUITE))
    sortie = capsys.readouterr().out
    assert ("construction rc=1" in sortie and "etape=pip" in sortie and "scalene" in sortie) is (etat == "ECHEC")


def test_lock_ci_en_reference_est_refuse_env_insuffisant(tmp_path):
    lock = _ecrire(tmp_path, "requirements-ci.lock", fcl.ROLE_OUTILLAGE)
    appels = []
    with pytest.raises(SystemExit) as e:
        cil._poser_env_lock(racine=tmp_path, assurer=lambda *a: appels.append(a), fichier=lock, certifiant=True)
    assert e.value.code == 2 and not appels
    assert "ENV_INSUFFISANT" in cil._refus_lock_certifiant(lock)


def test_lock_sans_role_est_refuse(tmp_path):
    lock = _ecrire(tmp_path, "x.lock", None)
    assert "ENV_INSUFFISANT" in cil._refus_lock_certifiant(lock)
    assert "ENV_INSUFFISANT" in cil._refus_lock_certifiant(tmp_path / "absent.lock")
    with pytest.raises(SystemExit):
        cil._poser_env_lock(racine=tmp_path, assurer=lambda *a: None, fichier=lock, certifiant=True)


def test_preflight_sur_lock_sans_role_est_non_certifiable(tmp_path, monkeypatch):
    """P0-3a : le refus de role tient jusqu'au verdict du preflight (git factice, aucun env)."""
    monkeypatch.setattr(cil, "_git_reference", lambda args: (0, "a" * 40, ""))
    monkeypatch.setattr(cil, "_LOCK_JUGE", _ecrire(tmp_path, "x.lock", None))
    r = cil._preflight_certification("HEAD", env_lock=True)
    assert r["verdict"] == "REJEU_NON_CERTIFIABLE" and "ENV_INSUFFISANT" in r["motifs"][0]


def test_lock_suite_est_accepte(tmp_path):
    assert cil._refus_lock_certifiant(_ecrire(tmp_path, PY314, fcl.ROLE_SUITE)) == ""


def test_refigeage_runtime_conserve_le_role(tmp_path):
    texte = fcl.rendu_runtime({"paquets": {"fastapi": "0.165.0", "torch": "2.13.0+cpu"}, "exclus": [],
                               "doublons": []}, "/x/laforge_py314/python.exe")
    p = tmp_path / "r.lock"
    p.write_text(texte, encoding="utf-8")
    lock, _ = fcl.lire_lock(p)
    assert lock["role"] == fcl.ROLE_SUITE
    assert lock["paquets"]["torch"] == "2.13.0+cpu"
    assert lock["extra_index"] == [fcl.INDEX_TORCH_CPU]
    ci = tmp_path / "c.lock"
    ci.write_text(fcl.rendu({"racines": ["pytest"], "paquets": {"pytest": "9"}, "declares_non_installes": [],
                             "illisibles": []}), encoding="utf-8")
    assert fcl.lire_lock(ci)[0]["role"] == fcl.ROLE_OUTILLAGE


def test_torch_local_recoit_l_index_declare(tmp_path):
    lock = _ecrire(tmp_path, PY314, fcl.ROLE_SUITE, "torch==2.13.0+cpu\n")
    with open(lock, "a", encoding="utf-8") as f:
        f.write("--extra-index-url %s\n" % fcl.INDEX_TORCH_CPU)
    lanceur = _Lanceur()
    rap, _ = fcl.lire_lock(lock)
    fcl.assurer_env(rap, lock, tmp_path / "e", lanceur=lanceur)
    assert lanceur.pip_argv[lanceur.pip_argv.index("--extra-index-url") + 1] == fcl.INDEX_TORCH_CPU


def test_role_hors_hash_du_lock(tmp_path):
    # Decision (contrat section 2) : le role est une METADONNEE d'usage, pas un contenu d'env. Le hash (identite
    # de l'env construit) ne doit donc PAS en dependre : poser/retirer l'en-tete ne doit pas invalider un env.
    # Les paquets, eux, y sont : voir le test de hash sur contenu different.
    a, _ = fcl.lire_lock(_ecrire(tmp_path, "a.lock", fcl.ROLE_SUITE))
    b, _ = fcl.lire_lock(_ecrire(tmp_path, "b.lock", None))
    assert fcl.hash_lock(a) == fcl.hash_lock(b)


def test_les_vrais_locks_portent_leur_role():
    assert fcl.lire_lock(ROOT / PY314)[0]["role"] == fcl.ROLE_SUITE
    assert "fastapi" in fcl.lire_lock(ROOT / PY314)[0]["paquets"]
    assert fcl.lire_lock(ROOT / "requirements-ci.lock")[0]["role"] == fcl.ROLE_OUTILLAGE
