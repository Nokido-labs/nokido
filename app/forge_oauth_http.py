"""forge_oauth_http.py - points HTTP OAuth des clients du hub (E3 du plan docs/PLAN_OAUTH_MCP_HUB_20261102.md).

Couche MINCE : chaque route traduit HTTP <-> `forge_oauth_clients.AutoriteClientsHub` (etat) et
`forge_oauth_route` (validateurs, metadonnees). Aucune decision d'autorisation n'est prise ici.

INTERRUPTEUR (`NOKIDO_OAUTH_CLIENTS`, eteint par defaut, lu A CHAQUE requete) : eteint, le hub garde EXACTEMENT son
comportement (decouverte 404 « Bearer token auth only », /oauth/token delegue au flot RFC 8693 des jobs).

CONSENTEMENT OBLIGATOIRE : /oauth/authorize ne rend jamais de code ; il ouvre une demande et une page d'attente qui
interroge /oauth/authorize/etat. La decision vient de `decider()` (branchee au tray owner en E4).

Normes : RFC 9728, 8414, 9207 (decouverte, iss) ; RFC 7591 §3.2.1 (201) ; RFC 6749 §4.1.2.1 (jamais de redirection
vers une URI non verifiee), §5.1 (`Cache-Control: no-store`, `Pragma: no-cache`) ; RFC 7009 (revocation).
NR : tests/nr/test_oauth_e3_http_nr.py
"""
from __future__ import annotations

__FORGE_COLOR__ = "membrane/autorisation-clients-oauth-http : routes OAuth du hub, couche mince sur l'autorite"

import contextvars
import hashlib
import html
import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from app import forge_oauth_route as _R

_LOG = logging.getLogger("Nokido.OAuthHttp")

POINTS = {"authorization_endpoint": "/oauth/authorize", "token_endpoint": "/oauth/token",
          "registration_endpoint": "/oauth/register", "revocation_endpoint": "/oauth/revoke",
          "jwks_uri": "/.well-known/jwks.json"}
_SANS_CACHE = {"Cache-Control": "no-store", "Pragma": "no-cache"}

_VERROU = threading.Lock()
_ATTENTE: Dict[str, Dict[str, Any]] = {}          # demande -> {cree, decision_url|None}
_AUTORITE: List[Optional[Callable]] = [None]
_NOTIFIER: List[Optional[Callable]] = [None]
_EMETTEUR: List[str] = ["http://127.0.0.1:8766"]
_VERIF_REQUETE: contextvars.ContextVar = contextvars.ContextVar("nokido_oauth_dpop_verif", default=None)


def _bearer_seul() -> JSONResponse:
    return JSONResponse({"error": "not_supported", "description": "This server uses Bearer token auth only"},
                        status_code=404)


def demandes_en_attente() -> List[str]:
    with _VERROU:
        return [k for k, v in _ATTENTE.items() if v.get("decision_url") is None]


def decider(ident: str, accord: bool, identite: str = "", ring: int = 3) -> str:
    """Decision owner (E4 : appelee depuis le tray). Rend l'URL de retour au client (code ou access_denied)."""
    autorite = _AUTORITE[0]()
    url = autorite.accorder(ident, identite=identite, ring=ring) if accord else autorite.refuser(ident)
    with _VERROU:
        if ident in _ATTENTE:
            _ATTENTE[ident]["decision_url"] = url
    _LOG.warning("[oauth] demande %s %s (identite=%s ring=%s)", ident, "ACCORDEE" if accord else "REFUSEE",
                 identite or "-", ring)
    return url


def entetes_defi_401(emetteur: str, auth_presente: bool) -> Dict[str, str]:
    """E5 : en-tetes du 401 de /mcp. Eteint : {} (hub inchange). Arme : defi RFC 6750 §3 + RFC 9728 §5.1
    (`resource_metadata`), par lequel un client MCP decouvre seul l'autorite ; `invalid_token` seulement si un jeton
    a ete presente (RFC 6750 §3.1 : sans jeton, pas de code d'erreur)."""
    if not _R.clients_oauth_armes():
        return {}
    return {"WWW-Authenticate": _R.defi_www_authenticate(emetteur, "/mcp",
                                                         erreur="invalid_token" if auth_presente else None)}


def poser_verification_requete(jeton: str, charge: Dict[str, Any]) -> contextvars.Token:
    """Pose le resultat DPoP verifie une seule fois pour cette requete HTTP (evite faux rejeu jti)."""
    h = hashlib.sha256(jeton.encode("utf-8")).hexdigest()
    return _VERIF_REQUETE.set((h, charge))


