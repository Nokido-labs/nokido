"""NR 21/11 (consigne P, variante « debug Claude ») : l'executeur Claude headless lance `claude -p` en mode debug MCP
avec une sortie PAR TACHE `sandbox/jobs/<task>/claude_debug.log` -- second observateur, cote client, des echanges MCP.

Source (doc ingeree claude_code_docs) : cli-reference.md chunk 28da7a2db06fa919 (`--debug` : « Enable debug mode with
optional category filtering ») ; remote-control.md chunk 900eed19b8ef9e99 (`--debug[=<filter>]` « Pass a filter only
in the `=` form », `--debug-file <path>` « Write debug logs to the given file »).

Jamais de jeton dans ce journal : l'executeur le filtre apres la tache (Bearer, access/refresh_token, code, cles).
Aucun appel reel (harness, hub, OAuth) : doublures.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_task_executor as T  # noqa: E402


def _debug_file(args):
    assert "--debug-file" in args, args
    return Path(args[args.index("--debug-file") + 1])


def test_job_claude_porte_le_debug_mcp_par_tache(monkeypatch, tmp_path):
    monkeypatch.setattr(T, "SANDBOX", tmp_path)
    for oauth in (True, False):
        job = T._job_claude("job_abc123", "p", tmp_path / "wt", "M", oauth=oauth)
        assert "--debug=mcp" in job["args"]
        assert _debug_file(job["args"]) == tmp_path / "jobs" / "job_abc123" / "claude_debug.log"


def test_deux_taches_deux_journaux_et_pas_d_evasion(monkeypatch, tmp_path):
    monkeypatch.setattr(T, "SANDBOX", tmp_path)
    a = _debug_file(T._job_claude("job_a", "p", tmp_path, "M")["args"])
    b = _debug_file(T._job_claude("job_b", "p", tmp_path, "M")["args"])
    assert a != b
    c = _debug_file(T._job_claude("../../owner", "p", tmp_path, "M")["args"])
    c.resolve().relative_to((tmp_path / "jobs").resolve())


def test_filtre_retire_tout_jeton(tmp_path):
    log = tmp_path / "claude_debug.log"
    log.write_text(
        "[DEBUG] MCP server \"nokido\": connected\n"
        "Authorization: Bearer eyJhbGciOi.payload.sig\n"
        '{"access_token":"at-xyz-123","refresh_token": "rt-abc-456","token_type":"Bearer"}\n'
        "callback ?code=c0de-789&state=s1\n"
        "x-api-key: sk-ant-api03-zzzz\n"
        "[DEBUG] tools/list -> 42 outils\n", encoding="utf-8")
    T._filtrer_jetons_debug(log)
    texte = log.read_text(encoding="utf-8")
    for secret in ("eyJhbGciOi.payload.sig", "at-xyz-123", "rt-abc-456", "c0de-789", "sk-ant-api03-zzzz"):
        assert secret not in texte, secret
    assert 'MCP server "nokido": connected' in texte and "tools/list -> 42 outils" in texte
    assert "[FILTRE]" in texte


def test_filtre_journal_absent_sans_erreur(tmp_path):
    T._filtrer_jetons_debug(tmp_path / "absent.log")


def test_delegation_reelle_cree_le_dossier_et_filtre_le_journal(monkeypatch, tmp_path):
    """Chemin REEL de `_delegate_to_claude` : le dossier de la tache existe avant le lancement, et le journal que le
    CLI a ecrit est filtre une fois la tache rendue."""
    monkeypatch.setattr(T, "SANDBOX", tmp_path / "sandbox")
    monkeypatch.setattr(T, "_HARNESS_JOBS", tmp_path / "harness_jobs")
    wt = tmp_path / "wt"
    wt.mkdir()
    monkeypatch.setattr(T, "_workdir_claude", lambda oauth=False: wt)
    monkeypatch.setattr(T, "_harness_vivant", lambda: (True, ""))
    monkeypatch.setattr(T, "_harness_attente_oubli", lambda tid: None)
    monkeypatch.setattr(T, "_avec_carte_attention", lambda s: s)
    monkeypatch.setattr(T, "_resoudre_pointeurs_consigne", lambda s: s)
    monkeypatch.setattr(T, "_extract_message", lambda s: s)
    monkeypatch.setattr(T, "precharger_corps_consigne", lambda s, **kw: s)
    monkeypatch.setattr(T, "servir_documents_cites", lambda s, **kw: (s, []))
    monkeypatch.setattr(T, "_consigner_manifeste_contexte", lambda *a, **k: None)
    monkeypatch.setattr(T, "_config_mcp_claude", lambda *a, **k: None)
    monkeypatch.setattr(T, "_etat_git", lambda w: "abc")
    monkeypatch.setattr(T, "_sales_avant_de", lambda w: set())
    monkeypatch.setattr(T, "_conseil_plan", lambda *a, **k: "")
    monkeypatch.setattr(T, "_conseil_actif", lambda: False)
    vus = {}

    def _faux_harness(job, timeout, task_id=None):
        args = json.loads(Path(job).read_text(encoding="utf-8"))["args"]
        dbg = _debug_file(args)
        vus["dossier_existait"] = dbg.parent.is_dir()
        dbg.write_text("Authorization: Bearer eyJ.secret.sig\n[DEBUG] MCP ok\n", encoding="utf-8")
        vus["dbg"] = dbg
        return None

    monkeypatch.setattr(T, "_attendre_harness", _faux_harness)
    monkeypatch.setattr(T, "_juger_livraison", lambda ok, detail, *a, **k: (False, "KO", ""))
    monkeypatch.setattr(T, "_finaliser_effet", lambda tid, ok, eff: ok)
    monkeypatch.setattr(T, "_conseil_compter", lambda *a, **k: None)
    monkeypatch.setattr(T, "_consigner_verdict_auto", lambda *a, **k: None)
    monkeypatch.setattr(T, "_motif_reaffectation_apres", lambda *a, **k: None)
    monkeypatch.setattr(T, "_clore_delegation", lambda *a, **k: None)
    monkeypatch.setattr(T, "ecrire_trace_tache", lambda *a, **k: None)
    T._delegate_to_claude({"id": "job_dbg1", "description": "x"}, "tok", oauth=True)
    assert vus["dossier_existait"] is True
    texte = vus["dbg"].read_text(encoding="utf-8")
    assert "eyJ.secret.sig" not in texte and "[DEBUG] MCP ok" in texte


def test_journaux_de_debug_hors_git():
    lignes = (ROOT / "sandbox" / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "jobs/*/claude_debug.log" in lignes
