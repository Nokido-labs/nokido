#!/usr/bin/env python3
"""tools/forge_supervisor_ctl.py - client minimal du superviseur Nokido.

Le superviseur (proxy_deno/core/supervisor.ts) ecoute sur :8765 et expose
GET /supervisor/status, POST /supervisor/{sleep,wake,restart}/{name}.

Le sandbox (run) ne peut pas atteindre localhost:8765 (isolation reseau).
Ce script, lance en trusted_script (compte LaForgeTrusted, non zone-restreint),
peut joindre le loopback -> permet de piloter le superviseur depuis l'agent.

Usage :
  forge_supervisor_ctl.py status
  forge_supervisor_ctl.py sleep   <ServiceName>
  forge_supervisor_ctl.py wake    <ServiceName>
  forge_supervisor_ctl.py restart <ServiceName>
"""

from __future__ import annotations

import os
import re
import secrets
import sys
import urllib.request
from pathlib import Path

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

BASE = "http://127.0.0.1:8765"


def _jeton_sujet() -> str:
    """Jeton de sujet du job par l'accesseur UNIQUE (classe INJECTE, 1e706fc2505e) :
    jamais `os.environ` en direct, que le cliquet secrets-hors-coffre refuse."""
    try:
        from nokido_agent.app.forge_agent_credential import jeton_sujet_du_job
    except ImportError:
        from app.forge_agent_credential import jeton_sujet_du_job
    return jeton_sujet_du_job()


def _token() -> str:
    """Token d'auth pour les mutations /supervisor/* (gate Phase 23A).

    Le superviseur compare le header `authorization` BRUT (sans préfixe
    'Bearer') à LAFORGE_SUPERVISOR_TOKEN sinon FORGE_MCP_TOKEN. On le lit
    dans l'env, sinon dans le vault DPAPI machine-wide (lisible par
    LaForgeTrusted). GET status/logs ne sont pas gatés → token optionnel.

    DOCTRINE OWNER 2026-08-19 : le COFFRE est l'autorite, l'environnement n'est
    qu'un repli quand il est injoignable. L'inverse a coute la panne du jour :
    l'ancienne version epuisait TOUT l'environnement avant de toucher au
    coffre, si bien qu'un `FORGE_MCP_TOKEN` perime traînant dans l'env
    MASQUAIT le `LAFORGE_SUPERVISOR_TOKEN` du coffre. Les trois valeurs en
    presence differaient (env FORGE_MCP b62094f1, coffre FORGE_MCP c9c42fea,
    coffre SUPERVISOR caf93090) : le client envoyait un jeton que le serveur
    ne connaissait pas, et TOUT stop/start repondait 401 — le geste servi qui
    arrete un service devenait indisponible sans que rien ne nomme la cause.
    Un secret qui vit a deux endroits diverge toujours ; seul le coffre est
    tenu a jour, donc seul le coffre decide.

    La precedence des CLES suit celle du serveur, qui resout
    `LAFORGE_SUPERVISOR_TOKEN ?? FORGE_MCP_TOKEN` : lire dans un autre ordre
    ferait parler les deux cotes de deux secrets differents.

    2b-5 (2026-09-28) : par le GUICHET (`get_secret`) -- coffre reserve d'abord sous
    SYSTEM, coffre machine, puis l'environnement en dernier : meme doctrine (le coffre
    decide), mais le `vault_get` DIRECT ne voyait jamais le coffre reserve, prealable
    de la fermeture 2b-6.
    """

    def _du_guichet(cle: str) -> str:
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            from nokido_agent.app.forge_secrets import get_secret

            return get_secret(cle) or ""
        except Exception:  # noqa: BLE001 - guichet injoignable : rien, jamais un jeton devine
            return ""

    for k in ("LAFORGE_SUPERVISOR_TOKEN", "FORGE_MCP_TOKEN"):
        v = _du_guichet(k)
        if v:
            return v
    return ""


# 2b-5 (decision owner 2026-09-28) : hors SYSTEM, une MUTATION passe par l'outil gouverne
# du hub au lieu de parler au superviseur avec son jeton. `sleep`/`wake`/`reload` n'ont pas
# d'equivalent exact cote hub : ils restent directs.
_MUTATIONS_HUB = {"start": "running", "ensure": "running", "stop": "stopped",
                  "restart": "restarted"}
