# -*- coding: utf-8 -*-
"""Non-regression -- /forge/doc-organes montre la DOCUMENTATION de chaque organe, vivante (owner 08/12).

Avant : la page ne comptait que les modules par organe (tally du recensement) ; la documentation regeneree n'y
etait branchee nulle part. Choix owner « Doc par organe, vivante » : pour un organe, ses modules, la premiere phrase
de leur docstring (meme lecteur que la reference des modules), le service qui les lance et son statut DEMANDE au
superviseur ; superviseur illisible = ILLISIBLE, jamais un statut invente. Route reelle via TestClient.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

V = pytest.importorskip("app.web_hub.hub_onglets_vues")
N = pytest.importorskip("app.forge_nervous_map")
fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

CARTE = ROOT / "sandbox" / "workspace" / "organ_map_full.json"


# Lent par nature : depasser les 30 s de la CI tue le bloc entier (22/12, job_565e3d862ae7).
pytestmark = pytest.mark.timeout(120)


def _organe_de(module: str):
    try:
        carte = json.loads(CARTE.read_text(encoding="utf-8")).get("module_organ") or {}
    except (OSError, ValueError):
        pytest.skip("recensement illisible sur ce poste")
    org = carte.get(module)
    if not org:
        pytest.skip("%s absent du recensement" % module)
    return org


@pytest.fixture()
def client():
    app = fastapi.FastAPI()
    app.include_router(V.router)
    V._CACHE_DOC.clear()
    return TestClient(app)


def test_organe_rend_modules_docstring_et_statut_superviseur(client, monkeypatch):
    org = _organe_de("forge_gate_consumer.py")
    monkeypatch.setattr(N, "_statuts_superviseur", lambda: ({"NokidoGateConsumer": "sleeping"}, None))
    d = client.get("/api/onglets/doc-organes/organe", params={"nom": org}).json()
    assert d["etat"] == "ok"
    ligne = next(m for m in d["modules"] if m["module"] == "forge_gate_consumer.py")
    assert ligne["service"] == "NokidoGateConsumer"
    assert ligne["statut"] == "sleeping"
    assert ligne["doc"], "la docstring du module doit etre rendue"
    assert d["n"] == len(d["modules"]) and d["superviseur"] == "ok"


def test_superviseur_illisible_rend_illisible(client, monkeypatch):
    org = _organe_de("forge_gate_consumer.py")
    monkeypatch.setattr(N, "_statuts_superviseur", lambda: (None, "ConnectionRefusedError"))
    d = client.get("/api/onglets/doc-organes/organe", params={"nom": org}).json()
    ligne = next(m for m in d["modules"] if m["module"] == "forge_gate_consumer.py")
    assert ligne["statut"] == "ILLISIBLE"
    assert d["superviseur"] == "illisible"


def test_organe_inconnu_est_vide_pas_une_erreur(client, monkeypatch):
    monkeypatch.setattr(N, "_statuts_superviseur", lambda: ({}, None))
    d = client.get("/api/onglets/doc-organes/organe", params={"nom": "organe-qui-n-existe-pas"}).json()
    assert d["etat"] == "vide"


def test_exposition_suit_le_perimetre_rbac(client, monkeypatch):
    """Owner 08/12 : ce qui est expose depend du ring (ring INFERIEUR = plus de droits) -- jamais une liste fixe."""
    monkeypatch.setattr(N, "_statuts_superviseur", lambda: ({"NokidoMCP": "running"}, None))
    r1 = client.get("/api/onglets/doc-organes/exposition", params={"ring": 1}).json()
    r4 = client.get("/api/onglets/doc-organes/exposition", params={"ring": 4}).json()
    assert r1["etat"] == "ok" and r4["etat"] == "ok"
    assert len(r1["outils_permis"]) > len(r4["outils_permis"]) > 0
    assert all(o["ring_requis"] >= 4 for o in r4["outils_permis"])
    assert r1["ressources"], "le ring 1 lit les ressources MCP"
    assert all(x["ring_max"] >= 4 for x in r4["ressources"])
    assert r1["rbac_mode"] in ("enforce", "warn")


def test_exposition_rend_les_protocoles_et_leur_etat(client, monkeypatch):
    monkeypatch.setattr(N, "_statuts_superviseur", lambda: ({"NokidoMCP": "running"}, None))
    d = client.get("/api/onglets/doc-organes/exposition", params={"ring": 1}).json()
    p = {x["protocole"]: x for x in d["protocoles"]}
    assert {"MCP", "A2A", "ACP", "M2M"} <= set(p)
    assert "2026-07-28" in p["MCP"]["versions"]
    assert p["MCP"]["statut"] == "running"
    # les methodes MCP vivent dans le hub et les ressources, pas seulement dans le module de version
    assert {"tools/call", "subscriptions/listen"} <= set(p["MCP"]["methodes"])
    assert p["A2A"]["version"] and p["ACP"]["version"] is not None and p["M2M"]["version"]


def test_exposition_confronte_version_servie_et_publiee(client, monkeypatch):
    """Owner 08/12 « mesure les dernieres versions des RFC » : lu dans la veille de versions, jamais en dur."""
    monkeypatch.setattr(N, "_statuts_superviseur", lambda: ({}, None))
    monkeypatch.setattr(V, "_publiees", lambda: {
        "proto_mcp": {"derniere_version": "2026-07-28", "flux_natif": {"statut": "ok", "url": "https://x/mcp"}},
        "proto_a2a": {"derniere_version": "v1.1.0-rc", "flux_natif": {"statut": "ok", "url": "https://x/a2a"}},
    })
    V._CACHE_DOC.clear()
    p = {x["protocole"]: x for x in client.get("/api/onglets/doc-organes/exposition", params={"ring": 1}).json()["protocoles"]}
    assert p["MCP"]["verdict"] == "ALIGNE" and p["MCP"]["url_publiee"] == "https://x/mcp"
    assert p["A2A"]["verdict"] == "EN_RETARD"
    assert p["ACP"]["derniere_publiee"] == "INCONNU" and "jamais mesure" in p["ACP"]["mesure"]
    assert p["M2M"]["derniere_publiee"] == "SANS_OBJET"


def test_veille_de_versions_illisible_rend_inconnu(client, monkeypatch):
    monkeypatch.setattr(N, "_statuts_superviseur", lambda: ({}, None))

    def _casse():
        raise OSError("cli_versions.json absent")

    monkeypatch.setattr(V, "_publiees", _casse)
    V._CACHE_DOC.clear()
    d = client.get("/api/onglets/doc-organes/exposition", params={"ring": 1}).json()
    autres = [x for x in d["protocoles"] if x["protocole"] != "M2M"]
    assert all(x["verdict"] == "INCONNU" and "illisible" in x["mesure"] for x in autres)


def test_exposition_ring_illisible_refuse(client):
    d = client.get("/api/onglets/doc-organes/exposition", params={"ring": "x"}).json()
    assert d["etat"] == "vide"


def test_chaque_ligne_d_organe_est_documentee(client, monkeypatch):
    """Owner 08/12 « il manque la doc pour chaque ligne » : criteres du recensement + docstrings + services."""
    monkeypatch.setattr(N, "_statuts_superviseur", lambda: ({"NokidoGateConsumer": "sleeping"}, None))
    d = client.get("/api/onglets/doc-organes/resume").json()
    assert d["etat"] == "ok" and len(d["organes"]) >= 10
    for x in d["organes"]:
        assert x["n"] > 0 and 0 <= x["documentes"] <= x["n"]
        assert all(r["doc"] for r in x["representatifs"]), "un module representatif porte une docstring"
    assert any(x["criteres"] for x in d["organes"]), "criteres de rattachement lus dans le recensement"
    assert sum(x["services"]["sleeping"] for x in d["organes"]) >= 1


def test_une_seule_passe_partagee_et_perime_servi_sans_attente(monkeypatch):
    """Mesure Chrome 08/12 : deux passes a froid (12 s chacune) depassaient le delai de 15 s de la page."""
    import time

    W = pytest.importorskip("tools.forge_wiki_modules")
    appels = []
    vraie = W.collecter
    monkeypatch.setattr(W, "collecter", lambda: appels.append(1) or vraie())
    V._CACHE_DOC.clear()
    V._fiches_par_nom()
    V._fraicheur_reference()
    assert len(appels) == 1, "resume et fraicheur partagent UNE passe sur les modules"

    V._CACHE_DOC["lent"] = (time.time() - 10_000, "ancienne")
    t0 = time.time()
    assert V._memo("lent", 1, lambda: time.sleep(3) or "neuve") == "ancienne"
    assert time.time() - t0 < 1, "une valeur perimee est servie pendant le recalcul en fond"


def test_premiere_phrase_sans_banniere_contrainte_ni_mojibake():
    """Constat Chrome 08/12 : « CONTRAINTE: +0 docs », bannieres `====` et `Ã©` affiches comme documentation."""
    W = pytest.importorskip("tools.forge_wiki_modules")
    pp = W._premiere_phrase
    assert pp("CONTRAINTE: +0 docs\nMoteur RAG hybride du corps. Suite.", "forge_rag_engine.py") == "Moteur RAG hybride du corps"
    assert pp("==========\nNokido Hub v18.3\n==========\nRouteur MCP central.", "nokido_hub.py").startswith("Nokido Hub v18.3")
    assert "====" not in pp("Titre ===== suite", "x.py")
    mojibake = "Ã©tat du corps".encode("utf-8").decode("cp1252", errors="replace") if False else "Ã©tat du corps"
    assert pp(mojibake, "x.py") == "état du corps"
    assert pp("Déjà propre : rien à réparer.", "x.py") == "Déjà propre : rien à réparer"


def test_verdict_de_version_publiee():
    vv = V.verdict_version
    assert vv(["2026-07-28", "2025-11-25"], "2026-07-28") == "ALIGNE"
    assert vv(["0.3"], "v1.0.1") == "EN_RETARD"
    assert vv(["1"], "v1.23.1") == "ALIGNE"
    assert vv(["1"], "schema-v2.0.0-beta.5") == "BETA_DISPONIBLE"
    assert vv(["2026-07-28"], "2026-12-01-RC") == "BETA_DISPONIBLE"
    # mesure 08/12 : le flux A2A porte v1.1.0-rc en tete, la stable v1.0.1 existe -> servi 0.3 = EN RETARD
    assert vv(["0.3"], "v1.1.0-rc") == "EN_RETARD"
    assert vv(["1"], "Rust Crate v1.23.1") == "ALIGNE"
    assert vv([], "v1.0.1") == "INCONNU" and vv(["1"], "") == "INCONNU" and vv(["1"], "sans-chiffre") == "INCONNU"


def test_la_page_branche_la_doc_par_organe(client):
    html = client.get("/forge/doc-organes").text
    assert "/api/onglets/doc-organes/organe" in html
    assert "data-organe" in html and "doc-organes/fraicheur" in html
    assert "doc-organes/exposition" in html and "doc-organes/resume" in html
