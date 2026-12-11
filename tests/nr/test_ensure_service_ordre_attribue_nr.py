"""NR -- attribution des ordres au superviseur via nokido_ensure_service + traceparent W3C.

Mesure 21/11 : `laforge-master.log` montrait `POST /supervisor/service/start/NokidoOllama`
avec `parent=` genere par le superviseur faute d'en-tete `traceparent`, et
`supervisor_ordres.jsonl` journalisait `agent_declare: "?"` meme pour un appel passe
par `nokido_ensure_service`.

Contrats gardes (purs : urlopen, subprocess.run, HubClient et spawn_as_trusted bouchonnes) :
  - `_call` avec `NOKIDO_CTL_AGENT` -> en-tetes `LaForge-Agent-Name` et `traceparent` valides ;
  - `_call` sans `NOKIDO_TRACEPARENT` -> `traceparent` W3C genere, valide, imprime (`trace=...`) ;
  - `_call` avec `NOKIDO_TRACEPARENT` valide -> propage tel quel ;
  - `forge_ensure_service._supervisor` avec agent `SUPERVISOR_CTL` et origine `LLAMA_KEEPER`
    -> env du sous-processus contient `NOKIDO_CTL_AGENT=LLAMA_KEEPER>SUPERVISOR_CTL` ;
  - `forge_ensure_service.main` avec `--agent` / `--origine` -> transmis a ctl ;
  - `_via_hub` avec `NOKIDO_CTL_AGENT` -> transmet `origine` a `nokido_ensure_service` ;
  - `_handle_ensure_service` -> passe `--agent` / `--origine` et `NOKIDO_TRACEPARENT` ;
  - valeur d'agent hostile (`"A\\r\\nX: y"`) -> ignoree a chaque etage.
"""
from __future__ import annotations

import asyncio
import importlib
import re
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools"), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_ensure_service as fes  # noqa: E402
import forge_supervisor_ctl as ctl  # noqa: E402

_RE_TRACEPARENT = re.compile(r"\A00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}\Z")


class _Reponse:
    status = 200

    def read(self):
        return b"{}"

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def _traceparent_valide(tp: str | None) -> bool:
    if not tp or not _RE_TRACEPARENT.match(tp):
        return False
    return set(tp[3:35]) != {"0"} and set(tp[36:52]) != {"0"}


def test_call_avec_agent_pose_entetes_agent_et_traceparent(monkeypatch):
    vues = []
    tp_attendu = "00-" + "a" * 32 + "-" + "b" * 16 + "-01"
    monkeypatch.setenv("NOKIDO_CTL_AGENT", "LLAMA_KEEPER>SUPERVISOR_CTL")
    monkeypatch.setenv("NOKIDO_TRACEPARENT", tp_attendu)
    monkeypatch.setattr(ctl, "_token", lambda: "jeton-nr")
    monkeypatch.setattr(ctl.urllib.request, "urlopen", lambda req, timeout=0: vues.append(req) or _Reponse())

    ctl._call("/supervisor/service/start/NokidoOllama", "POST")

    assert len(vues) == 1
    assert vues[0].get_header("Laforge-agent-name") == "LLAMA_KEEPER>SUPERVISOR_CTL"
    tp_envoye = vues[0].get_header("Traceparent")
    assert tp_envoye == tp_attendu
    assert _traceparent_valide(tp_envoye)


def test_call_sans_traceparent_genere_valide_et_imprime_dans_sortie(monkeypatch, capsys):
    vues = []
    monkeypatch.setenv("NOKIDO_CTL_AGENT", "LLAMA_KEEPER")
    monkeypatch.delenv("NOKIDO_TRACEPARENT", raising=False)
    monkeypatch.setattr(ctl, "_token", lambda: "jeton-nr")
    monkeypatch.setattr(ctl.urllib.request, "urlopen", lambda req, timeout=0: vues.append(req) or _Reponse())
    monkeypatch.setattr(ctl, "_TRACE_AFFICHEE", False)  # 03/12 : une trace par execution, etat module a remettre

    ctl._call("/supervisor/service/stop/NokidoLlamaEmbed", "POST")

    out = capsys.readouterr().out
    tp_envoye = vues[0].get_header("Traceparent")
    assert vues[0].get_header("Laforge-agent-name") == "LLAMA_KEEPER"
    assert _traceparent_valide(tp_envoye)
    assert f"trace={tp_envoye}" in out