# Refus EXPLICITES (le hub n'a pas agi) : seul cas, avec l'injoignable, ou l'on se replie.
_REFUS_HUB = ("GATE_DENIED", "no_auth", "bad_token", "[Hub] Erreur", " 401", " 403",
              "Unauthorized", "Forbidden")
# Marqueur pose par `tools/forge_ensure_service.py` quand le HUB lui-meme lance ctl
# (`nokido_ensure_service`, ring de l'appelant deja verifie) : ctl parle alors au superviseur
# directement. Sans lui, ctl rappelait le hub -- refus en ring 4 (mesure 2026-09-28), et
# RECURSION sans fin si l'identite SUPERVISOR_CTL avait ete provisionnee. Le poser a la main
# ne donne rien de plus qu'avant 13a8d7383 : l'appel direct exige le jeton du superviseur.
ENV_APPELE_PAR_LE_HUB = "NOKIDO_CTL_DIRECT"


def _refus_du_hub(rep: str) -> bool:
    """Refus explicite, quelle que soit sa casse : le hub rendait `forbidden` en minuscules
    et le repli n'avait pas lieu (mesure 2026-09-28)."""
    bas = (rep or "").lower()
    return any(m.lower() in bas for m in (*_REFUS_HUB, "'error': 'forbidden'",
                                          '"error": "forbidden"'))


def _sous_system() -> bool:
    try:
        from nokido_agent.app.forge_agent_credential import _sous_system as _ss

        return _ss()
    except Exception:  # noqa: BLE001 - compte illisible : on ne suppose jamais SYSTEM
        return False


_RE_AGENT_PART = re.compile(r"\A[A-Za-z0-9_\-]{1,40}\Z")
_RE_TRACEPARENT = re.compile(r"\A00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}\Z")


def _filtrer_agent_part(raw: str) -> str:
    if not isinstance(raw, str) or any(c in raw for c in "\r\n\x00"):
        return ""
    s = raw.strip()
    if not s or s.startswith("-"):
        return ""
    return s if _RE_AGENT_PART.match(s) else ""


def _agent_par_defaut() -> str:
    """Nom de l'ordre quand l'appelant n'a pas pose NOKIDO_CTL_AGENT (02/12 : une quinzaine d'appelants ne le posent
    pas, leurs ordres etaient journalises « ? »). Derive du script PARENT (declare, pas prouve -- mais nomme) ;
    illisible ou refuse par le validateur = SUPERVISOR_CTL. NR : tests/nr/test_ordres_superviseur_nommes_nr.py."""
    import re as _re  # noqa: PLC0415

    nom = ""
    try:
        import psutil  # noqa: PLC0415

        cmd = psutil.Process(os.getppid()).cmdline()
        nom = next((Path(a).stem for a in reversed(cmd) if str(a).endswith(".py")), "") or Path(cmd[0]).stem
    except Exception:  # noqa: BLE001 - parent illisible : nom generique, jamais « ? »
        nom = ""
    nom = _re.sub(r"[^A-Za-z0-9_]", "_", nom)[:40].strip("_")
    return (_valider_ctl_agent("CTL>" + nom) if nom else "") or "SUPERVISOR_CTL"


def _valider_ctl_agent(raw: str) -> str:
    if not isinstance(raw, str) or any(c in raw for c in "\r\n\x00"):
        return ""
    s = raw.strip()
    if not s:
        return ""
    parts = s.split(">")
    if len(parts) not in (1, 2):
        return ""
    return s if all(_RE_AGENT_PART.match(p) and not p.startswith("-") for p in parts) else ""


def _traceparent_valide(raw: str) -> bool:
    if not isinstance(raw, str) or any(c in raw for c in "\r\n\x00"):
        return False
    s = raw.strip()
    if not _RE_TRACEPARENT.match(s):
        return False
    return set(s[3:35]) != {"0"} and set(s[36:52]) != {"0"}