def verifier_requete_client(
    jeton: str,
    schema: str,
    dpop_headers: List[str],
    methode: str,
    uri: str,
    emetteur: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], Dict[str, str]]:
    """Verifie un appel /mcp pour un jeton OAuth client (DPoP §7.1, observation ou bascule client `exiger_dpop`)."""
    if not _R.clients_oauth_armes():
        return None, "clients OAuth desarmes", {}
    if _AUTORITE[0] is None:
        return None, "autorite OAuth non montee", {}
    autorite = _AUTORITE[0]()
    base = (emetteur or _EMETTEUR[0]).rstrip("/")
    if len(dpop_headers) > 1:
        return None, "invalid_dpop_proof:plusieurs en-tetes DPoP", {
            "WWW-Authenticate": _R.defi_www_authenticate(base, "/mcp", erreur="invalid_dpop_proof", schema="DPoP"),
        }
    dpop_preuve = dpop_headers[0] if dpop_headers else None
    charge, motif = autorite.verifier_acces(
        jeton, dpop_preuve=dpop_preuve, methode=methode, uri=uri, schema=schema
    )
    if charge is not None:
        extra = {"DPoP-Nonce": autorite.generer_nonce()} if getattr(autorite, "use_dpop_nonce", False) else {}
        return charge, None, extra
    motif_s = motif or "invalid_token"
    if motif_s.startswith("use_dpop_nonce"):
        hdrs = {
            "WWW-Authenticate": _R.defi_www_authenticate(base, "/mcp", erreur="use_dpop_nonce", schema="DPoP"),
            "DPoP-Nonce": autorite.generer_nonce(),
        }
        return None, motif_s, hdrs
    if motif_s.startswith("invalid_dpop_proof"):
        hdrs = {
            "WWW-Authenticate": _R.defi_www_authenticate(base, "/mcp", erreur="invalid_dpop_proof", schema="DPoP"),
        }
        return None, motif_s, hdrs
    return None, motif_s, {
        "WWW-Authenticate": _R.defi_www_authenticate(base, "/mcp", erreur="invalid_token", schema="Bearer"),
    }


def verifier_jeton_client(jeton: str):
    """E5 : (charge, None) ou (None, motif) pour un jeton d'acces OAuth presente a /mcp.

    Interrupteur eteint ou autorite non montee = REFUS dit (jamais une acceptation par defaut). La verification
    complete (signature ES256, iss, aud, exp, jti/famille revoques) est celle de l'autorite, sans recopie.
    """
    cached = _VERIF_REQUETE.get()
    if cached is not None and cached[0] == hashlib.sha256((jeton or "").encode("utf-8")).hexdigest():
        return cached[1], None
    if not _R.clients_oauth_armes():
        return None, "clients OAuth desarmes"
    if _AUTORITE[0] is None:
        return None, "autorite OAuth non montee"
    return _AUTORITE[0]().verifier_acces(jeton)


