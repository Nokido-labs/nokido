"""Route POST /oauth/token (RFC 8693) + observation des appels ring <= 3 (RFC 9449).

__FORGE_COLOR__ = "immunitaire/reconnaissance-du-soi"

Colle entre `forge_token_exchange` (logique pure) et le hub. L'echange est NEUF :
il est toujours bloquant (aucun appelant existant n'en depend). Le drapeau
d'enforcement ne concerne que `verifier_appel` sur les appels ring <= 3 : DESARME
par defaut, arme seulement par NOKIDO_OAUTH_ENFORCE=1. Aucune valeur de jeton
n'est journalisee ni renvoyee dans une erreur.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any, Dict, Iterable, Optional, Tuple
from urllib.parse import parse_qs

from app import forge_dpop
from app import forge_token_exchange as tx

TTL_JOB_MAX = 3600
RING_OBSERVE_MAX = 3
OBSERVES: list = []          # journal en memoire : aucune valeur de jeton
POLITIQUE_DEFAUT = {
    # 31/10 (accord owner) : un job redemarre un service par jeton COURT (forge_supervisor_ctl -> nokido_ensure_service)
    # au lieu de lire FORGE_TOKEN_SUPERVISOR_CTL au coffre (42 lectures mesurees en 30 min). Les gardes de l'outil
    # (world-model : pas de restart du hub par cette voie) restent. NR tests/nr/test_job_portee_ensure_service_nr.py.
    # 24/11 (owner « Portee dediee ») : demande de ressources (bail, ci_local -> demander_bail) depuis le bac, verifiee
    # par le hub sur POST /api/resource/request (refus_portee). NR tests/nr/test_portee_resource_request_rfc_nr.py.
    "JOB": {"ring": 3, "scopes": ["task:status", "task:assign", "nokido_ensure_service:appel", "resource:request"],
            "audiences": ["hub"]},
    # 30/10 (owner, option B) : portees MINIMALES, mesurees sur l'appelant reel (journal d'observation du coffre) ;
    # jamais `run:*` (trusted_script) depuis le bac. NR tests/nr/test_identite_de_job_par_script_nr.py.
    "SELF_PATCHER": {"ring": 3, "scopes": ["ask:appel"], "audiences": ["hub"]},
    "RSS_WATCHER": {"ring": 3, "scopes": ["rag:ingest"], "audiences": ["hub"]},
    # 02/12 (lot 2b) : lecteurs legitimes hors run_job, portees minimales mesurees (audit §2.2 A).
    "POST_COMMIT": {"ring": 3, "scopes": ["rag:index"], "audiences": ["hub"]},
    "SUPERVISOR_CTL": {"ring": 3, "scopes": ["nokido_ensure_service:appel"], "audiences": ["hub"]},
    "CI_REFERENCE": {"ring": 3, "scopes": ["resource:request"], "audiences": ["hub"]},
    "ROADMAP_KEEPER": {"ring": 3, "scopes": ["task:assign", "task:status"], "audiences": ["hub"]},
    "MCP_STDIO_BRIDGE": {"ring": 3, "scopes": ["mcp:appel", "rag:search", "rag:query", "task:status"],
                         "audiences": ["hub"]},
    "TASK_EXECUTOR": {"ring": 3, "scopes": ["ask:appel", "task:status", "task:assign"], "audiences": ["hub"]},
}
# Identite d'un job d'apres SON script (nom de fichier) ; DANS LE CODE, jamais dans une configuration modifiable par
# un agent. Script inconnu = JOB.
IDENTITES_PAR_SCRIPT = {
    "forge_banc_amelioration.py": "SELF_PATCHER",
    "forge_self_patcher.py": "SELF_PATCHER",
    "forge_rss_watcher.py": "RSS_WATCHER",
    "forge_post_commit.py": "POST_COMMIT",
    "forge_supervisor_ctl.py": "SUPERVISOR_CTL",
    "ci_local.py": "CI_REFERENCE",
    "forge_roadmap_keeper.py": "ROADMAP_KEEPER",
    "mcp_stdio_bridge.py": "MCP_STDIO_BRIDGE",
    "forge_task_executor.py": "TASK_EXECUTOR",
}
_ENTETES = {"Cache-Control": "no-store", "Pragma": "no-cache"}


def enforcement_arme() -> bool:
    return os.environ.get("NOKIDO_OAUTH_ENFORCE", "") == "1"


def _secret() -> bytes:
    from app.forge_integrity import get_manager
    return get_manager()._secret


def cle_test():
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec.generate_private_key(ec.SECP256R1())


def emettre_jeton_sujet(organe: str, portees: Optional[Iterable[str]] = None,
                        ttl: float = TTL_JOB_MAX, *,
                        job_id: Optional[str] = None,
                        now: Optional[float] = None) -> str:
    """Fonction unique d'emission d'un jeton de sujet (RFC 8693) pour un organe.

    Reutilisee par run_job (`emettre_pour_job`) et les lanceurs hotes.
    Fail-closed : leve RuntimeError si l'organe est inconnu, les portees hors
    politique, le TTL invalide ou le secret HMAC indisponible.
    """
    sujet = (organe or "").strip().upper()
    pol = POLITIQUE_DEFAUT.get(sujet)
    if pol is None:
        raise RuntimeError(f"organe inconnu pour jeton sujet: {organe!r}")
    portees_list: Optional[list[str]] = None
    if portees is not None:
        portees_list = [str(p).strip() for p in portees if str(p).strip()]
        if not portees_list:
            raise RuntimeError(f"portees vides pour {sujet}")
        hors = set(portees_list) - set(pol["scopes"])
        if hors:
            raise RuntimeError(f"portees hors politique pour {sujet}: {sorted(hors)}")
    try:
        ttl_f = float(ttl)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"ttl invalide pour {sujet}: {ttl!r}") from exc
    if ttl_f <= 0:
        raise RuntimeError(f"ttl invalide pour {sujet}: {ttl!r}")
    ttl_borne = max(1.0, min(ttl_f, float(TTL_JOB_MAX)))
    try:
        sec = _secret()
    except Exception as exc:
        raise RuntimeError(f"secret HMAC indisponible pour {sujet}") from exc
    if not sec:
        raise RuntimeError(f"secret HMAC vide pour {sujet}")
    jid = job_id or f"sujet_{sujet.lower()}_{uuid.uuid4().hex[:12]}"
    return tx.emettre_jeton_job(jid, sujet, ttl_borne, sec, now=now, portees=portees_list)


def preparer_env_jeton_sujet(organe: str, portees: Optional[Iterable[str]] = None,
                             ttl: float = TTL_JOB_MAX,
                             env: Optional[Dict[str, str]] = None) -> str:
    """Emet un jeton de sujet et l'injecte (avec NOKIDO_JOB_ID) dans `env` (defaut os.environ)."""
    sujet = (organe or "").strip().upper()
    jid = f"sujet_{sujet.lower()}_{uuid.uuid4().hex[:12]}"
    jeton = emettre_jeton_sujet(sujet, portees=portees, ttl=ttl, job_id=jid)
    cible = os.environ if env is None else env
    cible["NOKIDO_JOB_SUBJECT_TOKEN"] = jeton
    cible["NOKIDO_JOB_ID"] = jid
    return jid


