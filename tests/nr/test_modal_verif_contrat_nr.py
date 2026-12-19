"""NR -- la verification RED/GREEN deportee sur Modal REFUSE avant d'envoyer, et ne ment jamais sur son verdict.

CONTRAT (decision owner 16/11) : `tools/forge_modal_verif.py` deplace les verifications pytest hors du
PC (refus d'embolie RAM). Ce NR pose les six gardes qui font la valeur du deport :
  (a) un diff qui touche un sujet prive est REFUSE par son nom, sans RIEN envoyer a Modal ;
  (b) un TIMEOUT (ou une interruption) n'est JAMAIS un PASS ;
  (c) une base qui echoue par KeyError n'est pas un RED valide (RED_INVALIDE) ;
  (d) base AssertionError + livre verte -> PASS ;
  (e) un test hors tests/nr, ou une commande libre, est refuse ;
  (f) le verdict est ECRIT au Dict nomme (cle = livre_sha) par le job lui-meme, et rendu.

AUCUN appel Modal reel : le SDK est un FAUX module injecte dans `sys.modules` (plafond de depense non
confirme par l'owner, donc rien ne part). Les refus sont testes sur un VRAI depot git temporaire : un
filtrage qui n'a jamais vu un diff ne prouve rien.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(120)

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

CHEMIN = RACINE / "tools" / "forge_modal_verif.py"
BASE = "a" * 40
LIVRE = "b" * 40
# Sujets prives FACTICES : aucun mot de config/sujets_prives.txt n'apparait dans ce fichier.
SUJETS = {"chemins": ["**/prive_de_test/**"], "mots": ["motifprivedetest"],
          "caviarder": [], "retirer": [], "erreurs": []}

# Ce qui, dans une sortie pytest, distingue un RED valide d'un simple plantage.
SORTIE_KEYERROR = ("tests/nr/test_x_nr.py::test_x F\n"
                   "E   KeyError: 'symbole_neuf'\n"
                   "FAILED tests/nr/test_x_nr.py::test_x - KeyError: 'symbole_neuf'")
SORTIE_ASSERT = ("tests/nr/test_x_nr.py::test_x F\n"
                 "E   AssertionError: le correctif manque\n"
                 "FAILED tests/nr/test_x_nr.py::test_x - AssertionError")


class _Image:
    """Image Modal factice : les montages se chainent, rien n'est construit."""

    def apt_install(self, *a, **k):
        return self

    def pip_install(self, *a, **k):
        return self

    def add_local_file(self, *a, **k):
        return self


class _App:
    def __init__(self, nom, journal):
        self.nom, self.journal = nom, journal

    def function(self, **kw):
        def deco(f):
            f.modal_kwargs = dict(kw)     # les parametres distants sont verifiables sans deployer
            return f
        return deco


_MAGASIN: dict = {}


class FauxModal:
    """Le SDK Modal en memoire. `envois` trace ce qui, en vrai, QUITTERAIT la machine."""

    def __init__(self):
        self.appels = []
        self.envois = []

    def App(self, nom):
        self.appels.append(("App", nom))
        return _App(nom, self.appels)

    class Image:
        @staticmethod
        def debian_slim(*a, **k):
            return _Image()

    class Dict:
        @classmethod
        def from_name(cls, nom, create_if_missing=False):
            return _MAGASIN.setdefault(nom, {})


def _charger(monkeypatch):
    """Charge le module avec un FAUX SDK Modal ; rend (module, faux)."""
    assert CHEMIN.is_file(), "module absent : %s (le contrat RED/GREEN n'a pas de porteur)" % CHEMIN
    faux = FauxModal()
    _MAGASIN.clear()
    monkeypatch.setitem(sys.modules, "modal", faux)
    spec = importlib.util.spec_from_file_location("forge_modal_verif_nr", CHEMIN)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    faux.envois = []                       # la construction de l'app n'est pas un envoi
    return mod, faux


def _git(cwd, *args) -> str:
    return subprocess.run(["git", "-c", "safe.directory=*", "-C", str(cwd), *args],
                          check=True, capture_output=True, text=True, errors="replace").stdout.strip()


