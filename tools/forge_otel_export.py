#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""forge_otel_export.py — export OTLP des spans Nokido → Jaeger (Gantt distribué).

Exporte un span OpenTelemetry portant le `nokido.trace_id` (W3C 32-hex) vers un
collecteur OTLP (Jaeger). Recherche Jaeger par l'attribut nokido.trace_id →
timeline Gantt Hub ↔ workers à travers le LAN.

INERTE + FAIL-OPEN tant que :
  - opentelemetry-sdk / -exporter-otlp absents de l'env, OU
  - OTEL_EXPORTER_OTLP_ENDPOINT non défini.
→ aucune exception ne remonte, ne casse jamais le chemin appelant.

Roadmap observabilité chantier #6 (« lourd, après »). Activation :
  1. pip install opentelemetry-sdk opentelemetry-exporter-otlp  (dans py314)
  2. Jaeger all-in-one (docker run ... jaegertracing/all-in-one, OTLP :4317/4318)
  3. export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
  4. Câbler export_span() au sink forge_audit_log.persist (trace_id/parent_id/
     duration_ms déjà présents) — comme le hook Langfuse.

Sonde du collecteur : son résultat est memorise COLLECTOR_TTL_S secondes (absence
comprise). Dans une boucle asyncio, la sonde tourne dans un fil d'arriere-plan et
export_span rend tout de suite le dernier etat connu : jamais de connexion
synchrone dans la boucle.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import socket
import threading
import time
from urllib.parse import urlparse

logger = logging.getLogger("forge_otel_export")

_tracer = None
_lock = threading.Lock()
_disabled_reason: str | None = None
_sdk_inerte = False  # échec d'import/init du SDK : définitif pour le processus

# Durée de vie de la sonde du collecteur (présence ET absence memorisees).
COLLECTOR_TTL_S = 60.0
# Délai de connexion de la sonde TCP : court, la sonde ne doit pas traîner.
_PROBE_TIMEOUT_S = 0.3

_state_lock = threading.Lock()
_probe_state: bool | None = None   # dernier résultat connu (None = jamais sondé)
_probe_endpoint: str | None = None  # endpoint auquel correspond ce résultat
_probe_ts: float = 0.0             # time.monotonic() du résultat
_probe_inflight = False            # une sonde de fond est en cours


def _collector_present(endpoint: str) -> bool:
    """Sonde TCP courte du collecteur OTLP : True si `host:port` accepte la connexion.

    Jaeger est un dashboard OPTIONNEL (tools/forge_obs_setup.py : « au choix »),
    lance a la demande. Un collecteur absent n'est donc pas une panne a signaler
    a chaque span : c'est une politique, lue UNE fois par periode de cache. Une
    adresse illisible vaut absente (jamais une exception qui remonte).
    """
    try:
        p = urlparse(endpoint)
        host = p.hostname or "127.0.0.1"
        port = p.port or (443 if p.scheme == "https" else 80)
    except (ValueError, AttributeError):
        return False
    try:
        with socket.create_connection((host, port), timeout=_PROBE_TIMEOUT_S):
            return True
    except OSError:
        return False


def _dans_boucle_asyncio() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _etat_frais(endpoint: str) -> bool:
    return (_probe_state is not None and _probe_endpoint == endpoint
            and time.monotonic() - _probe_ts < COLLECTOR_TTL_S)


def _sonder_collecteur(endpoint: str) -> None:
    """Exécute la sonde et memorise le résultat. Bloquant : jamais dans la boucle."""
    global _probe_state, _probe_endpoint, _probe_ts, _probe_inflight, _disabled_reason
    try:
        present = bool(_collector_present(endpoint))
    except Exception:  # noqa: BLE001 - la sonde ne doit jamais casser l'appelant
        present = False
    with _state_lock:
        _probe_state = present
        _probe_endpoint = endpoint
        _probe_ts = time.monotonic()
        _probe_inflight = False
    if present:
        _disabled_reason = None
    else:
        # Politique, pas une panne : une ligne par période de cache.
        _disabled_reason = "collecteur OTLP absent (%s)" % endpoint
        logger.info("collecteur OTLP absent : export désactivé, lancer Jaeger "
                    "à la demande via tools/forge_obs_setup.py")


def _lancer_sonde_fond(endpoint: str) -> None:
    global _probe_inflight
    with _state_lock:
        if _probe_inflight:
            return
        _probe_inflight = True
    try:
        threading.Thread(target=_sonder_collecteur, args=(endpoint,),
                         name="otel-probe", daemon=True).start()
    except RuntimeError:
        with _state_lock:
            _probe_inflight = False


# 12/12 (texte owner « Confrontation avec le reel », constat verifie) : l'export creait un span OTel NEUF au moment
# de l'export (ids aleatoires, duree en simple attribut) -- la parente span_id/parent_id d'audit.db se perdait a la
# frontiere, Jaeger ne pouvait pas montrer l'arbre. Les ids Nokido sont deja au format W3C (trace 32 hex, span 16 hex,
# forge_audit_log.gen_*) : le generateur ci-dessous les REPREND, le parent devient le contexte OTel.
import contextvars as _cv

_IDS_FORCES = _cv.ContextVar("nokido_otel_ids_forces", default=(None, None))


