# -*- coding: utf-8 -*-
"""NR (lot ui-acceptance mesurable, 11/12) : /reports borne, /rag tolere une reponse incomplete,
le gate distingue « service injoignable » de « budget epuise / page figee ».

Mesure du run GitHub 48772431316 : /reports/ = 12 690 elements interactifs, 918 336 car. ;
39 routes NON JUGEES ; temoin « le service a cesse de repondre » alors que 52 pages etaient mesurees.
Hermetique : LOGS_DIR -> dossier temporaire, aucune lecture de logs/ reel, aucun RAGEngine.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
os.environ.setdefault("LAFORGE_JTI_PERSIST", "0")

N = 3000


def _logs(tmp_path, n=N, prefixe="service_j"):
    base = 1_700_000_000
    for i in range(n):
        p = tmp_path / ("%s%05d.log" % (prefixe, i))
        p.write_text("x\n", encoding="utf-8")
        os.utime(p, (base + i, base + i))  # i grand = recent
    return tmp_path


def _rv(monkeypatch, tmp_path):
    from app.web_hub import reports_views as rv
    monkeypatch.setattr(rv, "LOGS_DIR", tmp_path)
    monkeypatch.setattr(rv, "_COMPTES", {})
    return rv


def test_page_bornee_total_exact_et_les_plus_recents(tmp_path, monkeypatch):
    rv = _rv(monkeypatch, _logs(tmp_path))
    html = rv.page_reports().body.decode("utf-8")
    nb = html.count('data-action="ouvrir" data-chemin=')
    assert nb <= rv.MAX_ROWS_PAR_CAT, nb
    assert len(html) < 200_000
    assert ("%d sur %d" % (rv.MAX_ROWS_PAR_CAT, N)) in html          # rien de masque en silence
    assert "service_j%05d.log" % (N - 1) in html                      # le plus recent est la
    assert "service_j00000.log" not in html                           # le plus ancien est hors borne


def test_fichier_hors_borne_reste_atteignable(tmp_path, monkeypatch):
    rv = _rv(monkeypatch, _logs(tmp_path))
    r = json.loads(asyncio.run(rv.api_liste(categorie="service", offset=N - 5, limit=10)).body)
    noms = [f["nom"] for f in r["fichiers"]]
    assert "service_j00000.log" in noms and len(noms) == 5
    assert r["total_filtre"] == N
    r2 = json.loads(asyncio.run(rv.api_liste(q="j00007")).body)
    assert [f["nom"] for f in r2["fichiers"]] == ["service_j00007.log"]
    fen = json.loads(asyncio.run(rv.api_fenetre(chemin="logs/service_j00000.log")).body)
    assert fen["lignes"][0]["texte"] == "x"


def test_inventaire_sans_appel_disque_par_fichier(tmp_path, monkeypatch):
    """11/12 : iterdir + is_file + stat = 1,4 a 4,4 s par affichage pour 12 648 journaux, 0,04 s en un seul parcours."""
    rv = _rv(monkeypatch, _logs(tmp_path, n=300))
    appels = {"stat": 0}
    vrai = Path.stat

    def _stat(self, *a, **k):
        appels["stat"] += 1
        return vrai(self, *a, **k)

    monkeypatch.setattr(Path, "stat", _stat)
    d = rv._lister()
    assert len(d["fichiers"]) == 300 and d["total_lignes"] == 300
    assert appels["stat"] < 10, appels


def test_inventaire_ignore_dossiers_et_extensions_etrangeres(tmp_path, monkeypatch):
    rv = _rv(monkeypatch, _logs(tmp_path, n=3))
    (tmp_path / "dossier.log").mkdir()
    (tmp_path / "image.png").write_bytes(b"x")
    assert sorted(f["nom"] for f in rv._lister()["fichiers"]) == ["service_j%05d.log" % i for i in range(3)]


def test_negatif_petite_categorie_non_tronquee(tmp_path, monkeypatch):
    rv = _rv(monkeypatch, _logs(tmp_path, n=5))
    html = rv.page_reports().body.decode("utf-8")
    assert html.count('data-action="ouvrir" data-chemin=') == 5
    assert " sur 5" not in html and "Voir tout" not in html
    d = json.loads(asyncio.run(rv.api_liste()).body)
    assert d["total_fichiers"] == 5 and len(d["fichiers"]) == 5


def test_liste_sans_parametre_garde_tous_les_fichiers(tmp_path, monkeypatch):
    rv = _rv(monkeypatch, _logs(tmp_path, n=300))
    d = json.loads(asyncio.run(rv.api_liste()).body)
    assert len(d["fichiers"]) == 300


# -- /rag ---------------------------------------------------------------------
def test_tokenize_est_ecriture_sure_les_autres_posts_non():
    import forge_ui_campaign as U
    assert U.est_ecriture_sure("POST", "/api/rag/tokenize") is True
    assert U.est_ecriture_sure("POST", "/api/rag/search") is False
    assert U.est_ecriture_sure("POST", "/api/rag/ingest") is False


def _corps_tokenize() -> str:
    src = (ROOT / "app" / "web_hub" / "rag_dashboard.html").read_text(encoding="utf-8")
    m = re.search(r"async function tokenize\(\)\{.*?\n\}", src, re.S)
    assert m
    return m.group(0)


def test_reponse_incomplete_tokenize_est_inattendue_sans_exception():
    corps = _corps_tokenize()
    i_garde = corps.find("inattendue")
    i_usage = corps.find("d.tokens.toLocaleString")
    assert i_garde != -1, "aucune branche « reponse inattendue »"
    assert i_garde < i_usage, "la garde doit preceder la lecture de d.tokens"
    assert re.search(r"typeof d\.tokens|Number\.isFinite\(d\.tokens\)", corps)
    assert re.search(r"typeof d\.chars|Number\.isFinite\(d\.chars\)", corps)


def test_reponse_complete_tokenize_toujours_rendue():
    corps = _corps_tokenize()
    assert "d.tokens.toLocaleString()" in corps and "d.chars.toLocaleString()" in corps


# -- gate ci_local --------------------------------------------------------------
RAPPORT_BUDGET = {
    "verdict": "INDISPONIBLE",
    "interruption": {"phase": "clics", "route": "/reports/", "motif": "page figee"},
    "routes_non_jugees": ["/a", "/b"],
    "pages": [{"route": "/x"}] * 52,
}


def test_budget_epuise_nomme_la_route_et_n_accuse_pas_le_service():
    import ci_local as C
    nat, det = C.nature_indisponibilite_ui(RAPPORT_BUDGET)
    assert nat == "BUDGET_OU_PAGE_FIGEE"
    assert "/reports/" in det and "52 page(s) mesuree(s)" in det
    msg = C._message_unknown_ui(RAPPORT_BUDGET)
    assert "/reports/" in msg and "aucune page n'a ete chargee" not in msg
    assert "bloquant" in msg and "NON JUGE" in msg


def test_service_injoignable_reste_service_injoignable():
    import ci_local as C
    for rap in ({}, None, {"verdict": "INDISPONIBLE", "reason": "web_hub /health injoignable"}):
        assert C.nature_indisponibilite_ui(rap)[0] == "SERVICE_INJOIGNABLE"
        assert "interface injoignable" in C._message_unknown_ui(rap)


def test_gate_reste_bloquant_quand_il_est_demande():
    import ci_local as C
    gate = "ui-acceptance (contrat web_hub :7400)"
    assert C._gravite_inconclusion(gate, True) is True      # demande et non mesure : bloquant, jamais un vert
    assert C._gravite_inconclusion(gate, False) is False    # reveille seul : consigne, non bloquant
