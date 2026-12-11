# -*- coding: utf-8 -*-
"""NR -- la TUI vitrine (owner 08/12) : un bandeau en push, 7 commandes, un panneau de resultat.

Hermetique : hub FACTICE (aucun reseau, aucune base), consignes dans tmp_path. Le rendu est lu par la sonde
`forge_tui_sonde.texte_rendu`, comme sur un vrai ecran.
"""
from __future__ import annotations

import asyncio
import json
import queue
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

pytest.importorskip("textual")
import forge_tui_sonde as SONDE  # noqa: E402
import forge_tui_textual as TUI  # noqa: E402

COMMANDES = ["/corps", "/taches", "/quotas", "/demande", "/cherche", "/debat", "/decisions"]


def _ressources() -> dict:
    return {
        "nokido://corps": {"etat": "FRAIS", "diagnostic": "FRAIS", "score": 82, "confiance": 0.9,
                           "hormones": [{"hormone": "cortisol", "niveau": 0.4, "source": "foie",
                                         "raison": "disque plein"}]},
        "nokido://taches": {"etat": "FRAIS", "transitions": [], "taches": [
            {"job_id": "job_a", "agent": "AGY", "status": "running", "depend_de": None},
            {"job_id": "job_b", "agent": "CLAUDE", "status": "pending", "depend_de": None},
            {"job_id": "job_h", "agent": "AGY", "status": "needs_human", "depend_de": None}]},
        "nokido://abonnements": {"etat": "FRAIS", "surfaces": [
            {"surface": "deepseek", "etat": "a_sec", "exclu_jusqu_au": None, "source": "x"}]},
    }


class HubFactice:
    def __init__(self, ressources=None, push=True):
        self.ressources = _ressources() if ressources is None else ressources
        self.push = push
        self.trames: queue.Queue = queue.Queue()
        self.appels: list = []

    def lire(self, uri):
        if uri not in self.ressources:
            return {"etat": "ABSENT"}
        return json.loads(json.dumps(self.ressources[uri]))

    def ecouter(self, uris, stop):
        if not self.push:
            raise TUI.PushIndisponible("refus factice")
        yield "data: " + json.dumps({"method": "notifications/subscriptions/acknowledged",
                                     "params": {"notifications": {"resourceSubscriptions": list(uris)}}})
        while not stop.is_set():
            try:
                yield self.trames.get(timeout=0.05)
            except queue.Empty:
                continue

    def notifier(self, uri):
        self.trames.put("data: " + json.dumps({"method": "notifications/resources/updated",
                                               "params": {"uri": uri}}))

    def outil(self, nom, args):
        self.appels.append((nom, args))
        if nom == "task":
            return json.dumps({"ok": True, "task_id": "job_neuf"})
        if nom == "introspect":
            return "symbole collecter tools/forge_tui_textual.py:70"
        if nom == "rag":
            return "source RAG : docs/exemple.md"
        if nom == "hub":
            return json.dumps({"etat": "LISTE", "commandes": [{"id": "cmd-1", "texte": "git push"}]})
        return ""

    def options_debat(self):
        return {"lisible": True, "combinaisons": [
            {"nom": "Duel", "effort": "bas", "cout": {"usd": None},
             "participants": [{"provider": "groq", "modele": "llama"}]}]}

    def dossiers_owner(self):
        return "[arbitrage] 1 dossier(s) owner en attente (pont ombre) : d1"


async def _attendre(app, pilot, *motifs) -> str:
    """Attend la CONDITION (jamais un nombre de tours), borne dure : l'echec montre l'ecran."""
    txt = ""
    for _ in range(100):
        await pilot.pause(0.05)
        txt = SONDE.texte_rendu(app)
        if all(m in txt for m in motifs):
            return txt
    raise AssertionError("absent de l'ecran %s :\n%s" % ([m for m in motifs if m not in txt], txt))


def _jouer(hub, scenario, **kw):
    async def _run():
        app = TUI.construire_vitrine(hub=hub, **kw)()
        async with app.run_test(size=(160, 50)) as pilot:
            return await scenario(app, pilot)

    return asyncio.run(_run())


async def _commande(app, pilot, texte):
    app.query_one("#saisie").value = texte
    app.query_one("#saisie").focus()
    await pilot.press("enter")


def test_aide_liste_exactement_les_sept_commandes():
    async def s(app, pilot):
        await _commande(app, pilot, "/aide")
        await _attendre(app, pilot, "/decisions")
        return [str(getattr(l, "text", l)) for l in app.query_one("#resultat").lines]

    lignes = [l.strip() for l in _jouer(HubFactice(), s) if l.strip()]
    assert [l.split()[0] for l in lignes] == COMMANDES, lignes


def test_bandeau_porte_score_delegations_et_surfaces_a_sec():
    async def s(app, pilot):
        return await _attendre(app, pilot, "corps 82", "conf 0.9", "en vol 2", "à sec 1", "PUSH actif")

    _jouer(HubFactice(), s)


