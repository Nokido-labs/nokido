# -*- coding: utf-8 -*-
"""NR — Pipelines officiels incontournables : registre, gardes cross-surfaces et anergie/CASSE.

Consigne : consigne:pipelines_incontournables_20261123.md@4f22f848c64b
Inventaire mesure : feedback_gouvernance_biomimetique_gates_respectes_2026-11-23 (6 derives, sans audit GPTOSS).
Porte depuis la reference tache/antigravity/3a4bb3de63bd (b9f478492) sur alpha du 08/12.

Contrat verrouille (100 % hermetique, 0 reseau, 0 balayage %NOKIDO_DATA%\embeddings.db) :
  1. Registre declaratif unique `config/pipelines_officiels.json` lu par tous les gardes :
     au minimum les 5 pipelines prouves (`reconciliation_merge_gate`, `veille_url_create_job`,
     `digestion_pipeline_b`, `ancrage_lecons`, `ci_impacte`) + `ci_reference` + `services_lifecycle_intention`.
  2. Pour CHAQUE pipeline :
     - signature de contournement -> REFUSEE une fois avec le pointeur vers le pipeline officiel ;
     - seconde tentative dans la meme session -> autorisee apres rappel (modele `hook_recon_first`) ;
     - pipeline officiel -> passe sans refus.
  3. Parite cross-surfaces (meme registre, meme message) :
     - Claude Code (`hook_capability_gate.verdict_pipelines` + `hook_capability_gate.main`) ;
     - Cross-CLI (`forge_tool_gate.decide` Claude + Gemini) ;
     - Hub fail-closed (`forge_hub_gate.resolve` AGY / CODEX / OPENCODE / CLAUDE / HEADLESS).
  4. Anergie & CASSE :
     - pipeline sans invocation reelle dans sa fenetre -> ANERGIQUE en UNE ligne au demarrage
       (`ligne_anergie_pipelines`, `claude_session_start.alerte_anergie_pipelines`,
       `forge_introspect._anergie_pipelines`, `forge_memoire_active._proprioceptive`, `ci_local._summary`) ;
     - pipeline qui echoue a chaque invocation (cas `--impacte` du 10 au 23/11) -> CASSE ;
     - tous les pipelines actifs dans leur fenetre -> chaine vide (regle « une ligne quand tout va bien »).
     - registre ABSENT/ILLISIBLE -> le DIT en une ligne (UNKNOWN n'est pas NO).
"""
from __future__ import annotations

import asyncio
import io
import json
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(120)

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_pipelines_gate as PG  # noqa: E402
import forge_hub_gate as HG  # noqa: E402
import forge_introspect as INTRO  # noqa: E402
import forge_memoire_active as MEM  # noqa: E402
import claude_session_start as CSS  # noqa: E402
import forge_tool_gate as TG  # noqa: E402
import hook_capability_gate as HCG  # noqa: E402


@pytest.fixture(autouse=True)
def _etat_vus_isole(tmp_path, monkeypatch):
    """Aucun test n'ecrit l'etat « deja refuse » ni la vitalite reels."""
    monkeypatch.setenv("NOKIDO_PIPELINES_GATE_ETAT", str(tmp_path / "vus_defaut.json"))
    monkeypatch.setenv("NOKIDO_PIPELINES_VITALITE", str(tmp_path / "vitalite_defaut.json"))


def _allow_stub():
    async def _c(name, args, agent, ring, token):
        return (True, "stub")
    return _c


def _hub_checks_pipelines_seul() -> dict:
    """Stubs allow pour les autres checks, VRAI `_check_pipelines`."""
    return {k: _allow_stub() for k in HG._ORDER if k != "pipelines"} | {"pipelines": HG._check_pipelines}