def routes(fournir_autorite: Callable, emetteur: str, delegue_jeton: Callable,
           notifier: Optional[Callable[[str, Dict[str, Any]], None]] = None) -> List[Route]:
    """Routes a monter dans le hub. `delegue_jeton` = le point /oauth/token RFC 8693 existant (inchange)."""
    _AUTORITE[0] = fournir_autorite
    _NOTIFIER[0] = notifier
    base = emetteur.rstrip("/")
    _EMETTEUR[0] = base

    async def decouverte_ressource(request: Request) -> Response:
        if not _R.clients_oauth_armes():
            return _bearer_seul()
        aut = fournir_autorite()
        extra = aut.scopes_supportes() if hasattr(aut, "scopes_supportes") else None
        return JSONResponse(_R.metadonnees_ressource(base, "/mcp", scopes_extra=extra))

    async def decouverte_autorite(request: Request) -> Response:
        if not _R.clients_oauth_armes():
            return _bearer_seul()
        aut = fournir_autorite()
        extra = aut.scopes_supportes() if hasattr(aut, "scopes_supportes") else None
        return JSONResponse(_R.metadonnees_autorite(base, POINTS, scopes_extra=extra))

    async def jwks(request: Request) -> Response:
        if not _R.clients_oauth_armes():
            return _bearer_seul()
        return JSONResponse(fournir_autorite().jwks())

    async def inscription(request: Request) -> Response:
        if not _R.clients_oauth_armes():
            return _bearer_seul()
        try:
            meta = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"error": "invalid_client_metadata"}, status_code=400, headers=_SANS_CACHE)
        client, err = fournir_autorite().inscrire(meta if isinstance(meta, dict) else {})
        if err:
            # dit : sans cette trace, le refus d'un vrai client (localhost, 3/11) ne se voyait que chez le client
            _LOG.warning("[oauth] inscription refusee (%s) : client=%r redirections=%r", err,
                         str((meta or {}).get("client_name", ""))[:60] if isinstance(meta, dict) else "",
                         (meta or {}).get("redirect_uris") if isinstance(meta, dict) else None)
            return JSONResponse({"error": err}, status_code=400, headers=_SANS_CACHE)
        return JSONResponse(client, status_code=201, headers=_SANS_CACHE)

    async def gestion_inscription(request: Request) -> Response:
        """RFC 7592 GET|PUT|DELETE <registration_client_uri>, Bearer = registration_access_token (lot C, IDN-RAT)."""
        if not _R.clients_oauth_armes():
            return _bearer_seul()
        cid = str(request.path_params.get("client_id") or "")
        entete = request.headers.get("authorization") or ""
        rat = entete[7:].strip() if entete[:7].lower() == "bearer " else ""
        meta: Dict[str, Any] = {}
        if request.method == "PUT":
            try:
                meta = await request.json()
            except Exception:  # noqa: BLE001
                return JSONResponse({"error": "invalid_client_metadata"}, status_code=400, headers=_SANS_CACHE)
            if not isinstance(meta, dict):
                return JSONResponse({"error": "invalid_client_metadata"}, status_code=400, headers=_SANS_CACHE)
        statut, corps = fournir_autorite().gerer_inscription(request.method, cid, rat, meta)
        if statut == 401:
            return JSONResponse(corps, status_code=401, headers=dict(
                _SANS_CACHE, **{"WWW-Authenticate": 'Bearer error="invalid_token"'}))
        if statut == 204:
            return Response(status_code=204, headers=_SANS_CACHE)
        if statut == 202 and corps.get("a_valider"):
            # IDN-RAT-002 : redirect_uris hors loopback -> decision owner au tray, rien d'applique avant le Oui.
            from app import forge_ordres_bureau as _ob
            ordre = _ob.deposer_oauth_client_admin(
                "RFC7592", "modifier_rfc7592", cid, {"client_id": cid, "changes": corps.get("changes") or {}},
                motif="Client OAuth %s demande de nouvelles redirect_uris (RFC 7592)" % cid)
            _ADMIN_ORDRES_ETAT[ordre["id"]] = {"etat": "en_attente_tray", "op": "modifier_rfc7592", "client_id": cid}
            corps = {"statut": "en_attente_tray", "ordre_id": ordre["id"],
                     "registration_access_token": corps.get("registration_access_token"),
                     "registration_client_uri": corps.get("registration_client_uri")}
        return JSONResponse(corps, status_code=statut, headers=_SANS_CACHE)

    async def autorisation(request: Request) -> Response:
        if not _R.clients_oauth_armes():
            return _bearer_seul()
        params = dict(request.query_params)
        ident, err, peut, url = fournir_autorite().demander_autorisation(params)
        if err:
            if peut and url:
                return RedirectResponse(url, status_code=302)
            return HTMLResponse("<h1>Demande OAuth refusee</h1><p>%s</p>" % html.escape(err), status_code=400)
        with _VERROU:
            _ATTENTE[ident] = {"cree": time.time(), "decision_url": None}
        _dem = fournir_autorite().demande(ident) or {}
        _cli = fournir_autorite().client(_dem.get("client_id", "")) or {}

        def _propre(val: Any, n: int = 200) -> str:
            return str(val)[:n].replace("\n", " ").replace("\r", " ") if val is not None else "-"

        _LOG.warning(
            "[oauth] demande %s OUVERTE (client=%s redirect=%s resource=%s scope=%s state_len=%d)",
            ident, _propre(_cli.get("client_name") or _dem.get("client_id"), 60),
            _propre(_dem.get("redirect_uri")), _propre(_dem.get("resource")),
            _propre(_dem.get("scope"), 120), len(str(params.get("state") or "")),
        )
        if _NOTIFIER[0]:
            try:
                _NOTIFIER[0](ident, fournir_autorite().demande(ident) or {})
            except Exception:  # noqa: BLE001 - dit : sans notification, l'owner ne verra pas la demande
                _LOG.warning("[oauth] notification de consentement ECHOUEE pour %s", ident, exc_info=True)
        page = ("<h1>Consentement demande a l'owner de Nokido</h1><p>Demande <code>%s</code>. Cette page se met a "
                "jour seule.</p><meta http-equiv='refresh' content='3;url=/oauth/authorize/etat?demande=%s'>"
                % (html.escape(ident), html.escape(ident)))
        return HTMLResponse(page, status_code=200, headers=_SANS_CACHE)

    async def etat(request: Request) -> Response:
        if not _R.clients_oauth_armes():
            return _bearer_seul()
        ident = request.query_params.get("demande", "")
        with _VERROU:
            e = _ATTENTE.get(ident)
        if e is None:
            return HTMLResponse("<h1>Demande inconnue ou expiree</h1>", status_code=404)
        if e["decision_url"] is None:
            return HTMLResponse("<p>En attente du consentement de l'owner...</p><meta http-equiv='refresh' "
                                "content='3'>", status_code=202, headers=_SANS_CACHE)
        with _VERROU:
            _ATTENTE.pop(ident, None)
        return RedirectResponse(e["decision_url"], status_code=302)

    async def jeton(request: Request) -> Response:
        if _R.clients_oauth_armes():
            # Le corps est LU UNE FOIS et MEMORISE par Starlette : le delegue RFC 8693 (`delegue_jeton`) le relit
            # par `request.body()`. Sans ce prechargement, `request.form()` ci-dessous consommait le flux et le
            # delegue levait RuntimeError("Stream consumed") -> 500 server_error pour TOUT echange (mesure 02/12,
            # job_3c02242d7d34 ; sandbox/logs/oauth_token_erreurs.jsonl). La cause se lisait comme un refus de
            # portee cote client.
            # NR tests/nr/test_hub_client_echange_refuse_nr.py.
            await request.body()
            form = dict(await request.form())
            if form.get("grant_type") in ("authorization_code", "refresh_token"):
                dpop_hdrs = request.headers.getlist("dpop")
                if len(dpop_hdrs) > 1:
                    return JSONResponse(
                        {"error": "invalid_dpop_proof", "error_description": "plusieurs en-tetes DPoP"},
                        status_code=400, headers=_SANS_CACHE,
                    )
                dpop_preuve = dpop_hdrs[0] if dpop_hdrs else None
                autorite = fournir_autorite()
                if hasattr(autorite, "jeton_reponse"):
                    statut, corps, extra = autorite.jeton_reponse(
                        form, dpop_preuve=dpop_preuve, methode=request.method, url=str(request.url)
                    )
                else:
                    statut, corps = autorite.jeton(form)
                    extra = {}
                return JSONResponse(corps, status_code=statut, headers=dict(_SANS_CACHE, **extra))
        return await delegue_jeton(request)

    async def revocation(request: Request) -> Response:
        if not _R.clients_oauth_armes():
            return _bearer_seul()
        statut, corps = fournir_autorite().revoquer(dict(await request.form()))
        return JSONResponse(corps, status_code=statut, headers=_SANS_CACHE)

    return [
        Route("/.well-known/oauth-protected-resource", decouverte_ressource, methods=["GET"]),
        Route("/.well-known/oauth-protected-resource/mcp", decouverte_ressource, methods=["GET"]),
        Route("/.well-known/oauth-authorization-server", decouverte_autorite, methods=["GET"]),
        Route("/.well-known/oauth-authorization-server/mcp", decouverte_autorite, methods=["GET"]),
        Route("/.well-known/jwks.json", jwks, methods=["GET"]),
        Route("/oauth/register", inscription, methods=["POST"]),
        Route("/oauth/register/{client_id}", gestion_inscription, methods=["GET", "PUT", "DELETE"]),
        Route("/oauth/authorize", autorisation, methods=["GET"]),
        Route("/oauth/authorize/etat", etat, methods=["GET"]),
        Route("/oauth/token", jeton, methods=["POST"]),
        Route("/oauth/revoke", revocation, methods=["POST"]),
    ]


