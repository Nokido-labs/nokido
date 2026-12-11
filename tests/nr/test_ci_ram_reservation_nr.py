"""NR CI-RAM-RESERVE-001 / SHARD-002 / REPRISE-003 / ADMISSION-004 (matrice CI/CD, lot CI-1 du 09/12).

Hermetique : aucun service, aucune mesure reelle, aucun pytest enfant.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "tools", ROOT / "app", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ci_local as ci  # noqa: E402

rm = importlib.import_module("nokido_agent.app.forge_resource_manager")
er = importlib.import_module("nokido_agent.app.forge_embed_router")
jr = importlib.import_module("nokido_agent.app.forge_job_runner")


# ---- RESERVE-001 / SHARD-002 : ci_local demande avant de lancer ------------

def _regulateur(libre_go, demandes):
    def reserver(besoin, mini):
        demandes.append((round(besoin, 2), round(mini, 2)))
        return {"ok": libre_go >= mini, "libre_go": libre_go}
    return reserver


def test_reservation_obtenue_garde_les_shards():
    demandes = []
    n, res = ci._reserver_ram_suite(2, reserver=_regulateur(10.0, demandes))
    assert n == 2 and res["ok"] is True
    un = ci._SHARD_BUDGET_GO + ci._SHARD_MARGE_GO
    assert demandes == [(round(un + ci._SHARD_BUDGET_GO, 2), round(un, 2))]


def test_reservation_partielle_replie_sur_un_shard_en_un_appel():
    demandes = []
    n, _ = ci._reserver_ram_suite(2, reserver=_regulateur(5.0, demandes))
    assert n == 1 and len(demandes) == 1


def test_un_shard_ne_tient_pas_rend_zero():
    n, res = ci._reserver_ram_suite(2, reserver=_regulateur(2.0, []))
    assert n == 0 and res["ok"] is False


@pytest.mark.parametrize("libre,attendu", [(64.0, True), (0.5, False)])
def test_hub_injoignable_mesure_sans_levier(monkeypatch, libre, attendu):
    import psutil

    monkeypatch.setattr(ci, "_injecter_jeton_sujet_ci", lambda **k: None)
    monkeypatch.setattr(rm, "demander_reservation_ci", lambda *a, **k: {"ok": False, "error": "HUB(x)"})
    monkeypatch.setattr(psutil, "virtual_memory", lambda: type("V", (), {"available": libre * 2 ** 30})())
    res = ci._demander_reservation_hub(6.7, 4.1)
    assert res["ok"] is attendu and res["etat"] == "REGULATION_INDISPONIBLE" and not res.get("tient")


def test_le_hub_execute_la_reservation_et_garde_les_intentions(corps):
    code, res, _ = rm.decider_demande_deleguee(
        "CI_REFERENCE", 2, {"reservation_ci": {"action": "reserver", "besoin_go": 6.7, "besoin_min_go": 4.1}})
    assert code == 200 and res["ok"] is True and res["tient"] is True and "endormis" not in res
    assert corps["reveil"] == []
    code, res, _ = rm.decider_demande_deleguee("CI_REFERENCE", 2, {"reservation_ci": {"action": "rendre"}})
    assert code == 200 and corps["reveil"] == corps["dort"]
    assert (corps["dir"] / "embed.wanted").exists()


def test_le_hub_refuse_un_demandeur_non_fiable(corps):
    code, _, _ = rm.decider_demande_deleguee("x", 4, {"reservation_ci": {"action": "rendre"}})
    assert code == 403 and corps["dort"] == []


def test_un_seul_sommeil_quand_seul_le_minimum_tient(corps):
    res = rm.reserver_ram_ci(20.0, besoin_min_go=8.0)
    assert res["ok"] is True and len(corps["dort"]) == 2 and corps["reveil"] == []


# ---- levier embed/rerank sous reservation -----------------------------------

@pytest.fixture
def corps(tmp_path, monkeypatch):
    """Corps factice : la RAM libre monte de 3 Go quand un service dort."""
    etat = {"libre": 3.0, "dort": [], "reveil": [], "vivants": {"NokidoLlamaEmbed", "NokidoLlamaReranker"}}
    monkeypatch.setenv("NOKIDO_CI_RESA_PATH", str(tmp_path / "ci_ram_reservation.json"))
    monkeypatch.setattr(er, "SANDBOX_INTENTIONS", str(tmp_path))
    monkeypatch.setattr(er, "_WANT_TS", {})
    arbitre = importlib.import_module("nokido_agent.app.forge_pillar_arbiter")
    monkeypatch.setattr(arbitre, "reclamer", lambda *a, **k: {"accorde": True})  # ni etat ni journal reels
    monkeypatch.setattr(rm, "_audit_lifecycle", lambda *a, **k: None)
    monkeypatch.setattr(rm, "_free_now", lambda: etat["libre"])
    monkeypatch.setattr(rm, "_attendre_restitution", lambda: None)
    monkeypatch.setattr(rm, "endormir_executeurs_inactifs", lambda *a, **k: [])
    monkeypatch.setattr(rm, "_service_est_vivant", lambda s: s in etat["vivants"])

    def dormir(s):
        etat["dort"].append(s)
        etat["libre"] += 3.0
        return True, "ok"

    monkeypatch.setattr(rm, "_sleep_service_verdict", dormir)
    monkeypatch.setattr(rm, "_wake_service", lambda s: etat["reveil"].append(s) or True)
    (tmp_path / "embed.wanted").write_text("travail", encoding="utf-8")
    etat["dir"] = tmp_path
    return etat


def test_embed_endormi_puis_rendu(corps):
    res = rm.reserver_ram_ci(5.0)
    assert res["ok"] is True and corps["dort"] == ["NokidoLlamaEmbed"]
    assert not (corps["dir"] / "embed.wanted").exists()
    rm.rendre_ram_ci(res)
    assert corps["reveil"] == ["NokidoLlamaEmbed"]
    assert (corps["dir"] / "embed.wanted").read_text(encoding="utf-8") == "travail"
    assert rm.reservation_ci_active() is None


def test_intention_non_reposee_pendant_la_reservation(corps, caplog):
    res = rm.reserver_ram_ci(5.0)
    assert er.declare_wanted("embed.wanted", 0.0, "client") is False
    assert not (corps["dir"] / "embed.wanted").exists()
    assert "dense indisponible" in caplog.text
    rm.rendre_ram_ci(res)
    assert er.declare_wanted("embed.wanted", 0.0, "client") is True


def test_ram_suffisante_ne_touche_a_rien(corps):
    corps["libre"] = 9.0
    res = rm.reserver_ram_ci(5.0)
    assert res["ok"] is True and corps["dort"] == [] and (corps["dir"] / "embed.wanted").exists()


def test_service_deja_endormi_n_est_pas_reveille(corps):
    corps["vivants"] = set()
    res = rm.reserver_ram_ci(5.0)
    rm.rendre_ram_ci(res)
    assert res["ok"] is False and corps["dort"] == [] and corps["reveil"] == []


def test_reservation_impossible_rend_tout_de_suite(corps):
    res = rm.reserver_ram_ci(20.0)
    assert res["ok"] is False
    assert corps["dort"] and sorted(corps["reveil"]) == sorted(corps["dort"])
    assert (corps["dir"] / "embed.wanted").exists() and rm.reservation_ci_active() is None


# ---- REPRISE-003 -------------------------------------------------------------

_JUNIT_OK = '<testsuite tests="1" failures="0" errors="0"><testcase classname="a" name="t"/></testsuite>'


def _lanceur(scenario, appels):
    """`scenario[i]` = liste des (rc, ecrit_junit) successifs du bloc i."""
    def run(nom, cmd, blocking, env=None, cwd=None, veilleur=None):
        i = int(nom.split("bloc ")[1].split("/")[0])
        rc, junit = scenario[i].pop(0)
        appels.append(i)
        if junit:
            chemin = [c for c in cmd if c.startswith("--junitxml=")][0].split("=", 1)[1]
            Path(chemin).write_text(_JUNIT_OK, encoding="utf-8")
        run.par_nom[nom] = {"rc": rc, "sortie": ""}
        return nom, rc == 0

    run.par_nom = {}
    return run


def _lancer(tmp_path, scenario, appels):
    return ci._lancer_blocs_suite_pure(
        tmp_path, [["tests/a.py"], ["tests/b.py"]], tmp_path, str(tmp_path / "bt"), [], {},
        run=_lanceur(scenario, appels), timeout=0)


def test_bloc_tue_sans_budget_non_relance(tmp_path, monkeypatch):
    monkeypatch.setattr(ci, "_libre_suffit_un_shard", lambda: False)
    appels = []
    r = _lancer(tmp_path, {1: [(0, True)], 2: [(137, False)]}, appels)
    assert appels == [1, 2] and r["reprises"] == {"bloc 2/2": "NON_MESURE"}


def test_bloc_tue_relance_seul_une_fois_echec_conserve(tmp_path, monkeypatch):
    monkeypatch.setattr(ci, "_libre_suffit_un_shard", lambda: True)
    appels = []
    r = _lancer(tmp_path, {1: [(0, True)], 2: [(137, False), (0, True)]}, appels)
    assert appels == [1, 2, 2]
    assert r["reprises"] == {"bloc 2/2": "PASS"}
    assert r["blocs"]["bloc 2/2"] != "PASS" and r["verdict"] is False


def test_bloc_rouge_ordinaire_jamais_relance(tmp_path):
    appels = []
    r = _lancer(tmp_path, {1: [(0, True)], 2: [(1, True)]}, appels)
    assert appels == [1, 2] and r["reprises"] == {}


# ---- ADMISSION-004 -----------------------------------------------------------

def _admission(monkeypatch, pct, dispo):
    class _La:
        def current(self, lane):
            return None

        def check_ressources(self, heavy=True, lane=None):
            return {"ok": False, "reason": "RISQUE EMBOLIE RAM"}

    monkeypatch.setattr(jr, "_la_module", lambda: _La())
    monkeypatch.setattr(jr, "_ram_instant", lambda: (pct, dispo))


def test_job_leger_declare_admis_a_87_pct(monkeypatch, tmp_path):
    _admission(monkeypatch, 87.0, 3.9)
    r = jr.admettre_lancement(str(tmp_path / "j.py"), rss_cap_mb=200)
    assert r["ok"] is True and r["poids"]["rss_max_mb"] == 200


def test_job_lourd_declare_refuse(monkeypatch, tmp_path):
    _admission(monkeypatch, 87.0, 3.9)
    assert jr.admettre_lancement(str(tmp_path / "j.py"), rss_cap_mb=6000)["ok"] is False

