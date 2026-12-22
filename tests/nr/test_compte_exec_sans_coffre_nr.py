"""NR — R5 (audit externe, mesure 12/12) : le code execute par `run python` tournait sous LaForgeSbxOffline et LISAIT
les jetons d'agents du coffre machine. Decision owner : compte d'execution DEDIE, hors ligne et sans secrets.

Pur (aucun compte Windows touche) : choix du compte, cablage du registre, provisionnement (pare-feu et ACE DENY)
avec `ps` capture. La preuve d'effet REELLE (coffre illisible depuis `run python`) est une sonde apres le geste owner
de provisionnement : SPEC EXG-C11/R5, pas ici."""
import inspect
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE, RACINE / "app", RACINE / "tools"):
    sys.path.insert(0, str(p))
sx = pytest.importorskip("forge_sandbox_exec")
setup = pytest.importorskip("forge_sandbox_setup")


def test_code_non_fiable_sous_compte_exec_des_qu_il_existe():
    assert sx.compte_code_non_fiable(False, creds={sx.USER_EXEC: "x", sx.USER_OFFLINE: "y"}) == sx.USER_EXEC


def test_refus_signale_avant_provisionnement(caplog, monkeypatch):
    """SEC-COF-017 (17/12) : avant provisionnement, plus de repli sur USER_OFFLINE (il LIT le coffre) : refus nomme."""
    monkeypatch.setattr(sx, "_R5_SIGNALE", False)
    with caplog.at_level("WARNING"), pytest.raises(sx.CompteExecIndisponible):
        sx.compte_code_non_fiable(False, creds={sx.USER_OFFLINE: "y"})
    assert "R5_COMPTE_EXEC_ABSENT" in caplog.text


def test_en_ligne_reste_online():
    assert sx.compte_code_non_fiable(True, creds={sx.USER_EXEC: "x"}) == sx.USER_ONLINE


def test_spawn_accepte_le_compte_et_le_registre_le_passe(monkeypatch, tmp_path):
    import types
    from app.forge_mcp_registry import ToolRegistry as ForgeMCPRegistry

    assert "user" in inspect.signature(sx.spawn_as_sandbox).parameters

    recorded_users = []
    monkeypatch.setattr(sx, "dossier_scripts_bac", lambda: tmp_path)
    monkeypatch.setattr(sx, "compte_code_non_fiable", lambda _online=False: "LaForgeSbxExec")

    def _fake_spawn(_cmd, **kwargs):
        recorded_users.append(kwargs.get("user"))
        return {"exit_code": 0, "stdout": "1\n", "stderr": "", "timed_out": False}

    monkeypatch.setattr(sx, "spawn_as_sandbox", _fake_spawn)
    fake_self = types.SimpleNamespace(root=tmp_path)
    out = ForgeMCPRegistry._run_sandboxed_python(fake_self, "print(1)", online=False, timeout=5)
    assert "1" in out
    assert recorded_users == ["LaForgeSbxExec"]


def test_provisionnement_declare_le_compte_hors_ligne_sans_secrets():
    cfg = setup.USERS[setup.USER_EXEC]
    assert cfg["online"] is False and cfg["secrets"] is False and len(setup.USER_EXEC) <= 20
    assert "data/machine_vault.dat" in setup.SECRETS_REFUSES_EXEC
    assert setup.USER_EXEC == sx.USER_EXEC


def test_pare_feu_couvre_tous_les_comptes_hors_ligne(monkeypatch):
    appels = []
    monkeypatch.setattr(setup, "user_sid", lambda n: "SID-" + n)
    monkeypatch.setattr(setup, "ps", lambda script, **k: appels.append(script))
    setup.set_firewall()
    regle = next(a for a in appels if "New-NetFirewallRule" in a)
    assert "SID-LaForgeSbxOffline" in regle and "SID-LaForgeSbxExec" in regle
    assert "SID-LaForgeSbxOnline" not in regle


def _etapes_capturees(monkeypatch):
    journal = []
    for nom in ("ensure_user", "ensure_group", "grant_batch_logon", "refuser_secrets_au_compte_exec",
                "set_firewall", "save_creds", "set_acls"):
        monkeypatch.setattr(setup, nom, lambda *a, _n=nom, **k: journal.append((_n, a)))
    return journal


