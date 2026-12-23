"""NR -- un job detache passe par la MEME admission, quelle que soit la voie (16/10).

RED ecrit par Claude, trou signale par claude.ai (chantier A, inventaire Hamilton) et
VERIFIE sur alpha c781664df : la voie MCP `run action=run_job` (forge_mcp_registry
~L4005-4060) deduit une lane par defaut (`auto:<fichier>`), appelle
`forge_lane_admission.check_ressources(heavy=True)` (FAIL-CLOSED, anti-embolie du
2026-08-02) hors de la boucle, puis refuse une lane occupee. La voie REST
`POST /admin/run_job` (nokido_hub.admin_run_job) passe bien par `launch_job` mais ne
fait AUCUN des trois : un job lourd lance par REST sur une machine a 96 % de RAM
n'est pas refuse, et deux lancements du meme travail s'empilent.

Le controle vit dans l'organe qui lance (forge_job_runner), appele par les DEUX
voies : un garde qu'on franchit en changeant de porte ne garde rien.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
HUB = RACINE / "tools" / "nokido_hub.py"
REGISTRE = RACINE / "app" / "forge_mcp_registry.py"


def _modules():
    jr = importlib.import_module("nokido_agent.app.forge_job_runner")
    la = importlib.import_module("nokido_agent.app.forge_lane_admission")
    if not hasattr(jr, "admettre_lancement"):
        pytest.fail("forge_job_runner.admettre_lancement absent : l'admission vit encore dans un seul appelant")
    return jr, la


def _admettre(monkeypatch, ressources=None, occupee=None, **kw):
    jr, la = _modules()
    monkeypatch.setattr(la, "check_ressources", lambda heavy=True: ressources or {"ok": True})
    monkeypatch.setattr(la, "current", lambda lane: occupee)
    # 09/12 : hermetique -- une CI reelle sur le poste (ci_local.py vivant) refusait ici tout lancement.
    monkeypatch.setattr(la, "ci_en_cours", lambda *a, **k: None, raising=False)
    return jr.admettre_lancement(**kw)


def test_la_lane_par_defaut_porte_le_nom_du_fichier(monkeypatch):
    v = _admettre(monkeypatch, script="C:/tmp/x/mesure.py", online=False, lane="")
    assert v["ok"] is True and v["lane"] == "auto:mesure.py", v
    v = _admettre(monkeypatch, script="C:/tmp/x/mesure.py", online=True, lane="")
    assert v["lane"] == "auto:mesure.py@online", v
    v = _admettre(monkeypatch, script="C:/tmp/x/mesure.py", online=False, lane="gpu8091")
    assert v["lane"] == "gpu8091", v


def test_une_machine_saturee_refuse_le_lancement(monkeypatch):
    v = _admettre(monkeypatch, ressources={"ok": False, "reason": "RISQUE EMBOLIE", "freed_gb": 0.0},
                  script="C:/tmp/x/lourd.py", online=False, lane="")
    assert v["ok"] is False and v.get("admit") is False, v
    assert "EMBOLIE" in str(v.get("reason")), v


def test_le_refus_dit_de_ne_pas_passer_par_la_fenetre(monkeypatch):
    """Owner 26/10 : un refus RAM a ete contourne par un pytest « de 15 s » en appel direct. Le message du refus,
    lu par TOUS les appelants (Claude, AGY, Codex...), dit que ce detour est interdit -- pas seulement une memoire."""
    v = _admettre(monkeypatch, ressources={"ok": False, "reason": "RISQUE EMBOLIE", "freed_gb": 0.0},
                  script="C:/tmp/x/lourd.py", online=False, lane="")
    assert "jamais" in v["react"].lower() and "appel direct" in v["react"], v


def test_une_lane_occupee_refuse_le_lancement(monkeypatch):
    v = _admettre(monkeypatch, occupee={"holder": "job_autre"},
                  script="C:/tmp/x/lourd.py", online=False, lane="")
    assert v["ok"] is False and v.get("busy_by") == "job_autre", v


def test_la_lane_est_rendue_a_la_fin_du_job(monkeypatch, tmp_path):
    """launch_job enregistre la lane sans prendre de bail ; la voie MCP le prend puis le rend par un
    veilleur asyncio. Une route qui prend le bail sans le rendre bloque le meme travail 2 h (TTL)."""
    import asyncio

    jr, la = _modules()
    rendus = []
    monkeypatch.setattr(jr, "JOBS_DIR", tmp_path)
    monkeypatch.setattr(la, "release", lambda lane, jid: rendus.append((lane, jid)))
    (tmp_path / "job_x.rc").write_text("0", encoding="utf-8")
    asyncio.run(jr.liberer_lane_a_la_fin("job_x", "auto:x.py", pas_s=0.01))
    assert rendus == [("auto:x.py", "job_x")], rendus


def _arbre(chemin: Path) -> ast.Module:
    return ast.parse(chemin.read_text(encoding="utf-8-sig"))


def _fonction(arbre: ast.AST, nom: str):
    for n in ast.walk(arbre):
        if isinstance(n, (ast.AsyncFunctionDef, ast.FunctionDef)) and n.name == nom:
            return n
    raise LookupError("fonction %s introuvable : la forme du fichier a change" % nom)


def _nom(f: ast.AST) -> str:
    return f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")


def _admissions_hors_boucle(noeud: ast.AST, admissions: set) -> list:
    """Appels `to_thread(<admission>, ...)` : liste des arguments suivant l'admission (CI-HERM-SOURCE-002 : AST,
    jamais une sous-chaine du source)."""
    return [n.args[1:] for n in ast.walk(noeud)
            if isinstance(n, ast.Call) and _nom(n.func) == "to_thread" and n.args
            and isinstance(n.args[0], ast.Name) and n.args[0].id in admissions]


def _lit_rss_cap(args: list) -> bool:
    """Le 5e argument de l'admission (4e apres elle) lit `rss_cap_mb`."""
    if len(args) < 4:
        return False
    return any((isinstance(x, ast.Constant) and x.value == "rss_cap_mb")
               or (isinstance(x, ast.Name) and x.id == "rss_cap_mb") for x in ast.walk(args[3]))


