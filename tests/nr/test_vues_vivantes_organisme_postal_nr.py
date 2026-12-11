"""NR -- vues VIVANTES (owner 23/11 : « je voudrais voir l'etat vivant/temps reel sur organisme et flux aussi »).

Mesures avant correctif :
  - /forge/network, onglet Organisme : schema FIXE ; le bandeau disait « VIVANT » en dur et l'energie
    retombait sur 80 % quand l'humeur etait illisible (donnee INVENTEE) ;
  - /forge/network, onglet Flux : noeuds nommes par l'id brut, re-rendu seulement au bouton Refresh ;
  - :7400/postal : toutes les lignes du flux brut a l'heure du REJEU (13:19:41), « ring ? » pour tout agent
    hors liste codee, Chat « en attente de messages… » alors que le miroir porte des centaines de courriers
    (le rejeu initial ne prend que les 40 dernieres lignes, ou le postal est rare).

Chemin reel cote serveur : fonctions appelees telles que les routes les appellent. Le JavaScript inline
n'est pas execute ici : ses contrats sont lus dans la SOURCE servie ; la preuve d'execution reste la page.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (RACINE, RACINE / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

HUB = RACINE / "tools" / "nokido_hub.py"
POSTAL = RACINE / "app" / "web_hub" / "postal.html"


def _network_html() -> str:
    for n in ast.parse(HUB.read_text(encoding="utf-8")).body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "NETWORK_HTML":
            return n.value.value
    raise AssertionError("NETWORK_HTML introuvable dans le hub")


def _fonction_js(src: str, nom: str) -> str:
    i = src.index("function %s(" % nom)
    j = src.find("\nfunction ", i + 1)
    k = src.find("\nasync function ", i + 1)
    fins = [x for x in (j, k) if x != -1]
    return src[i:min(fins) if fins else len(src)]


# ── Organisme : etat REEL des organes (superviseur), lu en scalaires ─────────────────────────

def _sup(services, ok=True, status=200):
    return {"ok": ok, "status": status, "data": {"ts": "x", "supervisor_pid": 42, "services": services}}


def test_organes_lisibles_rendent_leur_etat_intention_et_alerte():
    from forge_organisme_vivant import lire_organes

    r = lire_organes(_sup({
        "hub": {"status": "running", "intention": "coeur", "essential": True, "restarts": 0,
                "pid": 1234, "cmdline": "python secret.py", "port": 8766, "compte": "x",
                "heartbeat_path": "C:/x", "heartbeat": {"health": "ok", "raw": {"a": 1}}},
        "veille": {"status": "sleeping", "intention": None, "essential": False},
        "rag": {"status": "stopped", "essential": True},
        "neuf": {"status": "zombie"},
    }))
    assert r["lisible"] is True
    o = {x["nom"]: x for x in r["organes"]}
    assert o["hub"]["etat"] == "running" and o["hub"]["intention"] == "coeur" and not o["hub"]["alerte"]
    assert o["veille"]["etat"] == "sleeping" and not o["veille"]["alerte"]
    assert o["rag"]["etat"] == "stopped" and o["rag"]["alerte"], "essentiel arrete = alerte"
    assert o["neuf"]["etat"] == "ILLISIBLE", "etat inconnu : ILLISIBLE, jamais sain ni eteint"
    assert r["compte"]["running"] == 1 and r["compte"]["ILLISIBLE"] == 1
    # scalaires seulement : ni pid, ni commande, ni port, ni chemin, ni compte systeme
    vu = json.dumps(r)
    for interdit in ("1234", "secret.py", "8766", "C:/x", "cmdline", "heartbeat_path", '"raw"'):
        assert interdit not in vu, "fuite de topologie/chemin : %s" % interdit


def test_superviseur_muet_rend_ILLISIBLE_et_non_eteint():
    from forge_organisme_vivant import lire_organes

    for rep in ({"ok": False, "status": 0, "error": "supervisor unreachable: refused"},
                {"ok": True, "status": 200, "data": {"raw": "<html>"}},
                None):
        r = lire_organes(rep)
        assert r["lisible"] is False and r["organes"] == [] and r["motif"], rep


def test_le_hub_expose_la_route_organisme_en_lecture_seule_et_la_page_la_lit():
    src = HUB.read_text(encoding="utf-8")
    assert re.search(r'Route\("/api/network/organism", network_organism, methods=\["GET"\]\)', src)
    corps = src[src.index("async def network_organism("):]
    corps = corps[:corps.index("\n    async def ", 10)]
    assert '"/supervisor/status"' in corps and "lire_organes" in corps
    html = _network_html()
    org = _fonction_js(html, "loadOrganism")
    assert "/api/network/organism" in org and "ILLISIBLE" in org


def test_le_bandeau_organisme_n_invente_plus_l_energie():
    org = _fonction_js(_network_html(), "renderOrganism")
    assert "||80" not in org.replace(" ", ""), "energie inventee a 80 % quand l'humeur est illisible"
    assert "ILLISIBLE" in org


# ── Flux : noeuds nommes, re-rendu vivant debounce ───────────────────────────────────────────

def test_flux_nomme_les_noeuds_et_vit_au_fil_des_evenements():
    html = _network_html()
    cg = _fonction_js(html, "renderCommGraph")
    assert "agent_label" in cg and "<title>" in cg, "noeud nomme par agent_label, id brut en infobulle"
    add = _fonction_js(html, "addEv")
    assert "planCommGraph" in add, "addEv ne programme pas le re-rendu du Flux"
    plan = _fonction_js(html, "planCommGraph")
    assert "panel-commgraph" in plan and "1000" in plan, "re-rendu borne a 1/s et seulement onglet actif"


# ── :7400/postal ─────────────────────────────────────────────────────────────────────────────

def test_rejeu_initial_inclut_le_courrier_ancien():
    from app.web_hub.wired_routes import _rejeu_initial

    postal = [json.dumps({"ts": 1.0 + i, "topic": "postal", "kind": "postal_queued", "data": {"id": "m%d" % i}})
              for i in range(5)]
    bruit = [json.dumps({"ts": 100.0 + i, "topic": "tools", "kind": "x", "data": {}}) for i in range(60)]
    lignes = postal + bruit
    r = _rejeu_initial(lignes, n_queue=40, n_postal=3)
    kinds = [json.loads(x)["topic"] for x in r]
    assert kinds.count("postal") == 3 and kinds.count("tools") == 40
    assert [json.loads(x)["ts"] for x in r] == sorted(json.loads(x)["ts"] for x in r), "ordre chronologique"
    assert len(set(r)) == len(r), "aucune ligne rejouee deux fois"
    assert _rejeu_initial(bruit[-10:], n_queue=40, n_postal=3) == bruit[-10:]


def test_la_page_postal_dit_l_heure_de_l_evenement_et_le_ring_illisible():
    html = POSTAL.read_text(encoding="utf-8")
    log = _fonction_js(html, "pushLog")
    assert "new Date().toTimeString" not in log, "heure du REJEU au lieu de celle de l'evenement"
    assert "heure(ev.ts)" in log, "le flux brut ne lit pas le ts de l'evenement"
    h = _fonction_js(html, "heure")
    assert "toLocaleTimeString" in h and "*1000" in h.replace(" ", ""), "ts epoch secondes -> heure locale"
    m = _fonction_js(html, "meta")
    assert 'ring:"?"' not in m.replace(" ", "") and "ILLISIBLE" in m
    assert "aliases" in html, "les alias du registre ne sont pas lus : ring ? pour claude_cli, agy..."
    assert "topic=postal" in html, "le Chat ne dit pas quelle source il attend"