def test_sondages_repetes_n_impriment_qu_une_trace(monkeypatch, capsys):
    """NR 03/12 : un restart sonde l'etat ~150 fois ; chaque sondage imprimait trace=, la console owner en debordait."""
    monkeypatch.delenv("NOKIDO_TRACEPARENT", raising=False)
    monkeypatch.setattr(ctl, "_token", lambda: "jeton-nr")
    monkeypatch.setattr(ctl.urllib.request, "urlopen", lambda req, timeout=0: _Reponse())
    monkeypatch.setattr(ctl, "_TRACE_AFFICHEE", False)

    for _ in range(5):
        ctl._call("/supervisor/status", "GET")

    assert capsys.readouterr().out.count("trace=") == 1


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _trace_pas_encore_affichee(monkeypatch):
    """10/12 (rejeu e86238f89, bloc 15 rejoue dans l'ordre : rouge reproduit) : `_TRACE_AFFICHEE` est un global de
    module (une ligne trace= par EXECUTION, 03/12) ; un test precedent du meme process qui appelle `_call` le passait a
    True, et la trace attendue ici n'etait plus imprimee. Chaque test repart d'une execution neuve."""
    monkeypatch.setattr(ctl, "_TRACE_AFFICHEE", False)


def test_call_traceparent_invalide_ignore_et_remplace(monkeypatch, capsys):
    vues = []
    monkeypatch.setenv("NOKIDO_CTL_AGENT", "LLAMA_KEEPER")
    monkeypatch.setenv("NOKIDO_TRACEPARENT", "00-" + "0" * 32 + "-" + "1" * 16 + "-01")
    monkeypatch.setattr(ctl, "_token", lambda: "jeton-nr")
    monkeypatch.setattr(ctl.urllib.request, "urlopen", lambda req, timeout=0: vues.append(req) or _Reponse())

    ctl._call("/supervisor/status", "GET")

    out = capsys.readouterr().out
    tp_envoye = vues[0].get_header("Traceparent")
    assert _traceparent_valide(tp_envoye)
    assert f"trace={tp_envoye}" in out


def test_supervisor_transmet_origine_et_agent_en_env(monkeypatch):
    vus: dict = {}

    def _faux_run(cmd, **kw):
        vus["cmd"] = cmd
        vus["env"] = dict(kw.get("env") or {})
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(fes.subprocess, "run", _faux_run)
    fes._supervisor("ensure", "NokidoOllama", agent="SUPERVISOR_CTL", origine="LLAMA_KEEPER")

    assert vus["env"].get("NOKIDO_CTL_DIRECT") == "1"
    assert vus["env"].get("NOKIDO_CTL_AGENT") == "LLAMA_KEEPER>SUPERVISOR_CTL"


def test_statut_mesure_transmet_origine_et_agent_en_env(monkeypatch):
    vus: dict = {}

    def _faux_run(cmd, **kw):
        vus["env"] = dict(kw.get("env") or {})
        return SimpleNamespace(
            returncode=0,
            stdout='{"NokidoOllama": {"status": "running", "pid": 42, "restarts": 0}}',
            stderr="",
        )

    monkeypatch.setattr(fes.subprocess, "run", _faux_run)
    st = fes._statut_mesure("NokidoOllama", agent="SUPERVISOR_CTL", origine="LLAMA_KEEPER")

    assert st == {"pid": 42, "restarts": 0, "status": "running"}
    assert vus["env"].get("NOKIDO_CTL_DIRECT") == "1"
    assert vus["env"].get("NOKIDO_CTL_AGENT") == "LLAMA_KEEPER>SUPERVISOR_CTL"


def test_main_lit_agent_et_origine_et_propage_a_ctl(monkeypatch):
    vus: dict = {}

    def _faux_run(cmd, **kw):
        vus["env"] = dict(kw.get("env") or {})
        return SimpleNamespace(returncode=0, stdout='{"NokidoTest": {"status": "running", "pid": 1, "restarts": 0}}',
                               stderr="")

    monkeypatch.setattr(fes.subprocess, "run", _faux_run)
    monkeypatch.setattr(fes, "ensure", lambda svc, st: fes._supervisor("ensure", svc))
    monkeypatch.setattr(sys, "argv", [
        "forge_ensure_service.py", "--service", "NokidoTest", "--state", "running",
        "--agent", "SUPERVISOR_CTL", "--origine", "LLAMA_KEEPER",
    ])
    assert fes.main() == 0
    assert vus["env"].get("NOKIDO_CTL_AGENT") == "LLAMA_KEEPER>SUPERVISOR_CTL"


