"""NR — /swarm du portail :7400 : jeton factice, corps {task} refuse, HTML non echappe.

TROIS DEFAUTS MESURES, un seul bouton qui ne pouvait donc jamais reussir.

1. `swarm_page` servait `swarm.html` BRUT. Le gabarit porte
   `<meta name="laforge-bearer" content="__LAFORGE_BEARER__">`, et le hub
   (tools/nokido_hub.py `debate_ui`) substitue le marqueur par "" avant de
   servir ; le portail ne le faisait pas. `swarm.html` lisait ce contenu comme
   jeton, l'envoyait dans `Authorization: Bearer __LAFORGE_BEARER__`, et
   `auth.extract_token` lit l'en-tete AVANT le cookie -> 401 meme connecte.

2. `swarm.html` POSTe `{task: "<texte>"}` ; `swarm_run` du portail n'acceptait
   que `tasks`/`plan` (liste de dicts) -> 400 « tasks/plan requis ». Le SEUL
   handler qui accepte `{task}` (essaim de specialistes, fan-out multi-LLM reel)
   est sur le hub :8766 (`tools/nokido_hub.py` `swarm_run`, route
   `/api/swarm/run`). Le portail relaie desormais.

3. Les evenements du bus etaient injectes dans innerHTML sans echappement
   (`${agent}`, `${ev.kind}`, `JSON.stringify(d)`) : une sortie de modele
   peut porter une balise. `esc` echappe desormais & < > " '.

CE QUE CE NR FIGE, SANS RESEAU : le client hub est substitue, aucune requete
reelle ne part. Les marqueurs sont fabriques, aucune valeur de secret ne
traverse ce fichier.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (RACINE, RACINE / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

WR = pytest.importorskip("app.web_hub.wired_routes", reason="webhub non importable")
SWARM_HTML = RACINE / "app" / "web_hub" / "swarm.html"


class _Requete:
    """Fausse `Request` : `swarm_run` n'appelle que `json()`."""

    def __init__(self, corps):
        self._corps = corps

    async def json(self):
        return self._corps


class _Reponse:
    """Fausse reponse httpx : le relais ne lit que ces trois attributs."""

    def __init__(self, content, status_code=200, headers=None):
        self.content = content
        self.status_code = status_code
        self.headers = headers if headers is not None else {"content-type": "application/json"}


@pytest.fixture()
def relais(monkeypatch):
    """Substitue le client hub du portail et note les appels."""
    appels = []

    async def _faux_hub_post(route, payload, timeout=120.0):
        appels.append((route, payload))
        return _Reponse(b'{"ok": true, "ran": 4}', 200)

    monkeypatch.setattr(WR, "_hub_post", _faux_hub_post)
    return appels


@pytest.fixture()
def vieux_chemin(monkeypatch):
    """Substitue `_safe` (l'ancien chemin code-edit) et note les appels."""
    appels = []

    async def _faux_safe(tool, args=None):
        appels.append((tool, args))
        from fastapi.responses import JSONResponse
        return JSONResponse({"ok": True, "data": {}})

    monkeypatch.setattr(WR, "_safe", _faux_safe)
    return appels


# ── 1. la page servie ne porte plus le marqueur de porteur ───────────────────

def test_la_page_swarm_ne_sert_plus_le_marqueur_de_porteur():
    contenu = asyncio.run(WR.swarm_page()).body.decode("utf-8")
    assert "__LAFORGE_BEARER__" not in contenu, (
        "le marqueur est servi au navigateur : la page enverrait "
        "`Authorization: Bearer __LAFORGE_BEARER__` et extract_token lit "
        "l'en-tete avant le cookie -> 401 meme connecte"
    )
    # CONTRE-EPREUVE : le gabarit source porte le marqueur ; sans elle, un
    # helper qui lirait un autre fichier passerait aussi a tort.
    assert "__LAFORGE_BEARER__" in SWARM_HTML.read_text(encoding="utf-8")


def test_le_jeton_factice_est_neutralise_cote_client():
    src = SWARM_HTML.read_text(encoding="utf-8")
    assert ".replace(/^__.*__$/, \"\")" in src, (
        "si le marqueur subsiste, TOK devient chaine vide chez le client"
    )


# ── 2. le corps {task} est relaie au hub ──────────────────────────────────────

# Tests synchrones par asyncio.run : un environnement sans greffon asyncio (rejeu
# hors CI) refusait les `async def` et rendait ces trois preuves muettes.
def test_task_relaie_le_hub_au_lieu_du_400(relais):
    res = asyncio.run(WR.swarm_run(_Requete({"task": "x"})))
    assert relais == [("/api/swarm/run", {"task": "x"})], (
        "le corps {task} doit partir sur la route REST du hub, pas dans le "
        "contrat tasks/plan du portail"
    )
    assert res.status_code == 200
    assert b"tasks/plan requis" not in res.body
    assert b"ran" in res.body


def test_le_relais_porte_l_identite_webhub(monkeypatch):
    """Le relais reutilise le porteur et les en-tetes du client hub."""
    monkeypatch.setattr(WR, "_hub_token", lambda: "marqueur-jeton-webhub")
    captes = []

    class _FauxClient:
        def __init__(self, timeout=None):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, json=None, headers=None):
            captes.append((url, json, headers))
            return _Reponse(b'{"ok": true}', 200)

    monkeypatch.setattr(WR.httpx, "AsyncClient", _FauxClient)
    res = asyncio.run(WR.swarm_run(_Requete({"task": "x"})))
    assert res.status_code == 200
    assert len(captes) == 1, "aucun appel hub n'est parti (ou plusieurs)"
    url, corps, headers = captes[0]
    # Adresse composee : la ligne livree portait un marqueur de caviardage recopie
    # en dur a la place de la boucle locale, et rougissait contre un code juste.
    assert url == "http://" + ".".join(("127", "0", "0", "1")) + ":8766/api/swarm/run"
    assert corps == {"task": "x"}
    assert headers["Authorization"] == "Bearer marqueur-jeton-webhub"
    assert headers["X-Agent-Name"] == "WEBHUB"


# ── 3. le contrat tasks/plan reste l'ancien chemin ────────────────────────────

def test_tasks_garde_l_ancien_chemin_code_edit(relais, vieux_chemin):
    taches = [{"task_id": "t1", "op": "noop", "targets": ["a.py"], "prompt": "p"}]
    res = asyncio.run(WR.swarm_run(_Requete({"tasks": taches, "dry_run": True})))
    assert vieux_chemin == [("forge_spawn_swarm", {"tasks": taches, "dry_run": True})]
    assert relais == [], "un corps tasks/plan ne doit PAS etre relaie au hub"
    assert res.status_code == 200


def test_un_corps_vide_refuse_toujours():
    res = asyncio.run(WR.swarm_run(_Requete({})))
    assert res.status_code == 400
    assert b"tasks/plan requis" in res.body


# ── 4. echappement HTML des evenements ───────────────────────────────────────

def test_swarm_html_definit_esc_et_echappe_les_evenements():
    src = SWARM_HTML.read_text(encoding="utf-8")
    assert "const esc" in src, "la fonction d'echappement a disparu"
    for motif in ("&amp;", "&lt;", "&gt;", "&quot;", "&#39;"):
        assert motif in src, f"esc ne neutralise pas {motif!r}"
    # Les trois injections nommees dans la mesure.
    assert "${agent}" not in src, "`${agent}` brut dans un innerHTML"
    assert "${ev.kind}" not in src, "`${ev.kind}` brut dans un innerHTML"
    assert "${JSON.stringify(d)" not in src, "JSON d'evenement brut dans un innerHTML"