def _vitalite_tous_actifs(jour: str = "2026-11-26") -> dict:
    reg = PG.charger_registre()
    return {
        "version": 1,
        "observe_le": jour,
        "pipelines": {
            p["id"]: {
                "dernier_succes": jour,
                "dernier_appel": jour,
                "dernier_etat": "OK",
                "invocations_ok": 2,
                "invocations_echec": 0,
                "echecs_consecutifs": 0,
                "derniere_erreur": "",
            }
            for p in reg["pipelines"]
        },
    }


# ---------------------------------------------------------------------------
# 1. Registre declaratif unique
# ---------------------------------------------------------------------------

def test_registre_est_valide_et_porte_les_pipelines_prouves():
    reg = PG.charger_registre()
    assert reg["etat"] == "LU"
    assert PG.valider_registre(reg) == []
    ids = {p["id"] for p in reg["pipelines"]}
    requis = {
        "reconciliation_merge_gate",
        "veille_url_create_job",
        "digestion_pipeline_b",
        "ancrage_lecons",
        "ci_impacte",
        "ci_reference",
        "services_lifecycle_intention",
    }
    assert requis.issubset(ids), f"pipelines manquants: {requis - ids}"
    brut = Path(reg["chemin"]).read_text(encoding="utf-8")
    assert "gptoss" not in brut.lower()


def test_registre_trois_etats_absent_et_illisible(tmp_path):
    absent = PG.charger_registre(tmp_path / "inexistant.json")
    assert absent["etat"] == "ABSENT"
    assert PG.valider_registre(absent)

    corrompu = tmp_path / "corrompu.json"
    corrompu.write_text("{json casse", encoding="utf-8")
    illisible = PG.charger_registre(corrompu)
    assert illisible["etat"] == "ILLISIBLE"
    assert PG.valider_registre(illisible)


def test_registre_absent_le_dit_en_une_ligne_au_demarrage(tmp_path):
    """UNKNOWN n'est pas NO : un registre absent ne se lit pas « tous les pipelines vont bien »."""
    absent = PG.charger_registre(tmp_path / "inexistant.json")
    ligne = PG.ligne_anergie_pipelines(registre=absent, vitalite={"pipelines": {}}, jour="2026-11-26")
    assert ligne.startswith("[pipelines] ")
    assert "ABSENT" in ligne
    assert "\n" not in ligne


# ---------------------------------------------------------------------------
# 2. NR par pipeline : contournement -> refus avec pointeur ; officiel -> passe
# ---------------------------------------------------------------------------

CAS_PAR_PIPELINE = [
    (
        "reconciliation_merge_gate",
        "Bash",
        {"command": "git -C repo cherry-pick tache/antigravity_abc123"},
        "Bash",
        {"command": "python tools/forge_merge_gate.py --reconcilier abc123 --fichiers app/x.py --apply"},
        "forge_merge_gate",
    ),
    (
        "veille_url_create_job",
        "Bash",
        {"command": "python C:/tmp/veille_url_maison.py https://example.com/doc"},
        "run",
        {"action": "python", "code": "from app.forge_watch_agent import create_job; create_job('doc', urls=['https://example.com/doc'])"},
        "create_job",
    ),
    (
        "digestion_pipeline_b",
        "query",
        {"sql": "UPDATE watch_jobs SET status='completed' WHERE id='wj_abc12'"},
        "run",
        {"action": "python", "code": "from app.forge_watch_agent import revalider_verdict_veille; revalider_verdict_veille('wj_abc12')"},
        "revalider_verdict_veille",
    ),
    (
        "ancrage_lecons",
        "run",
        {"action": "python", "code": "conn.execute('INSERT INTO rag_chunks (id, text) VALUES (?, ?)', ('x', 'y'))"},
        "run",
        {"action": "python", "code": "from app.forge_self_correction import anchor_solution; anchor_solution('p', 's')"},
        "anchor_solution",
    ),
    (
        "ci_impacte",
        "Bash",
        {"command": "pytest tests/nr/ -q"},
        "run",
        {"action": "run_job", "script": "tools/ci_local.py", "script_args": "--impacte"},
        "--impacte",
    ),
    (
        "ci_reference",
        "run",
        {"action": "run_job", "script": "tools/ci_local.py", "script_args": "--reference abc123"},
        "run",
        {"action": "run_job", "script": "tools/forge_ci_reference.py", "script_args": "--sha abc123"},
        "forge_ci_reference",
    ),
    (
        "services_lifecycle_intention",
        "PowerShell",
        {"command": "Restart-Service -Name NokidoQdrant"},
        "nokido_ensure_service",
        {"service": "qdrant", "desired_state": "running"},
        "nokido_ensure_service",
    ),
]


