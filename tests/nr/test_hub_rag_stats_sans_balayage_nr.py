# -*- coding: utf-8 -*-
"""NR -- la route /api/rag/stats du hub :8766 ne balaie plus la base RAG vivante (revue du 2026-11-13).

`rag_stats` (tools/nokido_hub.py) comptait toute la table a chaque appel : comptes par domaine,
total, vecteurs absents (`IS NULL`), et la somme des longueurs avec `?chars=1`, sur une base
d'environ 50 Go. RULES_SHARED (owner 24/10) : « les balayages massifs du RAG sont inadmissibles,
il y a des index pour ca ». Le web hub servait deja l'instantane de la phase health ; le hub sert
le meme, par le meme lecteur (forge_health_diagnostic.lire_stats_rag_instantane), et sans
instantane il ne mesure rien et le dit : None, jamais 0.

Le hub ne s'importe pas dans un test (plus de 7 000 lignes, services au demarrage) : la garde
porte sur le SOURCE de la fonction, et le comportement sur le lecteur partage.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_health_diagnostic as hd  # noqa: E402

HUB = ROOT / "tools" / "nokido_hub.py"


def _definition(chemin, nom):
    arbre = ast.parse(chemin.read_text(encoding="utf-8"))
    defs = [n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom]
    assert len(defs) == 1, f"{nom} : {len(defs)} definition(s) dans {chemin.name}"
    return defs[0]


def _corps(f):
    return f.body[1:] if ast.get_docstring(f) is not None else f.body


def _noms_importes(f):
    return {a.name for n in ast.walk(f) if isinstance(n, ast.ImportFrom) for a in n.names}


def test_la_route_du_hub_ne_requete_ni_ne_connecte_la_base():
    noeuds = [n for s in _corps(_definition(HUB, "rag_stats")) for n in ast.walk(s)]
    sql = [n.value for n in noeuds if isinstance(n, ast.Constant) and isinstance(n.value, str)
           and re.search(r"\brag_chunks\b|\bCOUNT\s*\(|\bIS\s+NULL\b|\bSUM\s*\(\s*LENGTH", n.value, re.I)]
    assert not sql, f"requete sur la base vivante dans rag_stats : {sql}"
    appels = sorted({n.func.attr for n in noeuds if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                     and n.func.attr in ("connect", "execute", "executescript")})
    assert not appels, f"acces SQLite dans rag_stats : {appels}"


def test_la_route_du_hub_et_le_web_hub_servent_le_meme_lecteur():
    assert "lire_stats_rag_instantane" in _noms_importes(_definition(HUB, "rag_stats"))
    web = ROOT / "app" / "web_hub" / "wired_routes.py"
    assert "lire_stats_rag_instantane" in _noms_importes(_definition(web, "_rag_stats_instantane"))


def _ecrire(tmp_path, rag, ts, nom="health_diagnostic.json"):
    p = tmp_path / nom
    p.write_text(json.dumps({"ts": ts, "rag_chunks": rag}), encoding="utf-8")
    return p


def test_le_lecteur_rend_l_instantane_avec_source_et_age(tmp_path):
    ts = (datetime.now() - timedelta(seconds=90)).isoformat()
    p = _ecrire(tmp_path, {"total": 10, "non_vectorized": 2,
                           "top_domains": [{"domain": "a", "count": 7}, {"domain": "b", "count": 3}]}, ts)
    r = hd.lire_stats_rag_instantane(p)
    assert r["total"] == 10 and r["no_embedding"] == 2
    assert r["domains"] == [{"name": "a", "chunks": 7}, {"name": "b", "chunks": 3}]
    assert r["source"] == "instantane phase health" and r["domaines_partiels"] is True
    assert 60 <= r["age_s"] <= 600


def test_sans_instantane_complet_le_lecteur_ne_mesure_rien(tmp_path):
    assert hd.lire_stats_rag_instantane(tmp_path / "absent.json") is None
    assert hd.lire_stats_rag_instantane(_ecrire(tmp_path, {"total": None, "non_vectorized": 2}, "x", "a.json")) is None
    assert hd.lire_stats_rag_instantane(_ecrire(tmp_path, {"total": 5}, "x", "b.json")) is None
    illisible = tmp_path / "illisible.json"
    illisible.write_text("{pas du json", encoding="utf-8")
    assert hd.lire_stats_rag_instantane(illisible) is None


def test_un_age_illisible_reste_inconnu(tmp_path):
    r = hd.lire_stats_rag_instantane(_ecrire(tmp_path, {"total": 1, "non_vectorized": 0}, "pas une date"))
    assert r is not None and r["age_s"] is None


def test_par_defaut_le_lecteur_lit_le_fichier_du_producteur(monkeypatch, tmp_path):
    p = _ecrire(tmp_path, {"total": 4, "non_vectorized": 1}, datetime.now().isoformat())
    monkeypatch.setattr(hd, "OUT_JSON", p)
    assert hd.lire_stats_rag_instantane()["total"] == 4
