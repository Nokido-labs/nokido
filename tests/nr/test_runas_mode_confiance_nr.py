# -*- coding: utf-8 -*-
"""SEC-COF-016 : le contrat de lancement des services persistants offre un principal de CONFIANCE.

`runAs = "trusted"` lance le service sous le compte de confiance DEJA provisionne par tools/forge_sandbox_setup.py
(TRUSTED_USER = LaForgeTrusted ; nokido-trusted hors Windows), identifiants lus par la lecture existante
(`forge_sandbox_exec._load_creds`). Identifiants absents ou illisibles -> REFUS nomme, JAMAIS de repli sur un compte
de bac ni sur `interactive` (meme motif que SEC-COF-017, `CompteExecIndisponible`).

Hermetique : aucun vrai `.sandbox_creds` lu (chargeur substitue), aucun processus lance (spawns substitues),
services.toml lu en lecture seule.
"""
from __future__ import annotations

import importlib.util
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.timeout(60)


def _lanceur():
    spec = importlib.util.spec_from_file_location("forge_runas_launcher_confiance_nr",
                                                  ROOT / "tools" / "forge_runas_launcher.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _setup():
    spec = importlib.util.spec_from_file_location("forge_sandbox_setup_confiance_nr",
                                                  ROOT / "tools" / "forge_sandbox_setup.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# --- 1. le mode existe, et designe le compte deja provisionne -------------------------------------------------------

def test_trusted_est_un_mode_du_lanceur():
    assert "trusted" in _lanceur()._MODES


def test_le_compte_de_confiance_est_celui_du_provisionnement_sans_creation(monkeypatch):
    m, s = _lanceur(), _setup()
    assert m.USER_TRUSTED == s.TRUSTED_USER
    assert m.utilisateur_posix("trusted", {}) == s.POSIX_TRUSTED
    # 17/12 (CI-HERM-SOURCE-002) : observe le COMPORTEMENT au lieu de chercher un nom dans le source -- aucune
    # primitive de creation ou de reinitialisation de compte n'est appelee, que les identifiants existent ou non.
    appels = []
    for nom in ("ensure_trusted_user", "ensure_user", "save_creds", "ensure_trusted_group"):
        monkeypatch.setattr(s, nom, lambda *a, _n=nom, **k: appels.append(_n))
    assert m.compte_de_confiance({s.TRUSTED_USER: "x"}) == s.TRUSTED_USER
    with pytest.raises(m.CompteConfianceIndisponible):
        m.compte_de_confiance({})
    assert appels == [], "le lanceur ne cree ni ne reinitialise jamais le compte"


# --- 2. refus nomme, absent != illisible ---------------------------------------------------------------------------

def test_identifiants_absents_refus_nomme():
    m = _lanceur()
    with pytest.raises(m.CompteConfianceIndisponible) as exc:
        m.compte_de_confiance({"LaForgeSbxOffline": "x", "LaForgeSbxOnline": "y"})
    assert "ABSENT" in str(exc.value)
    assert issubclass(m.CompteConfianceIndisponible, m.CompteExecIndisponible)


def test_identifiants_illisibles_refus_nomme_distinct_d_absent(monkeypatch):
    m = _lanceur()

    def illisible():
        raise PermissionError("acces refuse")
    monkeypatch.setattr(m, "_load_creds", illisible)
    with pytest.raises(m.CompteConfianceIndisponible) as exc:
        m.compte_de_confiance()
    assert "ILLISIBLE" in str(exc.value) and "PermissionError" in str(exc.value)


def test_illisible_par_le_vrai_chargeur_refus_nomme_illisible(monkeypatch):
    """Le VRAI `_load_creds` (seule l'E/S est detournee) : `.sandbox_creds` pointe sur un DOSSIER -> lecture en echec
    -> refus ILLISIBLE, pas ABSENT, sans aucun secret lu."""
    m = _lanceur()
    import nokido_agent.app.forge_sandbox_exec as fse
    assert m._load_creds is fse._load_creds, "le lanceur reutilise la lecture existante"
    monkeypatch.setattr(fse, "_creds_cache", None)
    monkeypatch.setenv("LAFORGE_SANDBOX_CREDS", str(ROOT / "tests" / "nr"))
    with pytest.raises(m.CompteConfianceIndisponible) as exc:
        m.compte_de_confiance()
    assert "ILLISIBLE" in str(exc.value) and "ABSENT" not in str(exc.value)


# --- 3. au point d'entree reel : aucun repli ------------------------------------------------------------------------

def _armer_main(monkeypatch, m, chargeur):
    appels = []

    def faux_bac(command, online=False, cwd=None, user=None, environ=None):
        assert environ is not None, "spawn_as_sandbox_jobbed appele sans environnement explicite"
        appels.append(("bac", online, user))
        raise m.SandboxError("arret du test apres le choix du compte")

    def faux_interactif(command, cwd=None, **k):
        appels.append(("interactive", None, None))
        raise m.SandboxError("arret du test")

    monkeypatch.setattr(m, "spawn_as_sandbox_jobbed", faux_bac)
    monkeypatch.setattr(m, "spawn_as_interactive_jobbed", faux_interactif)
    monkeypatch.setattr(m, "_load_creds", chargeur)
    prepare = []
    monkeypatch.setattr(m, "_preparer_environnement", lambda environ: prepare.append(1) or "0 secret(s)")
    monkeypatch.setattr(m.os, "name", "nt")
    monkeypatch.setattr(sys, "argv", ["forge_runas_launcher.py", "trusted", "python", "-V"])
    monkeypatch.setitem(sys.modules, "win32event", type(sys)("win32event"))
    monkeypatch.setitem(sys.modules, "win32process", type(sys)("win32process"))
    return appels, prepare


@pytest.mark.parametrize("cas", ["absent", "illisible"])
def test_main_trusted_sans_identifiants_refuse_sans_aucun_spawn(monkeypatch, capsys, cas):
    m = _lanceur()

    def chargeur():
        if cas == "illisible":
            raise OSError("illisible")
        return {"LaForgeSbxOffline": "x", "LaForgeSbxOnline": "y", "LaForgeSbxExec": "z"}
    appels, prepare = _armer_main(monkeypatch, m, chargeur)
    assert m.main() == 1
    assert appels == [], "aucun repli : ni compte de bac, ni interactive"
    assert prepare == [], "aucun jeton court emis pour un lancement refuse"
    err = capsys.readouterr().err
    assert "REFUS" in err and "trusted" in err


def test_main_trusted_avec_identifiants_lance_sous_le_compte_de_confiance_seul(monkeypatch):
    m = _lanceur()
    appels, _ = _armer_main(monkeypatch, m, lambda: {"LaForgeTrusted": "x", "LaForgeSbxOffline": "y"})
    assert m.main() == 1  # le faux spawn leve : on n'observe que le compte demande
    assert appels == [("bac", False, "LaForgeTrusted")]


def test_spawn_jobbed_refuse_tout_compte_hors_confiance():
    sys.path.insert(0, str(ROOT))
    from nokido_agent.app import forge_sandbox_exec as fse
    with pytest.raises(fse.SandboxError):
        fse.spawn_as_sandbox_jobbed("python -V", user="LaForgeSbxExec")


# --- 4. le contrat du superviseur porte le mode ---------------------------------------------------------------------

def test_service_loader_accepte_trusted():
    src = (ROOT / "proxy_deno" / "core" / "service_loader.ts").read_text(encoding="utf-8")
    decl = src[src.index("runAs?:"):]
    decl = decl[:decl.index(";")]
    assert '"trusted"' in decl
    filtre = src[src.index("s.runAs === \"sandbox-online\""):]
    filtre = filtre[:filtre.index("svc.runAs = s.runAs")]
    assert 's.runAs === "trusted"' in filtre


# --- 5. recensement mesure (ne bascule rien) ------------------------------------------------------------------------

_TOML_FIXTURE = '''
[[service]]
name = "LecteurSousBac"
runAs = "sandbox-online"
args = ["tools/lit_coffre.py"]

[[service]]
name = "LecteurDeConfiance"
runAs = "trusted"
args = ["tools/lit_coffre.py"]

[[service]]
name = "SansSecretSousBac"
runAs = "sandbox-offline"
args = ["tools/inoffensif.py"]

# [[service]]  commente : ne compte pas
# name = "Commente"
# runAs = "sandbox-offline"
'''
_SCRIPTS_FIXTURE = {"tools/lit_coffre.py": "from app.forge_secrets import get_secret\n",
                    "tools/inoffensif.py": "print('rien')\n"}


def test_recensement_sur_fixture_ne_signale_que_le_lecteur_sous_bac():
    """Fixture inline (pas de tmp_path) : seul le lecteur de secret declare sous un mode de bac est signale ; le meme
    script sous `trusted` ne l'est pas -- la bascule owner fera DISPARAITRE la ligne, sans rougir ce NR."""
    m = _lanceur()
    lus = []

    def lire(chemin_relatif):
        lus.append(chemin_relatif)
        return _SCRIPTS_FIXTURE.get(chemin_relatif, "")
    r = m.recenser_lecteurs_secret_sous_bac(texte_toml=_TOML_FIXTURE, lire_script=lire)
    assert r["modes"] == {"sandbox-online": 1, "trusted": 1, "sandbox-offline": 1}
    assert [e["service"] for e in r["lecteurs_sous_bac"]] == ["LecteurSousBac"]
    assert r["lecteurs_sous_bac"][0]["marqueurs"]
    assert "tools/lit_coffre.py" in lus


def test_recensement_mesure_sur_services_toml_vivant_lecture_seule(capsys):
    """Sortie MESUREE (imprimee) sur le vrai services.toml, sans figer son contenu : coherence seule."""
    m = _lanceur()
    toml = ROOT / "proxy_deno" / "core" / "services.toml"
    avant = toml.read_bytes()
    r = m.recenser_lecteurs_secret_sous_bac(toml, ROOT)
    assert toml.read_bytes() == avant, "lecture seule"
    doc = tomllib.loads(avant.decode("utf-8"))
    attendu = {}
    for s in doc.get("service", []):
        if s.get("runAs"):
            attendu[s["runAs"]] = attendu.get(s["runAs"], 0) + 1
    assert r["modes"] == attendu
    for e in r["lecteurs_sous_bac"]:
        assert e["runAs"] in ("sandbox-offline", "sandbox-online") and e["script"] and e["marqueurs"]
    print("RECENSEMENT SEC-COF-016", r)