def _resoudre_traceparent() -> tuple[str, bool]:
    env_tp = os.environ.get("NOKIDO_TRACEPARENT", "")
    if _traceparent_valide(env_tp):
        return env_tp.strip(), False
    tid = secrets.token_hex(16)
    while set(tid) == {"0"}:
        tid = secrets.token_hex(16)
    pid = secrets.token_hex(8)
    while set(pid) == {"0"}:
        pid = secrets.token_hex(8)
    tp = f"00-{tid}-{pid}-01"
    if not _traceparent_valide(tp):
        raise ValueError("traceparent W3C invalide")
    return tp, True


def _via_hub(action: str, service: str):
    """(code, corps) si le hub a TRAITE la demande ; None si injoignable ou refus explicite.

    Une reponse du hub qui n'est ni un succes ni un refus (`success:false` a deja menti :
    HTTP 200 dans le detail) est RAPPORTEE, jamais suivie d'un repli -- sinon un restart
    ambigu devient deux redemarrages.
    """
    etat = _MUTATIONS_HUB.get(action)
    if etat is None:
        return None
    if not _jeton_sujet() and not _sous_system():
        try:
            from nokido_agent.app.forge_oauth_route import preparer_env_jeton_sujet
            preparer_env_jeton_sujet("SUPERVISOR_CTL", portees=["nokido_ensure_service:appel"], ttl=120)
        except Exception as exc:  # noqa: BLE001 - contexte sans secret HMAC (ex. bac)
            print(
                "[supervisor_ctl] preparer_env_jeton_sujet echec (%s)" % type(exc).__name__,
                file=sys.stderr,
            )
    try:
        from nokido_agent.app.forge_hub_client import HubClient

        params: dict[str, str] = {"service": service, "desired_state": etat}
        origine = _filtrer_agent_part(os.environ.get("NOKIDO_CTL_AGENT", ""))
        if origine:
            params["origine"] = origine
        rep = HubClient(agent="SUPERVISOR_CTL").tool("nokido_ensure_service", params)
    except Exception:  # noqa: BLE001 - client indisponible : le repli le dira
        return None
    if rep is None or _refus_du_hub(rep):
        return None
    return (200 if '"success":true' in rep.replace(" ", "") else 502), rep


# Alias PUBLIC. `forge_supervisor_reconcile` resolvait le MEME jeton avec son
# propre clone, dont le repli coffre ne lisait qu'UNE des deux cles : deux
# resolutions du meme secret divergent toujours, et c'est l'outil de reprise
# apres incident qui portait la version la plus faible. Une seule resolution
# desormais, celle-ci.
jeton_superviseur = _token


_TRACE_AFFICHEE = False  # 03/12 : une ligne trace= par EXECUTION, pas par sondage (150+ lignes sur la console owner)


def _call(path: str, method: str = "GET") -> tuple[int, str]:
    global _TRACE_AFFICHEE
    req = urllib.request.Request(BASE + path, method=method)
    tok = _token()
    if tok:
        req.add_header("authorization", tok)
    # L'organe qui ordonne se NOMME (lu par _journalOrdre du superviseur) : sans lui l'ordre est journalise « ? »
    # (15/10, arrets de NokidoLlamaEmbed retrouves seulement par le journal du keeper).
    # ABSENT != REFUSE : variable absente -> nom par defaut ; valeur hostile ou trop longue -> AUCUN nom (le refus
    # reste visible, test_ensure_service_ordre_attribue_nr), jamais maquille par un nom derive.
    _agent_brut = os.environ.get("NOKIDO_CTL_AGENT", "")
    agent = _valider_ctl_agent(_agent_brut) if _agent_brut.strip() else _agent_par_defaut()
    if agent:
        req.add_header("LaForge-Agent-Name", agent)
    tp, genere = _resoudre_traceparent()
    if not _traceparent_valide(tp):
        raise ValueError("traceparent W3C invalide")
    req.add_header("traceparent", tp)
    if genere and not _TRACE_AFFICHEE:
        _TRACE_AFFICHEE = True
        print(f"trace={tp}")
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status, r.read().decode("utf-8", "replace")


def _etat_service(service: str):
    """Etat d'UN service vu par le superviseur ; None si le superviseur est illisible."""
    import json
    try:
        _st, body = _call("/supervisor/status")
        return (json.loads(body).get("services") or {}).get(service) or {}
    except Exception:  # noqa: BLE001 — illisible n'est pas « arrete » : None le dit
        return None