def emettre_pour_job(job_id: str, ttl: float = TTL_JOB_MAX, identite: str = "JOB",
                     now: Optional[float] = None, script: Optional[str] = None) -> str:
    """Jeton de JOB lie au job_id ; TTL plafonne a TTL_JOB_MAX (<= duree du job). `script` : l'identite suit le
    script lance (IDENTITES_PAR_SCRIPT), sinon `identite`."""
    if script:
        identite = IDENTITES_PAR_SCRIPT.get(str(script).replace("\\", "/").rsplit("/", 1)[-1], identite)
    return emettre_jeton_sujet(identite, portees=None, ttl=ttl, job_id=job_id, now=now)


def _err(statut: int, code: str, desc: str = "") -> Tuple[int, Dict[str, Any], Dict[str, str]]:
    c = {"error": code}
    if desc:
        c["error_description"] = desc
    return statut, c, dict(_ENTETES)


def _jwk_de_preuve(preuve: str) -> Optional[Dict[str, Any]]:
    try:
        ent = json.loads(forge_dpop.b64u_decode(preuve.split(".")[0]))
        jwk = ent.get("jwk")
        return jwk if isinstance(jwk, dict) else None
    except Exception:
        return None


LIES: Dict[str, int] = {}     # job_id -> pid lance par le hub (jamais de jeton ici)
_PID_INCONNU = object()


def lier_pid(job_id: str, pid) -> None:
    """Lie le job_id au pid reellement lance (appele par le hub apres le spawn)."""
    if job_id and pid:
        LIES[job_id] = int(pid)
        while len(LIES) > 2000:
            LIES.pop(next(iter(LIES)))


def _pid_dans_arbre(pid_appelant: int, pid_job: int) -> bool:
    if pid_appelant == pid_job:
        return True
    try:
        import psutil
        return any(p.pid == pid_job for p in psutil.Process(pid_appelant).parents())
    except Exception:  # noqa: BLE001 -- processus disparu/illisible : pas de preuve de filiation
        return False


def _verif_pid(subject_token: str, pid_appelant, now) -> Optional[str]:
    """None si OK ; sinon la raison DITE du refus. Ne s'applique qu'aux jetons de jobs que le
    hub a lances (LIES) : pid appelant illisible -> refus dit, jamais accepte en silence."""
    ch = tx.lire_jeton(subject_token or "", _secret(), now)
    if not ch or ch.get("job_id") not in LIES:
        return None
    if pid_appelant is None:
        return "pid de l'appelant illisible : jeton lie au pid du job, echange refuse"
    if not _pid_dans_arbre(int(pid_appelant), LIES[ch["job_id"]]):
        return "appelant hors du process lance pour ce job"
    return None