def _hex_ou_none(v, n: int):
    s = str(v or "").strip().lower()
    if len(s) == n and all(c in "0123456789abcdef" for c in s) and s.strip("0"):
        return int(s, 16)
    return None


def _generateur_ids():
    """IdGenerator OTel qui reprend les ids Nokido forces pour le span en cours d'emission (sinon aleatoire)."""
    from opentelemetry.sdk.trace.id_generator import RandomIdGenerator

    class _GenerateurNokido(RandomIdGenerator):
        def generate_span_id(self) -> int:
            sid = _IDS_FORCES.get()[1]
            return sid if sid is not None else super().generate_span_id()

        def generate_trace_id(self) -> int:
            tid = _IDS_FORCES.get()[0]
            return tid if tid is not None else super().generate_trace_id()

    return _GenerateurNokido()


def _get_tracer():
    global _tracer, _disabled_reason, _sdk_inerte
    if _tracer is not None:
        return _tracer
    if _sdk_inerte:
        return None
    # Backend OTLP HTTP. Défaut = Jaeger (Apache 2.0, LIBRE) :4318. Override via env.
    # PAS Arize Phoenix : Elastic License 2.0 (non-libre) -> bloqué forge_license_guard
    # + incompatible AGPLv3. Jaeger all-in-one : OTLP gRPC :4317 / HTTP :4318.
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") or "http://127.0.0.1:4318"
    if not _etat_frais(endpoint):
        if _dans_boucle_asyncio():
            # Ne jamais sonder dans la boucle : sonde de fond, span non exporté ce coup-ci.
            _lancer_sonde_fond(endpoint)
            return None
        _sonder_collecteur(endpoint)
    if _probe_state is not True or _probe_endpoint != endpoint:
        return None
    with _lock:
        if _tracer is not None:
            return _tracer
        if _sdk_inerte:
            return None
        try:
            from opentelemetry import trace
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            provider = TracerProvider(resource=Resource.create(
                {"service.name": os.environ.get("OTEL_SERVICE_NAME", "laforge-hub")}),
                id_generator=_generateur_ids())
            provider.add_span_processor(BatchSpanProcessor(
                OTLPSpanExporter(endpoint=endpoint.rstrip("/") + "/v1/traces")))
            trace.set_tracer_provider(provider)
            _tracer = trace.get_tracer("laforge")
            logger.info("[otel] actif endpoint=%s", endpoint)
        except Exception as exc:  # noqa: BLE001 - sdk absent → inerte
            _sdk_inerte = True
            _disabled_reason = f"opentelemetry indisponible: {exc}"
            logger.info("[otel] inerte: %s", _disabled_reason)
            _tracer = None
    return _tracer


def export_span(name: str, trace_id: str, duration_ms: float = 0.0,
                agent: str = "", target: str = "", status_ok: bool = True,
                attributes: dict | None = None, span_id: str = "", parent_id: str = "",
                start_ns: int | None = None, end_ns: int | None = None) -> None:
    """Émet un span OTLP corrélé par nokido.trace_id. Fail-open.

    Avec `span_id`/`parent_id` (W3C hex, ceux d'audit.db) : le span OTel PORTE ces ids et son parent, donc Jaeger
    reconstruit le meme arbre que forge_trace_viz. `start_ns`/`end_ns` : horodatages reels (sinon instant d'export).
    """
    try:
        tracer = _get_tracer()
        if tracer is None:
            return
        from opentelemetry import trace as _trace
        from opentelemetry.trace import (NonRecordingSpan, SpanContext, Status, StatusCode, TraceFlags)
        tid, sid, pid = _hex_ou_none(trace_id, 32), _hex_ou_none(span_id, 16), _hex_ou_none(parent_id, 16)
        ctx = None
        if tid is not None and pid is not None:
            ctx = _trace.set_span_in_context(NonRecordingSpan(SpanContext(
                trace_id=tid, span_id=pid, is_remote=True, trace_flags=TraceFlags(TraceFlags.SAMPLED))))
        jeton = _IDS_FORCES.set((tid, sid))
        try:
            span = tracer.start_span(name, context=ctx, start_time=start_ns)
        finally:
            _IDS_FORCES.reset(jeton)
        try:
            span.set_attribute("nokido.trace_id", trace_id or "")
            if agent:
                span.set_attribute("nokido.agent", agent)
            if target:
                span.set_attribute("nokido.target", target)
            span.set_attribute("nokido.duration_ms", float(duration_ms or 0))
            for k, v in (attributes or {}).items():
                try:
                    span.set_attribute(f"nokido.{k}", v)
                except Exception:
                    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_otel_export.py', 89, exc_info=True)
            if not status_ok:
                span.set_status(Status(StatusCode.ERROR))
        finally:
            span.end(end_time=end_ns)
    except Exception as exc:  # noqa: BLE001 - ne jamais casser l'appelant
        logger.debug("[otel] export skip: %s", exc)