@pytest.mark.parametrize(
    "pipeline_id,outil_ko,args_ko,outil_ok,args_ok,pointeur",
    CAS_PAR_PIPELINE,
    ids=[c[0] for c in CAS_PAR_PIPELINE],
)
def test_par_pipeline_contournement_refuse_une_fois_et_officiel_passe(
    pipeline_id, outil_ko, args_ko, outil_ok, args_ok, pointeur
):
    vus: dict[str, float] = {}

    # 1. Pipeline officiel -> passe sans refus
    ok_off, _ = PG.verifier_contournement_pipeline(outil_ok, args_ok, agent="CLAUDE", session="s1", vus=vus)
    assert ok_off is True

    # 2. Signature de contournement -> refusee une fois avec pointeur vers le pipeline officiel
    ok_1, msg_1 = PG.verifier_contournement_pipeline(outil_ko, args_ko, agent="CLAUDE", session="s1", vus=vus)
    assert ok_1 is False
    assert "[pipeline-incontournable]" in msg_1
    assert pipeline_id in msg_1
    assert pointeur in msg_1

    # 3. Seconde tentative dans la meme session -> autorisee apres rappel (modele hook_recon_first)
    ok_2, detail_2 = PG.verifier_contournement_pipeline(outil_ko, args_ko, agent="CLAUDE", session="s1", vus=vus)
    assert ok_2 is True
    assert pipeline_id in detail_2

    # 4. Nouvelle session -> a nouveau refusee une fois
    ok_3, msg_3 = PG.verifier_contournement_pipeline(outil_ko, args_ko, agent="CLAUDE", session="s2", vus=vus)
    assert ok_3 is False
    assert pointeur in msg_3


@pytest.mark.parametrize("commande", [
    'git -C "C:/Users/x/Script python IA/Nokido" add -- tools/ci_local.py',
    "git -C /depot add -- tools/ci_local.py",
    "git -c core.autocrlf=false diff -- tools/ci_local.py",
    "git add -- tools/ci_local.py",
])
def test_git_avec_options_globales_sur_ci_local_n_est_pas_un_lancement_de_ci(commande):
    """Faux positif paye le 12/12 : `git -C "<chemin>" add -- tools/ci_local.py` (forme imposee des commits Bash)
    etait pris pour un lancement de CI complete -- `sauf_si` exigeait `git add` colles, sans option globale entre."""
    ok, msg = PG.verifier_contournement_pipeline("Bash", {"command": commande}, agent="CLAUDE", session="s-git", vus={})
    assert ok is True, msg


def test_lancement_reel_de_ci_local_reste_refuse():
    ok, msg = PG.verifier_contournement_pipeline(
        "Bash", {"command": '"C:/miniforge3/python.exe" tools/ci_local.py'}, agent="CLAUDE", session="s-ci", vus={})
    assert ok is False and "ci_reference" in msg


def test_cherry_pick_direct_sha_et_exception_fusion_3_voies():
    vus: dict[str, float] = {}
    ok, msg = PG.verifier_contournement_pipeline(
        "Bash", {"command": "git -C repo cherry-pick 848844116"}, agent="CLAUDE", session="cp1", vus=vus
    )
    assert ok is False and "forge_merge_gate" in msg

    # fusion 3 voies prescrite par forge_merge_gate (`git cherry-pick -n`) -> passe
    ok_3w, _ = PG.verifier_contournement_pipeline(
        "Bash", {"command": "git -C repo cherry-pick -n 848844116"}, agent="CLAUDE", session="cp2", vus=vus
    )
    assert ok_3w is True


