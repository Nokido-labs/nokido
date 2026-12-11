"""NR SAVOIR-1c : le sidecar (:8098 = tools/forge_qdrant_sidecar.py, cf. proxy_deno/core/services.toml) expose les
ids par etage avec `debug_etapes`, et le banc `--sidecar` les consomme. HERMETIQUE : faux client Qdrant en memoire,
serveur local sur port ephemere, fichiers sous tmp_path (aucun sandbox/, aucun index reel, aucun RAG)."""
from __future__ import annotations

import json
import sqlite3
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

from tools import forge_qdrant_sidecar as sidecar
from tools.bancs import banc_rappel_lexical as banc


class _FakeQdrantClient:
    """Faux client Qdrant : repond selon l'etage interroge (using dense / colbert / fusion RRF)."""

    def query_points(self, collection_name=None, query=None, prefetch=None, using=None, limit=5, **kwargs):
        if using == "dense":
            pts = [("uuid-1", 0.9, "c1"), ("uuid-2", 0.8, "c2")]
        elif using == "colbert":
            pts = [("uuid-2", 0.95, "c2"), ("uuid-1", 0.85, "c1")]
        else:  # fusion RRF
            pts = [("uuid-1", 0.7, "c1"), ("uuid-3", 0.6, "c3")]
        return SimpleNamespace(
            points=[SimpleNamespace(id=i, score=s, payload={"chunk_id": c}) for i, s, c in pts][:limit]
        )


def _demarrer(client):
    srv = sidecar.SidecarHTTPServer(client, host="127.0.0.1", port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def _post(url: str, payload: dict) -> dict:
    req = urllib.request.Request(url + "/search", data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def test_gestionnaire_accepte_post_search():
    """Garde-fou : do_POST est bien une methode de la classe (une insertion au milieu de la classe la rendait 501)."""
    assert "do_POST" in vars(sidecar.SidecarHTTPRequestHandler)
    assert "do_GET" in vars(sidecar.SidecarHTTPRequestHandler)


def test_sidecar_sans_debug_etapes_inchange():
    srv, url = _demarrer(_FakeQdrantClient())
    try:
        rep = _post(url, {"query_dense": [0.1, 0.2], "top_k": 2})
        assert [r["id"] for r in rep["results"]] == ["c1", "c2"]
        assert not {"dense", "fusion", "rerank"} & set(rep)
    finally:
        srv.shutdown()
        srv.server_close()


def test_sidecar_debug_etapes_trois_etages_puis_omission():
    srv, url = _demarrer(_FakeQdrantClient())
    try:
        rep3 = _post(url, {"query_dense": [0.1, 0.2], "query_sparse": {"indices": [1], "values": [1.0]},
                           "query_colbert": [[0.1, 0.2]], "top_k": 2, "debug_etapes": True})
        assert rep3["dense"] == ["c1", "c2"]
        assert rep3["fusion"] == ["c1", "c3"]
        assert rep3["rerank"] == ["c2", "c1"]
        rep1 = _post(url, {"query_dense": [0.1, 0.2], "top_k": 2, "debug_etapes": True})
        assert rep1["dense"] == ["c1", "c2"]
        assert "fusion" not in rep1 and "rerank" not in rep1
    finally:
        srv.shutdown()
        srv.server_close()


def test_banc_sidecar_attribution_par_etage(tmp_path, monkeypatch):
    recus = []

    class _Faux(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            recus.append(json.loads(self.rfile.read(n).decode("utf-8")))
            corps = json.dumps({"results": [], "dense": ["c1"], "fusion": ["c1"], "rerank": []}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(corps)

        def log_message(self, *a):
            return

    srv = HTTPServer(("127.0.0.1", 0), _Faux)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        idx = tmp_path / "mini.db"
        con = sqlite3.connect(str(idx))
        con.execute("CREATE TABLE corpus (id TEXT PRIMARY KEY)")
        con.execute("CREATE VIRTUAL TABLE mini USING fts5(id UNINDEXED, source UNINDEXED, contenu)")
        con.execute("INSERT INTO corpus VALUES ('c1')")
        con.execute("INSERT INTO mini VALUES ('c1', 'doc1', 'alpha beta')")
        con.commit()
        con.close()
        golden = tmp_path / "golden.json"
        golden.write_text(json.dumps({"questions": [{"id": "q1", "question": "alpha",
                                                     "sources_attendues": ["c1"]}]}), encoding="utf-8")
        monkeypatch.setattr(banc, "verifier_index", lambda _i: "0" * 64)
        monkeypatch.setattr(banc, "charger_requete_fts", lambda _r: (lambda q: "alpha"))
        url = "http://127.0.0.1:%d" % srv.server_address[1]
        res = banc.mesurer(racine=tmp_path, index=idx, golden=golden, k=5, sidecar_url=url)
        assert recus and recus[0].get("debug_etapes") is True
        assert res["attribution"]["par_etape"]["RETROGRADE_RERANK"] == 1
    finally:
        srv.shutdown()
        srv.server_close()