def test_via_hub_ajoute_origine_depuis_env(monkeypatch):
    appels = []

    class _FauxHub:
        def __init__(self, *a, **kw):
            pass

        def tool(self, name, args):
            appels.append((name, dict(args)))
            return '{"success": true}'

    hc = importlib.import_module("nokido_agent.app.forge_hub_client")
    monkeypatch.setattr(hc, "HubClient", _FauxHub)
    monkeypatch.setenv("NOKIDO_CTL_AGENT", "LLAMA_KEEPER")

    st, _ = ctl._via_hub("start", "NokidoOllama")
    assert st == 200
    assert appels == [("nokido_ensure_service", {
        "service": "NokidoOllama", "desired_state": "running", "origine": "LLAMA_KEEPER",
    })]


def test_valeur_agent_hostile_ignoree_partout(monkeypatch):
    hostile = "A\r\nX: y"

    # 1. ctl._call ignore l'agent hostile
    vues = []
    monkeypatch.setenv("NOKIDO_CTL_AGENT", hostile)
    monkeypatch.setattr(ctl, "_token", lambda: "jeton-nr")
    monkeypatch.setattr(ctl.urllib.request, "urlopen", lambda req, timeout=0: vues.append(req) or _Reponse())
    ctl._call("/supervisor/status", "GET")
    assert vues[0].get_header("Laforge-agent-name") is None

    # 2. ctl._via_hub ignore l'origine hostile
    appels = []

    class _FauxHub:
        def __init__(self, *a, **kw):
            pass

        def tool(self, name, args):
            appels.append((name, dict(args)))
            return '{"success": true}'

    hc = importlib.import_module("nokido_agent.app.forge_hub_client")
    monkeypatch.setattr(hc, "HubClient", _FauxHub)
    ctl._via_hub("start", "NokidoOllama")
    assert "origine" not in appels[0][1]

    # 3. forge_ensure_service._supervisor ignore l'agent hostile
    vus: dict = {}

    def _faux_run(cmd, **kw):
        vus["env"] = dict(kw.get("env") or {})
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(fes.subprocess, "run", _faux_run)
    fes._supervisor("ensure", "NokidoOllama", agent=hostile, origine=hostile)
    assert "NOKIDO_CTL_AGENT" not in vus["env"]


def test_handler_ensure_service_passe_agent_origine_traceparent_et_filtre_hostile(monkeypatch, tmp_path):
    reg_mod = importlib.import_module("nokido_agent.app.forge_mcp_registry")
    se_mod = importlib.import_module("nokido_agent.app.forge_sandbox_exec")
    tc_mod = importlib.import_module("nokido_agent.app.forge_trace_context")

    appels = []

    def _faux_spawn(cmd, timeout=120, classe="NORMAL", env_extra=None):
        appels.append({"cmd": cmd, "env_extra": dict(env_extra or {})})
        return {"ok": True, "stdout": '{"success": true}', "stderr": "", "exit_code": 0}

    monkeypatch.setattr(se_mod, "spawn_as_trusted", _faux_spawn)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("LAFORGE_DB", str(tmp_path / "embeddings.db"))
    monkeypatch.setenv("LAFORGE_DB_PATH", str(tmp_path / "embeddings.db"))
    reg = reg_mod.ToolRegistry(root_dir=tmp_path)

    tid = "c" * 32
    with tc_mod.bind_trace_id(tid):
        res = asyncio.run(reg._handle_ensure_service(
            {"service": "ollama", "desired_state": "running", "origine": "LLAMA_KEEPER"},
            agent="SUPERVISOR_CTL", ring=1,
        ))
    assert res == {"success": True}
    assert "--agent SUPERVISOR_CTL" in appels[0]["cmd"]
    assert "--origine LLAMA_KEEPER" in appels[0]["cmd"]
    assert appels[0]["env_extra"].get("NOKIDO_TRACEPARENT", "").startswith(f"00-{tid}-")
    assert _traceparent_valide(appels[0]["env_extra"].get("NOKIDO_TRACEPARENT"))

    asyncio.run(reg._handle_ensure_service(
        {"service": "ollama", "desired_state": "running", "origine": "A\r\nX: y"},
        agent="B\r\nY: z", ring=1,
    ))
    cmd_hostile = appels[1]["cmd"]
    assert "\r" not in cmd_hostile and "\n" not in cmd_hostile
    assert "--agent" not in cmd_hostile and "--origine" not in cmd_hostile


