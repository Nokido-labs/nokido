"""NR EXG-C16 G2-G4 : le code non fiable part dans l'AppContainer quand l'interrupteur est pose, jamais hors conteneur
sur echec du lanceur, et le provisionnement du conteneur n'emet que des autorisations (jamais DENY)."""
import base64
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))
sys.path.insert(0, str(RACINE / "tools"))
import forge_lanceur_conteneur as L  # noqa: E402
import forge_sandbox_exec as SX  # noqa: E402
import forge_sandbox_setup as SETUP  # noqa: E402


class _Spawn(Exception):
    pass


def _capture(monkeypatch):
    vu = {}

    def stop(command):
        vu["command"] = command
        raise _Spawn
    monkeypatch.setattr(SX, "check_bios_access", stop)
    return vu


def test_interrupteur_pose_enveloppe_la_commande_exec(monkeypatch, tmp_path):
    inter = tmp_path / "bac_conteneur.on"
    inter.write_text("")
    monkeypatch.setattr(SX, "INTERRUPTEUR_CONTENEUR", inter)
    vu = _capture(monkeypatch)
    with pytest.raises(_Spawn):
        SX.spawn_as_sandbox('ping example.com', user=SX.USER_EXEC, timeout=30)
    cmd = vu["command"]
    assert "forge_lanceur_conteneur.py" in cmd
    charge = cmd.split()[-2]
    assert base64.b64decode(charge).decode() == "ping example.com"
    assert cmd.split()[-1] == "28"


def test_interrupteur_absent_commande_inchangee(monkeypatch, tmp_path):
    monkeypatch.setattr(SX, "INTERRUPTEUR_CONTENEUR", tmp_path / "absent.on")
    vu = _capture(monkeypatch)
    with pytest.raises(_Spawn):
        SX.spawn_as_sandbox("ping example.com", user=SX.USER_EXEC)
    assert vu["command"] == "ping example.com"


@pytest.mark.parametrize("compte", [SX.USER_OFFLINE, SX.USER_ONLINE, SX.USER_TRUSTED])
def test_autres_comptes_jamais_enveloppes(monkeypatch, tmp_path, compte):
    inter = tmp_path / "bac_conteneur.on"
    inter.write_text("")
    monkeypatch.setattr(SX, "INTERRUPTEUR_CONTENEUR", inter)
    vu = _capture(monkeypatch)
    with pytest.raises(_Spawn):
        SX.spawn_as_sandbox("echo x", user=compte)
    assert vu["command"] == "echo x"


def test_scripts_du_bac_dans_le_dossier_du_conteneur_quand_actif(monkeypatch, tmp_path):
    inter = tmp_path / "bac_conteneur.on"
    monkeypatch.setattr(SX, "INTERRUPTEUR_CONTENEUR", inter)
    monkeypatch.setattr(SX, "DOSSIER_CONTENEUR", tmp_path / "conteneur")
    monkeypatch.setattr(SX, "WORKSPACE", tmp_path / "workspace")
    assert SX.dossier_scripts_bac() == tmp_path / "workspace"
    inter.write_text("")
    assert SX.dossier_scripts_bac() == tmp_path / "conteneur"
    assert (tmp_path / "conteneur").is_dir()


def test_aucun_ecrivain_de_script_ne_vise_workspace_en_dur():
    # run python, oracle, dispatcher de trajectoire : un script dans WORKSPACE est illisible au conteneur.
    for rel in ("app/forge_mcp_registry.py", "app/forge_dispatchers.py"):
        texte = (RACINE / rel).read_text(encoding="utf-8")
        assert "WORKSPACE / f\"_run_" not in texte and "WORKSPACE / f\"_oracle_" not in texte
        assert "WORKSPACE / f\"_traj_" not in texte


def test_interrupteur_hors_ecriture_du_bac():
    # config/ : le bac n'y a que RX (set_acls : ROOT RX) ; sandbox/ lui est ouvert en ecriture.
    assert SX.INTERRUPTEUR_CONTENEUR.parent.name == "config"
    assert "sandbox" not in SX.INTERRUPTEUR_CONTENEUR.parts


def test_lanceur_refuse_arguments_mal_formes():
    assert L.main(["x"]) == L.RC_REFUS
    assert L.main(["x", "C:\\", "pas du base64 !"]) == L.RC_REFUS
    assert L.main(["x", "C:\\", base64.b64encode(b"   ").decode()]) == L.RC_REFUS


def test_lanceur_refuse_si_profil_impossible_sans_executer(monkeypatch):
    def echec():
        raise OSError("CreateAppContainerProfile hr=0x80070002")
    monkeypatch.setattr(L, "sid_conteneur", echec)
    assert L.executer("C:\\", "cmd /c echo FUITE", 5) == L.RC_REFUS