# ------------------------------------------------------------------------------------------------------
# METRIQUES OTLP (decision owner 24/11 : OpenObserve natif CONFINE ; collecteur = l'existant ETENDU)
# ------------------------------------------------------------------------------------------------------
# Owner : « ne rate plus rien, sans ca l'auto-regulation homeostatique ne fonctionnera jamais ».
# AUCUN second echantillonneur : la source est la ligne vitale que forge_resource_manager construit deja
# (_append_vitals_history, ~15 s : TOUS les canaux du palier « serie » de forge_vitals_channels) + sampler_tick ;
# les surfaces (forge_process_inventory) et le palier « sonde » passent dans UN fil a 60 s.
# Noms : aucune liste ecrite a la main -- SCHEMA nomme chaque canal, un canal ajoute demain part aussi.
# Garde-fous owner : PDH en memoire (deja dans forge_vitals_channels), jamais de subprocess recurrent ;
# cardinalite BORNEE (services Nokido, top N externes, le reste agrege).
# STALE n'est pas une valeur : un canal absent du dernier tour, une serie > 120 s ou des surfaces > 180 s ne
# sont PLUS exportes (sinon la jauge repeterait sa derniere valeur : faux calme).
# Inerte sans sandbox/otel_metrics.wanted (intention reversible : retirer le fichier arrete le fournisseur).
# Tampon local quand OpenObserve est coupe : sandbox/vitals_history.jsonl, deja persistante.
_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
METRIQUES_FICHIER_ARME = os.path.join(_RACINE, "sandbox", "otel_metrics.wanted")
METRIQUES_ENDPOINT_DEFAUT = "http://127.0.0.1:5080/api/default/v1/metrics"
METRIQUES_PERIODE_MS = 15000
SURFACES_PERIODE_S = 60.0
SERIE_PEREMPTION_S = 120.0
SURFACES_PEREMPTION_S = 180.0
TOP_EXTERNES = 10
_OO_EMAIL = "root@nokido.local"
_METRIQUES: dict = {"provider": None, "meter": None, "instruments": {}, "dernier": {}, "dernier_sonde": {},
                    "sonde_ts": 0.0, "surfaces": {}, "surfaces_ts": 0.0, "surfaces_ms": None, "panne": "",
                    "panne_surfaces": "", "init_en_cours": False, "dernier_essai": 0.0, "ts": 0.0,
                    "inst_surfaces": False, "fil_vivant": False, "fil_permis": True, "endpoint": None}
_LOCK_M = threading.Lock()
_CPU_PREC: dict = {}


# LECTEUR UNIQUE du temoin OpenObserve (lot 1, decision owner 24/11 « OO temoigne, les organes decident », rouvert
# 25/11, repris par Claude 30/11 ; NR test_oo_temoin_lot1_nr). OO absent, illisible ou refus -> None = INCONNU, jamais
# une valeur inventee ; serie lue mais vide -> [] ; delai borne ; aucun subprocess ; secret du coffre, jamais en clair.
import re as _re

_FLUX_VALIDE = _re.compile(r"^[A-Za-z0-9_.:\-]{1,160}$")


def _secret_oo():
    try:
        from nokido_agent.app.forge_secrets import get_secret
        return get_secret("OPENOBSERVE_ROOT_PASSWORD") or None
    except Exception:  # noqa: BLE001 - coffre illisible : le temoin est INCONNU, et c'est dit
        logging.getLogger(__name__).debug("secret OpenObserve illisible", exc_info=True)
        return None


_ETIQUETTE_VALEUR = _re.compile(r"^[A-Za-z0-9_.:\- ]{1,64}$")