def traiter(type_contenu: str, corps: bytes, preuve: str, url: str,
            politique: Optional[dict] = None, now: Optional[float] = None,
            pid_appelant=None):
    """RFC 8693 §2.1 -> (statut, corps, entetes) : §2.2.1 succes / §2.2.2 refus."""
    if (type_contenu or "").split(";")[0].strip().lower() != "application/x-www-form-urlencoded":
        return _err(400, "invalid_request", "corps form-urlencoded attendu (RFC 8693 §2.1)")
    p = {k: v[0] for k, v in parse_qs((corps or b"").decode("utf-8", "replace"),
                                      keep_blank_values=True).items()}
    jwk = _jwk_de_preuve(preuve or "")
    if jwk is None:
        return _err(400, "invalid_dpop_proof", "preuve DPoP absente (RFC 9449 §5)")
    etat, _raison = forge_dpop.verifier(preuve, "POST", url, jkt_attendu=forge_dpop.thumbprint(jwk))
    if etat != "LIEE":
        return _err(400, "invalid_dpop_proof", "preuve DPoP refusee")
    _raison_pid = _verif_pid(p.get("subject_token"), pid_appelant, now)
    if _raison_pid:
        return _err(400, "invalid_grant", _raison_pid)
    rep = tx.echanger(p.get("grant_type"), p.get("subject_token"), p.get("subject_token_type"),
                      p.get("job_id", ""), p.get("audience", ""), p.get("scope", ""), jwk,
                      politique or POLITIQUE_DEFAUT, _secret(), "bloquant", now=now)
    if not rep["ok"]:
        c = rep["corps"]
        return _err(400, c.get("error", "invalid_request"), c.get("error_description", ""))
    return 200, rep["corps"], dict(_ENTETES)


# 24/11 : /oauth/token rendait 500 en texte brut sans AUCUNE trace (101 journaux lus, job_d6c171e3576b) ; tout echange
# RFC 8693 retombait en silence sur le coffre. Trace durable : type + trames, JAMAIS le message (il peut porter un jeton).
# NR tests/nr/test_oauth_token_erreur_observable_nr.py.
from pathlib import Path as _Path_err
_JOURNAL_ERREURS_TOKEN = _Path_err(__file__).resolve().parents[1] / "sandbox" / "logs" / "oauth_token_erreurs.jsonl"