def test_lanceur_decode():
    assert L.decoder(["x", "D", base64.b64encode("é c".encode()).decode(), "9"]) == ("D", "é c", 9)


def test_preparer_conteneur_n_emet_que_des_autorisations(monkeypatch, tmp_path):
    appels = []
    monkeypatch.setattr(SETUP, "sid_conteneur_bac", lambda: "S-1-15-2-1-2")
    monkeypatch.setattr(SETUP, "SANDBOX_DIR", tmp_path)
    monkeypatch.setattr(SETUP, "MINIFORGE_ROOT", str(tmp_path))
    (tmp_path / "envs" / "laforge_py314").mkdir(parents=True)
    monkeypatch.setattr(SETUP, "propager", lambda cible, principal, droits, **k: appels.append((Path(cible).name,
                                                                                                principal, droits)))
    monkeypatch.setattr(SETUP, "icacls", lambda *a, **k: appels.append(a))
    monkeypatch.setattr(SETUP, "ROOT", tmp_path)
    assert SETUP.preparer_conteneur() == 0
    assert ("conteneur", "*S-1-15-2-1-2", "M") in appels
    assert ("laforge_py314", "*S-1-15-2-1-2", "RX") in appels
    assert all("deny" not in str(a).lower() for a in appels)


def test_conteneur_lit_le_code_du_depot_pas_ses_donnees(monkeypatch, tmp_path):
    vus, racine = [], []
    monkeypatch.setattr(SETUP, "sid_conteneur_bac", lambda: "S-1-15-2-1-2")
    monkeypatch.setattr(SETUP, "SANDBOX_DIR", tmp_path / "sandbox")
    (tmp_path / "sandbox").mkdir()
    monkeypatch.setattr(SETUP, "MINIFORGE_ROOT", str(tmp_path / "absent"))
    monkeypatch.setattr(SETUP, "ROOT", tmp_path)
    for d in ("app", "tools", "config", "data"):
        (tmp_path / d).mkdir()
    monkeypatch.setattr(SETUP, "propager", lambda cible, principal, droits, **k: vus.append(Path(cible).name))
    monkeypatch.setattr(SETUP, "icacls", lambda cible, *a, **k: racine.append((Path(cible), a)))
    SETUP.preparer_conteneur()
    assert {"app", "tools"} <= set(vus) and not {"config", "data"} & set(vus)
    # Racine du depot JAMAIS touchee (13/12 : un /grant sans /T sur la racine repropage l'heritage sur tout l'arbre,
    # icacls tue a 120 s) ; inutile : l'import passe par app/ et tools/ (mesure : forge_m2m_protocol importe).
    assert racine == [] and tmp_path.name not in vus


def test_env_du_conteneur_toujours_propage_en_explicite(monkeypatch, tmp_path):
    # liens durs pkgs/ <-> env : l'ACE heritee disparait (job_37bf30c8e190) ; la racine seule ne prouve rien.
    forces = {}
    monkeypatch.setattr(SETUP, "sid_conteneur_bac", lambda: "S-1-15-2-1-2")
    monkeypatch.setattr(SETUP, "SANDBOX_DIR", tmp_path)
    monkeypatch.setattr(SETUP, "MINIFORGE_ROOT", str(tmp_path))
    (tmp_path / "envs" / "laforge_py314").mkdir(parents=True)
    monkeypatch.setattr(SETUP, "propager", lambda cible, principal, droits, **k: forces.__setitem__(Path(cible).name,
                                                                                                    k.get("forcer")))
    monkeypatch.setattr(SETUP, "icacls", lambda *a, **k: None)
    monkeypatch.setattr(SETUP, "ROOT", tmp_path)
    SETUP.preparer_conteneur()
    assert forces["laforge_py314"] is True


def test_propager_force_ignore_la_racine(monkeypatch):
    appels = []
    monkeypatch.setattr(SETUP, "ace_heritable_presente", lambda *a: True)
    monkeypatch.setattr(SETUP, "icacls", lambda *a, **k: appels.append(a))
    monkeypatch.setattr(sys, "argv", ["forge_sandbox_setup.py"])
    assert SETUP.propager("C:\\x", "G", "RX", forcer=True) is True and appels


def test_ace_avec_etoile_reconnue(monkeypatch):
    import subprocess
    from types import SimpleNamespace
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(
        stdout="C:\\x S-1-15-2-1-2:(OI)(CI)(RX)\n", returncode=0))
    assert SETUP.ace_heritable_presente("C:\\x", "*S-1-15-2-1-2", "RX")