def test_script_hors_depot_ecrivant_rag_chunks_refuse():
    vus: dict[str, float] = {}
    ok, msg = PG.verifier_contournement_pipeline(
        "write_file",
        {
            "file_path": "C:/tmp/ingere_doc.py",
            "content": "import requests, sqlite3\nr = requests.get('https://example.org')\nconn.execute('INSERT INTO rag_chunks VALUES (1, 2)')",
        },
        agent="AGY",
        session="w1",
        vus=vus,
    )
    assert ok is False
    assert "create_job" in msg or "anchor_solution" in msg


@pytest.mark.parametrize("chemin", [
    "C:/tmp/qui_reveille_f_2026-12-14.py",
    "C:/tmp/surveille_disque.py",
    "C:/tmp/stopwatch_bench.py",
])
def test_mot_contenant_un_mot_cle_veille_n_est_pas_un_script_de_veille(chemin):
    """14/12 : `C:/tmp/qui_reveille_f_*.py` (lecture de journaux Windows) refuse comme « veille a URL »
    par le Write natif ET par le hub : la signature attrapait `veille` au milieu de `reveille`."""
    vus: dict[str, float] = {}
    ok, msg = PG.verifier_contournement_pipeline(
        "run", {"action": "run_job", "path": chemin}, agent="CLAUDE", session="mc", vus=vus)
    assert ok is True, msg


@pytest.mark.parametrize("chemin", [
    "C:/tmp/veille_rapide.py",
    "C:/tmp/ma_veille_url.py",
    "C:/tmp/ingest-doc.py",
    "/tmp/crawl.py",
])
def test_script_nomme_veille_reste_refuse(chemin):
    vus: dict[str, float] = {}
    ok, msg = PG.verifier_contournement_pipeline(
        "run", {"action": "run_job", "path": chemin}, agent="CLAUDE", session="mk", vus=vus)
    assert ok is False
    assert "veille_url_create_job" in msg


def test_appel_sans_signature_passe_et_n_ecrit_pas_l_etat(tmp_path):
    etat = tmp_path / "vus_neutre.json"
    ok, detail = PG.verifier_contournement_pipeline(
        "Bash", {"command": "git status"}, agent="CLAUDE", session="n1", etat_path=etat
    )
    assert ok is True and detail == "pipelines ok"
    assert not etat.exists()


# ---------------------------------------------------------------------------
# 3. Parite cross-surfaces : hook Claude, forge_tool_gate, forge_hub_gate
# ---------------------------------------------------------------------------