def test_depassement_40_caracteres_rejete_partout(monkeypatch, tmp_path):
    trop_long = "A" * 41
    borne_ok = "B" * 40

    # 1. ctl._call rejette > 40 et accepte == 40
    vues = []
    monkeypatch.setattr(ctl, "_token", lambda: "jeton-nr")
    monkeypatch.setattr(ctl.urllib.request, "urlopen", lambda req, timeout=0: vues.append(req) or _Reponse())
    for val_rejetee in (trop_long, f"{trop_long}>SUPERVISOR_CTL", f"LLAMA_KEEPER>{trop_long}"):
        monkeypatch.setenv("NOKIDO_CTL_AGENT", val_rejetee)
        ctl._call("/supervisor/status", "GET")
        assert vues[-1].get_header("Laforge-agent-name") is None
    monkeypatch.setenv("NOKIDO_CTL_AGENT", f"{borne_ok}>{borne_ok}")
    ctl._call("/supervisor/status", "GET")
    assert vues[-1].get_header("Laforge-agent-name") == f"{borne_ok}>{borne_ok}"

    # 2. ctl._via_hub rejette > 40
    appels = []

    class _FauxHub:
        def __init__(self, *a, **kw):
            pass

        def tool(self, name, args):
            appels.append((name, dict(args)))
            return '{"success": true}'

    hc = importlib.import_module("nokido_agent.app.forge_hub_client")
    monkeypatch.setattr(hc, "HubClient", _FauxHub)
    monkeypatch.setenv("NOKIDO_CTL_AGENT", trop_long)
    ctl._via_hub("start", "NokidoOllama")
    assert "origine" not in appels[0][1]

    # 3. fes._supervisor et fes._ctl_env rejettent > 40
    vus: dict = {}

    def _faux_run(cmd, **kw):
        vus["env"] = dict(kw.get("env") or {})
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(fes.subprocess, "run", _faux_run)
    fes._supervisor("ensure", "NokidoOllama", agent=trop_long, origine=trop_long)
    assert "NOKIDO_CTL_AGENT" not in vus["env"]
    monkeypatch.setenv("NOKIDO_CTL_AGENT", trop_long)
    assert "NOKIDO_CTL_AGENT" not in fes._ctl_env()

    # 4. _handle_ensure_service rejette > 40
    reg_mod = importlib.import_module("nokido_agent.app.forge_mcp_registry")
    se_mod = importlib.import_module("nokido_agent.app.forge_sandbox_exec")
    cmds = []
    monkeypatch.setattr(
        se_mod, "spawn_as_trusted",
        lambda cmd, timeout=120, classe="NORMAL", env_extra=None: cmds.append(cmd) or {
            "ok": True, "stdout": '{"success": true}', "stderr": "", "exit_code": 0,
        },
    )
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("LAFORGE_DB", str(tmp_path / "embeddings.db"))
    monkeypatch.setenv("LAFORGE_DB_PATH", str(tmp_path / "embeddings.db"))
    reg = reg_mod.ToolRegistry(root_dir=tmp_path)
    asyncio.run(reg._handle_ensure_service(
        {"service": "ollama", "desired_state": "running", "origine": trop_long},
        agent=trop_long, ring=1,
    ))
    assert "--agent" not in cmds[0] and "--origine" not in cmds[0]


