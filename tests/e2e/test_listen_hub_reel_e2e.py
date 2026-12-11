"""E2E 08/12 : `subscriptions/listen` de bout en bout sur le VRAI hub (:8766).

Lancer : python -m pytest tests/e2e/test_listen_hub_reel_e2e.py -m e2e -s
Les artefacts (horodates, sans aucun en-tete) sont imprimes en lignes `ARTEFACT {...}`.
"""
import http.client
import json
import os
import queue
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_job_watch_cli as W  # noqa: E402

pytestmark = pytest.mark.e2e

URI = "nokido://taches"
SUB_META = "io.modelcontextprotocol/subscriptionId"
ATTENTE_S = 180  # un tick du coeur dure 30 a 45 s


def _artefact(point, **faits):
    ligne = json.dumps(dict(point=point, ts=datetime.now().isoformat(timespec="seconds"), **faits),
                       ensure_ascii=False, default=str)
    print("ARTEFACT " + ligne[:900], flush=True)


def _entetes():
    from nokido_agent.app.forge_hub_client import entetes_organe

    h = entetes_organe(os.environ.get("NOKIDO_IDENTITE") or "CLAUDE")
    h["Accept"] = "application/json, text/event-stream"
    return h


@pytest.fixture(autouse=True)
def _identite_admise():
    """401 = ce processus n'a pas d'identite admise par le hub : ILLISIBLE (saute), jamais FAUX, jamais contourne."""
    import psutil

    entetes = _entetes()
    c = http.client.HTTPConnection("127.0.0.1", 8766, timeout=30)
    c.request("POST", "/mcp", json.dumps({"jsonrpc": "2.0", "id": 0, "method": "resources/list"}), entetes)
    statut = c.getresponse().status
    c.close()
    try:
        pids = sorted({x.pid for x in psutil.net_connections(kind="tcp")
                       if x.status == "LISTEN" and x.laddr.port == 8766})
        pids = [(p, psutil.Process(p).ppid(),
                 datetime.fromtimestamp(psutil.Process(p).create_time()).isoformat(timespec="seconds")) for p in pids]
    except psutil.Error as e:
        pids = type(e).__name__
    # SCHEMA et nom d'agent seuls : jamais la valeur d'un jeton
    _artefact("prealable", http=statut, schema=(entetes.get("Authorization") or "aucun").split(" ")[0],
              agent=entetes.get("LaForge-Agent-Name"), pid_ecoute_8766=pids)
    if statut == 401:
        pytest.skip("ILLISIBLE : le hub refuse (401) l'identite de ce processus")


def _requete(methode, params, rid, delai):
    c = http.client.HTTPConnection("127.0.0.1", 8766, timeout=delai)
    c.request("POST", "/mcp", json.dumps({"jsonrpc": "2.0", "id": rid, "method": methode, "params": params}),
              _entetes())
    return c


def _rpc(methode, params):
    c = _requete(methode, params, uuid.uuid4().hex[:8], 60)
    try:
        r = c.getresponse()
        brut = r.read().decode("utf-8", "replace")
        assert r.status == 200, "HTTP %d : %s" % (r.status, brut[:200])
        if brut.startswith("event:") or brut.startswith("data:"):
            brut = next(l[5:] for l in brut.splitlines() if l.startswith("data:"))
        d = json.loads(brut)
        assert "error" not in d, str(d["error"])[:300]
        return d["result"]
    finally:
        c.close()


def _tache(**args):
    texte = _rpc("tools/call", {"name": "task", "arguments": args})["content"][0]["text"]
    d, _ = json.JSONDecoder().raw_decode(texte[texte.index("{"):])
    return d


def _lire(uri=URI):
    return json.loads(_rpc("resources/read", {"uri": uri})["contents"][0]["text"])


class Flux:
    """Un abonnement ouvert, lu par un fil ; `lignes` recoit chaque ligne SSE."""

    def __init__(self, rid):
        self.lignes = queue.Queue()
        self.conn = _requete("subscriptions/listen", {"notifications": {"resourceSubscriptions": [URI]}}, rid, ATTENTE_S)
        self.port = self.conn.sock.getsockname()[1]
        self.sock = self.conn.sock
        self.reponse = self.conn.getresponse()
        threading.Thread(target=self._pomper, daemon=True).start()

    def _pomper(self):
        try:
            for brut in self.reponse:
                self.lignes.put(brut.decode("utf-8", "replace").strip())
        except Exception as e:  # noqa: BLE001 - la fin du flux est dite a l'attente
            self.lignes.put("FIN " + type(e).__name__)

    def attendre(self, garder, echeance=ATTENTE_S):
        fin = time.monotonic() + echeance
        while time.monotonic() < fin:
            try:
                ligne = self.lignes.get(timeout=max(0.1, fin - time.monotonic()))
            except queue.Empty:
                break
            assert not ligne.startswith("FIN "), ligne
            if garder(ligne):
                return ligne
        raise AssertionError("rien recu en %d s" % echeance)

    def fermer(self):
        import socket

        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.reponse.close()
        self.conn.close()


def _methode(nom):
    return lambda l: l.startswith("data:") and json.loads(l[5:]).get("method") == nom


def _cote_hub(port_client):
    """(pid, etat) des sockets du hub (:8766) face a notre port ; None = illisible."""
    try:
        import psutil

        return [(c.pid, c.status) for c in psutil.net_connections(kind="tcp")
                if c.laddr and c.laddr.port == 8766 and c.raddr and c.raddr.port == port_client]
    except Exception as e:  # noqa: BLE001
        _artefact("d", psutil_illisible=type(e).__name__)
        return None


