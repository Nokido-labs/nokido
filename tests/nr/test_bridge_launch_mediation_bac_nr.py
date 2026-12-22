"""NR -- SEC-COF-022 : sous le principal de CONFIANCE, le lanceur lit les seuls secrets du profil puis lance le
SERVEUR sous un compte de BAC, environnement de l'enfant restreint au profil ; aucun repli.

Choix owner 17/12 « Médier » : le serveur (ingress pairs / pont, entree NON FIABLE) ne lit jamais le coffre ; le
LANCEUR, sous `LaForgeTrusted` (runAs `trusted`, 52e3331d6), lit les secrets nommes du profil et les remet a
l'environnement du SEUL enfant, lance par `forge_sandbox_exec.spawn_as_sandbox_jobbed` (primitive existante).

Hermetique : principal courant, identifiants du bac, coffre (`lire`) et spawn sont SUBSTITUES ; `subprocess.call`
est piege (tout appel = repli interdit en mode medie). Valeurs factices seulement ; les noms sensibles sont lus dans
les constantes du module, jamais reecrits en litteral.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEMOIN = "valeur-temoin-a-ne-pas-fuiter-022"


def _charger():
    spec = importlib.util.spec_from_file_location("nr_lanceur_mediation", ROOT / "tools/forge_bridge_launch.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def lanceur(monkeypatch):
    m = _charger()
    lus: list = []
    coffre = {
        "NOKIDO_PAIR_OAUTH_APPARIEMENT": "code-owner-factice",
        "NOKIDO_PAIR_CAPABILITY_KEY": "cle-pair-factice",
        m.EXIGEE: "code-pont-factice",
        m.ALIAS_COFFRE["NOKIDO_BRIDGE_GITHUB_TOKEN"]: "jeton-github-factice",
        "NOKIDO_BRIDGE_CAPABILITY_KEY": "cle-pont-factice",
    }
    monkeypatch.setattr(m, "lire", lambda nom: lus.append(nom) or coffre.get(nom))
    etat = {"spawns": [], "env_au_spawn": None, "creds": {"LaForgeSbxOnline": "x", "LaForgeSbxOffline": "x"},
            "principal": "LaForgeTrusted", "rc": 0, "systeme": False}

    def _systeme():
        if isinstance(etat["systeme"], Exception):
            raise etat["systeme"]
        return etat["systeme"]

    def _principal():
        if isinstance(etat["principal"], Exception):
            raise etat["principal"]
        return etat["principal"]

    def _creds():
        if isinstance(etat["creds"], Exception):
            raise etat["creds"]
        return etat["creds"]

    def _spawn(commande, online=False, cwd=None, user=None):
        etat["spawns"].append({"commande": commande, "online": online, "user": user})
        etat["env_au_spawn"] = dict(os.environ)
        if isinstance(etat.get("spawn_leve"), Exception):
            raise etat["spawn_leve"]
        return {"ok": True, "pid": 4242, "sandbox_user": "LaForgeSbxOnline" if online else "LaForgeSbxOffline",
                "_job": None, "_proc": None}

    def _piege(*_a, **_k):
        raise AssertionError("subprocess.call appele : repli interdit sous le principal de confiance")

    monkeypatch.setattr(m, "compte_courant", _principal)
    monkeypatch.setattr(m, "jeton_systeme", _systeme)
    monkeypatch.setattr(m, "_identifiants_bac", _creds)
    monkeypatch.setattr(m, "_spawn_bac", _spawn)
    monkeypatch.setattr(m, "_attendre_enfant", lambda spawned: etat["rc"])
    monkeypatch.setattr(m.subprocess, "call", _piege)
    return m, coffre, lus, etat


def test_les_comptes_de_confiance_sont_ceux_du_lanceur_runas():
    from nokido_agent.app.forge_sandbox_exec import USER_TRUSTED

    m = _charger()
    assert USER_TRUSTED in m.COMPTES_DE_CONFIANCE


def test_superviseur_systeme_reconnu_par_le_sid_est_medie(lanceur):
    """Choix owner 17/12 « superviseur SYSTEM » : jeton LocalSystem -> mediation, quel que soit le NOM rendu
    (« Systeme » localise sur un Windows francais : une comparaison par nom laisserait le serveur sous SYSTEM)."""
    m, _coffre, lus, etat = lanceur
    etat["principal"], etat["systeme"] = "Syst\u00e8me", True
    assert m.main(["--passerelle", "pair"]) == 0
    assert len(etat["spawns"]) == 1 and etat["spawns"][0]["user"] is None
    assert etat["spawns"][0]["online"] is False
    assert TEMOIN not in str(etat["env_au_spawn"])
    assert lus  # le coffre est lu par le lanceur SYSTEM, pour le seul profil


def test_jeton_systeme_illisible_refuse_sans_lire_le_coffre(lanceur):
    """SID du jeton illisible : on ne sait pas si l'on est SYSTEM -> refus, 0 spawn, 0 lecture du coffre."""
    m, _coffre, lus, etat = lanceur
    etat["principal"], etat["systeme"] = "Syst\u00e8me", OSError("jeton")
    assert m.main(["--passerelle", "pair"]) == 1
    assert etat["spawns"] == [] and lus == []