def test_parite_claude_hook_capability_gate(tmp_path, monkeypatch, capsys):
    etat = tmp_path / "vus.json"
    monkeypatch.setenv("NOKIDO_PIPELINES_GATE_ETAT", str(etat))

    bloque, msg = HCG.verdict_pipelines(
        "mcp__nokido-oauth__run",
        {"action": "shell", "code": "git cherry-pick tache/agy_1234"},
        session="sess-hcg-1",
        etat_path=etat,
    )
    assert bloque is True
    assert "forge_merge_gate" in msg

    payload = {
        "session_id": "sess-hcg-2",
        "tool_name": "mcp__nokido-oauth__run",
        "tool_input": {"action": "run_job", "script": "tools/ci_local.py", "script_args": "--all"},
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    rc = HCG.main()
    assert rc == 0
    out = capsys.readouterr().out
    doc = json.loads(out)
    hso = doc["hookSpecificOutput"]
    assert hso["permissionDecision"] == "deny"
    assert "forge_ci_reference" in hso["permissionDecisionReason"]


def test_parite_forge_tool_gate_claude_et_gemini(tmp_path, monkeypatch):
    etat = tmp_path / "vus_tg.json"
    monkeypatch.setenv("NOKIDO_PIPELINES_GATE_ETAT", str(etat))

    d_claude = TG.decide(
        "claude", "CLAUDE", "Bash",
        {"command": "git cherry-pick tache/codex_999"},
        ring=1, session="tg-claude",
    )
    assert d_claude["action"] == "block"
    assert "forge_merge_gate" in d_claude["reason"]
    emitted_c = TG._emit_claude(d_claude)
    assert emitted_c["hookSpecificOutput"]["permissionDecision"] == "deny"

    d_gemini = TG.decide(
        "gemini", "GEMINI", "run_shell_command",
        {"command": "git cherry-pick tache/codex_999"},
        ring=1, session="tg-gemini",
    )
    assert d_gemini["action"] == "block"
    assert "forge_merge_gate" in d_gemini["reason"]
    emitted_g = TG._emit_gemini(d_gemini)
    assert emitted_g["status"] == "blocked"


@pytest.mark.parametrize("surface", ["ANTIGRAVITY", "CODEX", "OPENCODE", "CLAUDE", "HEADLESS"])
def test_parite_hub_gate_toutes_surfaces(surface, tmp_path, monkeypatch):
    etat = tmp_path / f"vus_hub_{surface}.json"
    monkeypatch.setenv("NOKIDO_PIPELINES_GATE_ETAT", str(etat))
    assert "pipelines" in HG._GOVERNED
    assert "pipelines" in HG._ORDER
    assert HG._DEFAULT_CHECKS["pipelines"] is HG._check_pipelines

    v_ko = asyncio.run(
        HG.resolve(
            "run",
            {"action": "shell", "code": "git cherry-pick tache/antigravity_xyz"},
            agent=surface,
            ring=1,
            checks=_hub_checks_pipelines_seul(),
        )
    )
    assert v_ko.allow is False
    assert "forge_merge_gate" in v_ko.deny_reason()
    assert "[pipeline-incontournable]" in v_ko.deny_reason()

    v_ok = asyncio.run(
        HG.resolve(
            "run",
            {"action": "run_job", "script": "tools/forge_merge_gate.py", "script_args": "--reconcilier abc123"},
            agent=surface,
            ring=1,
            checks=_hub_checks_pipelines_seul(),
        )
    )
    assert v_ok.allow is True


# ---------------------------------------------------------------------------
# 4. Anergie (fenetre depassee / jamais) et CASSE (echecs a chaque invocation)
# ---------------------------------------------------------------------------

def test_pipeline_sans_usage_dans_fenetre_devient_anergique_une_ligne():
    vit = _vitalite_tous_actifs("2026-11-26")
    vit["pipelines"]["reconciliation_merge_gate"]["dernier_succes"] = "2026-11-01"
    vit["pipelines"].pop("veille_url_create_job")

    ev = PG.evaluer_vitalite_pipelines(vitalite=vit, jour="2026-11-26")
    par_id = {it["id"]: it for it in ev["items"]}
    assert par_id["reconciliation_merge_gate"]["statut"] == "ANERGIQUE"
    assert par_id["reconciliation_merge_gate"]["ecart_j"] == 25
    assert par_id["veille_url_create_job"]["statut"] == "ANERGIQUE"
    assert par_id["veille_url_create_job"]["ecart_j"] == -1
    assert par_id["ancrage_lecons"]["statut"] == "ACTIF"

    ligne = PG.ligne_anergie_pipelines(vitalite=vit, jour="2026-11-26")
    assert ligne.startswith("[pipelines] ")
    assert "\n" not in ligne
    assert "reconciliation_merge_gate : ANERGIQUE" in ligne
    assert "veille_url_create_job : ANERGIQUE (jamais)" in ligne
    assert "ancrage_lecons" not in ligne


def test_pipeline_qui_echoue_a_chaque_invocation_devient_casse(tmp_path):
    """Cas prouve : `--impacte` qui echoue a chaque invocation du 10 au 23/11 -> CASSE."""
    vit_path = tmp_path / "vitalite_pipelines.json"
    data = _vitalite_tous_actifs("2026-11-26")
    data["pipelines"].pop("ci_impacte")
    vit_path.write_text(json.dumps(data), encoding="utf-8")

    for jour in ("2026-11-10", "2026-11-17", "2026-11-23"):
        res = PG.enregistrer_invocation("ci_impacte", False, erreur="testmon db locked", jour=jour, vitalite_path=vit_path)
        assert res["ok"] is True

    ev = PG.evaluer_vitalite_pipelines(vitalite_path=vit_path, jour="2026-11-26")
    par_id = {it["id"]: it for it in ev["items"]}
    assert par_id["ci_impacte"]["statut"] == "CASSE"
    assert par_id["ci_impacte"]["echecs_consecutifs"] == 3

    ligne = PG.ligne_anergie_pipelines(vitalite_path=vit_path, jour="2026-11-26")
    assert "\n" not in ligne
    assert "ci_impacte : CASSÉ" in ligne

    PG.enregistrer_invocation("ci_impacte", True, jour="2026-11-26", vitalite_path=vit_path)
    assert PG.ligne_anergie_pipelines(vitalite_path=vit_path, jour="2026-11-26") == ""


def test_chaque_pipeline_du_registre_a_un_enregistreur_reel():
    """Un pipeline sans point d'enregistrement serait ANERGIQUE (jamais) pour toujours, quel que soit
    l'usage de la voie officielle : la ligne de demarrage mentirait et apprendrait a l'ignorer."""
    import re as _re

    ids = [p["id"] for p in PG.charger_registre()["pipelines"]]
    appel = r"(?:_enreg_pipe|_vitalite_pipeline|enregistrer_invocation(?:_si_reel)?)\(\s*[\"']%s[\"']"
    sources = []
    for dossier in ("app", "tools"):
        for f in (ROOT / dossier).glob("*.py"):
            if f.name == "forge_pipelines_gate.py":
                continue
            try:
                sources.append(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
    corpus = "\n".join(sources)
    sans = [pid for pid in ids if not _re.search(appel % _re.escape(pid), corpus)]
    assert not sans, f"pipelines sans enregistreur d'invocation reelle : {sans}"


def test_tous_pipelines_actifs_rend_ligne_vide():
    vit = _vitalite_tous_actifs("2026-11-26")
    assert PG.ligne_anergie_pipelines(vitalite=vit, jour="2026-11-26") == ""


def test_vitalite_illisible_annonce_illisible_sans_faux_anergique(tmp_path):
    p = tmp_path / "vitalite_pipelines.json"
    p.write_text("{corrompu", encoding="utf-8")
    ev = PG.evaluer_vitalite_pipelines(vitalite_path=p, jour="2026-11-26")
    assert ev["etat"] == "ILLISIBLE"
    ligne = PG.ligne_anergie_pipelines(vitalite_path=p, jour="2026-11-26")
    assert "ILLISIBLE" in ligne
    assert "ANERGIQUE" not in ligne
    # Et un enregistrement ne detruit pas le fichier corrompu sans le dire
    res = PG.enregistrer_invocation("ci_impacte", True, jour="2026-11-26", vitalite_path=p)
    assert res["ok"] is False and res["etat"] == "ILLISIBLE"
    assert p.read_text(encoding="utf-8") == "{corrompu"


def test_demarrage_toutes_surfaces_restitue_une_ligne_anergie_et_casse(tmp_path, monkeypatch):
    vit_path = tmp_path / "vitalite_pipelines.json"
    vit = _vitalite_tous_actifs("2026-11-26")
    vit["pipelines"]["ancrage_lecons"]["dernier_succes"] = "2026-10-01"
    vit["pipelines"]["ci_impacte"] = {
        "dernier_succes": "",
        "dernier_appel": "2026-11-23",
        "dernier_etat": "FAIL",
        "invocations_ok": 0,
        "invocations_echec": 4,
        "echecs_consecutifs": 4,
        "derniere_erreur": "rc=2",
    }
    vit_path.write_text(json.dumps(vit), encoding="utf-8")
    monkeypatch.setenv("NOKIDO_PIPELINES_VITALITE", str(vit_path))

    # 1. Surface Claude Code (SessionStart)
    l_claude = CSS.alerte_anergie_pipelines(vitalite_path=vit_path, jour="2026-11-26")
    assert "\n" not in l_claude
    assert "ci_impacte : CASSÉ" in l_claude
    assert "ancrage_lecons : ANERGIQUE" in l_claude

    # 2. Toutes surfaces via introspect
    l_intro = INTRO._anergie_pipelines(vitalite_path=vit_path, jour="2026-11-26")
    assert l_intro == l_claude

    # 3. Memoire de travail commune (proprioception -> AGENTS.md / GEMINI.md / claude_inbox_tick)
    health_dir = tmp_path / "sandbox"
    health_dir.mkdir()
    (health_dir / "health_diagnostic.json").write_text(
        json.dumps({"score": 90, "confiance": 0.95, "gaps": []}), encoding="utf-8"
    )
    monkeypatch.setattr(MEM, "SANDBOX", health_dir)
    entrees, _ = MEM._proprioceptive(limit=4)
    textes = " ".join(e["texte"] for e in entrees)
    assert "ci_impacte : CASSÉ" in textes


def test_ci_local_summary_affiche_anergie_et_enregistre_impacte(tmp_path, monkeypatch, capsys):
    import types
    import ci_local as CI

    vit_path = tmp_path / "vitalite_pipelines.json"
    vit = _vitalite_tous_actifs("2026-11-26")
    vit["pipelines"].pop("ci_impacte")
    vit_path.write_text(json.dumps(vit), encoding="utf-8")
    monkeypatch.setenv("NOKIDO_PIPELINES_VITALITE", str(vit_path))
    monkeypatch.delenv("CI", raising=False)

    monkeypatch.setattr(CI, "_INCONCLUS", [])
    monkeypatch.setattr(CI, "_ONLY", None)
    monkeypatch.setattr(CI, "_charger_vitalite", lambda: {})
    monkeypatch.setattr(CI, "_maj_vitalite", lambda res, reg, jour: reg)
    monkeypatch.setattr(CI, "_anergiques", lambda reg, jour: [])
    monkeypatch.setattr(CI, "_VITALITE_ETAT", "LU")
    monkeypatch.setattr(CI, "_VITALITE_FRAICHEUR", "FRESH")
    monkeypatch.setattr(CI, "_VITALITE_PERIMETRE", "FULL")
    monkeypatch.setattr(CI, "_ecrire_ci_proof", lambda *a, **k: None)

    args = types.SimpleNamespace(impacte=True)
    rc = CI._summary([("pytest (suite pure)", False)], partiel=True, args=args)
    assert rc == 1
    out = capsys.readouterr().out
    assert "[pipelines]" in out
    assert "ci_impacte : CASSÉ" in out
    data = json.loads(vit_path.read_text(encoding="utf-8"))
    assert data["pipelines"]["ci_impacte"]["echecs_consecutifs"] == 1
    assert data["pipelines"]["ci_impacte"]["invocations_ok"] == 0


def test_nouveau_module_respecte_anatomie_et_racine_donnees():
    import forge_module_census as CENSUS
    from test_cliquet_racine_donnees_nr import derive_de_file

    src = (ROOT / "app" / "forge_pipelines_gate.py").read_text(encoding="utf-8")
    assert not derive_de_file(src), "forge_pipelines_gate.py doit passer par forge_db_path.racine_donnees()"
    org = CENSUS.organ("forge_pipelines_gate", "forge_pipelines_gate.py", "app/forge_pipelines_gate.py")
    assert org == "Immunitaire (firewall/garde)", f"organe inattendu: {org}"