def lire_serie(flux: str, fenetre_s: float = 900.0, timeout_s: float = 2.0, taille: int = 5000,
               etiquettes: dict | None = None):
    """[(ts_s, valeur)] tries du flux metrique OO sur la fenetre ; [] si lu mais vide ; None si INCONNU.

    30/11 (NR test_oo_lire_serie_etiquettes_nr) : un flux peut porter PLUSIEURS series (ex. `nokido_pool_tag` par tag
    de pool). Sans `etiquettes`, plusieurs series lues = None (ILLISIBLE) : jamais une courbe fabriquee par melange.
    `etiquettes` {nom: valeur} restreint le SQL ; nom ou valeur non conforme = None, jamais injecte."""
    import base64
    import json
    import urllib.request

    if not isinstance(flux, str) or not _FLUX_VALIDE.match(flux):
        return None   # nom non conforme : jamais injecte dans le SQL
    secret = _secret_oo()
    if not secret:
        return None
    base = os.environ.get("LAFORGE_OO_URL", "http://127.0.0.1:5080/api/default").rstrip("/")
    fin = time.time()
    clauses = []
    for nom, val in (etiquettes or {}).items():
        if not (isinstance(nom, str) and _FLUX_VALIDE.match(nom) and isinstance(val, str) and _ETIQUETTE_VALEUR.match(val)):
            return None   # etiquette non conforme : jamais injectee dans le SQL
        clauses.append("\"%s\" = '%s'" % (nom, val))
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    corps = json.dumps({"query": {"sql": 'SELECT _timestamp, value, "__hash__" FROM "%s"%s' % (flux, where),
                                  "start_time": int((fin - float(fenetre_s)) * 1e6), "end_time": int(fin * 1e6),
                                  "from": 0, "size": int(taille)}}).encode()
    auth = base64.b64encode(("root@nokido.local:%s" % secret).encode()).decode()
    req = urllib.request.Request(base + "/_search?type=metrics", data=corps, method="POST",
                                 headers={"Authorization": "Basic " + auth, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=float(timeout_s)) as r:
            hits = json.loads(r.read() or b"{}").get("hits")
    except Exception:  # noqa: BLE001 - OO absent, refus, delai : INCONNU, jamais une valeur inventee
        logging.getLogger(__name__).debug("lire_serie %s : OO illisible", flux, exc_info=True)
        return None
    if not isinstance(hits, list):
        return None
    out = []
    series = set()
    for h in hits:
        v = h.get("value", h.get("_value")) if isinstance(h, dict) else None
        ts = h.get("_timestamp") if isinstance(h, dict) else None
        if isinstance(h, dict) and h.get("__hash__") is not None:
            series.add(h.get("__hash__"))
        if isinstance(v, (int, float)) and not isinstance(v, bool) and isinstance(ts, (int, float)):
            out.append((float(ts) / 1e6, float(v)))
    if len(series) > 1:
        logging.getLogger(__name__).debug("lire_serie %s : %d series melangees, etiquettes requises", flux, len(series))
        return None
    out.sort()
    return out


def metriques_armees() -> bool:
    """Fichier d'armement present ET interrupteur LAFORGE_OTEL_METRIQUES != "0", lu a CHAQUE appel.
    09/12 : le fichier est un etat MACHINE ; il armait aussi les workers pytest et le runner auto-heberge, ou le fil
    [otel-surfaces] levait une access violation native -> suite figee (job_6b09c91fdd72). tests/conftest.py pose 0."""
    if os.environ.get("LAFORGE_OTEL_METRIQUES", "").strip() == "0":
        return False
    return os.path.exists(METRIQUES_FICHIER_ARME)


def _schema() -> dict:
    import importlib

    for mod in ("nokido_agent.app.forge_vitals_channels", "forge_vitals_channels"):
        try:
            return dict(importlib.import_module(mod).SCHEMA)
        except Exception:  # noqa: BLE001 - muet-ok : nom brut en repli, la valeur part quand meme
            continue
    return {}


def _nom_valide(nom: str) -> str:
    import re

    nom = re.sub(r"[^A-Za-z0-9_.\-/]", "_", nom)
    return nom[:255] if nom[:1].isalpha() else ("n" + nom)[:255]


def nom_metrique(cle: str) -> str:
    if cle.startswith("sampler_tick."):
        return _nom_valide("nokido.sampler.tick." + cle.split(".", 1)[1])
    return _nom_valide("nokido.vitaux." + str(_schema().get(cle, cle)))


def unite(nom: str) -> str:
    if "_ms_" in nom or nom.endswith("_ms"):
        return "ms"
    for suf, u in (("_pct", "%"), ("_mb_s", "MBy/s"), ("_kb_s", "kBy/s"), ("_gb", "GBy"), ("_mo", "MBy"),
                   ("_s", "1/s")):
        if nom.endswith(suf):
            return u
    return "1"


def _nombre(v):
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)) and v == v:  # NaN exclu
        return float(v)
    return None


def aplatir(row: dict, snap: dict | None = None) -> dict:
    """Champs NUMERIQUES de la ligne vitale (+ sampler_tick aplati). None/texte/listes : absents, jamais 0."""
    out = {}
    for k, v in (row or {}).items():
        x = None if k == "ts" else _nombre(v)
        if x is not None:
            out[k] = x
    for k, v in ((snap or {}).get("sampler_tick") or {}).items():
        x = _nombre(v)
        if x is not None:
            out["sampler_tick." + k] = x
    return out


# -- fin des aides de nommage (metriques) --


def agreger_surfaces(procs: list[dict], ident: dict, herit: dict, idt: dict,
                     top_externes: int = TOP_EXTERNES) -> dict:
    """Agrege les processus par surface (service:<nom>, nokido:<label>, externe:<exe>) avec cardinalite bornee."""
    buckets: dict[str, dict] = {}
    for p in procs or []:
        spid = str(p.get("pid"))
        if spid in ident and ident[spid].get("service"):
            surf = f"service:{ident[spid]['service']}"
        elif spid in herit and herit[spid].get("service"):
            surf = f"service:{herit[spid]['service']}"
        elif spid in idt:
            if idt[spid].get("service"):
                surf = f"service:{idt[spid]['service']}"
            elif idt[spid].get("label"):
                surf = f"nokido:{idt[spid]['label']}"
            else:
                surf = f"externe:{(p.get('nom') or 'inconnu').lower()}"
        else:
            surf = f"externe:{(p.get('nom') or 'inconnu').lower()}"
        b = buckets.setdefault(surf, {"process": 0, "prive_mo": 0.0, "rss_mo": 0.0, "cpu_pct": 0.0, "io_mo_s": 0.0})
        b["process"] += 1
        b["prive_mo"] += float(p.get("prive") or 0.0)
        b["rss_mo"] += float(p.get("rss") or 0.0)
        b["cpu_pct"] += float(p.get("cpu_pct") or 0.0)
        b["io_mo_s"] += float(p.get("io") or 0.0)

    externes = [k for k in buckets if k.startswith("externe:")]
    if len(externes) > top_externes:
        externes.sort(key=lambda k: -(buckets[k]["prive_mo"] + 100.0 * buckets[k]["cpu_pct"]))
        autre = {"process": 0, "prive_mo": 0.0, "rss_mo": 0.0, "cpu_pct": 0.0, "io_mo_s": 0.0}
        for k in externes[top_externes:]:
            b = buckets.pop(k)
            for champ in autre:
                autre[champ] += b[champ]
        buckets["externe:autre"] = autre
    return buckets