def test_jeton_systeme_reel_lit_le_sid_du_processus():
    """Appel REEL de l'API du jeton : un test ne tourne jamais sous LocalSystem -> False, sans lever."""
    m = _charger()
    assert m.SID_SYSTEME == "S-1-5-18"
    assert m.jeton_systeme() is False


def test_pair_sous_confiance_lance_le_serveur_sous_le_bac_hors_ligne(lanceur):
    m, _coffre, _lus, etat = lanceur
    assert m.main(["--passerelle", "pair"]) == 0
    assert len(etat["spawns"]) == 1
    s = etat["spawns"][0]
    assert s["online"] is False and s["user"] is None  # compte de bac, jamais `user=` (= LaForgeTrusted)
    assert "forge_pair_mcp.py" in s["commande"]


def test_github_sous_confiance_lance_le_serveur_sous_le_bac_en_ligne(lanceur):
    m, _coffre, _lus, etat = lanceur
    assert m.main([]) == 0
    s = etat["spawns"][0]
    assert s["online"] is True and s["user"] is None
    assert "forge_github_bridge_mcp.py" in s["commande"]


def test_argument_compte_bac_explicite(lanceur):
    m, _coffre, _lus, etat = lanceur
    assert m.main(["--passerelle", "pair", "--compte-bac", "sandbox-online"]) == 0
    assert etat["spawns"][0]["online"] is True


def test_env_de_l_enfant_restreint_aux_secrets_du_profil(lanceur, monkeypatch):
    m, _coffre, _lus, etat = lanceur
    canaris = {"NOKIDO_JETON_COURT": TEMOIN, "NOKIDO_JETON_FICHIER": TEMOIN, "FORGE_TOKEN_X": TEMOIN,
               "UNE_CLE_API_QUELCONQUE": TEMOIN, m.ALIAS_COFFRE["NOKIDO_BRIDGE_GITHUB_TOKEN"]: TEMOIN}
    for k, v in canaris.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    avant = dict(os.environ)
    assert m.main(["--passerelle", "pair"]) == 0
    env = etat["env_au_spawn"]
    for k in canaris:
        assert k not in env, f"{k} herite par l'enfant"
    assert TEMOIN not in env.values()
    # les seuls secrets : ceux du profil pair, sous les noms du serveur
    assert env[m.EXIGEE] == "code-owner-factice"
    assert env["NOKIDO_BRIDGE_CAPABILITY_KEY"] == "cle-pair-factice"
    for nom in m.OPTIONNELLES + ("NOKIDO_BRIDGE_GITHUB_TOKEN",):
        assert nom not in env
    assert env["NOKIDO_BRIDGE_OAUTH_CLIENTS"].endswith(m.PROFIL_PAIR["registre"][-1])
    assert env.get("PYTHONIOENCODING") == "utf-8"  # reglage non secret conserve
    assert dict(os.environ) == avant  # l'environnement du lanceur est restaure apres le spawn