@pytest.fixture
def depot(tmp_path):
    """Depot git REEL a deux commits : la base, puis le commit de tache ajoute par chaque test."""
    p = tmp_path / "depot"
    (p / "tests" / "nr").mkdir(parents=True)
    _git(p, "init", "-q", "-b", "alpha")
    _git(p, "config", "user.email", "nr@test")
    _git(p, "config", "user.name", "nr")
    (p / "lisez.txt").write_text("base\n", encoding="utf-8")
    (p / "tests" / "nr" / "test_x_nr.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    _git(p, "add", "-A")
    _git(p, "commit", "-q", "-m", "base")
    return p, _git(p, "rev-parse", "HEAD")


def _commit(p, chemin, contenu, message="plus"):
    f = p / chemin
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(contenu, encoding="utf-8")
    _git(p, "add", "-A")
    _git(p, "commit", "-q", "-m", message)
    return _git(p, "rev-parse", "HEAD")


def _lancer_script(base_res, livre_res):
    """Faux `_lancer` : git rend 0, pytest rend la sortie scriptee (1re passe = base, 2e = livre)."""
    etats = {"pytest": 0}

    def lancer(cmd, cwd=None, delai=None, env=None):
        if "pytest" in cmd:
            etats["pytest"] += 1
            return base_res if etats["pytest"] == 1 else livre_res
        return {"rc": 0, "sortie": "", "timeout": False}

    return lancer


# ------------------------------------------------------------------ (a) refus avant envoi


def test_un_diff_sur_un_sujet_prive_est_refuse_et_rien_ne_part(depot, monkeypatch):
    p, base = depot
    livre = _commit(p, "sandbox/prive_de_test/outil.py", "x = 1\n")
    mod, faux = _charger(monkeypatch)
    with pytest.raises(mod.RefusVerification) as err:
        mod.preparer(base, livre, ["tests/nr/test_x_nr.py"], depot=p, sujets=SUJETS)
    assert "chemin #1" in str(err.value), str(err.value)
    assert faux.envois == [], "un refus ne doit RIEN envoyer a Modal"


def test_un_mot_prive_dans_une_ligne_ajoutee_est_refuse(depot, monkeypatch):
    p, base = depot
    livre = _commit(p, "outil.py", "MOTIFPRIVEDETEST = 1\n")
    mod, faux = _charger(monkeypatch)
    with pytest.raises(mod.RefusVerification) as err:
        mod.preparer(base, livre, ["tests/nr/test_x_nr.py"], depot=p, sujets=SUJETS)
    assert "mot #1" in str(err.value), str(err.value)
    assert faux.envois == []


def test_un_fichier_de_secrets_dans_le_diff_est_refuse(depot, monkeypatch):
    p, base = depot
    livre = _commit(p, "config/.env", "JETON=factice\n")
    mod, faux = _charger(monkeypatch)
    with pytest.raises(mod.RefusVerification) as err:
        mod.preparer(base, livre, ["tests/nr/test_x_nr.py"], depot=p, sujets=SUJETS)
    assert ".env" in str(err.value), str(err.value)
    assert faux.envois == []


def test_une_liste_privee_vide_refuse_au_lieu_de_laisser_passer(depot, monkeypatch):
    """Fail-closed : sans liste lisible, rien ne garantit que le sujet prive ne part pas."""
    p, base = depot
    livre = _commit(p, "outil.py", "z = 1\n")
    mod, faux = _charger(monkeypatch)
    with pytest.raises(mod.RefusVerification) as err:
        mod.preparer(base, livre, ["tests/nr/test_x_nr.py"], depot=p,
                     sujets={"chemins": [], "mots": [], "caviarder": [], "retirer": [], "erreurs": []})
    assert "liste privee" in str(err.value), str(err.value)
    assert faux.envois == []


def test_la_liste_privee_vient_du_lecteur_existant(monkeypatch):
    """Anti-dup : la liste est lue par `forge_git_egress.sujets_prives`, jamais recopiee ici."""
    if not (RACINE / "config" / "sujets_prives.txt").is_file():
        pytest.skip("liste privee absente hors du depot source")
    mod, faux = _charger(monkeypatch)
    sp = mod._sujets()
    assert isinstance(sp, dict) and (sp.get("chemins") or sp.get("mots")), sp
    assert mod._egress().__name__.endswith("forge_git_egress"), mod._egress().__name__


def test_le_cli_dry_run_prepare_et_n_appelle_pas_modal(depot, monkeypatch, capsys):
    """(4) du contrat : `--dry-run` prepare et affiche le manifeste, sans aucun appel Modal."""
    p, base = depot
    livre = _commit(p, "outil.py", "z = 3\n")
    mod, faux = _charger(monkeypatch)
    monkeypatch.setattr(mod, "_sujets", lambda chemin=None: SUJETS)     # liste FACTICE
    rc = mod.main(["--base", base, "--livre", livre, "--tests", "tests/nr/test_x_nr.py",
                   "--depot", str(p), "--dry-run"])
    sortie = capsys.readouterr()
    assert rc == 0, sortie.err
    manifeste = json.loads(sortie.out.split("\n[dry-run]")[0])
    assert manifeste["livre_sha"] == livre and manifeste["commits"] == 1
    assert manifeste["tests"] == ["tests/nr/test_x_nr.py"]
    assert faux.envois == [], "un dry-run ne doit rien envoyer"


def test_preparer_construit_un_bundle_auto_portant_des_seuls_commits_base_livre(depot, monkeypatch):
    """Le bundle doit etre AUTO-PORTANT (aucun prerequis) : c'est ce qui rend le clone du conteneur possible."""
    p, base = depot
    livre = _commit(p, "outil.py", "y = 2\n")
    mod, faux = _charger(monkeypatch)
    data, man = mod.preparer_avec_manifeste(base, livre, ["tests/nr/test_x_nr.py"], depot=p, sujets=SUJETS)
    assert isinstance(data, bytes) and len(data) > 100, "bundle vide : rien a envoyer"
    assert man["commits"] == 1 and man["livre_sha"] == livre
    assert man["arbre_base"] != man["arbre_livre"], "base et livre doivent differer"
    assert faux.envois == []


# ------------------------------------------------------------------ (b) timeout / interruption


def test_un_timeout_n_est_jamais_pass(monkeypatch):
    mod, faux = _charger(monkeypatch)
    monkeypatch.setattr(mod, "_lancer", _lancer_script(
        {"rc": 124, "sortie": "DELAI depasse (600 s)", "timeout": True},
        {"rc": 0, "sortie": "1 passed in 0.01s", "timeout": False}))
    res = mod.verifier(b"bundle-factice", BASE, LIVRE, ["tests/nr/test_x_nr.py"])
    assert res["verdict"] == "TIMEOUT", res
    assert res["verdict"] != "PASS"


def test_une_interruption_n_est_jamais_pass(monkeypatch):
    mod, faux = _charger(monkeypatch)

    def interrompu(cmd, cwd=None, delai=None, env=None):
        if "pytest" in cmd:
            raise KeyboardInterrupt("interrompu par l'owner")
        return {"rc": 0, "sortie": "", "timeout": False}

    monkeypatch.setattr(mod, "_lancer", interrompu)
    res = mod.verifier(b"bundle-factice", BASE, LIVRE, ["tests/nr/test_x_nr.py"])
    assert res["verdict"] in ("UNKNOWN", "TIMEOUT", "ERROR"), res
    assert res["verdict"] != "PASS"


# ------------------------------------------------------------------ (c) RED invalide


def test_une_base_qui_echoue_par_keyerror_n_est_pas_un_red_valide(monkeypatch):
    mod, faux = _charger(monkeypatch)
    monkeypatch.setattr(mod, "_lancer", _lancer_script(
        {"rc": 1, "sortie": SORTIE_KEYERROR, "timeout": False},
        {"rc": 0, "sortie": "1 passed in 0.01s", "timeout": False}))
    res = mod.verifier(b"b", BASE, LIVRE, ["tests/nr/test_x_nr.py"])
    assert res["verdict"] != "PASS", res
    assert res["verdict"] == "FAIL" and "RED_INVALIDE" in res["motif"], res


# ------------------------------------------------------------------ (d)+(f) PASS et persistence


def test_base_assertion_et_livre_verte_donnent_pass_et_le_verdict_est_persiste(monkeypatch):
    mod, faux = _charger(monkeypatch)
    monkeypatch.setattr(mod, "_lancer", _lancer_script(
        {"rc": 1, "sortie": SORTIE_ASSERT, "timeout": False},
        {"rc": 0, "sortie": "1 passed in 0.02s", "timeout": False}))
    res = mod.verifier(b"b", BASE, LIVRE, ["tests/nr/test_x_nr.py"])
    assert res["verdict"] == "PASS", res
    assert "AssertionError" in res["red_base"], "le RED doit nommer son assertion : %r" % res["red_base"]
    assert res["plateforme"] == "linux" and res["livre_sha"] == LIVRE
    ecrit = _MAGASIN[mod.NOM_DICT][LIVRE]
    assert ecrit["verdict"] == "PASS" and ecrit["livre_sha"] == LIVRE
    assert res["persiste"] is True


# ------------------------------------------------------------------ (e) tests bornes


@pytest.mark.parametrize("tests", [
    ["tests/unit/test_x.py"],
    ["-k", "x"],
    ["tests/nr/test_x_nr.py; rm -rf /"],
    ["/etc/passwd"],
    ["tests/nr/../../../etc/passwd"],
])
def test_un_test_hors_tests_nr_ou_une_commande_libre_est_refuse(tests, monkeypatch):
    mod, faux = _charger(monkeypatch)
    with pytest.raises(mod.RefusVerification):
        mod.preparer(BASE, LIVRE, tests, sujets=SUJETS)
    assert faux.envois == []


def test_verifier_refuse_aussi_une_commande_libre(monkeypatch):
    """Defense en profondeur : le conteneur ne fait pas confiance a l'appelant."""
    mod, faux = _charger(monkeypatch)
    res = mod.verifier(b"b", BASE, LIVRE, ["rm -rf /"])
    assert res["verdict"] == "ERROR" and "refus" in res["motif"], res