def test_la_route_rest_passe_par_l_admission_hors_de_la_boucle():
    corps = _fonction(_arbre(HUB), "admin_run_job")
    # check_ressources mesure et libere : appele en direct, il a fige la boucle du hub 567 s en 7 jours.
    appels = _admissions_hors_boucle(corps, {"admettre_lancement"})
    assert len(appels) == 1, "POST /admin/run_job doit admettre une fois, hors de la boucle (asyncio.to_thread)"
    appeles = {_nom(n.func) for n in ast.walk(corps) if isinstance(n, ast.Call)}
    assert "veiller_liberation" in appeles and "_lane_acq" in appeles, \
        "la route REST doit prendre le bail de lane ET le rendre a la fin du job"
    # CI-RAM-ADMISSION-004 (owner 10/12) : le poids declare du job (rss_cap_mb) atteint l'admission.
    assert _lit_rss_cap(appels[0]), "POST /admin/run_job admet sans le poids declare (rss_cap_mb)"


def test_la_voie_mcp_appelle_la_meme_admission():
    arbre = _arbre(REGISTRE)
    importe = [n for n in ast.walk(arbre) if isinstance(n, ast.ImportFrom) and (n.module or "").endswith("forge_job_runner")
               and any(a.name == "admettre_lancement" and a.asname == "_admettre" for a in n.names)]
    assert importe, "la voie MCP garde sa propre copie du controle : deux admissions divergeront"
    # CI-RAM-ADMISSION-004 (owner 10/12) : meme poids declare sur la voie MCP que sur la voie REST.
    appels = _admissions_hors_boucle(arbre, {"_admettre"})
    assert len(appels) == 1 and _lit_rss_cap(appels[0]), "la voie MCP run_job admet sans le poids declare (rss_cap_mb)"


def test_les_gardes_de_cablage_mordent():
    sans = ast.parse("async def h():\n    await asyncio.to_thread(admettre_lancement, s, o, lane)\n")
    appels = _admissions_hors_boucle(sans, {"admettre_lancement"})
    assert len(appels) == 1 and not _lit_rss_cap(appels[0])
    direct = ast.parse("async def h():\n    admettre_lancement(s, o, lane, params['rss_cap_mb'])\n")
    assert _admissions_hors_boucle(direct, {"admettre_lancement"}) == []