def outils_autorises_client(client_id: str, charge: Optional[Dict[str, Any]] = None) -> Optional[frozenset]:
    """Outils MCP autorises pour un jeton OAuth client (IDN-PAGE-004).
    Retourne None si le client n'a aucune restriction d'outils declaree."""
    aut_outils = None
    if _AUTORITE[0] is not None and client_id:
        aut = _AUTORITE[0]()
        if hasattr(aut, "outils_autorises"):
            aut_outils = aut.outils_autorises(client_id)
    tok_outils = None
    scope_str = str((charge or {}).get("scope") or "")
    portees = scope_str.split()
    if "mcp:tools_scoped" in portees or any(p.startswith("tool:") for p in portees):
        tok_outils = frozenset(p[5:] for p in portees if p.startswith("tool:") and len(p) > 5)
    if aut_outils is not None and tok_outils is not None:
        return aut_outils & tok_outils
    return aut_outils if aut_outils is not None else tok_outils


_ADMIN_ORDRES_ETAT: Dict[str, Dict[str, Any]] = {}


def routes_admin_clients(
    fournir_autorite: Callable,
    verifier_proprietaire: Callable[[Request], bool],
    ordres_bureau=None,
    ring_admin=None,
    emetteur: str = "http://127.0.0.1:8766",
) -> List[Route]:
    """Routes JSON locales `/admin/clients*` (lot A, IDN-PAGE-001..008).

    - Chaque route (GET et POST) exige `_appelant_loopback_du_proprietaire` ET une origine locale (sinon 403).
    - Chaque ecriture (POST inscrire, modifier, revoquer) depose une decision `oauth-client-admin` au tray et
      n'ecrit AUCUN fichier sans le Oui de l'owner.
    """
    from app import forge_oauth_clients as _OC

    if ordres_bureau is None:
        from app import forge_ordres_bureau as ordres_bureau  # type: ignore[no-redef]
    if ring_admin is None:
        from app import forge_ring_admin as ring_admin  # type: ignore[no-redef]

    base = emetteur.rstrip("/")
    origines_admises = frozenset({
        base,
        "http://127.0.0.1:8766",
        "http://localhost:8766",
        "http://[::1]:8766",
    })
    # Lot C A2 : plus de « testclient » (artefact de test en production) ; les NR passent un hote loopback reel.
    hotes_loopback = frozenset({"127.0.0.1", "::1", "localhost"})

    def _verifier_owner_local(request: Request) -> bool:
        host = (request.client.host if request.client else "") or ""
        if host.lower() not in hotes_loopback:
            return False
        origine = (request.headers.get("origin") or "").strip().rstrip("/")
        if origine:
            if origine not in origines_admises:
                return False
        else:
            referer = (request.headers.get("referer") or "").strip()
            if referer and not any(referer == o or referer.startswith(o + "/") for o in origines_admises):
                return False
        try:
            return bool(verifier_proprietaire(request))
        except Exception:  # noqa: BLE001 - fail-closed
            return False

    def _refus_403(raison: str = "reserve a l'owner local") -> JSONResponse:
        return JSONResponse({"ok": False, "error": "forbidden", "detail": raison}, status_code=403, headers=_SANS_CACHE)

    def _decideur_admin(cible: str, oui: bool, parametres: Optional[Dict[str, Any]] = None,
                        ordre_id: str = "") -> Dict[str, Any]:
        err_hmac = ordres_bureau.consommer_empreinte(ordre_id, parametres)
        if not oui:
            res = {"ok": False, "applique": False, "decision": "refuse par l'owner"}
            if ordre_id:
                _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="refuse")
            return res
        if err_hmac:
            res = {"ok": False, "applique": False, "error": err_hmac}
            if ordre_id:
                _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="refuse")
            return res
        if not isinstance(parametres, dict):  # lot C : refus explicite (un assert disparait sous -O)
            res = {"ok": False, "applique": False, "error": "parametres_invalides"}
            if ordre_id:
                _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="echec")
            return res
        op = parametres.get("op")
        autorite = fournir_autorite()
        accord_ref = ordre_id or "tray"

        if op == "inscrire":
            meta = dict(parametres.get("meta") or {})
            per = dict(parametres.get("perimetre") or {})
            client, err = autorite.inscrire_owner_page(meta, per, auteur="owner", accord_tray=accord_ref)
            if err or client is None:
                res = {"ok": False, "applique": False, "error": err or "echec_inscription"}
                _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="echec")
                return res
            cid = client["client_id"]
            r_reg = ring_admin.inscrire_client_oauth(
                "OAUTH_" + cid,
                per.get("ring", 3),
                "inscription page clients OAuth %s (%s)" % (accord_ref, client.get("client_name") or cid),
                write_paths=per.get("write_paths"),
            )
            if not r_reg.get("ok"):
                res = {"ok": False, "applique": False, "error": r_reg.get("error") or "echec_registre"}
                _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="echec")
                return res
            res = {"ok": True, "applique": True, "op": "inscrire", "client_id": cid, "client": client}
            _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="applique")
            return res

        if op == "modifier":
            cid = str(parametres.get("client_id") or "")
            per = dict(parametres.get("perimetre") or {})
            client, err = autorite.modifier_perimetre(cid, per, auteur="owner", accord_tray=accord_ref)
            if err or client is None:
                res = {"ok": False, "applique": False, "error": err or "echec_modification"}
                _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="echec")
                return res
            r_reg = ring_admin.inscrire_client_oauth(
                "OAUTH_" + cid,
                per.get("ring", 3),
                "modification page clients OAuth %s" % accord_ref,
                write_paths=per.get("write_paths"),
            )
            if not r_reg.get("ok"):
                res = {"ok": False, "applique": False, "error": r_reg.get("error") or "echec_registre"}
                _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="echec")
                return res
            res = {"ok": True, "applique": True, "op": "modifier", "client_id": cid, "client": client}
            _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="applique")
            return res

        if op == "revoquer":
            cids = list(parametres.get("client_ids") or [])
            motif = str(parametres.get("motif") or "")
            if len(cids) == 1:
                r_rev = autorite.revoquer_client(cids[0], auteur="owner", motif=motif, accord_tray=accord_ref)
                if not r_rev.get("ok"):
                    res = {"ok": False, "applique": False, "error": r_rev.get("raison") or "echec_revocation"}
                    _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="echec")
                    return res
                ring_admin.retirer_client_oauth("OAUTH_" + cids[0], "revocation page clients OAuth %s" % accord_ref)
                res = {"ok": True, "applique": True, "op": "revoquer", "resultat": r_rev}
                _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="applique")
                return res
            r_lot = autorite.revoquer_lot(cids, auteur="owner", motif=motif, accord_tray=accord_ref)
            for cid in r_lot.get("revoques") or []:
                ring_admin.retirer_client_oauth("OAUTH_" + cid, "revocation lot page clients OAuth %s" % accord_ref)
            res = {"ok": True, "applique": True, "op": "revoquer", "resultat": r_lot}
            _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="applique")
            return res

        if op == "modifier_rfc7592":  # IDN-RAT-002 : redirect_uris hors loopback, appliquees au Oui seulement
            cid = str(parametres.get("client_id") or "")
            client, err = autorite.appliquer_meta_rfc7592(cid, dict(parametres.get("changes") or {}),
                                                          auteur="owner", accord_tray=accord_ref)
            res = ({"ok": True, "applique": True, "op": op, "client_id": cid} if client is not None
                   else {"ok": False, "applique": False, "error": err or "echec_modification"})
            _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="applique" if client is not None else "echec")
            return res

        res = {"ok": False, "applique": False, "error": "operation inconnue : %r" % (op,)}
        _ADMIN_ORDRES_ETAT[ordre_id] = dict(res, etat="echec")
        return res

    ordres_bureau.enregistrer_decideur("oauth-client-admin", _decideur_admin)

    async def admin_clients_page(request: Request) -> Response:
        """Sert la page locale « Clients OAuth » (lot B) sous la MEME garde owner loopback que ses appels : la page
        n'est jamais servie a un appelant qui ne pourrait pas l'utiliser. CSP stricte : la page n'a ni script ni
        style en ligne ; aucune trame (anti-clickjacking sur des gestes owner)."""
        if not _verifier_owner_local(request):
            return _refus_403()
        page = Path(__file__).resolve().parent / "web_hub" / "static" / "clients_oauth.html"
        try:
            html = page.read_text(encoding="utf-8")
        except OSError:
            return JSONResponse({"ok": False, "error": "page_absente"}, status_code=404, headers=_SANS_CACHE)
        return HTMLResponse(html, headers=dict(_SANS_CACHE, **{
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}))

    async def admin_clients_liste(request: Request) -> Response:
        if not _verifier_owner_local(request):
            return _refus_403()
        clients = fournir_autorite().lister_clients()
        return JSONResponse({"ok": True, "clients": clients}, status_code=200, headers=_SANS_CACHE)

    async def admin_clients_inscrire(request: Request) -> Response:
        if not _verifier_owner_local(request):
            return _refus_403()
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "invalid_client_metadata"}, status_code=400, headers=_SANS_CACHE)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "invalid_client_metadata"}, status_code=400, headers=_SANS_CACHE)
        meta = dict(body.get("meta") if isinstance(body.get("meta"), dict) else body)
        per_brut = body.get("perimetre") if isinstance(body.get("perimetre"), dict) else {
            k: body[k] for k in ("ring", "outils", "write_paths", "expire_le") if k in body
        }
        cid = meta.get("client_id")
        if not _OC.client_id_conforme(cid):
            return JSONResponse({"ok": False, "error": "invalid_client_id"}, status_code=400, headers=_SANS_CACHE)
        aut = fournir_autorite()
        if cid in getattr(aut, "_preinscrits", {}):
            return JSONResponse({"ok": False, "error": "client_id_reserve"}, status_code=400, headers=_SANS_CACHE)
        if aut.client(cid, inclure_revoques=True) is not None:
            return JSONResponse({"ok": False, "error": "client_id_deja_inscrit"}, status_code=400, headers=_SANS_CACHE)
        _, err = _R.valider_inscription(meta)
        if err:
            return JSONResponse({"ok": False, "error": err}, status_code=400, headers=_SANS_CACHE)
        per_norm, err_p = _OC.valider_perimetre(per_brut)
        if err_p or per_norm is None:
            return JSONResponse({"ok": False, "error": err_p}, status_code=400, headers=_SANS_CACHE)
        scope_per = _OC.perimetre_vers_scope(per_norm)
        if meta.get("scope") is not None:
            if not isinstance(meta["scope"], str) or not meta["scope"].strip() \
                    or not set(meta["scope"].split()) <= set(scope_per.split()):
                return JSONResponse({"ok": False, "error": "invalid_scope"}, status_code=400, headers=_SANS_CACHE)
        if meta.get("resource") is not None and meta["resource"] not in getattr(aut, "_ressources", {}):
            return JSONResponse({"ok": False, "error": "invalid_target"}, status_code=400, headers=_SANS_CACHE)
        ordre = ordres_bureau.deposer_oauth_client_admin(
            "HUB_ADMIN_PAGE",
            "inscrire",
            cid,
            {"meta": meta, "perimetre": per_norm},
            motif="Inscrire client OAuth %s (ring %s)" % (cid, per_norm["ring"]),
        )
        _ADMIN_ORDRES_ETAT[ordre["id"]] = {"etat": "en_attente_tray", "op": "inscrire", "client_id": cid}
        return JSONResponse(
            {"ok": True, "statut": "en_attente_tray", "a_valider": True, "ordre_id": ordre["id"], "client_id": cid},
            status_code=202,
            headers=_SANS_CACHE,
        )

    async def admin_clients_modifier(request: Request) -> Response:
        if not _verifier_owner_local(request):
            return _refus_403()
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "invalid_request"}, status_code=400, headers=_SANS_CACHE)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "invalid_request"}, status_code=400, headers=_SANS_CACHE)
        cid = str(body.get("client_id") or "")
        if not cid:
            return JSONResponse({"ok": False, "error": "client_id_requis"}, status_code=400, headers=_SANS_CACHE)
        aut = fournir_autorite()
        if cid in getattr(aut, "_preinscrits", {}):
            return JSONResponse({"ok": False, "error": "client_preinscrit_immuable"}, status_code=400, headers=_SANS_CACHE)
        existant = aut.client(cid, inclure_revoques=True)
        if existant is None:
            return JSONResponse({"ok": False, "error": "client_inconnu"}, status_code=404, headers=_SANS_CACHE)
        if existant.get("statut") in ("revoque", "expire"):
            return JSONResponse({"ok": False, "error": "client_%s" % existant.get("statut")},
                                status_code=400, headers=_SANS_CACHE)
        per_brut = body.get("perimetre") if isinstance(body.get("perimetre"), dict) else {
            k: body[k] for k in ("ring", "outils", "write_paths", "expire_le") if k in body
        }
        per_norm, err_p = _OC.valider_perimetre(per_brut)
        if err_p or per_norm is None:
            return JSONResponse({"ok": False, "error": err_p}, status_code=400, headers=_SANS_CACHE)
        ordre = ordres_bureau.deposer_oauth_client_admin(
            "HUB_ADMIN_PAGE",
            "modifier",
            cid,
            {"client_id": cid, "perimetre": per_norm},
            motif="Modifier perimetre client OAuth %s (ring %s)" % (cid, per_norm["ring"]),
        )
        _ADMIN_ORDRES_ETAT[ordre["id"]] = {"etat": "en_attente_tray", "op": "modifier", "client_id": cid}
        return JSONResponse(
            {"ok": True, "statut": "en_attente_tray", "a_valider": True, "ordre_id": ordre["id"], "client_id": cid},
            status_code=202,
            headers=_SANS_CACHE,
        )

    async def admin_clients_revoquer(request: Request) -> Response:
        if not _verifier_owner_local(request):
            return _refus_403()
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "invalid_request"}, status_code=400, headers=_SANS_CACHE)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "invalid_request"}, status_code=400, headers=_SANS_CACHE)
        bruts = body.get("client_ids")
        if bruts is None and body.get("client_id"):
            bruts = [body["client_id"]]
        if not isinstance(bruts, list) or not bruts or not all(isinstance(c, str) and c.strip() for c in bruts):
            return JSONResponse({"ok": False, "error": "client_ids_requis"}, status_code=400, headers=_SANS_CACHE)
        cids = list(dict.fromkeys(c.strip() for c in bruts))
        aut = fournir_autorite()
        if not any(aut.client(c, inclure_revoques=True) is not None for c in cids):
            return JSONResponse({"ok": False, "error": "aucun_client_connu"}, status_code=404, headers=_SANS_CACHE)
        motif = str(body.get("motif") or "")[:200]
        ordre = ordres_bureau.deposer_oauth_client_admin(
            "HUB_ADMIN_PAGE",
            "revoquer",
            ",".join(cids)[:120],
            {"client_ids": cids, "motif": motif},
            motif="Revoquer %d client(s) OAuth (%s)" % (len(cids), ", ".join(cids)[:120]),
        )
        _ADMIN_ORDRES_ETAT[ordre["id"]] = {"etat": "en_attente_tray", "op": "revoquer", "client_ids": cids}
        return JSONResponse(
            {"ok": True, "statut": "en_attente_tray", "a_valider": True, "ordre_id": ordre["id"], "client_ids": cids},
            status_code=202,
            headers=_SANS_CACHE,
        )

    async def admin_clients_action(request: Request) -> Response:
        """Lot C, contrat unique avec la page (lot B) : `POST /admin/clients {"action": inscrire|modifier|revoquer,
        ...}` reparti vers les gestionnaires existants (aucune logique dupliquee) ; action inconnue -> 400.
        Starlette garde le JSON lu en cache (`request.json()`) : retirer `action` ici le retire pour le gestionnaire."""
        if not _verifier_owner_local(request):
            return _refus_403()
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "invalid_request"}, status_code=400, headers=_SANS_CACHE)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "invalid_request"}, status_code=400, headers=_SANS_CACHE)
        gestionnaire = {"inscrire": admin_clients_inscrire, "modifier": admin_clients_modifier,
                        "revoquer": admin_clients_revoquer}.get(str(body.pop("action", "") or ""))
        if gestionnaire is None:
            return JSONResponse({"ok": False, "error": "invalid_request", "error_description": "action inconnue"},
                                status_code=400, headers=_SANS_CACHE)
        return await gestionnaire(request)

    async def admin_clients_ordre(request: Request) -> Response:
        if not _verifier_owner_local(request):
            return _refus_403()
        oid = request.path_params.get("ordre_id", "")
        etat = _ADMIN_ORDRES_ETAT.get(oid)
        if etat is None:
            return JSONResponse({"ok": False, "error": "ordre_inconnu"}, status_code=404, headers=_SANS_CACHE)
        return JSONResponse({"ok": True, "ordre_id": oid, **etat}, status_code=200, headers=_SANS_CACHE)

    return [
        Route("/admin/clients/page", admin_clients_page, methods=["GET"]),
        Route("/admin/clients", admin_clients_liste, methods=["GET"]),
        Route("/admin/clients", admin_clients_action, methods=["POST"]),
        Route("/admin/clients/inscrire", admin_clients_inscrire, methods=["POST"]),
        Route("/admin/clients/modifier", admin_clients_modifier, methods=["POST"]),
        Route("/admin/clients/revoquer", admin_clients_revoquer, methods=["POST"]),
        Route("/admin/clients/ordre/{ordre_id}", admin_clients_ordre, methods=["GET"]),
    ]