def test_ajout_cible_garde_les_autres_mots_de_passe(monkeypatch):
    journal = _etapes_capturees(monkeypatch)
    anciens = {u: "ancien-" + u for u in (*setup.USERS, setup.TRUSTED_USER) if u != setup.USER_EXEC}
    assert setup.ajouter_compte_exec(lire_creds=lambda: dict(anciens)) == 0
    noms = [n for n, _ in journal]
    assert noms[-1] == "save_creds" and noms.count("save_creds") == 1
    assert "set_acls" not in noms, "pas de re-ACL recursive"
    assert [a[0] for n, a in journal if n == "ensure_user"] == [setup.USER_EXEC]
    ecrits = journal[-1][1][0]
    assert {u: ecrits[u] for u in anciens} == anciens and ecrits[setup.USER_EXEC]


def test_ajout_cible_sans_identifiants_lisibles_ne_touche_rien(monkeypatch):
    journal = _etapes_capturees(monkeypatch)

    def _illisible():
        raise OSError("dpapi")
    assert setup.ajouter_compte_exec(lire_creds=_illisible) == 1
    assert journal == []


def test_option_refuser_secrets_ne_fait_que_le_deny(monkeypatch):
    """SEC-COF-019 (17/12) : geste owner CIBLE -- poser le DENY de LaForgeSbxExec sur les secrets sans compte, sans mot
    de passe, sans pare-feu ni passe icacls recursive (--compte-exec et --acls-only en faisaient bien plus)."""
    if sys.platform != "win32":
        pytest.skip("chemin Windows")
    journal = []
    for nom in ("ensure_user", "ensure_trusted_user", "ensure_group", "ensure_trusted_group", "grant_batch_logon",
                "save_creds", "refuser_secrets_au_compte_exec", "set_firewall", "set_acls", "set_trusted_acls",
                "verrouiller_creds", "status", "sortie_ollama", "proteger_artefacts_de_confiance",
                "preparer_conteneur_si_actif", "ajouter_compte_exec", "afficher_deny_secrets"):
        monkeypatch.setattr(setup, nom, lambda *a, _n=nom, **k: journal.append(_n) or 0, raising=False)
    monkeypatch.setattr(setup, "is_admin", lambda: True)
    monkeypatch.setattr(sys, "argv", ["forge_sandbox_setup.py", "--refuser-secrets"])
    assert setup.main() == 0
    assert journal == ["refuser_secrets_au_compte_exec", "afficher_deny_secrets"]


def test_option_refuser_secrets_exige_l_admin(monkeypatch):
    if sys.platform != "win32":
        pytest.skip("chemin Windows")
    appels = []
    monkeypatch.setattr(setup, "refuser_secrets_au_compte_exec", lambda: appels.append(1))
    monkeypatch.setattr(setup, "is_admin", lambda: False)
    monkeypatch.setattr(sys, "argv", ["forge_sandbox_setup.py", "--refuser-secrets"])
    assert setup.main() == 1 and appels == []


def test_provisionnement_complet_enregistre_les_identifiants_avant_les_passes_acl(monkeypatch):
    if sys.platform != "win32":
        pytest.skip("chemin Windows")
    journal = []
    for nom in ("ensure_user", "ensure_trusted_user", "ensure_group", "ensure_trusted_group", "grant_batch_logon",
                "save_creds", "refuser_secrets_au_compte_exec", "set_firewall", "set_acls", "set_trusted_acls",
                "verrouiller_creds", "status", "sortie_ollama", "proteger_artefacts_de_confiance",
                "preparer_conteneur_si_actif"):
        monkeypatch.setattr(setup, nom, lambda *a, _n=nom, **k: journal.append(_n))
    monkeypatch.setattr(setup, "is_admin", lambda: True)
    monkeypatch.setattr(sys, "argv", ["forge_sandbox_setup.py"])
    assert setup.main() == 0
    assert journal.index("save_creds") < journal.index("set_acls") < journal.index("set_trusted_acls")
    apres = journal[journal.index("set_trusted_acls"):]
    assert "refuser_secrets_au_compte_exec" in apres and "verrouiller_creds" in apres


def test_delai_de_ps_arrete_aussi_le_petit_enfant():
    """Mesure 12/12 : l'expiration tuait PowerShell mais pas icacls -> Python bloque 40 min. Petit-enfant de 120 s
    qui tient les tubes : `ps` doit rendre la main peu apres son delai de 3 s."""
    if sys.platform != "win32":
        pytest.skip("chemin Windows")
    import time
    debut = time.monotonic()
    assert setup.ps('cmd /c "ping -n 120 127.0.0.1 >nul"', check=False, timeout=3) == ""
    assert time.monotonic() - debut < 45, "le petit-enfant a garde ps() bloque au-dela du delai"


