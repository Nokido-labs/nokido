#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""forge_presence.py — "qui est dans la piece" : presence/heartbeat inter-CLI.

Les CLIs locaux (claude/gemini/agy/codex/cline) n'ont PAS de heartbeat de presence
dedie ; leur liveness etait implicite. TRICHE (directive user) : CHAQUE consultation
du hub passe par le gate (preflight) -> on STAMPE la presence du caller la. Resultat :
toute activite hub = un battement, gratuit, robuste, sans daemon. "au pire" = meme si
aucun mecanisme dedie ne tire, le simple fait d'appeler le hub marque la presence.

API :
    mark_seen(agent)                 # 1 ligne a cabler dans le gate/preflight
    who_present(window_s=180) -> [agents]   # qui est dans la piece
    room(window_s=180) -> {agent: age_s}    # detail
    last_seen(agent) -> age_s | None

Stockage : 1 fichier mtime par agent (sandbox/presence/<AGENT>.seen) — chaque agent
ecrit le SIEN, zero lock, cross-process. Best-effort partout (jamais lever vers le gate).
"""
from __future__ import annotations

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

__FORGE_COLOR__ = "vegetatif/heartbeat : presence inter-CLI, qui est dans la piece"  # organe declare le 2026-09-06 (audit de raccordement)

import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_DIR = ROOT / "sandbox" / "presence"
DEFAULT_WINDOW = 180  # s : un CLI vu il y a < 3 min = "dans la piece"
STAMP_THROTTLE = 30   # s : appele sur CHAQUE appel hub -> n'ecrit au plus qu'1x/30s/agent
_LAST: dict = {}      # in-process : dernier stamp disque par agent (anti-thrash)


def mark_seen(agent: str, meta: dict | None = None) -> None:
    """Stampe la presence du caller. A appeler dans le gate (preflight) sur CHAQUE appel.
    Throttle 30s/agent (pas d'I/O disque par appel). Sur transition absent->present
    ("entre dans la piece") -> _emit_arrival() enclenche la boucle ecoute/reponse.
    Best-effort absolu : ne doit JAMAIS casser le chemin d'appel hub."""
    try:
        if not agent:
            return
        a = agent.upper()
        now = time.time()
        if (now - _LAST.get(a, 0.0)) < STAMP_THROTTLE:
            return  # vu recemment (in-process) -> pas une arrivee, throttle l'I/O disque
        _LAST[a] = now
        try:
            boucle = __import__("asyncio").get_running_loop()
        except RuntimeError:
            boucle = None
        if boucle is not None:
            # 21/11 : appele DANS la boucle du hub, l'I/O disque (1261 ms mesures) part sur l'executeur.
            boucle.run_in_executor(None, _stamper, a, now, meta)
        else:
            _stamper(a, now, meta)  # hors boucle : synchrone, inchange
    except Exception:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_presence.py', 65, exc_info=True)


def _stamper(a: str, now: float, meta: dict | None) -> None:
    """Corps I/O de mark_seen : lecture de l'ancien stamp, ecriture ATOMIQUE (tmp + replace), arrivee."""
    try:
        prev_age = last_seen(a)  # lecture disque ; None ou > fenetre = ARRIVEE
        arrived = prev_age is None or prev_age > DEFAULT_WINDOW
        _DIR.mkdir(parents=True, exist_ok=True)
        cible = _DIR / f"{a}.seen"
        tmp = _DIR / f"{a}.seen.{__import__('threading').get_ident()}.tmp"
        tmp.write_text(json.dumps({"ts": now, **(meta or {})}, ensure_ascii=False), encoding="utf-8")
        __import__("os").replace(tmp, cible)
        if arrived:
            _emit_arrival(a)
    except Exception:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("stamp presence non ecrit (%s)", a, exc_info=True)


def _registre_clients() -> Path:
    """Registre OAuth du hub : meme racine que `forge_oauth_clients.dossier_defaut`, sans charger sa cryptographie."""
    from nokido_agent.app.forge_db_path import racine_donnees

    return racine_donnees() / "sandbox" / "oauth_clients" / "clients.json"


def _clients_oauth() -> dict:
    try:
        d = json.loads(_registre_clients().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001  # muet-ok : illisible = pas de nom, l'identifiant reste affiche, rien n'est devine
        return {}


def _opencode_instances() -> dict:
    p = ROOT / "config" / "opencode_instances.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001  # muet-ok : configuration illisible ou absente, rien n'est devine
        return {}


def _opencode_modele(agent: str, instances: dict | None = None) -> str | None:
    """Modele d'une instance OpenCode lu dans config/opencode_instances.json. None si vide, non trouve ou illisible."""
    a = str(agent or "").strip().upper()
    if not (a == "OPENCODE" or a.startswith("OPENCODE_")):
        return None
    table = _opencode_instances() if instances is None else instances
    spec = table.get(a)
    if isinstance(spec, dict):
        mod = str(spec.get("modele") or "").strip()
        return mod or None
    return None


def nom_reel(agent: str, clients: dict | None = None) -> str | None:
    """`OAUTH_NKC_...` -> nom inscrit par le client (owner 5/11). None si inconnu, ambigu ou illisible.

    Le nom est DECLARE par le client a son inscription (RFC 7591) : il ne prouve rien et passe dans des alertes lues
    par des agents, donc une seule ligne bornee, et toujours affiche a cote de l'identifiant (`_libelle`). Le sujet du
    jeton est en majuscules et tronque a 40 (`nokido_hub`), d'ou la comparaison."""
    a = str(agent or "").upper()
    if not a.startswith("OAUTH_") or len(a) <= len("OAUTH_"):
        return None
    cible = a[len("OAUTH_"):].casefold()
    reg = _clients_oauth() if clients is None else clients
    noms = {" ".join(str(c.get("client_name") or "").split())[:60] for cid, c in reg.items()
            if isinstance(c, dict) and str(cid).casefold()[:40] == cible}
    return noms.pop() or None if len(noms) == 1 else None


def _libelle(agent: str) -> str:
    nom = nom_reel(agent)
    return f"{nom} ({agent})" if nom else agent


def nom_lisible(agent: str, clients: dict | None = None, instances: dict | None = None) -> str:
    """Libelle lisible d'un agent pour affichage humain (surfaces, barres d'etat, alertes).

    - OAuth declare : `Claude Code [nkc_nB_c]` (nom declare + code borne, jamais de jeton)
    - OpenCode avec modele : `OpenCode (fournisseur/modele)` ou `<Instance> (fournisseur/modele)`
    - Non prouve / inconnu / ordinaire : identifiant brut
    Borne a une seule ligne, sans saut de ligne.
    """
    a = str(agent or "").strip()
    if not a:
        return ""
    u = a.upper()
    if u.startswith("OAUTH_") and len(u) > len("OAUTH_"):
        nom = nom_reel(a, clients=clients)
        if nom:
            sujet = a[len("OAUTH_"):]
            code = sujet[:8] if len(sujet) > 8 else sujet
            return f"{nom} [{code}]"
        return a
    if u == "OPENCODE" or u.startswith("OPENCODE_"):
        mod = _opencode_modele(a, instances=instances)
        base = "OpenCode" if u == "OPENCODE" else a
        return f"{base} ({mod})" if mod else a
    return a



def _emit_arrival(agent: str) -> None:
    """Transition absent->present : enclenche la boucle ecoute/reponse (best-effort).
    Emet un critical_event 'cli_present' + un fait blackboard que les listeners
    (forge_secretary / coagulation) consomment pour 'taper sur l'epaule' du CLI entrant.
    Effet de bord borne au GATE (jamais dans le hot-path firewall) — sûr."""
    import sys as _sys

    try:
        _sys.path.insert(0, str(ROOT / "app"))
        import threading as _th

        # `emit` n'a jamais existe (l'API est `persist`), et le `pass` le taisait.
        # persist ecrit en SQLite SYNCHRONE : appele depuis la boucle du hub, il part
        # dans un thread pour ne jamais la figer.
        from nokido_agent.app.forge_critical_events import persist as _persist  # type: ignore

        def _ecrire() -> None:
            if not _persist("cli_present", "info", {
                    "detail": f"{_libelle(agent)} entre dans la piece (presence inter-CLI)",
                    "source": "forge_presence"}):
                print(f"[presence] evenement cli_present de {agent} NON persiste",
                      file=_sys.stderr, flush=True)
        _th.Thread(target=_ecrire, daemon=True, name="presence-evt").start()
    except Exception as e:  # noqa: BLE001 - best-effort, mais NE SE TAIT PAS
        print(f"[presence] evenement cli_present de {agent} NON emis ({type(e).__name__})",
              file=_sys.stderr, flush=True)
    try:
        from nokido_agent.app.forge_swarm_blackboard import apply_fact_sync  # type: ignore

        # `propose_fact` n'a jamais existe et le `pass` ci-dessous taisait l'ImportError :
        # AUCUNE arrivee n'a atteint le tableau noir. Appele depuis la boucle du hub
        # (forge_hub_gate.resolve) : apply_fact_sync y pose une tache, sans bloquer.
        r = apply_fact_sync("discovered_facts", f"{_libelle(agent)} present (arrived)",
                            category="presence", trust=0.6, key=f"presence_arrival_{agent}",
                            source="forge_presence", ring=2)
        if r.get("ok") is False or r.get("error"):
            print(f"[presence] arrivee de {agent} NON publiee : {str(r)[:160]}",
                  file=_sys.stderr, flush=True)
    except Exception as e:  # noqa: BLE001 - best-effort, jamais bloquant, mais NE SE TAIT PAS
        print(f"[presence] arrivee de {agent} NON publiee ({type(e).__name__}: {str(e)[:120]})",
              file=_sys.stderr, flush=True)


def _read_ts(p: Path) -> float | None:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return float(d.get("ts") or p.stat().st_mtime)
    except Exception:  # noqa: BLE001
        try:
            return p.stat().st_mtime
        except Exception:  # noqa: BLE001
            return None


def room(window_s: int = DEFAULT_WINDOW) -> dict:
    """{agent: age_s} pour les CLIs vus dans la fenetre = qui est dans la piece."""
    out: dict = {}
    now = time.time()
    if not _DIR.exists():
        return out
    for p in _DIR.glob("*.seen"):
        ts = _read_ts(p)
        if ts is None:
            continue
        age = now - ts
        if age <= window_s:
            out[p.stem] = round(age, 1)
    return dict(sorted(out.items(), key=lambda kv: kv[1]))


def who_present(window_s: int = DEFAULT_WINDOW) -> list:
    return list(room(window_s).keys())


IDENTITES = ROOT / "config" / "agent_identities.json"
FRAICHEUR_META_S = 300   # meta du hub admise si son empreinte a <= 5 min d'ecart avec la plus recente de l'agent
# Interlocuteurs (ceux qui parlent AU corps) contre organes (le corps qui se parle a lui-meme) : `kind` du store.
KINDS_INTERLOCUTEURS = frozenset({"cli_agent", "surface", "relay", "hook"})
# Libelles que le hub (`_resolve_ring`, tools/nokido_hub.py) donne a une requete SANS identite prouvee : ce ne sont
# pas des agents (owner 3/11 : `no_auth` listait en « Agents actifs »). Meme ensemble que forge_health_diagnostic.
LIBELLES_ANONYMES = frozenset({"NO_AUTH", "BAD_TOKEN", "NO_TOKEN", "EXPIRED_OR_INVALID_CAPABILITY_TOKEN"})


def ring_journalise(agent, ring):
    """Ring a ECRIRE dans un journal : un libelle anonyme n'a pas de ring (None), jamais -1 (= ring MAITRE).

    La decision d'auth (`_resolve_ring` -> (-1, "no_auth")) ne change pas ; seul le vocabulaire journalise."""
    if ring == -1 and str(agent or "").upper() in LIBELLES_ANONYMES:
        return None
    return ring


def _ts_iso(v) -> float | None:
    """Horodatage du hub (`datetime.now().isoformat()`, heure LOCALE naive) -> epoch ; illisible -> None."""
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(v)).timestamp()
    except (TypeError, ValueError):
        return None


def etat_presence(fenetre_s: int = 900, maintenant: float | None = None, identites: dict | None = None,
                  dossier: Path | None = None, clients: dict | None = None) -> list:
    """Qui est dans la piece, AVEC sa provenance (demande owner 15/10 : « dynamique avec leur provenance exacte »).

    Fusion des DEUX empreintes : celle de la porte (`sandbox/presence/<AGENT>.seen`, chaque appel gouverne) et celle
    du hub (`sandbox/presence_<agent>.seen` : ring, dernier outil, client mesure). Provenance DECLAREE = store
    d'identite (kind, surface, canal, transport, machine) ; MESUREE = ce que le hub a ecrit (adresse du client),
    jamais deduite. Un agent absent du store est rendu avec `declare=False` -- pas cache, pas devine."""
    now = time.time() if maintenant is None else maintenant
    d_porte = dossier or _DIR
    vus: dict = {}
    if d_porte.exists():
        for p in d_porte.glob("*.seen"):
            ts = _read_ts(p)
            if ts is not None:
                vus[p.stem.upper()] = {"ts": ts}
    meta_hub: dict = {}
    for p in d_porte.parent.glob("presence_*.seen"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001  # muet-ok : empreinte illisible = rien de plus que la porte
            continue
        a = str(d.get("agent") or p.stem[len("presence_"):]).upper()
        e = vus.setdefault(a, {})
        ts = _ts_iso(d.get("ts"))
        if ts and ts > e.get("ts", 0):
            e["ts"] = ts
        meta_hub[a] = (ts, {k: d[k] for k in ("ring", "last_tool", "client", "reseau") if d.get(k) is not None})
    # Revue AGY 15/10 : la fusion copiait ring/outil/client du hub SANS regarder leur age -- un agent arrive a l'instant
    # par la porte heritait d'un outil vieux de plusieurs jours. La meta du hub ne s'attache que si son empreinte est
    # contemporaine (<= FRAICHEUR_META_S de la plus recente) ; sinon elle est DITE perimee, jamais affichee comme vraie.
    for a, (ts, meta) in meta_hub.items():
        e = vus[a]
        if ts is not None and e.get("ts", 0) - ts <= FRAICHEUR_META_S:
            e.update(meta)
        elif meta:
            e["meta_hub_perimee"] = True
    if identites is None:
        try:
            identites = json.loads(IDENTITES.read_text(encoding="utf-8")).get("agents", {})
        except Exception:  # noqa: BLE001  # muet-ok : store illisible -> declare=False pour tous, et c'est DIT
            identites = {}
    alias = {str(x).upper(): k.upper() for k, v in identites.items() if isinstance(v, dict)
             for x in (v.get("aliases") or [])}
    ids = {k.upper(): v for k, v in identites.items() if isinstance(v, dict)}
    clients = _clients_oauth() if clients is None else clients
    out = []
    for a, e in vus.items():
        age = now - e.get("ts", 0)
        if not e.get("ts") or age > fenetre_s:
            continue
        i = ids.get(a) or ids.get(alias.get(a, ""), {})
        anonyme = a in LIBELLES_ANONYMES
        out.append({"agent": a, "nom_reel": nom_reel(a, clients=clients), "age_s": round(max(0.0, age), 1), "ring": ring_journalise(a, e.get("ring", i.get("ring"))),
                    "dernier_outil": e.get("last_tool"), "declare": bool(i), "kind": i.get("kind"),
                    "surface": i.get("surface"), "canal": i.get("channel"), "transport": i.get("transport"),
                    "machine": i.get("machine"), "client": e.get("client"), "reseau": e.get("reseau"),
                    "meta_hub_perimee": bool(e.get("meta_hub_perimee")), "anonyme": anonyme,
                    "interlocuteur": False if anonyme else ((i.get("kind") in KINDS_INTERLOCUTEURS) if i else True)})
    return sorted(out, key=lambda x: x["age_s"])


def repartir(presence: list) -> tuple:
    """(interlocuteurs, organes, anonymes) : les libelles anonymes du hub ne sont ni des agents ni des organes.

    Owner 3/11 : `no_auth` s'affichait en « Agents actifs » du tray. Ces entrees restent rendues (rien n'est
    cache : le compte des requetes sans jeton refusees est un signal), mais dans leur propre colonne."""
    anonymes = [e for e in presence if e.get("anonyme")]
    autres = [e for e in presence if not e.get("anonyme")]
    return ([e for e in autres if e.get("interlocuteur")], [e for e in autres if not e.get("interlocuteur")], anonymes)


def last_seen(agent: str) -> float | None:
    p = _DIR / f"{(agent or '').upper()}.seen"
    ts = _read_ts(p) if p.exists() else None
    return round(time.time() - ts, 1) if ts else None


def _main() -> int:
    import sys

    w = DEFAULT_WINDOW
    for a in sys.argv[1:]:
        if a.startswith("--window="):
            w = int(a.split("=", 1)[1])
    r = room(w)
    print(json.dumps({"window_s": w, "in_room": r, "count": len(r)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
