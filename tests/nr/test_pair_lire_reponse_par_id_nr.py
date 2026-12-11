# -*- coding: utf-8 -*-
"""NR (30/11, consigne pair_lire_reponses_par_id) — relecture d'une réponse par son identifiant APR.

Mesure : la réponse `apr_351862994ca07ae6` (déposée par `forge_pair_quarantaine --repondre`) a été lue
une fois ; l'outil ne rendait que les `unread` et n'acceptait aucun identifiant : ChatGPT ne pouvait
plus jamais la rouvrir. `id` rend MAINTENANT CETTE réponse, lue ou non, SI ET SEULEMENT SI elle est
adressée au pair appelant — la boîte d'un autre pair dit « introuvable », au même titre qu'un id qui
n'existe nulle part, sans rien révéler (commits d612b8a3f8e7, 4e7d43d7aeae). Sans `id`, flux inchangé.

Chemin réel : `construire_serveur(oauth=False)` + `call_tool`, seule l'identité du client (normalement
tirée du jeton Bearer) est posée par `client_courant`. Hors réseau, données factices.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MOI = "claude-1"          # client du pair qui lit
AUTRE = "gpt-1"           # un AUTRE pair, meme registre, autre nom -> autre boite
APR_MOI = "apr_351862994ca07ae6"     # forme reelle : "apr_" + secrets.token_hex(8) = 16 hex
APR_AUTRE = "apr_0f1e2d3c4b5a6978"


@pytest.fixture()
def pair(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("nr_pair_lire_reponse_par_id",
                                                  ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    db = tmp_path / "m2m.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE agent_messages (id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, "
                "correlation_id TEXT, method TEXT, payload TEXT, status TEXT, created_at TEXT)")
    con.commit()
    con.close()
    registre = tmp_path / "clients.json"
    registre.write_text(json.dumps([{"client_id": MOI, "client_name": "Claude"},
                                    {"client_id": AUTRE, "client_name": "ChatGPT"}]), encoding="utf-8")
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    monkeypatch.syspath_prepend(str(ROOT))
    monkeypatch.setenv("NOKIDO_BRIDGE_OAUTH_CLIENTS", str(registre))
    monkeypatch.setattr(m, "chemin_m2m", lambda: str(db))
    monkeypatch.setattr(m, "dossier_sandbox", lambda: sandbox)
    from nokido_agent.app import forge_postal
    monkeypatch.setattr(forge_postal, "DB", tmp_path / "postal.db")   # l'accuse « reponse lue » y est poste
    etat = {"client": MOI}
    monkeypatch.setattr(m, "client_courant", lambda _mod: etat["client"])
    return m, db, etat


def _poser(db, ident, vers, statut="unread"):
    con = sqlite3.connect(db)
    con.execute("INSERT INTO agent_messages VALUES (?,?,?,?,?,?,?,?)",
                (ident, "OWNER_APPROBATION", vers, ident, "pair.reponse",
                 json.dumps({"intent": "OK_DONE"}), statut, "2026-11-30T10:00:00+00:00"))
    con.commit()
    con.close()


def _statut(db, ident):
    con = sqlite3.connect(db)
    try:
        return con.execute("SELECT status FROM agent_messages WHERE id=?", (ident,)).fetchone()[0]
    finally:
        con.close()


def _serveur(m):
    return m.construire_serveur(oauth=False)


def _appel(serveur, args=None):
    """Appel REEL de l'outil, sortie denoue de rediger()."""
    res = asyncio.run(serveur.call_tool("lire_reponses", args or {}))
    contenu = res[1] if isinstance(res, tuple) else res
    if not isinstance(contenu, dict):
        contenu = json.loads(contenu[0].text)
    contenu = contenu.get("result", contenu)
    if isinstance(contenu, dict) and isinstance(contenu.get("contenu"), str):
        try:
            return json.loads(contenu["contenu"])
        except ValueError:
            pass
    return contenu


