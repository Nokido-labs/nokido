"""NR — sonde d'interface ACTIVE branchee sur le corps (consigne N10, owner 23/11).

Question owner : « pourquoi Nokido ne se rend pas compte que ca bug ? ». Mesure du 23/11 : `/hub` rendait 200 avec
40 `EvalError`, `/ctf/` rendait 200 et figeait le navigateur, et la campagne lancee a la main s'est FIGEE 30 min
faute de delai par page. Ce NR verrouille les quatre contrats :
  1. page a erreur console -> ROUGE (le 200 du transport ne vaut pas sante) ;
  2. page figee -> RENDU_FIGE sous un delai DUR, et la page suivante est quand meme sondee ;
  3. verdict perime -> STALE, jamais sain, meme si le fichier disait VERT ;
  4. rouge -> alerte au canal existant (`forge_critical_events.alerter_owner`), avec la page et l'erreur.
Plus deux cablages : le diagnostic consomme la sonde dans `run_cycle`, et le circadien la planifie.
Aucun navigateur, aucun reseau : les pages sont des doubles.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools"), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_ui_campaign as ui  # noqa: E402
import forge_health_diagnostic as hd  # noqa: E402


class _Msg:
    def __init__(self, texte):
        self.type, self.text, self.location = "error", texte, {}


class _Rep:
    def __init__(self, status):
        self.status = status


class _Page:
    """Double minimal d'une page Playwright : `on`, `goto`, `evaluate`, `close`."""

    def __init__(self, comportement):
        self.comportement = comportement
        self.ecouteurs: dict = {}
        self.fermee = False

    def on(self, evt, cb):
        self.ecouteurs.setdefault(evt, []).append(cb)

    async def goto(self, url, wait_until=None, timeout=None):
        if self.comportement == "fige":
            await asyncio.sleep(3600)          # thread principal bloque : rien ne rend la main
        if self.comportement == "erreur":
            for cb in self.ecouteurs.get("console", []):
                cb(_Msg("EvalError: Refused to evaluate a string as JavaScript"))
        return _Rep(200)

    async def evaluate(self, js, *a):
        return 1

    async def wait_for_timeout(self, ms):
        return None

    async def close(self):
        self.fermee = True


def _ouvreur(table):
    async def ouvrir(path):
        return _Page(table.get(path, "sain"))
    return ouvrir


def test_page_a_erreur_console_est_rouge():
    res = asyncio.run(ui.sonder(["/hub"], _ouvreur({"/hub": "erreur"}), delai_s=2.0))
    p = res["pages"][0]
    assert p["route"] == "/hub" and p["statut"] == 200
    assert p["verdict"] == "ERREUR_CONSOLE", p
    assert any("EvalError" in e for e in p["erreurs"])
    assert res["verdict"] == "ROUGE" and res["rouges"] == ["/hub"]


def test_page_figee_rend_rendu_fige_sans_bloquer_la_suite():
    t0 = time.monotonic()
    res = asyncio.run(ui.sonder(["/ctf/", "/vitals"], _ouvreur({"/ctf/": "fige"}), delai_s=0.3))
    assert time.monotonic() - t0 < 5, "le delai par page n'est pas DUR"
    par = {p["route"]: p for p in res["pages"]}
    assert par["/ctf/"]["verdict"] == "RENDU_FIGE"
    assert par["/vitals"]["verdict"] == "OK", "la page suivante doit etre sondee malgre le gel"
    assert res["verdict"] == "ROUGE" and res["rouges"] == ["/ctf/"]


def test_pages_canoniques_lecture_seule():
    pages = ui.pages_sonde()
    assert "/hub" in pages and "/ctf/" in pages
    assert not any("logout" in p for p in pages)
    assert len(pages) == len(set(pages))


def test_verdict_perime_est_stale_jamais_sain(tmp_path):
    f = tmp_path / "sonde_interface.json"
    vieux = time.time() - (hd.SONDE_FRAICHEUR_H + 1) * 3600
    f.write_text(json.dumps({"ts": vieux, "verdict": "VERT", "pages": [], "rouges": []}), encoding="utf-8")
    s = hd.audit_sonde_interface(chemin=f)
    assert s["etat"] == "STALE", s
    assert not hd.sonde_saine(s)
    # absent et illisible ne sont pas sains non plus
    assert hd.audit_sonde_interface(chemin=tmp_path / "absent.json")["etat"] == "ABSENT"
    (tmp_path / "casse.json").write_text("{", encoding="utf-8")
    assert hd.audit_sonde_interface(chemin=tmp_path / "casse.json")["etat"] == "ILLISIBLE"
    # frais et vert : seul cas sain
    f.write_text(json.dumps({"ts": time.time(), "verdict": "VERT", "pages": [], "rouges": []}), encoding="utf-8")
    assert hd.sonde_saine(hd.audit_sonde_interface(chemin=f))


def test_rouge_emet_une_alerte_avec_page_et_erreur(tmp_path, monkeypatch):
    import forge_critical_events as ce

    emises = []
    monkeypatch.setattr(ce, "alerter_owner",
                        lambda sujet, gravite, detail, emetteur="?", maintenant=None:
                        emises.append((sujet, gravite, detail, emetteur)) or "emise")
    f = tmp_path / "sonde_interface.json"
    f.write_text(json.dumps({"ts": time.time(), "verdict": "ROUGE", "rouges": ["/hub"], "pages": [
        {"route": "/hub", "statut": 200, "verdict": "ERREUR_CONSOLE", "erreurs": ["EvalError: x"]},
        {"route": "/vitals", "statut": 200, "verdict": "OK", "erreurs": []}]}), encoding="utf-8")
    s = hd.audit_sonde_interface(chemin=f)
    assert s["etat"] == "ROUGE"
    rendus = hd.alerter_sonde_interface(s)
    assert len(emises) == 1, emises
    sujet, gravite, detail, emetteur = emises[0]
    assert "/hub" in sujet and "/hub" in detail and "EvalError" in detail
    assert gravite in ("error", "high", "critical")
    assert rendus == {"/hub": "emise"}


def test_perime_alerte_aussi(tmp_path, monkeypatch):
    import forge_critical_events as ce

    emises = []
    monkeypatch.setattr(ce, "alerter_owner",
                        lambda sujet, gravite, detail, emetteur="?", maintenant=None:
                        emises.append(sujet) or "emise")
    s = hd.audit_sonde_interface(chemin=tmp_path / "absent.json")
    hd.alerter_sonde_interface(s)
    assert emises and "sonde_ui" in emises[0]


def test_cablages_diagnostic_et_circadien():
    src = (RACINE / "app" / "forge_health_diagnostic.py").read_text(encoding="utf-8")
    corps = src.split("def run_cycle", 1)[1].split("\ndef ", 1)[0]
    assert "audit_sonde_interface()" in corps and "alerter_sonde_interface(" in corps
    sup = (RACINE / "proxy_deno" / "core" / "supervisor.ts").read_text(encoding="utf-8")
    nrem1 = sup.split('if (phase === "NREM1")', 1)[1].split('if (phase === "NREM3")', 1)[0]
    assert "forge_ui_campaign.py" in nrem1 and "--sonde" in nrem1