def _port_ouvert(port) -> bool:
    import socket
    if not port:
        return False
    s = socket.socket()
    s.settimeout(1.0)
    try:
        s.connect(("127.0.0.1", int(port)))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _attendre(service: str, atteint, delai_s: float, pas_s: float = 0.5):
    """Sonde l'etat jusqu'a ce que `atteint(etat)` soit vrai.

    Rend (verdict, dernier etat) avec verdict True (atteint), False (MESURE non atteint
    a l'echeance) ou None (NON MESURABLE : superviseur illisible 3 sondes d'affilee).
    UNKNOWN n'est pas NO : un superviseur muet ne fabrique ni un succes ni un echec,
    et on ne le sonde pas 90 s pour rien.
    """
    import time
    fin = time.monotonic() + delai_s
    dernier, illisibles = None, 0
    while True:
        dernier = _etat_service(service)
        if dernier is None:
            illisibles += 1
            if illisibles >= 3:
                return None, None
        else:
            illisibles = 0
            if atteint(dernier):
                return True, dernier
        if time.monotonic() >= fin:
            return False, dernier
        time.sleep(pas_s)


def _maintenant() -> float:
    import time
    return time.monotonic()


def _dormir(s: float) -> None:
    import time
    time.sleep(s)


DELAI_EFFET_S = 20


def _verifier_effet(service: str, port, st: int, body: str) -> int:
    """Apres sleep/stop ACCEPTES : mesure l'EFFET (port ferme), l'imprime en JSON, rend le code.

    0 ATTEINT, 3 NON_ATTEINT, 4 ILLISIBLE. Aucune action corrective (CONTROL != OWNERSHIP).
    """
    import json
    try:
        demande = json.loads(body)
    except Exception:  # noqa: BLE001 - corps non JSON : rapporte tel quel
        demande = {"http": st, "corps": body[:600]}
    if not port:
        effet, rc = "ILLISIBLE", 4
        preuve = "le service ne declare pas de port : effet non verifiable (demande acceptee seulement)"
    else:
        fin = _maintenant() + DELAI_EFFET_S
        while _port_ouvert(port):
            if _maintenant() >= fin:
                break
            _dormir(1.0)
        if _port_ouvert(port):
            effet, rc = "NON_ATTEINT", 3
            preuve = ("port %s encore en ecoute apres %d s ; `wake %s` remet le registre en "
                      "accord (auto-guerison du superviseur)" % (port, DELAI_EFFET_S, service))
        else:
            effet, rc = "ATTEINT", 0
            preuve = "port %s ferme" % port
    print(json.dumps({"demande": demande, "effet": effet, "preuve": preuve}, ensure_ascii=False))
    return rc


# Maintien apres « running » : un lanceur qui meurt (`exited code=1 after 0s`) quitte l'etat
# running en quelques secondes ; 15 s couvrent cet echec sans allonger sensiblement un restart
# (qui expire deja en agissant, cf. RULES_SHARED) : le surcout est borne a MAINTIEN_S.
MAINTIEN_S = 15
_PAS_MAINTIEN_S = 3.0


def _maintenir(service: str, pid):
    """(verdict, dernier etat) : True si running au meme pid pendant MAINTIEN_S ; False si
    statut autre ou pid change ; None si le superviseur est muet 2 lectures d'affilee."""
    fin = _maintenant() + MAINTIEN_S
    muets, dernier = 0, None
    while True:
        _dormir(_PAS_MAINTIEN_S)
        s = _etat_service(service)
        if s is None:
            muets += 1
            if muets >= 2:
                return None, dernier
        else:
            muets, dernier = 0, s
            if s.get("status") != "running" or s.get("pid") != pid:
                return False, s
        if _maintenant() >= fin:
            return True, dernier


