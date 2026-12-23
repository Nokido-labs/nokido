"""CI-ENV-LOCK-001 / CI-ENV-PREUVE-003 : env isole construit depuis le lock, reutilise, divergence nommee.

Hermetique : lanceur factice (aucun venv ni pip reels), dossiers sous tmp_path."""
import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
fcl = importlib.import_module("forge_ci_lock")
fcp = importlib.import_module("forge_ci_proof")

LOCK = {"paquets": {"pytest": "9.0.0", "rich": "15.0.0"}, "racines": ["pytest"],
        "declares_non_installes": [], "illisibles": []}


class _Lanceur:
    def __init__(self, derive=None):
        self.venvs = 0
        self.installs = 0
        self.etat = {}
        self.derive = derive or {}

    def __call__(self, args, **kw):
        a = [str(x) for x in args]
        if a[1:3] == ["-m", "venv"]:
            self.venvs += 1
            d = Path(a[3])
            for rel in ("Scripts/python.exe", "bin/python"):
                (d / rel).parent.mkdir(parents=True, exist_ok=True)
                (d / rel).write_text("x")
            return SimpleNamespace(returncode=0, stdout="")
        if "pip" in a:
            self.installs += 1
            self.etat[a[0]] = {**LOCK["paquets"], **self.derive}
            return SimpleNamespace(returncode=0, stdout="")
        return SimpleNamespace(returncode=0, stdout=json.dumps(self.etat.get(a[0], {})))


def _assurer(tmp_path, l):
    return fcl.assurer_env(LOCK, tmp_path / "requirements-ci.lock", tmp_path / "envs", lanceur=l)


def test_construit_une_fois_puis_reutilise(tmp_path):
    l = _Lanceur()
    r1 = _assurer(tmp_path, l)
    r2 = _assurer(tmp_path, l)
    assert (r1["etat"], r1["match"]) == ("CONSTRUIT", "CONFORME")
    assert (r2["etat"], r2["match"]) == ("REUTILISE", "CONFORME")
    assert l.venvs == 1 and l.installs == 1
    assert r1["empreinte"] == r2["empreinte"] and r1["lock_hash"] == fcl.hash_lock(LOCK)


def test_env_conforme_ne_bloque_pas_la_certification(tmp_path):
    r = _assurer(tmp_path, _Lanceur())
    m = fcp.manifeste("a" * 40, "CAPTURED", "SUITE_COMPLETE", "p", "c", {}, observed_head="a" * 40,
                      dependency_lock_hash=r["lock_hash"], dependency_match=r["match"], execution_id="x")
    _ok, motif = fcp.certifie(m)
    assert "environnement" not in motif and "lock" not in motif


def test_paquet_divergent_est_non_certifiant_et_nomme(tmp_path):
    r = _assurer(tmp_path, _Lanceur(derive={"rich": "14.3.3"}))
    assert r["match"] == "DIVERGENT" and "rich" in r["details"]["ecarts"]
    m = fcp.manifeste("a" * 40, "CAPTURED", "SUITE_COMPLETE", "p", "c", {}, observed_head="a" * 40,
                      dependency_lock_hash=r["lock_hash"], dependency_match=r["match"], execution_id="x")
    ok, motif = fcp.certifie(m)
    assert not ok and "DIVERGENT" in motif


# Rejeu 4d898603f : l'enfant `--reference` cherchait l'env sous SON worktree (vide) et lancait pip hors ligne,
# alors que le parent venait de le reutiliser ; il perdait aussi le mode certifiant avec `--reference`.
# Le cablage dans _main_impl se prouve par le chemin reel (rejeu : `[env-lock] REUTILISE` dans le worktree),
# jamais par la lecture du texte source (CI-HERM-SOURCE-002).
def test_enfant_reference_recoit_la_racine_env_du_parent_et_le_mode_certifiant():
    ci = importlib.import_module("ci_local")
    env = ci._env_lock_pour_enfant({})
    assert env["NOKIDO_ENV_LOCK_RACINE"] == str(ci.ROOT / "sandbox" / "env_lock")
    assert env["NOKIDO_ENV_LOCK_CERTIFIANT"] == "1"
    options = ci._options_env_lock(SimpleNamespace(reference=None), env)
    assert options == {"racine": ci.ROOT / "sandbox" / "env_lock", "certifiant": True}
    assert not env, "consommees : la suite pytest ne doit pas en heriter"


def test_la_ligne_env_lock_dit_role_racine_et_mode(tmp_path, capsys, monkeypatch):
    """Revue du pair : parent et enfant `--reference` doivent se distinguer dans le journal agrege."""
    ci = importlib.import_module("ci_local")
    lock = tmp_path / "lock.txt"
    lock.write_text("x==1\n", encoding="utf-8")
    monkeypatch.setattr(ci, "PY", ci.PY)
    monkeypatch.setattr(ci, "_ENV_LOCK", None)
    monkeypatch.setattr("forge_ci_lock.lire_lock", lambda f: ({"x": "1"}, ""))
    rendu = {"etat": "REUTILISE", "cle": "env-k", "match": "CONFORME", "duree": 0.1, "python": ci.PY}
    ci._poser_env_lock(racine=tmp_path / "env_lock", assurer=lambda *a: rendu, fichier=lock)
    ci._poser_env_lock(assurer=lambda *a: rendu, fichier=lock)
    lignes = [l for l in capsys.readouterr().out.splitlines() if l.startswith("[env-lock] REUTILISE")]
    assert len(lignes) == 2, lignes
    assert "role=enfant-reference" in lignes[0] and ("racine=%s" % (tmp_path / "env_lock")) in lignes[0]
    assert "role=appelant" in lignes[1] and "certifiant=non" in lignes[1]


def test_sans_transmission_le_comportement_local_est_inchange():
    ci = importlib.import_module("ci_local")
    assert ci._options_env_lock(SimpleNamespace(reference=None), {}) == {"racine": None, "certifiant": False}
    assert ci._options_env_lock(SimpleNamespace(reference="a" * 40), {}) == {"racine": None, "certifiant": True}


def test_env_derive_est_reconstruit_pas_repare(tmp_path):
    l = _Lanceur()
    r1 = _assurer(tmp_path, l)
    l.etat[r1["python"]]["rich"] = "1.0"
    r2 = _assurer(tmp_path, l)
    assert r2["etat"] == "CONSTRUIT" and l.venvs == 2
