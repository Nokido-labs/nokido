"""NR (T3 securite) : accord lie au patch via RFC 8785 (JCS) + SHA-256."""
from __future__ import annotations

import asyncio
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE.parent), str(RACINE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_mcp_elicitation as eli  # noqa: E402
from nokido_agent.app import forge_mcp_registry as reg  # noqa: E402
from nokido_agent.app import forge_sandbox_exec as sbx  # noqa: E402

RINGS_LEGAUX = (-1, 0, 1, 2, 3, 4)


def _accord_owner(session, outil, contenu):
    """Un accord ne nait que d'une confirmation owner : preuve emise par l'elicitation, consommee a la creation."""
    return reg.enregistrer_accord_patch(session, outil, contenu, preuve_owner=eli.emettre_preuve_owner())


@pytest.fixture(autouse=True)
def _reset_accords():
    if hasattr(reg, "_ACCORDS_PATCH"):
        with reg._ACCORDS_PATCH_VERROU:
            reg._ACCORDS_PATCH.clear()
    yield
    if hasattr(reg, "_ACCORDS_PATCH"):
        with reg._ACCORDS_PATCH_VERROU:
            reg._ACCORDS_PATCH.clear()


@pytest.fixture
def bareme_db(tmp_path):
    db = tmp_path / "bareme.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE forge_tools (tool_name TEXT PRIMARY KEY, min_ring INTEGER, is_active INTEGER)")
    con.executemany("INSERT INTO forge_tools VALUES (?,?,?)", [("run", 2, 1), ("governed_edit", 1, 1)])
    con.commit()
    con.close()
    return db


def _registre(tmp_path, bareme_db=None):
    r = object.__new__(reg.ToolRegistry)
    r.root = str(tmp_path)
    if bareme_db is not None:
        r.db_path = bareme_db
    return r


def _creer_sauvegarde(tmp_path: Path, contenu_fichier: str = "print('v1')\n"):
    sauv_rel = "sandbox/sauvegardes_executeurs/agy/tache_patch_1"
    sauv_dir = tmp_path / sauv_rel
    (sauv_dir / "tools").mkdir(parents=True, exist_ok=True)
    cible = sauv_dir / "tools" / "nokido_hub.py"
    cible.write_text(contenu_fichier, encoding="utf-8")
    (sauv_dir / "manifeste.json").write_text(
        json.dumps({"tache": "tache_patch_1", "fichiers": ["tools/nokido_hub.py"]}), encoding="utf-8")
    return sauv_rel, cible


def _args_integrer_sauv(sauv_rel: str, **extra) -> dict:
    base = {
        "action": "integrer", "mode": "reconcilier_sauvegarde", "sauvegarde": sauv_rel,
        "fichiers": ["tools/nokido_hub.py"], "tests": ["tests/nr/test_demo_nr.py"],
        "sujet": "lot1 accord patch", "agent": "agt_test", "allow_critical": True, "apply": True,
    }
    base.update(extra)
    return base


def _mock_exec_integrer(monkeypatch):
    appels = []

    def _faux_owner(argv, timeout=600.0, cwd=None, **kw):
        appels.append(list(argv))
        if "--sortie" in argv:
            sortie = Path(argv[argv.index("--sortie") + 1])
            sortie.write_text(json.dumps({"applique": False, "decision": "SIMULE_OK"}), encoding="utf-8")
        return {"rc": 0, "timed_out": False, "stdout": "", "stderr": ""}

    monkeypatch.setattr(sbx, "run_argv_as_owner", _faux_owner)
    _vrai_run = subprocess.run

    def _faux_git(cmd, *a, **k):
        if isinstance(cmd, list) and cmd and cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0, "deadbeef00000000000000000000000000000000\n", "")
        return _vrai_run(cmd, *a, **k)

    monkeypatch.setattr(subprocess, "run", _faux_git)
    return appels


def test_rfc8785_canonique_deterministe_et_invariants():
    a = {"b": 2, "a": {"z": 1.0, "y": -0.0, "x": "café"}}
    b = {"a": {"x": "café", "y": 0, "z": 1}, "b": 2}
    assert reg.canonique_rfc8785(a) == reg.canonique_rfc8785(b)
    assert reg.canonique_rfc8785(a) == b'{"a":{"x":"caf\xc3\xa9","y":0,"z":1},"b":2}'
    c = {"a": {"x": "café", "y": 0, "z": 2}, "b": 2}
    assert reg.sha256_canonique_rfc8785(a) != reg.sha256_canonique_rfc8785(c)
    with pytest.raises(ValueError):
        reg.canonique_rfc8785({"v": float("nan")})
    with pytest.raises(ValueError):
        reg.canonique_rfc8785({"v": float("inf")})