def _importer_module(noms: tuple[str, ...]):
    import importlib

    for mod in noms:
        try:
            return importlib.import_module(mod)
        except Exception:  # muet-ok : on essaie le nom suivant, None dit l'absence a l'appelant
            continue
    return None


def _collecter_surfaces() -> None:
    """Collecte les surfaces via forge_process_inventory + UN passage psutil, puis le palier sonde."""
    t0 = time.monotonic()
    try:
        import psutil

        inv_mod = _importer_module(("nokido_agent.tools.forge_process_inventory", "forge_process_inventory"))
        inv = inv_mod.collect() if inv_mod is not None else {}
        ident = inv.get("identifies") or {}
        herit = inv.get("herites") or {}
        idt = inv.get("identites") or {}

        now = time.monotonic()
        procs = []
        nouveau_cpu = {}
        for proc in psutil.process_iter(["pid", "name", "memory_info", "cpu_times", "io_counters"]):
            try:
                info = proc.info
                mi = info.get("memory_info")
                if mi is None:
                    continue
                pid = info["pid"]
                prive_b = getattr(mi, "private", None)
                if prive_b is None:
                    prive_b = getattr(mi, "uss", None)
                if prive_b is None:
                    prive_b = mi.rss
                prive = float(prive_b) / (1024 * 1024)
                rss = float(mi.rss) / (1024 * 1024)
                ct = info.get("cpu_times")
                io = info.get("io_counters")
                cpu_t = (ct.user + ct.system) if ct is not None else None
                io_b = (io.read_bytes + io.write_bytes) if io is not None else None
                cpu_pct = 0.0
                io_mo_s = 0.0
                if pid in _CPU_PREC:
                    prev_t, prev_cpu, prev_io = _CPU_PREC[pid]
                    dt = now - prev_t
                    if dt > 0:
                        if cpu_t is not None and prev_cpu is not None and cpu_t >= prev_cpu:
                            cpu_pct = ((cpu_t - prev_cpu) / dt) * 100.0
                        if io_b is not None and prev_io is not None and io_b >= prev_io:
                            io_mo_s = ((io_b - prev_io) / dt) / (1024 * 1024)
                nouveau_cpu[pid] = (now, cpu_t, io_b)
                procs.append({
                    "pid": pid,
                    "nom": info.get("name") or "",
                    "prive": prive,
                    "rss": rss,
                    "cpu_pct": cpu_pct,
                    "io": io_mo_s,
                })
            except Exception:  # muet-ok : process disparu ou refuse pendant l'iteration (courant, inonderait le journal)
                continue

        _CPU_PREC.clear()
        _CPU_PREC.update(nouveau_cpu)
        _METRIQUES["surfaces"] = agreger_surfaces(procs, ident, herit, idt)
        _METRIQUES["surfaces_ts"] = time.time()
        _METRIQUES["surfaces_ms"] = round((time.monotonic() - t0) * 1000.0, 2)
        _METRIQUES["panne_surfaces"] = ""

        vc_mod = _importer_module(("nokido_agent.app.forge_vitals_channels", "forge_vitals_channels"))
        if vc_mod is not None:
            sonde = vc_mod.echantillon("sonde")
            _METRIQUES["dernier_sonde"] = aplatir(sonde)
            _METRIQUES["sonde_ts"] = time.time()
    except Exception as exc:  # noqa: BLE001
        _METRIQUES["panne_surfaces"] = f"{type(exc).__name__}: {exc}"


def _fil_surfaces() -> None:
    _METRIQUES["fil_vivant"] = True
    try:
        while metriques_armees() and _METRIQUES.get("meter") is not None:
            _collecter_surfaces()
            time.sleep(SURFACES_PERIODE_S)
    finally:
        _METRIQUES["fil_vivant"] = False


def _demarrer_fil_surfaces() -> None:
    if not _METRIQUES.get("fil_permis", True) or _METRIQUES.get("fil_vivant"):
        return
    threading.Thread(target=_fil_surfaces, name="otel-surfaces", daemon=True).start()


def _enregistrer_jauges_vitaux(meter, cles: list[str], sonde: bool = False) -> None:
    from opentelemetry.metrics import Observation

    instruments = _METRIQUES["instruments"]
    cle_dict = "dernier_sonde" if sonde else "dernier"
    cle_ts = "sonde_ts" if sonde else "ts"
    peremption = SURFACES_PEREMPTION_S if sonde else SERIE_PEREMPTION_S

    for cle in cles:
        if cle in instruments:
            continue
        nom = nom_metrique(cle)
        u = unite(nom)

        def _cb(options, _c=cle, _d=cle_dict, _t=cle_ts, _p=peremption):
            ts = _METRIQUES.get(_t) or 0.0
            if not ts or (time.time() - ts) > _p:
                return []
            val = _METRIQUES.get(_d, {}).get(_c)
            if val is None:
                return []
            return [Observation(val)]

        instruments[cle] = meter.create_observable_gauge(nom, callbacks=[_cb], unit=u)