def _maj_coherente(flux, rid, verdict):
    """Premiere `resources/updated` apres laquelle la relecture montre NOTRE transition (le hub a d'autres taches)."""
    fin = time.monotonic() + ATTENTE_S
    while time.monotonic() < fin:
        brut = flux.attendre(_methode("notifications/resources/updated"), fin - time.monotonic())
        msg = json.loads(brut[5:])
        assert msg["params"]["uri"] == URI
        assert msg["params"]["_meta"][SUB_META] == rid
        lu = _lire()
        if verdict(lu):
            return brut, lu
    raise AssertionError("aucune notification suivie de la transition attendue")


def test_a_b_c_d_abonnement_transitions_relecture_fermeture():
    rid = 880042
    tid = "e2e_listen_" + uuid.uuid4().hex[:8]
    mienne = lambda lu: [t for t in lu.get("taches") or [] if t["job_id"] == tid]
    compteur_avant = _lire("nokido://abonnements").get("flux_listen_ouverts")
    flux = Flux(rid)
    assignee = close = False
    try:
        ack = flux.attendre(_methode("notifications/subscriptions/acknowledged"), 30)
        params = json.loads(ack[5:])["params"]
        assert params["notifications"] == {"resourceSubscriptions": [URI]} and params["_meta"][SUB_META] == rid
        _artefact("a", http=flux.reponse.status, type=flux.reponse.getheader("Content-Type"), trame=ack[:300])

        # le hub accuse AVANT de photographier les versions : un keepalive prouve que la reference est posee
        flux.attendre(lambda l: l.startswith(":") or "notifications/resources/updated" in l)
        r = _tache(action="assign", agent="E2E_FACTICE", task_id=tid, job_id=tid, intent="task_assign",
                   description="Tache factice du test e2e listen : ne rien executer.", contrat={"type": "aucun"})
        assert r.get("ok"), r
        assignee = True
        _artefact("b", geste="assign", task_id=tid, agent=r.get("agent"))
        brut, lu = _maj_coherente(flux, rid, mienne)
        assert mienne(lu)[0]["status"] == "pending"
        _artefact("b", apres="assign", trame=brut[:300])
        _artefact("c", apres="assign", etat=lu["etat"], version=lu.get("version"), tache=mienne(lu)[0])

        r = _tache(action="result", task_id=tid, result='{"intent":"OK_DONE","pointer_ref":"e2e:listen"}')
        assert r.get("ok"), r
        close = True
        _artefact("b", geste="result", task_id=tid, reponse=str(r)[:200])
        voit = lambda lu: [t for t in lu.get("transitions") or [] if t["job_id"] == tid and t["status"] != "pending"]
        brut, lu = _maj_coherente(flux, rid, lambda lu: not mienne(lu))
        _artefact("b", apres="result", trame=brut[:300])
        _artefact("c", apres="result", version=lu.get("version"), dans_taches_vivantes=False, transition=voit(lu))
        assert voit(lu), "la tache close doit figurer dans les transitions"

        pendant = _lire("nokido://abonnements").get("flux_listen_ouverts")
        sockets_pendant = _cote_hub(flux.port)
    finally:
        flux.fermer()
        if assignee and not close:
            _artefact("b", cloture_de_secours=str(_tache(
                action="result", task_id=tid, result='{"intent":"ERR_INTERNAL","pointer_ref":"e2e:listen"}'))[:200])

    sockets_apres, ferme_a = _cote_hub(flux.port), time.monotonic()
    while time.monotonic() - ferme_a < 90 and any(s == "ESTABLISHED" or s == "CLOSE_WAIT"
                                                   for _, s in sockets_apres or []):
        time.sleep(3)
        sockets_apres = _cote_hub(flux.port)
    _artefact("d", compteur_avant=compteur_avant, compteur_pendant=pendant,
              compteur_apres=_lire("nokido://abonnements").get("flux_listen_ouverts"),
              port_client=flux.port, sockets_hub_pendant=sockets_pendant, sockets_hub_apres=sockets_apres,
              delai_s=round(time.monotonic() - ferme_a))


def test_e_expiration_repli_sondage_puis_reconnexion(monkeypatch):
    """Coupure : delai de lecture ramene a 3 s, le hub reel se taisant ~30 s apres l'accuse."""
    commun = Path((ROOT / ".git").read_text(encoding="utf-8").split(":", 1)[1].strip()) \
        if (ROOT / ".git").is_file() else ROOT / ".git" / "worktrees" / "x"
    db = commun.parents[2] / "sandbox" / "tasks.db"
    assert db.exists(), "tasks.db du hub introuvable"
    monkeypatch.setattr(W, "_PUSH_DELAI_LECTURE_S", 3)
    journal = []

    def noter(texte):
        journal.append("%s %s" % (datetime.now().strftime("%H:%M:%S"), texte))

    def ouvrir():
        noter("OUVERTURE")
        for ligne in W._ouvrir_flux_hub():
            if "subscriptions/acknowledged" in ligne:
                noter("ACK")
            yield ligne

    assert W.ecouter_delegations(db=db, de="e2e_personne", max_s=25, intervalle=2, ecrire=noter,
                                 ouvrir_flux=ouvrir) == 0
    _artefact("e", journal=[l[:120] for l in journal])
    acks = [i for i, l in enumerate(journal) if l.endswith(" ACK")]
    repli = [i for i, l in enumerate(journal) if "PUSH indisponible" in l and "repli sondage" in l]
    assert acks and repli, journal
    assert [i for i in acks if i > repli[0]], "pas de reconnexion apres le repli"