def test_call_valide_format_traceparent_w3c_avant_impression(monkeypatch, capsys):
    import pytest

    monkeypatch.setattr(ctl, "_token", lambda: "jeton-nr")
    monkeypatch.setattr(ctl.urllib.request, "urlopen", lambda req, timeout=0: _Reponse())

    for tp_invalide in (
        "invalide",
        "01-" + "a" * 32 + "-" + "b" * 16 + "-01",
        "00-" + "A" * 32 + "-" + "b" * 16 + "-01",
        "00-" + "a" * 31 + "-" + "b" * 16 + "-01",
        "00-" + "a" * 32 + "-" + "b" * 16 + "-01\n",
    ):
        assert not ctl._traceparent_valide(tp_invalide)
        monkeypatch.setattr(ctl, "_resoudre_traceparent", lambda tp=tp_invalide: (tp, True))
        with pytest.raises(ValueError):
            ctl._call("/supervisor/status", "GET")
        assert capsys.readouterr().out == ""


def test_propagation_variables_nokido_dans_ctl_env_et_handler(monkeypatch, tmp_path):
    monkeypatch.setenv("NOKIDO_REQUEST_ID", "req-abc-123")
    monkeypatch.setenv("NOKIDO_CUSTOM_CTX", "val-ctx")
    monkeypatch.setenv("NOKIDO_CTL_AGENT", "NE_PAS_FUITER")

    env_ctl = fes._ctl_env(agent="SUPERVISOR_CTL", origine="LLAMA_KEEPER")
    assert env_ctl.get("NOKIDO_REQUEST_ID") == "req-abc-123"
    assert env_ctl.get("NOKIDO_CUSTOM_CTX") == "val-ctx"
    assert env_ctl.get("NOKIDO_CTL_AGENT") == "LLAMA_KEEPER>SUPERVISOR_CTL"

    reg_mod = importlib.import_module("nokido_agent.app.forge_mcp_registry")
    se_mod = importlib.import_module("nokido_agent.app.forge_sandbox_exec")
    envs = []
    monkeypatch.setattr(
        se_mod, "spawn_as_trusted",
        lambda cmd, timeout=120, classe="NORMAL", env_extra=None: envs.append(dict(env_extra or {})) or {
            "ok": True, "stdout": '{"success": true}', "stderr": "", "exit_code": 0,
        },
    )
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("LAFORGE_DB", str(tmp_path / "embeddings.db"))
    monkeypatch.setenv("LAFORGE_DB_PATH", str(tmp_path / "embeddings.db"))
    reg = reg_mod.ToolRegistry(root_dir=tmp_path)

    asyncio.run(reg._handle_ensure_service(
        {"service": "ollama", "desired_state": "running"},
        agent="SUPERVISOR_CTL", ring=1,
    ))
    assert envs[0].get("NOKIDO_REQUEST_ID") == "req-abc-123"
    assert envs[0].get("NOKIDO_CUSTOM_CTX") == "val-ctx"
    assert "NOKIDO_CTL_AGENT" not in envs[0]


def test_securite_arguments_cli_tiret_initial_rejete(monkeypatch, tmp_path):
    assert fes._filtrer_agent("--help") == ""
    assert fes._filtrer_agent("-v") == ""
    assert ctl._filtrer_agent_part("--service") == ""
    assert ctl._valider_ctl_agent("LLAMA_KEEPER>-x") == ""

    reg_mod = importlib.import_module("nokido_agent.app.forge_mcp_registry")
    se_mod = importlib.import_module("nokido_agent.app.forge_sandbox_exec")
    cmds = []
    monkeypatch.setattr(
        se_mod, "spawn_as_trusted",
        lambda cmd, timeout=120, classe="NORMAL", env_extra=None: cmds.append(cmd) or {
            "ok": True, "stdout": '{"success": true}', "stderr": "", "exit_code": 0,
        },
    )
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("LAFORGE_DB", str(tmp_path / "embeddings.db"))
    monkeypatch.setenv("LAFORGE_DB_PATH", str(tmp_path / "embeddings.db"))
    reg = reg_mod.ToolRegistry(root_dir=tmp_path)

    res_svc = asyncio.run(reg._handle_ensure_service(
        {"service": "--help", "desired_state": "running"},
        agent="SUPERVISOR_CTL", ring=1,
    ))
    assert "error" in res_svc and not cmds

    asyncio.run(reg._handle_ensure_service(
        {"service": "ollama", "desired_state": "running", "origine": "--service"},
        agent="-x", ring=1,
    ))
    assert len(cmds) == 1
    assert "--agent" not in cmds[0] and "--origine" not in cmds[0]
