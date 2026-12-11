"""NR chantier RAM C : Ollama a la demande (chemin reel, tools/nokido_homeostasis.py)."""
from __future__ import annotations

import json
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app import forge_resource_manager as frm  # noqa: E402
from app.forge_service_capabilities import is_critical  # noqa: E402
from tools import nokido_homeostasis as nh  # noqa: E402


def _flag(tmp_path: Path, age_s: float, now: float, contenu: str = "nr:test:m1\n") -> Path:
    # 01/12 : le drapeau d'Ollama est ollama.wanted (llama.wanted = llama-server :8091 pour les autres organes).
    f = tmp_path / "ollama.wanted"
    f.write_text(contenu, encoding="utf-8")
    os.utime(f, (now - age_s, now - age_s))
    return f


def _serveur_ollama_local(charges_init: list[str]):
    """Serveur HTTP local reel implementant GET /api/ps et POST /api/generate (keep_alive)."""
    charges = list(charges_init)
    appels: list[dict] = []
    verrou = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def do_GET(self):
            if self.path == "/api/ps":
                with verrou:
                    corps = json.dumps({"models": [{"name": m, "model": m} for m in charges]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(corps)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            if self.path == "/api/generate":
                taille = int(self.headers.get("Content-Length", "0"))
                data = json.loads(self.rfile.read(taille).decode("utf-8"))
                nom = data.get("model")
                ka = data.get("keep_alive")
                with verrou:
                    appels.append(data)
                    if ka == 0:
                        if nom in charges:
                            charges.remove(nom)
                    elif nom and nom not in charges:
                        charges.append(nom)
                corps = json.dumps({"model": nom, "done": True}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(corps)
                return
            self.send_response(404)
            self.end_headers()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    url = f"http://127.0.0.1:{srv.server_port}"
    return srv, url, charges, appels


def test_inactif_30min_decharge(tmp_path):
    now = 1_000_000.0
    out: list[str] = []
    r = nh.decharger_si_inactif(
        lambda: [{"name": "m1"}],
        lambda n: out.append(n) or True,
        flag=_flag(tmp_path, 31 * 60, now),
        now=now,
    )
    assert r["etat"] == "DECHARGE"
    assert out == ["m1"]
    assert r["decharges"] == ["m1"]


def test_actif_ne_decharge_pas(tmp_path):
    now = 1_000_000.0
    out: list[str] = []
    r = nh.decharger_si_inactif(
        lambda: [{"name": "m1"}],
        lambda n: out.append(n) or True,
        flag=_flag(tmp_path, 5 * 60, now),
        now=now,
    )
    assert r["etat"] == "ACTIF"
    assert out == []


def test_rien_a_decharger(tmp_path):
    now = 1_000_000.0
    out: list[str] = []
    r = nh.decharger_si_inactif(
        lambda: [],
        lambda n: out.append(n) or True,
        flag=_flag(tmp_path, 31 * 60, now),
        now=now,
    )
    assert r["etat"] == "RIEN_A_DECHARGER"
    assert out == []


def test_flag_absent_est_inconnu_pas_non(tmp_path):
    out: list[str] = []
    r = nh.decharger_si_inactif(
        lambda: [{"name": "m1"}],
        lambda n: out.append(n) or True,
        flag=tmp_path / "absent.wanted",
    )
    assert r["etat"] == "INCONNU"
    assert out == []


def test_api_ps_injoignable_est_inconnu(tmp_path):
    now = 1_000_000.0
    out: list[str] = []
    r = nh.decharger_si_inactif(
        lambda: None,
        lambda n: out.append(n) or True,
        flag=_flag(tmp_path, 31 * 60, now),
        now=now,
    )
    assert r["etat"] == "INCONNU"
    assert out == []


def test_dechargement_echoue_est_inconnu(tmp_path):
    now = 1_000_000.0
    r = nh.decharger_si_inactif(
        lambda: [{"name": "m1"}],
        lambda _n: False,
        flag=_flag(tmp_path, 31 * 60, now),
        now=now,
    )
    assert r["etat"] == "INCONNU"
    assert r["echoues"] == ["m1"]


def test_appel_reel_rearme_le_flag(tmp_path, monkeypatch):
    """declare_ollama_intent (chemin reel, isole dans tmp_path) ecrit sandbox/ollama.wanted (01/12, ex llama.wanted)."""
    monkeypatch.setenv("NOKIDO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(frm, "__file__", str(tmp_path / "app" / "forge_resource_manager.py"))
    frm.declare_ollama_intent("qwen2.5-coder:1.5b", "nr", "nr_ollama_demande")
    flag = nh.drapeau_intention()
    assert flag == tmp_path / "sandbox" / "ollama.wanted"
    assert flag.exists()
    age = nh.secondes_depuis_dernier_appel()
    assert age is not None and age < nh.INACTIVITE_S
    assert nh.modele_demande() == "qwen2.5-coder:1.5b"
    r = nh.decharger_si_inactif(lambda: [{"name": "qwen2.5-coder:1.5b"}], lambda _n: True)
    assert r["etat"] == "ACTIF"


def test_chemin_http_reel_inactif_decharge_puis_appel_recharge(tmp_path):
    """Chemin HTTP reel : GET /api/ps -> POST /api/generate keep_alive=0 -> reveil sur .wanted."""
    srv, url, charges, appels = _serveur_ollama_local(["deepseek-coder:6.7b"])
    try:
        now = 2_000_000.0
        # 1. Modele charge visible via GET /api/ps
        vus = nh.modeles_charges(base=url)
        assert vus is not None and [m["name"] for m in vus] == ["deepseek-coder:6.7b"]

        # 2. Inactif > 30 min -> decharge via POST /api/generate keep_alive=0
        drapeau = _flag(tmp_path, 31 * 60, now, contenu="proxy:ask:deepseek-coder:6.7b\n")
        res = nh.decharger_si_inactif(flag=drapeau, now=now, base=url)
        assert res["etat"] == "DECHARGE"
        assert res["decharges"] == ["deepseek-coder:6.7b"]
        assert charges == []
        assert appels[-1] == {"model": "deepseek-coder:6.7b", "keep_alive": 0}

        # 3. Plus rien de charge -> RIEN_A_DECHARGER
        res_vide = nh.decharger_si_inactif(flag=drapeau, now=now, base=url)
        assert res_vide["etat"] == "RIEN_A_DECHARGER"

        # 4. Nouvel appel (flag .wanted re-arme) -> recharge via POST /api/generate (sans keep_alive=0)
        os.utime(drapeau, (now - 5, now - 5))
        reveil = nh.reveiller_si_demande(flag=drapeau, now=now, base=url)
        assert reveil["etat"] == "RECHARGE"
        assert reveil["modele"] == "deepseek-coder:6.7b"
        assert charges == ["deepseek-coder:6.7b"]
        assert appels[-1]["model"] == "deepseek-coder:6.7b"
        assert appels[-1]["keep_alive"] != 0

        # 5. Desormais actif -> ne decharge pas
        res_actif = nh.decharger_si_inactif(flag=drapeau, now=now, base=url)
        assert res_actif["etat"] == "ACTIF"
    finally:
        srv.shutdown()
        srv.server_close()


def test_essential_retire_pour_ollama_seul():
    txt = (ROOT / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8")
    ess: dict[str, bool] = {}
    for b in re.split(r"(?m)^\[\[service\]\]", txt)[1:]:
        n = re.search(r'(?m)^name\s*=\s*"([^"]+)"', b)
        e = re.search(r'(?m)^essential\s*=\s*(true|false)', b)
        if n and e:
            ess[n.group(1)] = e.group(1) == "true"
    assert ess["NokidoOllama"] is False
    for noyau in (
        "NokidoMCP",
        "NokidoNetcfgProxy",
        "NokidoNetcfgMCP",
        "NokidoDenoProxy",
        "NokidoDenoWebHub",
    ):
        assert ess[noyau] is True, f"{noyau} doit rester essential=true"
    # Garde-fou incident 24/07 : les 3 piliers RAG restent proteges par leurs capabilities critiques
    for pilier in ("NokidoQdrantServer", "NokidoLlamaEmbed", "NokidoLlamaReranker"):
        assert is_critical(pilier) is True, f"{pilier} doit rester protege (incident 24/07)"