def _journaliser_erreur_token(exc: BaseException) -> None:
    try:
        import traceback as _tb
        trames = ["%s:%s:%s" % (os.path.basename(f.filename or "?"), f.lineno, f.name)
                  for f in _tb.extract_tb(exc.__traceback__)][-12:]
        _JOURNAL_ERREURS_TOKEN.parent.mkdir(parents=True, exist_ok=True)
        with open(_JOURNAL_ERREURS_TOKEN, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": round(time.time(), 3), "type": type(exc).__name__, "trames": trames}) + "\n")
    except Exception:  # noqa: BLE001 - muet-ok : le journal d'erreur ne doit jamais masquer la reponse 500
        pass


async def oauth_token(request):
    """Handler Starlette : POST /oauth/token. Exception -> 500 JSON `server_error` + trace durable sans message."""
    from starlette.responses import JSONResponse
    pid = None
    try:
        from app.forge_authz_shadow import resoudre_appelant
        pid = resoudre_appelant(request.client.port if request.client else None).get("pid")
    except Exception:  # noqa: BLE001 -- illisible : traiter() refuse (dit) pour un job du hub
        pid = None
    try:
        statut, corps, entetes = traiter(request.headers.get("content-type", ""),
                                         await request.body(), request.headers.get("dpop", ""),
                                         str(request.url), pid_appelant=pid)
    except Exception as exc:  # noqa: BLE001 -- erreur DITE : journal durable + corps JSON, jamais du texte brut
        _journaliser_erreur_token(exc)
        return JSONResponse({"error": "server_error",
                             "error_description": "erreur interne du point de jeton (journalisee)"},
                            status_code=500, headers=dict(_ENTETES))
    return JSONResponse(corps, status_code=statut, headers=entetes)


def observer_appel(jeton, preuve, methode, uri, scope_requis, ring: int):
    """Appel ring <= 3 : OBSERVATION (journalise, ne bloque pas) sauf enforcement arme.
    None si l'appel n'est pas concerne (ring > 3)."""
    if ring > RING_OBSERVE_MAX:
        return None
    mode = "bloquant" if enforcement_arme() else "observation"
    rep = tx.verifier_appel(jeton, preuve, methode, uri, scope_requis, _secret(), mode)
    if rep.get("aurait_refuse"):
        OBSERVES.append({"ts": round(time.time(), 3), "uri": uri, "scope_requis": scope_requis,
                         "aurait_refuse": rep["aurait_refuse"], "raison": rep.get("raison", "")})
        del OBSERVES[:-500]
    return rep


class ObservationASGI:
    """ASGI pur : sur les appels HTTP de ring <= 3, appelle observer_appel (OBSERVATION) ; sur /mcp avec un jeton
    OAuth client (at+jwt ES256), applique le controle DPoP RFC 9449 §7.1 et pose la verification de requete."""

    def __init__(self, app, ring_de=None):
        self.app = app
        self.ring_de = ring_de or (lambda scope: 99)

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            raw_headers = scope.get("headers", [])
            h = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in raw_headers}
            chemin = scope.get("path", "")
            if clients_oauth_armes() and chemin in ("/mcp", "/mcp/batch"):
                auth = h.get("authorization", "")
                sch, _, tok = auth.strip().partition(" ")
                if sch.lower() in ("dpop", "bearer") and tok.count(".") == 2:
                    try:
                        ent = json.loads(forge_dpop.b64u_decode(tok.split(".", 1)[0]))
                    except Exception:
                        ent = None
                    if isinstance(ent, dict) and ent.get("typ") == "at+jwt" and ent.get("alg") == "ES256":
                        from starlette.responses import JSONResponse
                        from app import forge_oauth_http as _oh

                        dpop_hdrs = [v.decode("latin-1") for k, v in raw_headers if k.lower() == b"dpop"]
                        host = h.get("host") or ""
                        if not host:
                            srv = scope.get("server")
                            if isinstance(srv, (tuple, list)) and len(srv) >= 2:
                                host = "%s:%s" % (srv[0], srv[1]) if srv[1] else str(srv[0])
                            else:
                                host = "127.0.0.1:8766"
                        uri = "%s://%s%s" % (scope.get("scheme", "http"), host, chemin)
                        charge, motif, entetes = _oh.verifier_requete_client(
                            tok, sch, dpop_hdrs, scope.get("method", "POST"), uri
                        )
                        if motif != "autorite OAuth non montee":
                            if charge is None:
                                resp = JSONResponse({"error": "Unauthorized"}, status_code=401, headers=entetes)
                                await resp(scope, receive, send)
                                return
                            new_scope = scope
                            if sch.lower() == "dpop":
                                hdrs_mod = [
                                    (k, (b"Bearer " + tok.encode("latin-1")) if k.lower() == b"authorization" else v)
                                    for k, v in raw_headers
                                ]
                                new_scope = dict(scope, headers=hdrs_mod)
                            extra_raw = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in entetes.items()]

                            async def _send_wrap(message):
                                if extra_raw and message.get("type") == "http.response.start":
                                    message = dict(message, headers=list(message.get("headers", [])) + extra_raw)
                                await send(message)

                            ctx_tok = _oh.poser_verification_requete(tok, charge)
                            try:
                                await self.app(new_scope, receive, _send_wrap)
                            finally:
                                _oh._VERIF_REQUETE.reset(ctx_tok)
                            return
            try:
                ring = int(self.ring_de(scope))
                if ring <= RING_OBSERVE_MAX:
                    auth = h.get("authorization", "")
                    jeton = auth.split(" ", 1)[1] if auth.lower().startswith(("dpop ", "bearer ")) else None
                    host = h.get("host", "")
                    uri = "%s://%s%s" % (scope.get("scheme", "http"), host, scope.get("path", ""))
                    observer_appel(jeton, h.get("dpop", ""), scope.get("method", "GET"), uri,
                                   scope.get("path", ""), ring)
            except Exception as _e_obs:  # noqa: BLE001 -- l'observation ne casse jamais un appel ; l'echec est DIT
                import logging as _lg_obs
                _lg_obs.getLogger("forge.oauth_route").debug("observation OAuth indisponible (%s)",
                                                             type(_e_obs).__name__)
        await self.app(scope, receive, send)


# ─── E2 du plan OAuth MCP (docs/PLAN_OAUTH_MCP_HUB_20261102.md) : metadonnees publiees par le HUB ──────────────
# Owner 2/11 : « le OAuth doit venir de Nokido, les clients sont interchangeables » ; « reste conforme RFC ».
# Fonctions PURES : le hub les sert (oauth_discovery) seulement quand l'interrupteur est arme ET que les points
# annonces sont reellement servis (RFC 8414 : on n'annonce jamais un point absent). NR :
# tests/nr/test_oauth_metadonnees_hub_nr.py

PORTEE_HUB = "mcp:hub"
_POINTS_CONNUS = ("authorization_endpoint", "token_endpoint", "registration_endpoint", "revocation_endpoint",
                  "jwks_uri")
_ERREURS_BEARER = ("invalid_request", "invalid_token", "insufficient_scope")   # RFC 6750 §3.1
DPOP_ALGS_SUPPORTES = ("ES256",)
_ERREURS_DPOP = ("invalid_request", "invalid_token", "insufficient_scope",
                 "invalid_dpop_proof", "use_dpop_nonce")                       # RFC 9449 §7.1 / §8