def test_preparer_conteneur_ouvre_wasi_lib_et_binaire_pas_travail(monkeypatch, tmp_path):
    vus, fichiers = [], []
    monkeypatch.setattr(SETUP, "sid_conteneur_bac", lambda: "S-1-15-2-1-2")
    monkeypatch.setattr(SETUP, "SANDBOX_DIR", tmp_path / "sandbox")
    monkeypatch.setattr(SETUP, "MINIFORGE_ROOT", str(tmp_path / "absent"))
    monkeypatch.setattr(SETUP, "ROOT", tmp_path)
    cp = tmp_path / "sandbox" / "wasm" / "cpython-3.14.7"
    for d in ("lib", "travail"):
        (cp / d).mkdir(parents=True)
    (cp / "python.wasm").write_bytes(b"\0asm")
    monkeypatch.setattr(SETUP, "propager", lambda cible, principal, droits, **k: vus.append((Path(cible).name, droits)))
    monkeypatch.setattr(SETUP, "icacls", lambda cible, *a, **k: fichiers.append((Path(cible).name, a)))
    SETUP.preparer_conteneur()
    assert ("lib", "RX") in vus and not any(n == "travail" for n, _ in vus)
    (nom, args), = fichiers
    assert nom == "python.wasm" and "*S-1-15-2-1-2:(RX)" in args and "/T" not in args
    assert all("deny" not in str(x).lower() for x in vus + fichiers)


def test_argv_wasm_script_monte_lib_et_outil_seuls(tmp_path):
    argv = SX.argv_wasm(tmp_path, script="oracle.py", delai_s=7)
    montages = [argv[i + 1] for i, a in enumerate(argv) if a == "--dir"]
    assert len(montages) == 2 and montages[0].endswith("::/lib") and montages[1] == f"{tmp_path}::/outil"
    assert "cache=n" in argv and "timeout=7s" in argv and argv[-1] == "/outil/oracle.py" and "-c" not in argv
    assert SX.argv_wasm(tmp_path, code="print(1)")[-2:] == ["-c", "print(1)"]


@pytest.mark.parametrize("code, compte, actif, pret, attendu", [
    ("print(1)", "EXEC", True, True, True),
    ("import forge_m2m_protocol", "EXEC", True, True, False),  # WASI ne voit pas le depot -> natif
    ("print(1)", "OFFLINE", True, True, False),                # hors compte Exec : jamais enveloppe
    ("print(1)", "EXEC", False, True, False),                  # conteneur inactif
    ("print(1)", "EXEC", True, False, False),                  # WASM absent -> natif (confine)
    ("LONG", "EXEC", True, True, False),                       # trop long (genere : un id de test de 70 ko noie tout)
], ids=["pur", "forge", "offline", "inactif", "sans_wasm", "trop_long"])
def test_oracle_en_wasm_conditions(monkeypatch, code, compte, actif, pret, attendu):
    code = "x" * (SX.TAILLE_MAX_EXTRAIT_WASM + 1) if code == "LONG" else code
    monkeypatch.setattr(SX, "conteneur_actif", lambda: actif)
    monkeypatch.setattr(SX, "wasm_pret", lambda: pret)
    user = SX.USER_EXEC if compte == "EXEC" else "LaForgeSbxOffline"
    assert SX.oracle_en_wasm(code, user) is attendu


def test_oracle_route_wasi_avant_le_natif_et_purge_son_dossier(monkeypatch, tmp_path):
    import asyncio
    import types
    import app.forge_sandbox_exec as sbx
    import app.forge_swarm_bus as bus
    from app.forge_mcp_registry import ToolRegistry as ForgeMCPRegistry

    import importlib
    calls = []

    def _fake_spawn(cmd, **_kw):
        calls.append(cmd)
        return {"exit_code": 0, "stdout": "2\n", "stderr": "", "timed_out": False}

    # Le registre importe le bac sous `nokido_agent.app.*` : on double les DEUX instances du module (sinon le vrai
    # spawn natif tourne et dechiffre sandbox/.sandbox_creds -- mesure job_0c84293b9d09).
    for nom in ("app.forge_sandbox_exec", "nokido_agent.app.forge_sandbox_exec"):
        try:
            mod = importlib.import_module(nom)
        except ImportError:
            continue
        monkeypatch.setattr(mod, "dossier_scripts_bac", lambda: tmp_path)
        monkeypatch.setattr(mod, "compte_code_non_fiable", lambda _online=False: "LaForgeSbxExec")
        monkeypatch.setattr(mod, "oracle_en_wasm", lambda _code, _compte: True)
        monkeypatch.setattr(mod, "argv_wasm",
                            lambda d, delai_s=7, script="oracle.py": ["wasmtime", str(d / script)])
        monkeypatch.setattr(mod, "spawn_as_sandbox", _fake_spawn)
        monkeypatch.setattr(mod, "_load_creds", lambda: {})   # jamais le coffre DPAPI reel
    monkeypatch.setattr(bus, "publish", lambda **_kw: None)

    fake_self = types.SimpleNamespace(root=tmp_path)
    res = asyncio.run(
        ForgeMCPRegistry._handle_oracle_python_repl(
            fake_self, "oracle_python_repl", {"code": "print(1+1)"}, "agent", 1
        )
    )
    assert "[moteur : CPython WASI dans le conteneur]" in res
    assert "2" in res
    assert len(calls) == 1 and "wasmtime" in calls[0]
    assert list(tmp_path.glob("_oracle_wasm_*")) == []