def _windows_photo() -> dict:
    """Detail Windows LU par les capteurs du corps (forge_resource_manager), jamais un second echantillonneur :
    tags de pool noyau (cache 5 min cote capteur) et top-10 handles tous comptes (cache 60 s ici). {} = illisible."""
    maintenant = time.time()
    cache = _METRIQUES.get("windows_cache")
    if cache and maintenant - cache[0] < 60.0:
        return cache[1]
    photo: dict = {}
    try:
        from nokido_agent.app import forge_resource_manager as _rm
        photo["tags"] = _rm.tags_pool_noyau() or []
        procs = _rm.processus_systeme() or []
        photo["handles"] = sorted(procs, key=lambda p: p.get("handles", 0), reverse=True)[:10]
    except Exception:  # noqa: BLE001 - capteur illisible : aucune observation (jamais 0 invente), et c'est dit
        logging.getLogger(__name__).debug("photo Windows illisible", exc_info=True)
    _METRIQUES["windows_cache"] = (maintenant, photo)
    return photo


def _enregistrer_jauges_windows(meter) -> None:
    """Owner 30/11 : « étends otel et openobserve aux métrics windows » ; zero zone d'ombre (NR
    test_oo_windows_jauges_nr). Cardinalite bornee : top-10 tags de pool, top-10 detenteurs de handles."""
    if _METRIQUES.get("inst_windows"):
        return
    from opentelemetry.metrics import Observation

    _METRIQUES["inst_windows"] = True

    def _cb_pool(champ: str):
        def _cb(options):
            return [Observation(float(t[champ]) * float(2 ** 20), {"nokido.pool.tag": t["tag"].strip() or "?"})
                    for t in (_windows_photo().get("tags") or []) if champ in t]
        return _cb

    def _cb_allocs(options):
        return [Observation(float(t["allocs_vivantes"]), {"nokido.pool.tag": t["tag"].strip() or "?"})
                for t in (_windows_photo().get("tags") or []) if "allocs_vivantes" in t]

    def _cb_handles(options):
        return [Observation(float(p["handles"]), {"process.pid": int(p["pid"]),
                                                  "process.executable.name": str(p.get("nom") or "?")})
                for p in (_windows_photo().get("handles") or [])]

    meter.create_observable_gauge("nokido.windows.pool.pagine", callbacks=[_cb_pool("pagine_mo")], unit="By")
    meter.create_observable_gauge("nokido.windows.pool.non_pagine", callbacks=[_cb_pool("non_pagine_mo")], unit="By")
    meter.create_observable_gauge("nokido.windows.pool.allocs", callbacks=[_cb_allocs], unit="1")
    meter.create_observable_gauge("nokido.windows.process.handles", callbacks=[_cb_handles], unit="1")


# 04/12 (fiche_n8n_3x_metriques_runners_mcp_2026-12-04, choix owner « brancher la vraie metrique », NR
# test_oo_n8n_jauges_nr) : /metrics de n8n (N8N_METRICS=true, Compose docker/n8n) vers le temoin OpenObserve.
# n8n eteint ou page illisible = AUCUNE observation (UNKNOWN), jamais un 0 invente.
N8N_METRICS_URL = os.environ.get("NOKIDO_N8N_METRICS_URL", "http://127.0.0.1:5678/metrics")
_N8N_LABELS = ("status", "workflow_id", "type")  # liste blanche : cardinalite bornee
_N8N_JAUGES = (
    ("nokido.n8n.process.memoire_residente", "n8n_process_resident_memory_bytes", "By"),
    ("nokido.n8n.eventloop.retard", "n8n_nodejs_eventloop_lag_seconds", "s"),
    ("nokido.n8n.executions.nombre", "n8n_workflow_execution_duration_seconds_count", "1"),
    ("nokido.n8n.executions.duree_cumulee", "n8n_workflow_execution_duration_seconds_sum", "s"),
    ("nokido.n8n.instance_ai.jetons", "n8n_instance_ai_tokens_total", "1"),
)
_RX_PROM_LIGNE = re.compile(r"^([a-zA-Z_:][\w:]*)(?:\{(.*)\})?\s+(\S+)(?:\s+\S+)?$")
_RX_PROM_LABEL = re.compile(r'(\w+)="((?:[^"\\]|\\.)*)"')


def _parse_prometheus(texte: str) -> list:
    """Texte d'exposition Prometheus -> [(nom, {label: valeur brute}, valeur)] ; NaN/Inf et lignes illisibles ecartes."""
    import math
    lignes = []
    for brut in (texte or "").splitlines():
        brut = brut.strip()
        if not brut or brut.startswith("#"):
            continue
        m = _RX_PROM_LIGNE.match(brut)
        if not m:
            continue
        try:
            valeur = float(m.group(3))
        except ValueError:  # muet-ok : ligne d'exposition illisible ecartee (NR), la famille reste sans observation
            continue
        if not math.isfinite(valeur):
            continue
        lignes.append((m.group(1), dict(_RX_PROM_LABEL.findall(m.group(2) or "")), valeur))
    return lignes


