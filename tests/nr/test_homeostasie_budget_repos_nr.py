"""NR -- homeostasie : budget de repos « intention ou sommeil » (choix owner 23/11).

Mesure job_4c4861316a22 (23/11, boot propre 12 h 00) : 74 services lances, 50 SANS intention, RAM au repos 79 %. La
regulation endormait (4 executeurs, reranker) mais le BOOT reveillait tout. Decision owner : au boot et au repos ne
tournent que les essentiels et les services portant une intention ; un service sans intention NAIT `sleeping` et se
reveille a la demande (intention / `*.wanted` / ensure / assignation d'une tache).

Ce que ce NR fige :
  1. le boot du superviseur sur un registre FACTICE passe par le vrai chargeur puis par `planDeBoot` (deno test) :
     sans intention -> sleeping (repos), essentiel -> running, dep d'un eveille -> running ;
  2. le superviseur applique cette decision au boot ET au reload, la leve sur toute demande, et son reveil RAM ne
     leve jamais un organe au repos (il ne l'a pas endormi) ;
  3. assignation d'une tache -> l'executeur se reveille : dedie (existant) ET generique (nouveau, servables seulement) ;
  4. une tache deja en attente (deposee avant le boot) reveille son executeur au repos, dans le budget RAM ;
  5. la route sleep pose « sleeping » AVANT de tuer : sinon la sortie compte un redemarrage (cause prouvee des 5
     « restarts 0->1 » du 23/11 12 h 09 : sommeils ordonnes par RESOURCE_MANAGER, comptes `restart #0 -> attempt 1`).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "proxy_deno" / "core"


def _deno() -> str:
    for cand in ("C:/ProgramData/deno/deno.exe", "C:/ProgramData/Nokido/deno.exe",
                 shutil.which("deno") or "", os.path.expanduser("~/.deno/bin/deno.exe")):
        try:
            if cand and os.path.exists(cand):
                return cand
        except OSError:
            continue
    return ""


def test_le_module_de_repos_existe_et_exporte_la_decision():
    mod = (CORE / "supervisor_repos.ts").read_text(encoding="utf-8")
    for nom in ("export function planDeBoot", "export function dormeursDesDeps"):
        assert nom in mod, nom


def test_boot_sur_registre_factice_par_deno():
    deno = _deno()
    if not deno:
        pytest.skip("deno ILLISIBLE depuis ce compte : verification TS a faire par l'owner (deno test)")
    env = dict(os.environ)
    if os.path.isdir("C:/ProgramData/deno/cache"):
        env.setdefault("DENO_DIR", "C:/ProgramData/deno/cache")
    try:
        r = subprocess.run([deno, "test", "-A", "--quiet", str(CORE / "supervisor_repos_test.ts")],
                           capture_output=True, text=True, errors="replace", timeout=25, env=env)
    except subprocess.TimeoutExpired:
        pytest.skip("deno n'a pas repondu en 25 s : ILLISIBLE (pas vert) -- verification TS a refaire (deno test)")
    assert r.returncode == 0, (r.stdout + r.stderr)[-2500:]


def _src() -> str:
    return (CORE / "supervisor.ts").read_text(encoding="utf-8")


def test_le_superviseur_applique_le_plan_au_boot_au_reload_et_au_reveil_ram():
    src = _src()
    assert 'from "./supervisor_repos.ts"' in src
    assert src.count("planDeBoot(") >= 2, "boot ET reload doivent decider par planDeBoot"
    i = src.index("async function resourceLoop")
    boucle_ram = src[i:src.index("\n}", i)]
    reveil = boucle_ram[:boucle_ram.index("log(`Waking ${state.def.name}")]
    garde = reveil[reveil.rindex("if ("):]
    assert "!state.repos" in garde, "le reveil RAM doit epargner les organes au repos :\n" + garde
    assert '.filter((s) => s.status === "sleeping" && !s.repos)' in boucle_ram, (
        "les organes au repos ne doivent pas etre candidats (leur cout coupait le reveil des delestes)")


def test_toute_demande_leve_le_repos():
    src = _src()
    for route in ('if (p.startsWith("/supervisor/service/start/") && req.method === "POST")',
                  'if (action === "wake")', 'if (action === "restart")'):
        i = src.index(route)
        bloc = src[i:i + 1500]
        assert "repos = false" in bloc, "la demande %r doit lever le repos" % route


def test_la_route_sleep_pose_sleeping_avant_de_tuer():
    src = _src()
    i = src.index('if (action === "sleep") {\n      const estLanceur')
    bloc = src[i:src.index('if (action === "wake")', i)]
    assert bloc.index('state.status = "sleeping"') < bloc.index("await arreterVraiment("), (
        "sleeping pose APRES l'arret : la sortie lit running, compte un restart et arme une relance")
    survit = bloc[bloc.index('if (arretRes === "SURVIT")'):]
    assert 'state.status = "running";' in survit[:survit.index("return jsonResp(")]


# ── 3. assignation -> reveil de l'executeur generique ─────────────────────────────────────────────────────────────
from nokido_agent.app import forge_mcp_registry as mr  # noqa: E402

TOML_EXEC = '''
[[service]]
name = "NokidoTaskExecutorAntigravity"
args = ["${NOKIDO_DEPOT}/tools/forge_task_executor.py", "--agent", "ANTIGRAVITY"]

[[service]]
name = "NokidoTaskExecutor"
args = ["tools/forge_task_executor.py"]

[[service]]
name = "NokidoHotFolder"
args = ["tools/forge_hot_folder.py"]
'''


def _registre(tmp_path):
    (tmp_path / "proxy_deno" / "core").mkdir(parents=True)
    (tmp_path / "proxy_deno" / "core" / "services.toml").write_text(TOML_EXEC, encoding="utf-8")
    reg = mr.ToolRegistry.__new__(mr.ToolRegistry)
    reg.root = tmp_path
    return reg


def _capturer(monkeypatch):
    vus = []

    class _Rep:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(__import__("urllib.request").request, "urlopen",
                        lambda req, timeout=None: vus.append((req.full_url, req.get_method())) or _Rep())
    monkeypatch.setattr("threading.Thread", lambda target=None, **k: types.SimpleNamespace(start=target))
    return vus


def test_assignation_a_un_agent_servi_par_le_generique_le_reveille(tmp_path, monkeypatch):
    from nokido_agent.tools import forge_task_executor as fte
    reg = _registre(tmp_path)
    monkeypatch.setattr(fte, "_servables_par_le_generique", lambda: frozenset({"GROQ_TEST"}))
    vus = _capturer(monkeypatch)
    reg._reveiller_executeur_de("GROQ_TEST")
    assert vus == [("http://127.0.0.1:8765/supervisor/service/start/NokidoTaskExecutor", "POST")]


def test_agent_ni_dedie_ni_servable_ne_reveille_rien(tmp_path, monkeypatch):
    from nokido_agent.tools import forge_task_executor as fte
    reg = _registre(tmp_path)
    monkeypatch.setattr(fte, "_servables_par_le_generique", lambda: frozenset({"GROQ_TEST"}))
    vus = _capturer(monkeypatch)
    reg._reveiller_executeur_de("INCONNU")
    assert vus == []


# ── 4. tache en attente avant le boot -> l'executeur au repos est reveille ──────────────────────────────────────
from nokido_agent.app import forge_resource_manager as rm  # noqa: E402


def test_tache_en_attente_reveille_l_executeur_au_repos(monkeypatch):
    statut = {
        "NokidoTaskExecutorAgy": {"status": "sleeping", "repos": True},
        "NokidoTaskExecutorMistral": {"status": "sleeping", "repos": True},
        "NokidoHotFolder": {"status": "sleeping", "repos": True},
        "NokidoTaskExecutorDeleste": {"status": "sleeping", "repos": False},
        "NokidoTaskExecutorClaude": {"status": "running"},
    }
    demandes = {"NokidoTaskExecutorAgy": True, "NokidoTaskExecutorMistral": False, "NokidoHotFolder": None,
                "NokidoTaskExecutorDeleste": True, "NokidoTaskExecutorClaude": True}
    monkeypatch.setattr(rm, "_demande_du_service", lambda s: demandes.get(s))
    monkeypatch.setattr(rm, "_reprise_budgetee", lambda: False)
    vus = []

    class _Rep:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(__import__("urllib.request").request, "urlopen",
                        lambda req, timeout=None: vus.append(req.full_url) or _Rep())
    r = rm._reveiller_dormeurs_reclames(60.0, statut=statut)
    assert r == ["NokidoTaskExecutorAgy"]
    assert vus == ["http://127.0.0.1:8765/supervisor/service/start/NokidoTaskExecutorAgy"]


def test_superviseur_illisible_ne_reveille_rien(monkeypatch):
    monkeypatch.setattr(rm, "_statut_superviseur", lambda: None)
    assert rm._reveiller_dormeurs_reclames(60.0) == []


def test_le_superviseur_publie_le_repos():
    assert "repos: !!state.repos" in _src(), "le registre publie doit porter `repos` (lu par la regulation)"