def _relire_definition(nom: str) -> bool:
    """Fait relire a ce service SA definition de services.toml, sans le demarrer.

    Mesure 5/11 (NokidoLogRetention) : stop + service/start garde l'env du dernier chargement,
    car service/start ne relit pas le TOML. Seules les routes restart et wake le relisent ;
    restart expire en agissant (voir la branche restart de main). wake ne touche pas un service
    stopped ou running. Sur sleeping ou quarantine il le DEMARRE : on s'abstient et on le dit.
    Un echec n'empeche jamais la relance : l'ancienne definition reste, et le texte le dit.
    """
    try:
        statut = (_etat_service(nom) or {}).get("status")
        if statut in (None, "sleeping", "quarantine"):
            print("[ctl] definition NON relue : statut %s" % statut)
            return False
        st, body = _call(f"/supervisor/wake/{nom}", method="POST")
    except Exception as e:  # noqa: BLE001
        print(f"[ctl] definition NON relue : {type(e).__name__}: {e}")
        return False
    if 200 <= st < 300 and '"def_refreshed":true' in body.replace(" ", ""):
        print("[ctl] definition relue depuis services.toml")
        return True
    print("[ctl] definition NON relue : HTTP %s %s" % (st, body[:200]))
    return False


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print("usage: status | reload | sleep <svc> | wake <svc> | restart <svc>")
        return 1
    action = args[0]
    try:
        port_avant = _etat_service(args[1]) if action in ("sleep", "stop") and len(args) >= 2 \
            else None
        if action in _MUTATIONS_HUB and len(args) >= 2 and not _sous_system() \
                and os.environ.get(ENV_APPELE_PAR_LE_HUB) != "1":
            r = _via_hub(action, args[1])
            if r is not None:
                st, body = r
                print(f"HTTP {st} (via hub, nokido_ensure_service)")
                if action == "stop" and 200 <= st < 300:
                    print(body[:3000])
                    return _verifier_effet(args[1], (port_avant or {}).get("port"), st, body)
                print(body[:3000])
                return 0 if 200 <= st < 300 else 1
            print("[ctl] hub injoignable ou refus explicite : appel DIRECT au superviseur "
                  "en TRANSITION (2b-5, fermeture = 2b-6)")
        if action == "status" and len(args) >= 2:
            # status <service> : CE service, pas tout le superviseur coupe a 3000 caracteres (28/10 : l'etat
            # demande n'y figurait pas). None = superviseur illisible, {} = service absent : deux etats distincts.
            import json
            e = _etat_service(args[1])
            if e is None:
                print("[ctl] superviseur ILLISIBLE")
                return 2
            if not e:
                print("[ctl] service %s absent du superviseur" % args[1])
                return 1
            print(json.dumps({args[1]: e}, ensure_ascii=False, indent=1)[:6000])
            return 0
        if action == "status":
            st, body = _call("/supervisor/status")
        elif action == "reload":
            # Hot-reload services.toml (additif) : spawn les services nouvellement
            # déclarés sans reboot. Pas de <name>.
            # `reload --running` (29/10) : rafraichit AUSSI la definition des services en marche (?force=running,
            # sans les interrompre) -- sans lui, un `restart` relance avec l'ancienne env (OLLAMA_IGPU_ENABLE vide).
            chemin = "/supervisor/reload?force=running" if "--running" in args[1:] else "/supervisor/reload"
            st, body = _call(chemin, method="POST")
        elif action == "restart" and len(args) >= 2:
            # RESTART = stop PUIS start, cote CLIENT (mesure 2026-07-25, 3 fois :
            # ollama, searxng, docker keeper). /supervisor/restart depasse le timeout
            # HTTP de _call -> le client voit TimeoutError, le service reste
            # `restarting`/pid=None (limbo supervisor) et les `start` suivants
            # s'ecrasent dessus sans jamais spawner. Deux mutations COURTES et
            # atomiques n'ont pas ce mode de defaillance -- c'est deja le pattern de
            # recovery documente, on le rend simplement natif au verbe.
            st, body = _call(f"/supervisor/service/stop/{args[1]}", method="POST")
            print(f"HTTP {st} (stop)")
            print(body[:600])
            if not 200 <= st < 300:
                return 1
            # COURSE stop/start (mesure 2026-10-01, NokidoPairMCP) : le start partait
            # 12 ms apres le stop, pendant que l'ancien process tenait encore son port.
            # Le superviseur ne relancait rien, l'exit de l'ancien laissait le service
            # `stopped`, et le garde anti-double-demarrage ignorait les relances ~90 s.
            # On ATTEND donc l'arret effectif (statut ET port libere) avant de relancer.
            ok, e = _attendre(args[1], lambda s: s.get("status") in ("stopped", "sleeping")
                              and not _port_ouvert(s.get("port")), 30)
            print("[ctl] arret %s : %s" % (
                {True: "CONSTATE", False: "NON CONSTATE apres 30 s", None: "NON MESURABLE"}[ok],
                (e or {}).get("status", "superviseur illisible")))
            _relire_definition(args[1])
            st, body = _call(f"/supervisor/service/start/{args[1]}", method="POST")
            print(f"HTTP {st} (start)")
            print(body[:600])
            if not 200 <= st < 300:
                return 1
            # « starting » est une commande ACCEPTEE, pas un etat ATTEINT : on le mesure.
            ok, e = _attendre(args[1], lambda s: s.get("status") == "running"
                              and (not s.get("port") or _port_ouvert(s.get("port"))), 90)
            if ok:
                # REQUESTED != ACCEPTED != ACHIEVED : « running » vu une fois ne prouve rien
                # (03:00, lanceur mort 0 s apres). On exige running au MEME pid apres maintien.
                v, dernier = _maintenir(args[1], e.get("pid"))
                if v is True:
                    print("[ctl] relance ATTEINTE : running, pid %s, maintenu %d s"
                          % (e.get("pid"), MAINTIEN_S))
                    return 0
                if v is None:
                    print("[ctl] relance ILLISIBLE pendant le maintien (superviseur muet) : "
                          "NON prouvee atteinte")
                    return 4
                print("[ctl] relance NON ATTEINTE : %s au bout du maintien (pid vu %s, dernier etat "
                      "%s/pid %s) -- lire laforge-master.log"
                      % ("etat instable", e.get("pid"), (dernier or {}).get("status"),
                         (dernier or {}).get("pid")))
                return 3
            if ok is None:
                # Etat jamais LU : ni succes ni echec prouve. UNKNOWN n'est pas NO : code 0 (la
                # commande est passee, cf. NR test_ctl_restart_attend_l_arret / sans_boucle_par_le_hub :
                # forge_ensure_service lit ce rc), et le texte DIT que rien n'est prouve. Le cas
                # « running vu puis superviseur muet pendant le maintien » reste rc 4 (plus haut).
                print("[ctl] relance DEMANDEE, etat NON MESURABLE (superviseur illisible) : "
                      "NON prouvee atteinte")
                return 0
            print("[ctl] relance NON ATTEINTE apres 90 s : %s -- lire laforge-master.log"
                  % ((e or {}).get("status", "superviseur illisible")))
            return 1
        elif action == "relire" and len(args) >= 2:
            return 0 if _relire_definition(args[1]) else 1
        elif action == "sleep" and len(args) >= 2:
            st, body = _call(f"/supervisor/sleep/{args[1]}", method="POST")
            if 200 <= st < 300:
                return _verifier_effet(args[1], (port_avant or {}).get("port"), st, body)
        elif action == "wake" and len(args) >= 2:
            # 2026-10-18 (integre cafdbae37, NEMOTRON) : la route /supervisor/wake n'existe pas cote superviseur (404
            # mesure). Le bon point d'entree est POST /supervisor/service/start/<nom>, qui cree l'etat d'un service
            # disabled via etatALaDemande (meme logique que start/restart).
            st, body = _call(f"/supervisor/service/start/{args[1]}", method="POST")
        elif action in ("start", "ensure") and len(args) >= 2:
            # Lanceur ON-DEMAND générique : /supervisor/service/start réveille
            # même un service `disabled=true` (à la différence de l'ancienne /wake).
            # 'ensure' == 'start' (supervisor idempotent, no-op si déjà running).
            # Usage : ensure NokidoSearxng.
            st, body = _call(f"/supervisor/service/start/{args[1]}", method="POST")
        elif action == "stop" and len(args) >= 2:
            st, body = _call(f"/supervisor/service/stop/{args[1]}", method="POST")
            if 200 <= st < 300:
                return _verifier_effet(args[1], (port_avant or {}).get("port"), st, body)
        else:
            print("usage: status | reload | sleep <svc> | wake <svc> | relire <svc> | "
                  "restart <svc> | start <svc> | ensure <svc> | stop <svc>")
            return 1
        print(f"HTTP {st}")
        print(body[:3000])
        return 0 if 200 <= st < 300 else 1
    except Exception as e:  # noqa: BLE001
        print(f"ERR {type(e).__name__}: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