def _normaliser_uri_htu(uri: str) -> Optional[str]:
    """Normalisation RFC 9449 §4.3 / RFC 3986 : scheme et hote en minuscules, port par defaut retire, sans query/fragment."""
    from urllib.parse import urlsplit

    if not isinstance(uri, str) or not uri:
        return None
    try:
        p = urlsplit(uri)
        scheme = p.scheme.lower()
        hote = p.hostname
        if scheme not in ("http", "https") or not hote:
            return None
        hote_l = hote.lower()
        if ":" in hote_l:
            hote_l = "[%s]" % hote_l
        port = p.port
    except (TypeError, ValueError):
        return None
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None
    netloc = "%s:%d" % (hote_l, port) if port is not None else hote_l
    chemin = p.path or "/"
    return "%s://%s%s" % (scheme, netloc, chemin)


def verifier_preuve_dpop(
    preuve: Optional[str],
    methode: str,
    uri: str,
    jeton_acces: Optional[str] = None,
    jkt_attendu: Optional[str] = None,
    nonce_valide=None,
    now: Optional[float] = None,
) -> Tuple[str, str, Optional[Dict[str, Any]]]:
    """Verifie une preuve DPoP (RFC 9449 §4.2-4.3, §11.1) avec horloge injectable et algos == DPOP_ALGS_SUPPORTES."""
    import math

    maintenant = time.time() if now is None else float(now)
    if not preuve or not isinstance(preuve, str):
        forge_dpop._compteur["sans_preuve"] += 1
        return "INVERIFIABLE", "aucune preuve presentee", None

    def _refus(raison: str) -> Tuple[str, str, None]:
        forge_dpop._compteur["refuse"] += 1
        return "REFUSEE", raison, None

    parts = preuve.split(".")
    if len(parts) != 3:
        return _refus("JWT malforme : %d segments" % len(parts))
    try:
        entete = json.loads(forge_dpop.b64u_decode(parts[0]))
        charge = json.loads(forge_dpop.b64u_decode(parts[1]))
        signature = forge_dpop.b64u_decode(parts[2])
    except Exception as exc:
        return _refus("segments illisibles (%s)" % type(exc).__name__)
    if not isinstance(entete, dict) or not isinstance(charge, dict):
        return _refus("entete ou charge n'est pas un objet")

    if entete.get("typ") != "dpop+jwt":
        return _refus("typ=%r, attendu dpop+jwt" % (entete.get("typ"),))
    alg = entete.get("alg")
    if alg in forge_dpop.ALGOS_INTERDITS or not alg:
        return _refus("alg=%r interdit : la preuve doit etre asymetrique" % (alg,))
    if alg not in DPOP_ALGS_SUPPORTES:
        return _refus("alg=%r non supporte par cette implementation" % (alg,))

    jwk = entete.get("jwk")
    if not isinstance(jwk, dict):
        return _refus("jwk absente de l'entete")
    privees = {"d", "p", "q", "dp", "dq", "qi", "k", "oth"} & set(jwk)
    if privees:
        return _refus("jwk porte une partie privee : %s" % sorted(privees))
    if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256" \
            or not isinstance(jwk.get("x"), str) or not isinstance(jwk.get("y"), str):
        return _refus("jwk EC P-256 publique requise")

    for champ in ("jti", "htm", "htu", "iat"):
        if champ not in charge:
            return _refus("champ requis absent : %s" % champ)

    jti = charge["jti"]
    if not isinstance(jti, str) or not jti.strip():
        return _refus("jti invalide")
    if not isinstance(charge["htm"], str) or charge["htm"].upper() != methode.upper():
        return _refus("htm ne correspond pas a la methode")
    htu_brut = charge["htu"]
    if not isinstance(htu_brut, str) or "?" in htu_brut or "#" in htu_brut:
        return _refus("htu doit etre sans requete ni fragment")
    htu_norm = _normaliser_uri_htu(htu_brut)
    uri_norm = _normaliser_uri_htu(uri)
    if not htu_norm or not uri_norm or htu_norm != uri_norm:
        return _refus("htu ne correspond pas a l'URI")

    iat_raw = charge["iat"]
    if isinstance(iat_raw, bool) or not isinstance(iat_raw, (int, float)) or not math.isfinite(float(iat_raw)):
        return _refus("iat illisible")
    if abs(maintenant - float(iat_raw)) > forge_dpop._FENETRE_IAT_S:
        return _refus("iat hors fenetre (%.0f s d'ecart)" % (maintenant - float(iat_raw)))

    if jeton_acces:
        if charge.get("ath") != forge_dpop.hacher_jeton(jeton_acces):
            return _refus("ath ne correspond pas au jeton presente")
    elif "ath" in charge:
        return _refus("ath presente sans jeton d'acces")

    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec

        pub = ec.EllipticCurvePublicNumbers(
            int.from_bytes(forge_dpop.b64u_decode(jwk["x"]), "big"),
            int.from_bytes(forge_dpop.b64u_decode(jwk["y"]), "big"),
            ec.SECP256R1(),
        ).public_key()
        pub.verify(forge_dpop._jws_vers_der(signature),
                   ("%s.%s" % (parts[0], parts[1])).encode("ascii"),
                   ec.ECDSA(hashes.SHA256()))
    except Exception as exc:
        return _refus("signature invalide (%s)" % type(exc).__name__)

    if nonce_valide is not None and not nonce_valide(charge.get("nonce")):
        return _refus("use_dpop_nonce")

    if jkt_attendu is not None:
        try:
            reel = forge_dpop.thumbprint(jwk)
        except Exception as exc:
            forge_dpop._compteur["inverifiable"] += 1
            return "INVERIFIABLE", "empreinte incalculable (%s)" % type(exc).__name__, None
        if reel != jkt_attendu:
            return _refus("la cle ne correspond pas au cnf.jkt du jeton")

    with forge_dpop._verrou:
        forge_dpop._oublier_vieux_jti(maintenant)
        if jti in forge_dpop._jti_vus:
            return _refus("jti deja vu : rejeu")
        forge_dpop._jti_vus[jti] = maintenant

    forge_dpop._compteur["lie"] += 1
    return "LIEE", "preuve valide", jwk


