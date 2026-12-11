"""NR 25/11 (decision owner « lancer sous ta session ») : `run action=gordon` lance `tools/forge_gordon.py`
sous la session interactive de l'owner via le hub, apres elicitation MCP (`confirmer_owner`).

Contrats verrouilles :
  1. refus sans ACCEPTE (REFUSE, ANNULE, EXPIRE, INDISPONIBLE, None) : rien n'est lance ;
  2. seul ACCEPTE lance `argv` exact `[LAFORGE_PYTHON, tools/forge_gordon.py, question]` sous compte owner
     avec timeout borne, et rend la sortie JSON de `forge_gordon` telle quelle ;
  3. liste blanche stricte des cles (toute cle hors liste refusee avant elicitation et sans lancement ;
     metadonnees `_br_*` du pont OAuth tolerees), ring <= 1, question bornee sans drapeau ni metacaractere ;
  4. schema MCP de `run` expose `gordon` et `question` ;
  5. `run_argv_as_owner(..., capture_output=True)` lit stdout/stderr et nettoie ses fichiers temporaires.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent.parent
for _p in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_mcp_elicitation as eli  # noqa: E402
from nokido_agent.app import forge_mcp_registry as reg_mod  # noqa: E402
from nokido_agent.app import forge_python_bin as py_mod  # noqa: E402
from nokido_agent.app import forge_sandbox_exec as sbx_mod  # noqa: E402


def _make_registry(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(reg_mod, "evaluate_intent", lambda *_a, **_k: {"status": "safe"})
    monkeypatch.setattr("nokido_agent.app.forge_corrigibility.corrigibility_gate", lambda *_a, **_k: (True, ""))
    monkeypatch.setenv("NOKIDO_MOTIVATION_RESULTATS", str(tmp_path / "motivation.jsonl"))

    obj = reg_mod.ToolRegistry.__new__(reg_mod.ToolRegistry)
    obj.root = tmp_path
    obj.db_path = tmp_path / "tools.db"
    obj._unicode_meta_clean = set()
    return obj


def _mock_elicitation(monkeypatch, etat):
    vu: list[tuple[str, str]] = []

    async def _faux(action, detail="", delai=0):
        vu.append((action, detail))
        return None if etat is None else {"etat": etat}

    monkeypatch.setattr(eli, "confirmer_owner", _faux)
    return vu


@pytest.mark.parametrize("etat", ["REFUSE", "ANNULE", "EXPIRE", "INDISPONIBLE", None])
@pytest.mark.parametrize("ring", [1, 0])
def test_refus_sans_accepte_ne_lance_rien(tmp_path, monkeypatch, etat, ring):
    r = _make_registry(tmp_path, monkeypatch)
    vu = _mock_elicitation(monkeypatch, etat)
    appels: list[tuple] = []

    def _interdit(*a, **k):
        appels.append((a, k))
        raise AssertionError("run_argv_as_owner ne doit jamais etre appele sans ACCEPTE")

    monkeypatch.setattr(sbx_mod, "run_argv_as_owner", _interdit)

    q = "Comment configurer un healthcheck Docker Compose ?"
    raw = asyncio.run(r._handle_gordon({"action": "gordon", "question": q}, "OAUTH_test", ring))
    data = json.loads(raw)

    assert vu == [("consulter Gordon (lecture seule)", q)]
    assert appels == []
    if etat == "INDISPONIBLE":
        # 95da77953 (07/12, voulu) : sans elicitation, la demande part au tray (Oui/Non owner) ;
        # rien n'est lance pour autant -- c'est l'invariant que ce test garde.
        assert data["verdict"] == "EN_ATTENTE_TRAY", data
        return
    assert data["verdict"] == "REFUS_ELICITATION"
    assert "non confirmee" in data["motif"]


def test_accepte_lance_argv_exact_et_rend_json_tel_quel(tmp_path, monkeypatch):
    r = _make_registry(tmp_path, monkeypatch)
    vu = _mock_elicitation(monkeypatch, eli.ACCEPTE)
    appels: list[dict] = []

    sortie_gordon = json.dumps({
        "verdict": "SOURCE_BASE_DOCKER",
        "reponse": "Utiliser healthcheck dans compose.yaml.",
        "base_vide": False,
        "outils_refuses": 0,
        "rc": 0,
    }, ensure_ascii=False, indent=1)

    def _faux_owner(argv, timeout=300.0, cwd=None, capture_output=False):
        appels.append({
            "argv": list(argv),
            "timeout": timeout,
            "cwd": cwd,
            "capture_output": capture_output,
        })
        return {
            "ok": True,
            "rc": 0,
            "timed_out": False,
            "sandbox_user": "OWNER_TEST",
            "stdout": sortie_gordon + "\n",
            "stderr": "",
        }

    monkeypatch.setattr(sbx_mod, "run_argv_as_owner", _faux_owner)

    q = "Comment declarer un healthcheck Docker Compose ?"
    raw = asyncio.run(r.dispatch("run", {"action": "gordon", "question": q, "timeout": 90}, agent="CLAUDE", ring=1))

    attendu_script = str((Path(reg_mod.__file__).resolve().parent.parent / "tools" / "forge_gordon.py").resolve())
    assert vu == [("consulter Gordon (lecture seule)", q)]
    assert len(appels) == 1
    assert appels[0]["argv"] == [str(py_mod.LAFORGE_PYTHON), attendu_script, q]
    assert appels[0]["timeout"] == 90.0
    assert appels[0]["capture_output"] is True
    assert raw == sortie_gordon


def test_sortie_json_refus_interne_forge_gordon_rendue_telle_quelle(tmp_path, monkeypatch):
    r = _make_registry(tmp_path, monkeypatch)
    _mock_elicitation(monkeypatch, eli.ACCEPTE)

    refus_gordon = json.dumps({
        "verdict": "REFUS_SUJET_PRIVE",
        "motif": "la question touche un sujet prive : rien n'est envoye",
    }, ensure_ascii=False)

    monkeypatch.setattr(
        sbx_mod,
        "run_argv_as_owner",
        lambda argv, timeout=300.0, cwd=None, capture_output=False: {
            "ok": False,
            "rc": 1,
            "timed_out": False,
            "sandbox_user": "OWNER_TEST",
            "stdout": refus_gordon,
            "stderr": "",
        },
    )

    raw = asyncio.run(r._handle_gordon({"action": "gordon", "question": "question test"}, "CLAUDE", 1))
    assert raw == refus_gordon


@pytest.mark.parametrize("extra", [
    {"commande": "calc.exe"},
    {"code": "print(1)"},
    {"script": "tools/x.py"},
    {"operer": True},
    {"canari": True},
    {"sandbox": "console"},
    {"network": True},
])
def test_cle_hors_liste_blanche_refusee_sans_elicitation_ni_lancement(tmp_path, monkeypatch, extra):
    r = _make_registry(tmp_path, monkeypatch)
    vu = _mock_elicitation(monkeypatch, eli.ACCEPTE)
    appels: list = []
    monkeypatch.setattr(sbx_mod, "run_argv_as_owner", lambda *a, **k: appels.append(a))

    args = {"action": "gordon", "question": "docker compose healthcheck ?", **extra}
    val, err = reg_mod.ToolRegistry._valider_args_gordon(args, 1)
    assert val is None and "hors liste blanche" in (err or "")

    raw = asyncio.run(r._handle_gordon(args, "OAUTH_test", 1))
    data = json.loads(raw)
    assert data["verdict"] == "REFUS_VALIDATION"
    assert "hors liste blanche" in data["motif"]
    assert vu == []
    assert appels == []


def test_metadonnees_pont_oauth_tolerees():
    val, err = reg_mod.ToolRegistry._valider_args_gordon(
        {"action": "gordon", "question": "docker ps ?", "_br_agent": "OAUTH_x", "_br_ts": 1.0},
        1,
    )
    assert err is None and val == {"question": "docker ps ?", "timeout": 150}


def test_validation_ring_question_et_timeout():
    # Ring > 1 ou invalide
    val, err = reg_mod.ToolRegistry._valider_args_gordon({"action": "gordon", "question": "docker ps ?"}, 2)
    assert val is None and "ring <= 1" in (err or "")
    val, err = reg_mod.ToolRegistry._valider_args_gordon({"action": "gordon", "question": "docker ps ?"}, "bad")
    assert val is None and "ring invalide" in (err or "")

    # Questions invalides (vide, trop longue, drapeau CLI, controle, metacaractere)
    for mauvaise in ("", "   ", 42, "a" * 1001, "--canari", "--operer", "-h", "a\nb", "a & calc", "a|b", "%TEMP%"):
        val, err = reg_mod.ToolRegistry._valider_args_gordon({"action": "gordon", "question": mauvaise}, 1)
        assert val is None and err, f"devrait refuser {mauvaise!r}"

    # Timeout hors bornes ou mauvais type
    for mauvais_t in (5, 301, "abc", True):
        val, err = reg_mod.ToolRegistry._valider_args_gordon(
            {"action": "gordon", "question": "docker ps ?", "timeout": mauvais_t}, 1
        )
        assert val is None and err, f"devrait refuser timeout={mauvais_t!r}"


def test_timeout_et_exception_owner_rendus_en_json(tmp_path, monkeypatch):
    r = _make_registry(tmp_path, monkeypatch)
    _mock_elicitation(monkeypatch, eli.ACCEPTE)

    monkeypatch.setattr(
        sbx_mod,
        "run_argv_as_owner",
        lambda argv, timeout=300.0, cwd=None, capture_output=False: {
            "ok": False, "rc": -1, "timed_out": True, "sandbox_user": "OWNER_TEST", "stdout": "", "stderr": "",
        },
    )
    data = json.loads(asyncio.run(r._handle_gordon({"action": "gordon", "question": "docker ps ?"}, "CLAUDE", 1)))
    assert data["verdict"] == "TIMEOUT"

    def _boom(*a, **k):
        raise sbx_mod.SandboxError("no active console session")

    monkeypatch.setattr(sbx_mod, "run_argv_as_owner", _boom)
    data2 = json.loads(asyncio.run(r._handle_gordon({"action": "gordon", "question": "docker ps ?"}, "CLAUDE", 1)))
    assert data2["verdict"] == "INDISPONIBLE" and "no active console session" in data2["motif"]


def test_schema_mcp_run_expose_gordon(tmp_path, monkeypatch):
    monkeypatch.setenv("LAFORGE_TOOLS_LIST_ROLESCOPE", "0")
    r = _make_registry(tmp_path, monkeypatch)
    tools = r.get_tool_list(ring=0, agent="TEST")
    run_tool = next((t for t in tools if t.get("name") == "run"), None)
    assert run_tool is not None
    props = run_tool.get("inputSchema", {}).get("properties", {})
    assert "gordon" in props.get("action", {}).get("enum", [])
    assert "question" in props
    assert "gordon" in (run_tool.get("description") or "").lower()


def test_run_argv_as_owner_capture_output_lit_et_nettoie(tmp_path, monkeypatch):
    monkeypatch.setattr(sbx_mod, "WORKSPACE", tmp_path)
    fichiers_vus: list[Path] = []

    def _fake_spawn(cmd_str, cwd=None, out_file=None, err_file=None):
        assert out_file and err_file
        p_out, p_err = Path(out_file), Path(err_file)
        fichiers_vus.extend([p_out, p_err])
        p_out.write_text('{"verdict": "INDICE_NON_SOURCE"}', encoding="utf-8")
        p_err.write_text("", encoding="utf-8")
        return {"ok": True, "pid": 99, "sandbox_user": "OWNER_TEST", "_job": 1, "_proc": 2}

    monkeypatch.setattr(sbx_mod, "spawn_as_interactive_jobbed", _fake_spawn)
    monkeypatch.setattr(sbx_mod, "_wait_interactive_jobbed", lambda _sp, _t: (False, 0))

    res = sbx_mod.run_argv_as_owner(
        [sys.executable, "tools/forge_gordon.py", "question publique ?"],
        timeout=30.0,
        capture_output=True,
    )
    assert res["ok"] is True
    assert res["stdout"] == '{"verdict": "INDICE_NON_SOURCE"}'
    assert res["stderr"] == ""
    assert len(fichiers_vus) == 2 and all(not f.exists() for f in fichiers_vus)