def test_reponse_deja_lue_se_relecture_par_son_id(pair):
    m, db, _etat = pair
    _poser(db, APR_MOI, "PAIR:" + MOI)
    serveur = _serveur(m)
    premiere = _appel(serveur)
    assert premiere["ok"] is True, premiere
    assert [r["id"] for r in premiere["reponses"]] == [APR_MOI]
    assert _appel(serveur)["reponses"] == [], "la reponse lue revient dans le flux normal"
    # Le defaut constate : elle est lue, l'outil ne la rend plus. Par son identifiant, si : 
    relue = _appel(serveur, {"id": APR_MOI})
    assert relue["ok"] is True, relue
    assert [r["id"] for r in relue["reponses"]] == [APR_MOI]
    assert relue["reponses"][0]["charge"] == {"intent": "OK_DONE"}
    assert relue["reponses"][0]["methode"] == "pair.reponse"
    assert _appel(serveur, {"id": APR_MOI})["ok"] is True      # relecture idempotente
    assert _appel(serveur)["reponses"] == []                    # et le flux normal reste ferme
    assert _statut(db, APR_MOI) == "read"                       # rendue = lue


def test_id_d_un_autre_pair_introuvable_sans_reveler_sa_boite(pair):
    m, db, etat = pair
    _poser(db, APR_MOI, "PAIR:" + MOI)
    _poser(db, APR_AUTRE, "PAIR:" + AUTRE)
    serveur = _serveur(m)
    rep = _appel(serveur, {"id": APR_AUTRE})
    assert rep["ok"] is False and rep["erreur"] == "introuvable", rep
    brut = json.dumps(rep, ensure_ascii=False)
    assert APR_AUTRE not in brut and "gpt" not in brut.lower(), brut
    # la boite d'autrui n'est pas touchee : sa reponse est toujours non lue, et rendue a lui seul
    assert _statut(db, APR_AUTRE) == "unread"
    etat["client"] = AUTRE
    assert [r["id"] for r in _appel(serveur)["reponses"]] == [APR_AUTRE]


def test_sans_id_seules_les_non_lues_comme_avant(pair):
    m, db, _etat = pair
    _poser(db, "apr_1111111111111111", "PAIR:" + MOI)
    _poser(db, "apr_2222222222222222", "PAIR:" + MOI, statut="read")
    _poser(db, "apr_3333333333333333", "PAIR:" + AUTRE)
    serveur = _serveur(m)
    rep = _appel(serveur)
    assert rep["ok"] is True and [r["id"] for r in rep["reponses"]] == ["apr_1111111111111111"], rep
    assert _appel(serveur)["reponses"] == [], "une reponse lue revient"
    # id absent ou null = flux normal (une non lue de plus arrive entre temps)
    _poser(db, "apr_4444444444444444", "PAIR:" + MOI)
    assert [r["id"] for r in _appel(serveur, {"id": None})["reponses"]] == ["apr_4444444444444444"]
    assert _appel(serveur)["reponses"] == []


@pytest.mark.parametrize("malforme", [
    "", "r_hier", "apr_", "apr_zzzzzzzzzzzzzzzz", "apr_351862994ca07ae", "apr_351862994ca07ae66",
    "APR_351862994ca07ae6", " apr_351862994ca07ae6", "apr_351862994ca07ae6 ", "../apr_351862994ca07ae6",
    "pair_00", "apr_351862994ca07ae6\n",
])
def test_id_mal_forme_refuse_explicite(pair, malforme):
    m, db, _etat = pair
    _poser(db, APR_MOI, "PAIR:" + MOI)
    serveur = _serveur(m)
    rep = _appel(serveur, {"id": malforme})
    assert rep["ok"] is False and rep["erreur"] == "identifiant mal forme", rep
    assert [r["id"] for r in _appel(serveur)["reponses"]] == [APR_MOI], "un id refuse ne doit rien consommer"


def test_le_schema_mcp_declare_le_parametre_id(pair):
    m, _db, _etat = pair
    outil = next(t for t in asyncio.run(_serveur(m).list_tools()) if t.name == "lire_reponses")
    schema = outil.inputSchema or {}
    assert "id" in (schema.get("properties") or {}), schema
    assert "id" not in (schema.get("required") or []), schema
    assert "apr_" in (outil.description or ""), outil.description