def test_ressource_absente_est_dite_ABSENT():
    async def s(app, pilot):
        await _attendre(app, pilot, "corps ABSENT", "en vol ABSENT", "à sec ABSENT")
        await _commande(app, pilot, "/quotas")
        await _attendre(app, pilot, "nokido://abonnements : ABSENT")

    _jouer(HubFactice(ressources={}), s)


def test_push_indisponible_est_dit_et_le_sondage_prend_le_relais():
    hub = HubFactice(push=False)

    async def s(app, pilot):
        await _attendre(app, pilot, "PUSH INDISPONIBLE", "corps 82")
        hub.ressources["nokido://corps"]["score"] = 55
        await _attendre(app, pilot, "corps 55")

    _jouer(hub, s, periode_s=0.1)


def test_notification_rafraichit_le_bandeau_sans_commande():
    hub = HubFactice()

    async def s(app, pilot):
        await _attendre(app, pilot, "corps 82", "PUSH actif")
        hub.ressources["nokido://corps"]["score"] = 41
        hub.notifier("nokido://corps")
        await _attendre(app, pilot, "corps 41")

    _jouer(hub, s)


def test_demande_depose_la_consigne_et_assigne_par_pointeur(tmp_path, monkeypatch):
    hub = HubFactice()

    async def s(app, pilot):
        await _commande(app, pilot, "/demande range le grenier — été")
        await _attendre(app, pilot, "job_neuf")

    _jouer(hub, s, consignes_dir=tmp_path)
    ((nom, args),) = [a for a in hub.appels if a[0] == "task"]
    assert args["action"] == "assign"
    assert re.fullmatch(r"consigne:[\w.\-]+\.md@[0-9a-f]{12}", args["description"]), args
    (fichier,) = list(tmp_path.glob("*.md"))
    assert b"\r" not in fichier.read_bytes()
    # la porte REELLE de l'assignation accepte ce pointeur
    from nokido_agent.tools import forge_task_executor as X

    monkeypatch.setattr(X, "_CONSIGNES_DIR", tmp_path)
    _desc, erreur = X.servir_consignes_a_l_assignation(args["description"])
    assert erreur is None, erreur
    assert "range le grenier" in fichier.read_text(encoding="utf-8")


def test_le_client_reel_lit_les_enveloppes_du_hub(monkeypatch):
    """Le hub factice ne passe pas par HubReel : ses enveloppes JSON-RPC sont verifiees ici, sans reseau."""
    import io

    def _repond(charge):
        monkeypatch.setattr(TUI.HubReel, "_poster",
                            lambda self, m, p, d: io.BytesIO(json.dumps(charge).encode()))
        return TUI.HubReel()

    h = _repond({"result": {"contents": [{"text": '{"etat": "FRAIS"}'}]}})
    assert h.lire("nokido://corps") == {"etat": "FRAIS"}
    assert _repond({"error": {"code": -32002}}).lire("nokido://corps")["etat"] == "ABSENT"
    with pytest.raises(TUI.PushIndisponible):
        _repond({"error": {"code": -32603}}).lire("nokido://corps")
    assert _repond({"result": {"content": [{"text": "a"}, {"text": "b"}]}}).outil("rag", {}) == "a\nb"
    with pytest.raises(TUI.PushIndisponible):
        _repond({"result": {"isError": True, "content": [{"text": "non"}]}}).outil("rag", {})


@pytest.mark.parametrize("commande,attendus", [
    ("/corps", ("cortisol", "foie", "disque plein", "ressenti : ABSENT")),
    ("/taches", ("job_a", "needs_human", "gels : ABSENT")),
    ("/quotas", ("deepseek", "à sec jusqu'au INCONNU")),
    ("/cherche qui collecte ?", ("forge_tui_textual.py:70", "docs/exemple.md")),
    ("/debat le sommeil", ("Duel", "groq", "llama", "bas", "coût INCONNU")),
    ("/decisions", ("d1", "cmd-1", "job_h")),
])
def test_chaque_commande_rend_ses_sources(commande, attendus):
    async def s(app, pilot):
        await _attendre(app, pilot, "corps 82")
        await _commande(app, pilot, commande)
        await _attendre(app, pilot, *attendus)

    _jouer(HubFactice(), s)


def test_une_source_en_panne_est_ILLISIBLE_pas_vide():
    hub = HubFactice()

    def _casse():
        raise OSError("secret-a-ne-pas-montrer")

    hub.options_debat = _casse

    async def s(app, pilot):
        await _commande(app, pilot, "/debat x")
        return await _attendre(app, pilot, "ABSENT", "OSError")

    assert "secret-a-ne-pas-montrer" not in _jouer(hub, s)


def test_le_pont_sert_la_vitrine_par_defaut():
    import nokido_tui_bridge as B

    assert "forge_tui_textual.py" in B.DEFAULT_CMD and "--vitrine" in B.DEFAULT_CMD
    assert "Nokido.py" not in B.DEFAULT_CMD