def clients_oauth_armes() -> bool:
    """Interrupteur des clients OAuth du hub (`NOKIDO_OAUTH_CLIENTS`), ETEINT par defaut : geste owner."""
    return (os.environ.get("NOKIDO_OAUTH_CLIENTS") or "").strip().lower() in ("1", "on", "true", "yes")


def _base(base: str) -> str:
    return base.rstrip("/")


def metadonnees_ressource(base: str, chemin_mcp: str = "/mcp",
                          scopes_extra: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """RFC 9728 §2 : metadonnees de ressource protegee du point MCP.

    `scopes_supported` = la portee du hub SEULE (14/12) : un client MCP sans 401 neuf (Claude Code 2.1.346,
    /mcp -> Authenticate) demande TOUTES les portees listees ici ; son client DCR n'admet que `mcp:hub` ->
    invalid_scope. `scopes_extra` reste annonce par l'autorite (metadonnees_autorite, RFC 8414).
    """
    b = _base(base)
    return {
        "resource": b + chemin_mcp,
        "authorization_servers": [b],
        "bearer_methods_supported": ["header"],          # RFC 6750 §2.1 seulement : jamais en parametre d'URL
        "scopes_supported": [PORTEE_HUB],
        "resource_name": "Nokido hub MCP",
    }


def metadonnees_autorite(base: str, points: Dict[str, str],
                         scopes_extra: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """RFC 8414 §2 : metadonnees du serveur d'autorisation. `points` = SEULS les points reellement servis."""
    inconnus = set(points) - set(_POINTS_CONNUS)
    if inconnus:
        raise ValueError("point OAuth inconnu : %s" % sorted(inconnus))
    b = _base(base)
    m: Dict[str, Any] = {"issuer": b}
    for nom, chemin in points.items():
        m[nom] = b + chemin
    flots = ["urn:ietf:params:oauth:grant-type:token-exchange"]          # RFC 8693, deja servi (/oauth/token)
    if "authorization_endpoint" in points:
        flots = ["authorization_code", "refresh_token"] + flots
        m["authorization_response_iss_parameter_supported"] = True        # RFC 9207 §3 : `iss` toujours rendu
    portees = sorted({PORTEE_HUB, *(str(s) for s in (scopes_extra or ()) if isinstance(s, str) and s.strip())})
    m.update({
        "response_types_supported": ["code"],                 # OAuth 2.1 : pas de flot implicite
        "grant_types_supported": flots,
        "code_challenge_methods_supported": ["S256"],         # RFC 7636 : plain refuse
        "token_endpoint_auth_methods_supported": ["none"],    # clients publics (natifs, RFC 8252)
        "scopes_supported": portees,
        "dpop_signing_alg_values_supported": list(DPOP_ALGS_SUPPORTES),  # RFC 9449, aligne sur verifier_preuve_dpop
    })
    return m


def defi_www_authenticate(base: str, chemin_mcp: str = "/mcp", erreur: Optional[str] = None,
                          schema: str = "Bearer") -> str:
    """Defi d'un 401 : RFC 6750 §3 + RFC 9728 §5.1 (`resource_metadata`), ou RFC 9449 §7.1 (`DPoP`)."""
    url = "%s/.well-known/oauth-protected-resource%s" % (_base(base), chemin_mcp)
    if schema == "DPoP":
        if erreur is not None and erreur not in _ERREURS_DPOP:
            raise ValueError("code d'erreur DPoP non normatif : %s" % erreur)
        parties = []
        if erreur:
            parties.append('error="%s"' % erreur)
        parties.append('algs="%s"' % " ".join(DPOP_ALGS_SUPPORTES))
        parties.append('realm="nokido-hub"')
        parties.append('resource_metadata="%s"' % url)
        return "DPoP " + ", ".join(parties)
    if schema != "Bearer":
        raise ValueError("schema WWW-Authenticate non supporte : %s" % schema)
    if erreur is not None and erreur not in _ERREURS_BEARER:
        raise ValueError("code d'erreur Bearer non normatif : %s" % erreur)
    parties = ['realm="nokido-hub"']
    if erreur:
        parties.append('error="%s"' % erreur)
    # RFC 6750 §3 `scope` : la spec MCP fait demander au client la portee du DEFI avant `scopes_supported` ;
    # sans elle, Claude Code 2.1.346 demandait toutes les portees annoncees -> invalid_scope (14/12).
    parties.append('scope="%s"' % PORTEE_HUB)
    parties.append('resource_metadata="%s"' % url)
    return "Bearer " + ", ".join(parties)


# ─── E3 du plan OAuth MCP : validateurs PURS (inscription RFC 7591, autorisation RFC 6749/7636/8707/8252) ─────
# NR : tests/nr/test_oauth_e3_validateurs_nr.py. Aucun etat ici : les points HTTP (E3 suite) les appellent.

_FLOTS_CLIENT = ("authorization_code", "refresh_token")
# RFC 8252 §7.3 : bouclage local. §8.3 DECONSEILLE « localhost » aux CLIENTS sans l'interdire, et la spec MCP l'admet ;
# 3/11, premier vrai client (Claude Code) : inscription refusee en invalid_redirect_uri, il envoie
# http://localhost:<port>/callback. Nom EXACT (urlsplit met l'hote en minuscules) : jamais un suffixe.
_HOTES_BOUCLAGE = ("127.0.0.1", "::1", "localhost")


def _bouclage(uri: str):
    """(scheme, hote, chemin, requete) si `uri` est une redirection de bouclage local valide (RFC 8252 §7.3), sinon None."""
    from urllib.parse import urlsplit

    try:
        p = urlsplit(uri)
        hote = p.hostname
        _ = p.port                        # leve si le port est mal forme
    except (TypeError, ValueError):
        return None
    if p.scheme != "http" or hote not in _HOTES_BOUCLAGE or p.fragment or p.username or p.password:
        return None
    return (p.scheme, hote, p.path or "/", p.query)


# Lot P1 (3/11) : redirections HTTPS admises, en comparaison de chaine EXACTE (RFC 6749 §3.1.2.2, OAuth 2.1) --
# jamais un motif ni un prefixe. claude.ai web/Desktop/mobile/Cowork : doc connecteurs/authentication
# (claude_docs:claude.com/docs/connectors/building/authentication.md). Claude Code garde son bouclage a port libre.
# AGY (3/11, mesure : 11 inscriptions « Google Antigravity » refusees) : page de code hebergee, l'owner recopie le code
# dans AGY ; PKCE (verificateur detenu par AGY) + consentement au tray restent exiges. Doc antigravity.google/docs/cli/mcp.
# VS Code (3/11, mesure : 3 inscriptions « Visual Studio Code » refusees) : pages hebergees qui relaient le code a
# VS Code (stable et insiders), declarees avec deux bouclages ; PKCE + consentement au tray restent exiges.
REDIRECTIONS_HTTPS_ADMISES = ("https://claude.ai/api/mcp/auth_callback",
                              "https://antigravity.google/oauth-callback",
                              "https://vscode.dev/redirect",
                              "https://insiders.vscode.dev/redirect")


def _redirection_admise(uri: str) -> bool:
    # 12/12 (IDN-PAGE-003, RFC 9700) : jamais de joker dans une URI de redirection
    if not isinstance(uri, str) or "*" in uri:
        return False
    return uri in REDIRECTIONS_HTTPS_ADMISES or _bouclage(uri) is not None


def valider_inscription(meta: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """RFC 7591 §2/§3.2.2 : (client, None) ou (None, code d'erreur normatif). Client PUBLIC seulement."""
    import secrets as _secrets

    uris = meta.get("redirect_uris")
    if not isinstance(uris, list) or not uris or not all(_redirection_admise(u) for u in uris):
        return None, "invalid_redirect_uri"
    methode = meta.get("token_endpoint_auth_method", "none")
    flots = meta.get("grant_types", list(_FLOTS_CLIENT))
    reponses = meta.get("response_types", ["code"])
    if methode != "none" or meta.get("client_secret") not in (None, "") \
            or not isinstance(flots, list) or not set(flots) <= set(_FLOTS_CLIENT) \
            or not isinstance(reponses, list) or set(reponses) != {"code"}:
        return None, "invalid_client_metadata"
    return {
        "client_id": "nkc_" + _secrets.token_urlsafe(18),
        "client_id_issued_at": int(time.time()),
        "redirect_uris": list(uris),
        "token_endpoint_auth_method": "none",
        "grant_types": list(flots),
        "response_types": ["code"],
        "client_name": str(meta.get("client_name") or "")[:120],
    }, None


def _redirection_inscrite(demandee: str, inscrites) -> bool:
    """Meme schema, hote, chemin et requete qu'une URI inscrite ; port LIBRE en bouclage (RFC 8252 §7.3).
    Redirection HTTPS admise : egalite de chaine EXACTE avec une URI inscrite."""
    if demandee in REDIRECTIONS_HTTPS_ADMISES:
        return demandee in list(inscrites or ())
    d = _bouclage(demandee or "")
    return d is not None and any(_bouclage(i) == d for i in inscrites)


def _table_ressources(ressource) -> Dict[str, set]:
    """Forme historique (une chaine = le hub, portee mcp:hub) ou table {ressource: portees admises} (lot P1)."""
    if isinstance(ressource, str):
        return {ressource: {PORTEE_HUB}}
    return {str(r): set(p) for r, p in dict(ressource or {}).items()}


def valider_autorisation(params: Dict[str, Any], clients: Dict[str, Dict[str, Any]],
                         ressource) -> Tuple[Optional[Dict[str, Any]], Optional[str], bool]:
    """RFC 6749 §4.1.1/§4.1.2.1 + RFC 7636 §4.3 + RFC 8707 §2.

    -> (demande, None, True) ou (None, code, peut_rediriger). `peut_rediriger` est FAUX quand le client ou la
    redirection sont invalides : l'erreur s'affiche alors a l'utilisateur, jamais renvoyee vers une URI non verifiee.
    """
    client = clients.get(params.get("client_id") or "")
    if client is None:
        return None, "invalid_request", False
    redirection = params.get("redirect_uri") or ""
    if not _redirection_inscrite(redirection, client.get("redirect_uris", [])):
        return None, "invalid_request", False
    if params.get("response_type") != "code":
        return None, "unsupported_response_type", True
    if not params.get("code_challenge") or params.get("code_challenge_method") != "S256":
        return None, "invalid_request", True
    table = _table_ressources(ressource)
    cible = params.get("resource")
    if cible not in table:
        return None, "invalid_target", True
    scope_client = str(client.get("scope") or "").strip()
    if scope_client:
        admises = set(scope_client.split())
        portees = (params.get("scope") or scope_client).split()
    else:
        admises = table[cible]
        portees = (params.get("scope") or " ".join(sorted(admises))).split()
    if not portees or not set(portees) <= admises:
        return None, "invalid_scope", True
    return {
        "client_id": client["client_id"],
        "redirect_uri": redirection,
        "code_challenge": params["code_challenge"],
        "resource": cible,
        "scope": " ".join(sorted(set(portees))),
        "state": params.get("state"),
    }, None, True


def verifier_pkce(verifier: str, defi: str) -> bool:
    """RFC 7636 §4.1/§4.6 : verifier 43-128 car. non reserves ; BASE64URL(SHA256(verifier)) == defi (temps constant)."""
    import base64 as _b64
    import hashlib as _hl
    import hmac as _hm
    import re as _re

    if not isinstance(verifier, str) or not _re.fullmatch(r"[A-Za-z0-9\-._~]{43,128}", verifier):
        return False
    calcule = _b64.urlsafe_b64encode(_hl.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return isinstance(defi, str) and _hm.compare_digest(calcule, defi)


def envelopper_observation(app, ring_de=None):
    return ObservationASGI(app, ring_de)


def verifier_portee_github_bot(
    role: Optional[str],
    depot: Optional[str] = None,
    branche: Optional[str] = None,
    *,
    ref: Optional[str] = None,
    agent: Optional[str] = None,
    ring: Optional[int] = None,
) -> Tuple[bool, int, str]:
    """Controle de portee pour les actions bot GitHub cote hote.

    Tout role absent ou inconnu est refuse immediatement (403, 'role inconnu').
    """
    import fnmatch as _fnm

    if not role or not isinstance(role, str) or not role.strip():
        return False, 403, "role inconnu: role absent"
    role_clean = role.strip()

    depot_clean = depot.strip() if isinstance(depot, str) else ""
    if "/" not in depot_clean:
        return False, 403, f"depot invalide pour le bot ({depot!r})"
    depot_lower = depot_clean.lower()

    branche_clean = branche.strip() if isinstance(branche, str) else ""
    ref_clean = ref.strip() if isinstance(ref, str) else ""

    if role_clean == "agents":
        if depot_lower != "nokido-labs/nokido-private":
            return False, 403, f"portee agents refusee pour depot={depot_clean!r}"
        if ref_clean:
            if not _fnm.fnmatchcase(ref_clean, "refs/heads/tache/*"):
                return False, 403, f"portee agents refusee pour ref={ref_clean!r}"
            return True, 200, "ok"
        if branche_clean and _fnm.fnmatchcase(branche_clean, "tache/*"):
            return True, 200, "ok"
        return False, 403, f"portee agents refusee pour branche={branche!r}"

    if role_clean == "publieur":
        if ring is not None and int(ring) > 0:
            return False, 403, f"role publieur reserve au ring 0 (ring={ring})"
        if depot_lower != "nokido-labs/nokido":
            return False, 403, f"portee publieur refusee pour depot={depot_clean!r}"
        if ref_clean:
            if _fnm.fnmatchcase(ref_clean, "refs/tags/v*") or ref_clean == "refs/heads/main":
                return True, 200, "ok"
            return False, 403, f"portee publieur refusee pour ref={ref_clean!r}"
        if branche_clean == "main":
            return True, 200, "ok"
        return False, 403, f"portee publieur refusee pour branche={branche!r}"

    return False, 403, f"role inconnu: {role_clean!r}"