def test_integrer_patch_modifie_pendant_elicitation_refuse(tmp_path, monkeypatch):
    sauv_rel, fichier_patch = _creer_sauvegarde(tmp_path, "VALEUR = 1\n")
    r = _registre(tmp_path)
    appels_exec = _mock_exec_integrer(monkeypatch)

    async def _elicit_avec_alteration(action, detail="", delai=0):
        fichier_patch.write_text("VALEUR = 999\n", encoding="utf-8")
        return {"etat": eli.ACCEPTE, "contenu": {"confirmer": True}}

    monkeypatch.setattr(eli, "confirmer_owner", _elicit_avec_alteration)
    rep = json.loads(asyncio.run(r._handle_integrer(_args_integrer_sauv(sauv_rel), "OAUTH_claude", 1)))
    assert rep.get("applique") is False
    assert "REFUS" in str(rep.get("decision", "")).upper(), rep
    assert appels_exec == []


def test_integrer_patch_inchange_pendant_elicitation_passe_et_affiche_sha256(tmp_path, monkeypatch):
    sauv_rel, _ = _creer_sauvegarde(tmp_path, "VALEUR = 1\n")
    r = _registre(tmp_path)
    appels_exec = _mock_exec_integrer(monkeypatch)
    vu = []

    async def _elicit_ok(action, detail="", delai=0):
        vu.append((action, detail))
        return {"etat": eli.ACCEPTE, "contenu": {"confirmer": True}}

    monkeypatch.setattr(eli, "confirmer_owner", _elicit_ok)
    rep = json.loads(asyncio.run(r._handle_integrer(_args_integrer_sauv(sauv_rel), "OAUTH_claude", 1)))
    assert len(vu) == 1
    assert "sha256" in vu[0][1].lower()
    assert len(appels_exec) == 1, rep


def test_integrer_rejeu_accord_patch_modifie_session_outil_double_usage(tmp_path, monkeypatch):
    sauv_rel, fichier_patch = _creer_sauvegarde(tmp_path, "VALEUR = 1\n")
    r = _registre(tmp_path)
    appels_exec = _mock_exec_integrer(monkeypatch)
    elicit_appele = []

    async def _elicit_interdit(action, detail="", delai=0):
        elicit_appele.append(action)
        return {"etat": eli.ACCEPTE, "contenu": {"confirmer": True}}

    monkeypatch.setattr(eli, "confirmer_owner", _elicit_interdit)
    base_args = _args_integrer_sauv(sauv_rel, _meta={"session_id": "sess-alpha"})
    val, err = r._valider_args_integrer(base_args, "OAUTH_claude", 1, tmp_path)
    assert err is None and val is not None
    contenu_v1 = reg._contenu_canonique_integrer(val, tmp_path, base_args)

    def _appel(session, accord):
        return json.loads(asyncio.run(r._handle_integrer(
            _args_integrer_sauv(sauv_rel, _meta={"session_id": session}, accord_id=accord), "OAUTH_claude", 1)))

    acc = _accord_owner("sess-alpha", "run:integrer", contenu_v1)
    fichier_patch.write_text("VALEUR = 2\n", encoding="utf-8")
    rep = _appel("sess-alpha", acc["accord_id"])
    assert rep.get("applique") is False and "REFUS" in str(rep.get("decision", "")).upper(), rep
    assert appels_exec == []
    fichier_patch.write_text("VALEUR = 1\n", encoding="utf-8")

    acc = _accord_owner("sess-alpha", "run:integrer", contenu_v1)
    rep = _appel("sess-beta", acc["accord_id"])
    assert rep.get("applique") is False and "REFUS" in str(rep.get("decision", "")).upper(), rep
    assert appels_exec == []

    acc = _accord_owner("sess-alpha", "run:trusted_script", contenu_v1)
    rep = _appel("sess-alpha", acc["accord_id"])
    assert rep.get("applique") is False and "REFUS" in str(rep.get("decision", "")).upper(), rep
    assert appels_exec == []

    acc_ok = _accord_owner("sess-alpha", "run:integrer", contenu_v1)
    rep_ok = _appel("sess-alpha", acc_ok["accord_id"])
    assert len(appels_exec) == 1, rep_ok
    assert elicit_appele == []
    rep = _appel("sess-alpha", acc_ok["accord_id"])
    assert rep.get("applique") is False and "REFUS" in str(rep.get("decision", "")).upper(), rep
    assert len(appels_exec) == 1