def test_lecture_du_coffre_limitee_au_profil(lanceur):
    m, _coffre, lus, _etat = lanceur
    assert m.main(["--passerelle", "pair"]) == 0
    assert set(lus) == {"NOKIDO_PAIR_OAUTH_APPARIEMENT", "NOKIDO_PAIR_CAPABILITY_KEY"}


@pytest.mark.parametrize("creds,motif", [({}, "ABSENT"), (PermissionError("acces refuse"), "ILLISIBLE")])
def test_identifiants_du_bac_absents_ou_illisibles_refus_sans_repli(lanceur, capsys, creds, motif):
    m, _coffre, lus, etat = lanceur
    etat["creds"] = creds
    assert m.main(["--passerelle", "pair"]) != 0
    assert etat["spawns"] == []          # aucun lancement, ni bac ni confiance
    assert lus == []                     # coffre non lu pour un lancement refuse
    err = capsys.readouterr().err
    assert "REFUS" in err and motif in err and "LaForgeSbxOffline" in err


def test_echec_du_spawn_refus_sans_repli(lanceur, capsys):
    m, _coffre, _lus, etat = lanceur
    etat["spawn_leve"] = RuntimeError("LogonUser echoue")
    assert m.main(["--passerelle", "pair"]) != 0
    err = capsys.readouterr().err
    assert "REFUS" in err
    for v in ("code-owner-factice", "cle-pair-factice"):
        assert v not in err


def test_compte_effectif_inattendu_refuse(lanceur, monkeypatch, capsys):
    m, _coffre, _lus, etat = lanceur
    monkeypatch.setattr(m, "_spawn_bac", lambda commande, online=False, cwd=None, user=None:
                        {"ok": True, "pid": 1, "sandbox_user": "LaForgeTrusted", "_job": None, "_proc": None})
    assert m.main(["--passerelle", "pair"]) != 0
    assert "REFUS" in capsys.readouterr().err


def test_principal_illisible_refus_nomme(lanceur, capsys):
    m, _coffre, lus, etat = lanceur
    etat["principal"] = OSError("jeton illisible")
    assert m.main(["--passerelle", "pair"]) != 0
    assert etat["spawns"] == [] and lus == []
    assert "REFUS" in capsys.readouterr().err


def test_code_de_sortie_de_l_enfant_rendu(lanceur):
    m, _coffre, _lus, etat = lanceur
    etat["rc"] = 7
    assert m.main(["--passerelle", "pair"]) == 7


def test_aucune_valeur_dans_stderr_en_mode_medie(lanceur, capsys):
    m, coffre, _lus, _etat = lanceur
    assert m.main(["--passerelle", "pair", "--dry-run"]) == 0
    err = capsys.readouterr().err
    for v in coffre.values():
        assert v not in err


def test_hors_confiance_comportement_inchange(lanceur, monkeypatch):
    """Lanceur NON sous le compte de confiance : subprocess.call, env complet, aucun spawn de bac."""
    m, _coffre, _lus, etat = lanceur
    etat["principal"] = "LaForgeSbxOnline"
    appels = []
    monkeypatch.setattr(m.subprocess, "call", lambda cmd, env=None, cwd=None: appels.append((cmd, env)) or 0)
    monkeypatch.setenv("UNE_VARIABLE_DU_SUPERVISEUR", "conservee")
    assert m.main([]) == 0
    assert etat["spawns"] == []
    cmd, env = appels[0]
    assert cmd == m.commande(m.PORT_PAR_DEFAUT)  # profil github inchange
    assert env.get("UNE_VARIABLE_DU_SUPERVISEUR") == "conservee"
    assert env["NOKIDO_BRIDGE_GITHUB_TOKEN"] == "jeton-github-factice"