def test_deny_pose_sur_chaque_secret_present(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "machine_vault.dat").write_bytes(b"x")
    (tmp_path / "Nokido.env").write_text("x", encoding="utf-8")
    appels = []
    monkeypatch.setattr(setup, "ROOT", tmp_path)
    monkeypatch.setattr(setup, "icacls", lambda cible, *a, **k: appels.append(a))
    setup.refuser_secrets_au_compte_exec()
    assert len(appels) == 2
    assert all("/deny" in a and "LaForgeSbxExec:(R)" in a for a in appels)


def test_verrouillage_creds_efface_d_abord_l_explicite(monkeypatch):
    """12/12 : `/inheritance:r` seul laissait les ACE EXPLICITES du groupe du bac (posees par icacls /T sur sandbox/)
    sur le fichier des mots de passe des 4 comptes."""
    appels = []
    monkeypatch.setattr(setup, "icacls", lambda cible, *a, **k: appels.append(a))
    setup.verrouiller_creds()
    assert appels[0][0] == "/reset", "l'explicite doit etre efface AVANT de restreindre"
    tout = " ".join(" ".join(a) for a in appels)
    assert "/inheritance:r" in tout and "SYSTEM:(F)" in tout and "S-1-5-32-544:(F)" in tout
    assert setup.GROUP not in tout and "LaForgeSbx" not in tout


def _faux_miniforge(tmp_path):
    for e in ("laforge_py314", "nokido_services", "ryzen-ai-final"):
        (tmp_path / "envs" / e).mkdir(parents=True)
    (tmp_path / "Lib").mkdir()
    return tmp_path


def test_le_bac_ne_recoit_explicitement_que_ses_envs(tmp_path):
    mf = _faux_miniforge(tmp_path)
    subs = [Path(p).name for p in setup._sous_arbres(str(mf), setup.ENVS_DU_BAC)]
    assert "laforge_py314" in subs and "nokido_services" not in subs and "ryzen-ai-final" not in subs
    assert {"laforge_py314", "nokido_services", "ryzen-ai-final"} <= {Path(p).name for p in setup._sous_arbres(str(mf))}


def test_aucun_deny_sur_un_env_conda():
    """Incident 12/12 (74a70e5eb) : conda partage ses fichiers par HARDLINKS ; un DENY sur un env frappait les DLL
    de laforge_py314 (meme objet fichier) et le Python du bac ne demarrait plus. Aucun DENY ne vise miniforge."""
    import ast

    tree = ast.parse((RACINE / "tools" / "forge_sandbox_setup.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            assert node.name != "refuser_envs_hors_bac"
        elif isinstance(node, ast.Constant) and node.value == "--envs-bac":
            raise AssertionError("--envs-bac ne doit plus exister")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "icacls":
            has_deny = any(isinstance(a, ast.Constant) and a.value == "/deny" for a in node.args)
            if has_deny and node.args:
                target = node.args[0]
                for sub in ast.walk(target):
                    if isinstance(sub, ast.Name):
                        assert "MINIFORGE" not in sub.id and "env" not in sub.id.lower()
                    elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                        assert "MINIFORGE" not in sub.value and "env" not in sub.value.lower()


def test_l_interpreteur_du_code_non_fiable_reste_dans_le_bac():
    """Mesure 12/12 : `run python` tourne sur envs\\laforge_py314 -- le refuser casserait tout `run python`."""
    assert "laforge_py314" in setup.ENVS_DU_BAC


def test_icacls_lance_sans_powershell(monkeypatch):
    vus = []
    monkeypatch.setattr(setup.subprocess, "run", lambda cmd, **k: vus.append(cmd) or type("R", (), {"stdout": ""})())
    setup.icacls("C:/x", "/grant", "G:(R)", "/C", timeout=5)
    assert vus[0][0] == "icacls" and "powershell" not in " ".join(vus[0]).lower()


def test_aucun_icacls_ne_passe_plus_par_powershell():
    import ast

    tree = ast.parse((RACINE / "tools" / "forge_sandbox_setup.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "ps":
            for arg in node.args:
                for sub in ast.walk(arg):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                        assert "icacls" not in sub.value.lower()