def _preparer_trusted_script(tmp_path: Path, monkeypatch, contenu="print('ok')\n", *, hook_ready=None):
    (tmp_path / "tools").mkdir(parents=True, exist_ok=True)
    script = tmp_path / "tools" / "mon_script.py"
    script.write_text(contenu, encoding="utf-8")
    appels = []

    def _faux_spawn(cmd, timeout=120, classe="NORMAL", env_extra=None, **kw):
        appels.append(cmd)
        return {"exit_code": 0, "timed_out": False, "sandbox_user": "T", "stdout": "ok", "stderr": ""}

    def _faux_ready():
        if hook_ready is not None:
            hook_ready(script)
        return (True, "")

    monkeypatch.setattr(sbx, "spawn_as_trusted", _faux_spawn)
    monkeypatch.setattr(sbx, "trusted_ready", _faux_ready)
    _vrai_run = subprocess.run

    def _faux_git(cmd, *a, **k):
        if isinstance(cmd, list) and cmd and cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return _vrai_run(cmd, *a, **k)

    monkeypatch.setattr(subprocess, "run", _faux_git)
    return script, appels


def test_trusted_script_toctou_modification_apres_validation_refuse(tmp_path, monkeypatch):
    _, appels = _preparer_trusted_script(
        tmp_path, monkeypatch, "print('sain')\n",
        hook_ready=lambda p: p.write_text("print('altere')\n", encoding="utf-8"))
    r = _registre(tmp_path)
    out = asyncio.run(r._handle_trusted_script({"path": "tools/mon_script.py", "script_args": "--check"}, "OAUTH_a", 1))
    assert out.startswith("ERR"), out
    assert appels == []


def test_trusted_script_accord_lie_au_hash_rejeu_refuse(tmp_path, monkeypatch):
    script, appels = _preparer_trusted_script(tmp_path, monkeypatch, "print('v1')\n")
    r = _registre(tmp_path)
    _, contenu_v1 = r._contenu_canonique_appel(
        "run", {"action": "trusted_script", "path": "tools/mon_script.py", "script_args": "--check"})

    def _appel(accord, script_args="--check"):
        return asyncio.run(r._handle_trusted_script(
            {"path": "tools/mon_script.py", "script_args": script_args,
             "_meta": {"session_id": "sess-ts"}, "accord_id": accord}, "OAUTH_a", 1))

    acc = _accord_owner("sess-ts", "run:trusted_script", contenu_v1)
    script.write_text("print('v2')\n", encoding="utf-8")
    assert _appel(acc["accord_id"]).startswith("ERR")
    script.write_text("print('v1')\n", encoding="utf-8")
    acc = _accord_owner("sess-ts", "run:trusted_script", contenu_v1)
    assert _appel(acc["accord_id"], "--evil").startswith("ERR")
    acc = _accord_owner("sess-autre", "run:trusted_script", contenu_v1)
    assert _appel(acc["accord_id"]).startswith("ERR")
    assert appels == []

    acc_ok = _accord_owner("sess-ts", "run:trusted_script", contenu_v1)
    assert not _appel(acc_ok["accord_id"]).startswith("ERR")
    assert len(appels) == 1
    assert _appel(acc_ok["accord_id"]).startswith("ERR")
    assert len(appels) == 1


def test_get_ring_needed_meme_ring_et_blocage_sur_accord_altere(tmp_path, bareme_db):
    r = _registre(tmp_path, bareme_db)
    args_1 = {"path": "app/demo.py", "patch": {"b": 2, "a": 1.0}}
    args_2 = {"patch": {"a": 1, "b": 2}, "path": "app/demo.py"}
    _, c1 = r._contenu_canonique_appel("governed_edit", args_1)
    _, c2 = r._contenu_canonique_appel("governed_edit", args_2)
    assert reg.sha256_canonique_rfc8785(c1) == reg.sha256_canonique_rfc8785(c2)
    assert r._get_ring_needed("governed_edit", args_1) == r._get_ring_needed("governed_edit", args_2) == 1

    acc = _accord_owner("sess-r", "governed_edit", c1)
    meta = {"session_id": "sess-r"}
    assert r._get_ring_needed("governed_edit", dict(args_1, _meta=meta, accord_id=acc["accord_id"])) == 1
    assert r._get_ring_needed("governed_edit", dict(args_2, _meta=meta, accord_id=acc["accord_id"])) == 1

    p = r._get_ring_needed("governed_edit", {"path": "app/demo.py", "patch": {"a": 1, "b": 999},
                                             "_meta": meta, "accord_id": acc["accord_id"]})
    assert all(ring > p for ring in RINGS_LEGAUX), p
    p = r._get_ring_needed("governed_edit", dict(args_1, _meta={"session_id": "intrus"}, accord_id=acc["accord_id"]))
    assert all(ring > p for ring in RINGS_LEGAUX), p
    p = r._get_ring_needed("run", {"action": "integrer", "_meta": meta, "accord_id": acc["accord_id"]})
    assert all(ring > p for ring in RINGS_LEGAUX), p