def _n8n_photo() -> list:
    """/metrics de n8n lu au plus une fois par minute ; [] = illisible (n8n eteint, metriques coupees)."""
    maintenant = time.time()
    cache = _METRIQUES.get("n8n_cache")
    if cache and maintenant - cache[0] < 60.0:
        return cache[1]
    lignes: list = []
    try:
        import urllib.request as _u
        with _u.urlopen(N8N_METRICS_URL, timeout=4) as r:
            lignes = _parse_prometheus(r.read().decode("utf-8", "replace"))
    except Exception:  # noqa: BLE001 - injoignable = aucune observation, jamais 0
        logging.getLogger(__name__).debug("metriques n8n illisibles", exc_info=True)
    _METRIQUES["n8n_cache"] = (maintenant, lignes)
    return lignes


def _observations_n8n(lignes: list, nom: str) -> list:
    """[(valeur, attributs)] d'une famille ; seuls les labels de la liste blanche passent, prefixes `n8n.`."""
    return [(v, {"n8n." + k: val for k, val in labels.items() if k in _N8N_LABELS})
            for n, labels, v in lignes if n == nom]


# 04/12 (NR test_disque_par_service_publie_nr) : E/S disque PAR SERVICE, photo du tick de forge_resource_manager.
# Photo absente, abimee ou plus vieille que le TTL -> aucune observation (STALE != DEAD, jamais 0).
DISQUE_SERVICES_PATH = None  # surcharge (tests) ; sinon le chemin de l'organe
_DISQUE_SERVICES_TTL_S = 600.0


def _observations_disque_services() -> list:
    import json
    import math
    from pathlib import Path
    try:
        chemin = DISQUE_SERVICES_PATH
        if chemin is None:
            from nokido_agent.app import forge_resource_manager as _rm
            chemin = _rm.chemin_couts_disque()
        photo = json.loads(Path(chemin).read_text(encoding="utf-8"))
        if time.time() - float(photo["ts"]) > _DISQUE_SERVICES_TTL_S:
            return []
        obs = []
        for svc, v in (photo.get("services") or {}).items():
            es = float(v["es_mo_s"])
            if math.isfinite(es):
                obs.append((es, {"nokido.service": str(svc)}))
        return obs
    except Exception:  # noqa: BLE001 - photo illisible ou absente : aucune observation, et c'est dit
        logging.getLogger(__name__).debug("photo disque par service illisible", exc_info=True)
        return []


def _enregistrer_jauges_disque_services(meter) -> None:
    if _METRIQUES.get("inst_disque_services"):
        return
    from opentelemetry.metrics import Observation

    _METRIQUES["inst_disque_services"] = True

    def _cb(options):
        return [Observation(v, a) for v, a in _observations_disque_services()]

    meter.create_observable_gauge("nokido.service.disque.es", callbacks=[_cb], unit="MiBy/s")


def _enregistrer_jauges_n8n(meter) -> None:
    if _METRIQUES.get("inst_n8n"):
        return
    from opentelemetry.metrics import Observation

    _METRIQUES["inst_n8n"] = True

    def _cb(nom_prom: str):
        def _f(options):
            return [Observation(v, a) for v, a in _observations_n8n(_n8n_photo(), nom_prom)]
        return _f

    for nom_oo, nom_prom, unite in _N8N_JAUGES:
        meter.create_observable_gauge(nom_oo, callbacks=[_cb(nom_prom)], unit=unite)


def _enregistrer_jauges_surfaces(meter) -> None:
    if _METRIQUES.get("inst_surfaces"):
        return
    from opentelemetry.metrics import Observation

    _METRIQUES["inst_surfaces"] = True

    def _obs_surface(champ: str, facteur: float = 1.0):
        def _cb(options):
            ts = _METRIQUES.get("surfaces_ts") or 0.0
            if not ts or (time.time() - ts) > SURFACES_PEREMPTION_S:
                return []
            surfs = _METRIQUES.get("surfaces") or {}
            return [
                Observation(float(v[champ]) * facteur, {"nokido.surface": k})
                for k, v in surfs.items()
                if champ in v
            ]
        return _cb

    meter.create_observable_gauge("nokido.surface.memoire.privee", callbacks=[_obs_surface("prive_mo", float(2**20))], unit="By")
    meter.create_observable_gauge("nokido.surface.memoire.rss", callbacks=[_obs_surface("rss_mo", float(2**20))], unit="By")
    meter.create_observable_gauge("nokido.surface.process", callbacks=[_obs_surface("process")], unit="1")
    meter.create_observable_gauge("nokido.surface.cpu", callbacks=[_obs_surface("cpu_pct")], unit="%")
    meter.create_observable_gauge("nokido.surface.io", callbacks=[_obs_surface("io_mo_s")], unit="MBy/s")

    def _cb_collecte_ms(options):
        ts = _METRIQUES.get("surfaces_ts") or 0.0
        ms = _METRIQUES.get("surfaces_ms")
        if ms is None or not ts or (time.time() - ts) > SURFACES_PEREMPTION_S:
            return []
        return [Observation(float(ms))]

    meter.create_observable_gauge("nokido.otel.surfaces.collecte_ms", callbacks=[_cb_collecte_ms], unit="ms")