def test_droits_station_bureau_minimaux():
    # station : jamais ACCESSCLIPBOARD 0x4, CREATEDESKTOP 0x8, WRITEATTRIBUTES 0x10, EXITWINDOWS 0x40, READSCREEN 0x200,
    # ni WRITE_DAC/WRITE_OWNER/DELETE
    assert L.DROITS_STATION & (0x4 | 0x8 | 0x10 | 0x40 | 0x200 | 0x40000 | 0x80000 | 0x10000) == 0
    # bureau : jamais HOOKCONTROL 0x8, JOURNALRECORD 0x10, JOURNALPLAYBACK 0x20, ENUMERATE 0x40, SWITCHDESKTOP 0x100
    assert L.DROITS_BUREAU & (0x8 | 0x10 | 0x20 | 0x40 | 0x100 | 0x40000 | 0x80000 | 0x10000) == 0


def test_station_ouverte_avant_le_lancement_et_echec_non_bloquant(monkeypatch, capsys, tmp_path):
    import ctypes
    import tools.forge_lanceur_conteneur as lc

    events = []

    class _FakeK32:
        def __getattr__(self, name):
            if name == "CreateProcessW":
                def _cp(*_a, **_kw):
                    events.append("CreateProcessW")
                    return 0
                return _cp
            if name == "InitializeProcThreadAttributeList":
                return lambda *a, **kw: True
            if name == "UpdateProcThreadAttribute":
                return lambda *a, **kw: True
            if name == "CreateJobObjectW":
                return lambda *a, **kw: 1
            return lambda *a, **kw: 0

    monkeypatch.setattr(ctypes, "WinDLL", lambda *_a, **_kw: _FakeK32())
    monkeypatch.setattr(lc, "sid_conteneur", lambda: ctypes.c_void_p(1))

    def _fake_ouvrir(_psid):
        events.append("ouvrir_station")
        return ["user32_fail"]

    monkeypatch.setattr(lc, "ouvrir_station_au_conteneur", _fake_ouvrir)
    lc.executer(str(tmp_path), "python.exe", 5)

    assert events == ["ouvrir_station", "CreateProcessW"]
    assert "CONTENEUR_STATION_NON_OUVERTE" in capsys.readouterr().err


def test_reprovisioning_rejoue_le_conteneur_si_interrupteur_pose(tmp_path, monkeypatch):
    appels = []
    monkeypatch.setattr(SETUP, "preparer_conteneur", lambda: appels.append("prep") or 0)
    monkeypatch.setattr(SETUP, "INTERRUPTEUR_CONTENEUR", tmp_path / "bac_conteneur.on")
    assert SETUP.preparer_conteneur_si_actif() is False and appels == [], "interrupteur absent : rien"
    (tmp_path / "bac_conteneur.on").write_text("")
    assert SETUP.preparer_conteneur_si_actif() is True and appels == ["prep"]


def test_interrupteur_du_setup_est_celui_du_hub():
    assert SETUP.INTERRUPTEUR_CONTENEUR == SX.INTERRUPTEUR_CONTENEUR


def test_provisioning_et_acls_only_rejouent_le_conteneur_apres_les_passes_t():
    src = (RACINE / "tools" / "forge_sandbox_setup.py").read_text(encoding="utf-8")
    corps = src[src.index("def main() -> int:"):]
    for debut in ("if args.acls_only:", 'print("=== provisioning Nokido sandbox ===")'):
        bloc = corps[corps.index(debut):]
        bloc = bloc[:bloc.index("return 0")]
        assert bloc.index("preparer_conteneur_si_actif()") > bloc.index("proteger_artefacts_de_confiance()"), debut