def _init_metriques(lecteur=None, fil_surfaces: bool = True) -> bool:
    if _METRIQUES.get("meter") is not None:
        return True
    if str(os.environ.get("OTEL_SDK_DISABLED", "")).strip().lower() == "true":
        # 24/11 : interrupteur standard RESPECTE et dit (le lot A le retirait pour masquer une fuite de test).
        _METRIQUES["panne"] = "OTEL_SDK_DISABLED=true : metriques coupees par l'interrupteur"
        return False
    try:
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.resources import Resource

        endpoint = os.environ.get("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT") or METRIQUES_ENDPOINT_DEFAUT
        if lecteur is None:
            import base64
            from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
            from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter

            sec_mod = _importer_module(("nokido_agent.app.forge_secrets", "forge_secrets"))
            secret = sec_mod.get_secret("OPENOBSERVE_ROOT_PASSWORD") if sec_mod is not None else None
            if not secret:
                _METRIQUES["panne"] = "secret OPENOBSERVE_ROOT_PASSWORD absent"
                return False
            token = base64.b64encode(f"{_OO_EMAIL}:{secret}".encode("utf-8")).decode("ascii")
            exporter = OTLPMetricExporter(endpoint=endpoint, headers={"Authorization": f"Basic {token}"})
            lecteur = PeriodicExportingMetricReader(exporter, export_interval_millis=METRIQUES_PERIODE_MS)

        provider = MeterProvider(
            resource=Resource.create({"service.name": os.environ.get("OTEL_SERVICE_NAME", "laforge-hub")}),
            metric_readers=[lecteur],
        )
        meter = provider.get_meter("laforge")
        _METRIQUES["provider"] = provider
        _METRIQUES["meter"] = meter
        _METRIQUES["endpoint"] = endpoint
        _METRIQUES["panne"] = ""
        _enregistrer_jauges_surfaces(meter)
        _enregistrer_jauges_windows(meter)
        _enregistrer_jauges_n8n(meter)
        _enregistrer_jauges_disque_services(meter)
        if _METRIQUES["dernier"]:
            _enregistrer_jauges_vitaux(meter, list(_METRIQUES["dernier"].keys()), sonde=False)
        if _METRIQUES["dernier_sonde"]:
            _enregistrer_jauges_vitaux(meter, list(_METRIQUES["dernier_sonde"].keys()), sonde=True)
        if fil_surfaces:
            _demarrer_fil_surfaces()
        return True
    except Exception as exc:  # noqa: BLE001
        _METRIQUES["panne"] = f"{type(exc).__name__}: {exc}"
        return False


def publier_vitaux(row: dict, snap: dict | None = None) -> None:
    """Publie la ligne vitale vers les jauges OTLP. Ne leve JAMAIS."""
    try:
        _METRIQUES["dernier"] = aplatir(row, snap)
        _METRIQUES["ts"] = time.time()
        if not metriques_armees():
            prov = _METRIQUES.get("provider")
            if prov is not None:
                _METRIQUES.update(provider=None, meter=None, instruments={}, inst_surfaces=False)
                threading.Thread(target=prov.shutdown, daemon=True).start()
            return
        meter = _METRIQUES.get("meter")
        if meter is None:
            now = time.time()
            if not _METRIQUES.get("init_en_cours") and (now - _METRIQUES.get("dernier_essai", 0.0) >= 300.0):
                _METRIQUES["init_en_cours"] = True
                _METRIQUES["dernier_essai"] = now

                def _init_bg():
                    try:
                        _init_metriques()
                    finally:
                        _METRIQUES["init_en_cours"] = False

                threading.Thread(target=_init_bg, name="otel-init-metriques", daemon=True).start()
            return
        _enregistrer_jauges_vitaux(meter, list(_METRIQUES["dernier"].keys()), sonde=False)
        if _METRIQUES.get("dernier_sonde"):
            _enregistrer_jauges_vitaux(meter, list(_METRIQUES["dernier_sonde"].keys()), sonde=True)
        _demarrer_fil_surfaces()
    except Exception as exc:  # noqa: BLE001 - ne leve jamais, mais la panne se DIT (status_metriques)
        _METRIQUES["panne"] = f"publier_vitaux {type(exc).__name__}: {exc}"


def status_metriques() -> dict:
    ts = _METRIQUES.get("ts") or 0.0
    return {
        "armees": metriques_armees(),
        "actives": _METRIQUES.get("meter") is not None,
        "endpoint": _METRIQUES.get("endpoint"),
        "panne": _METRIQUES.get("panne", ""),
        "panne_surfaces": _METRIQUES.get("panne_surfaces", ""),
        "nb_instruments": len(_METRIQUES.get("instruments") or {}),
        "age_serie_s": round(time.time() - ts, 1) if ts else None,
        "nb_surfaces": len(_METRIQUES.get("surfaces") or {}),
        "surfaces_ms": _METRIQUES.get("surfaces_ms"),
        "fil_vivant": bool(_METRIQUES.get("fil_vivant")),
    }


def status() -> dict:
    return {
        "active": _tracer is not None,
        "disabled_reason": _disabled_reason,
        "endpoint": os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"),
    }
