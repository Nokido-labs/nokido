# -*- coding: utf-8 -*-
"""service_intention.py — Cycle d'intention court pour les services web a la demande (N3).

Reutilise l'homeostasie existante (« intention ou sommeil », 23/11) :
  - `proxy_deno/core/services.toml` : source de verite des services, `essential` et `intention` ;
  - `proxy_deno/core/supervisor_intention.ts` (`DEP_INTENT`, `*.wanted`) : drapeaux externes ;
  - `tools/forge_ensure_service.py` (`SVC_MAP`, `ensure`) & `tools/forge_supervisor_ctl.py`
    (`nokido_ensure_service`, `/supervisor/service/start/`, `/supervisor/sleep/`) : reveil et sommeil ;
  - `app/forge_resource_manager.py` (`services_tenus_par_un_bail`, `get_active_intents`) :
    porteurs externes en cours ;
  - `app/web_hub/launcher.py` (`MODULES`, `start`, `stop`) : modules locaux (ex. `opencode`).

Note : `app/forge_intention_gate.py` porte la derive de scope des appels d'outils MCP
(`check_scope_drift`, `gate_tool_call`), pas les baux de service ; ce module-ci porte le bail
de page web et le raccorde aux effecteurs du superviseur sans toucher a `NokidoGraph` (:7474).
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import socket
import subprocess
import sys
import threading
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("nokido.hub.service_intention")

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TOML = ROOT / "proxy_deno" / "core" / "services.toml"
try:  # 10/12 : cliquet racine des donnees -- donnees via racine_donnees()
    from nokido_agent.app.forge_db_path import racine_donnees as _racine_donnees
except ImportError:
    from app.forge_db_path import racine_donnees as _racine_donnees
DEFAULT_SANDBOX = _racine_donnees() / "sandbox"

DEFAULT_LEASE_TTL_S = 15.0
MIN_LEASE_TTL_S = 1.0
MAX_LEASE_TTL_S = 120.0
_WAKE_COALESCE_S = 8.0
# Delai de grace apres une fermeture ordinaire : un rechargement de page (F5) ne doit pas eteindre le service.
# Passe ce delai sans nouveau bail, `expire_intentions` (balayage app.py::_sweep_expired_intentions, toutes les 2 s) l'endort.
RELEASE_GRACE_S = 45.0
_INTENTION_FLAG_TTL_S = 900.0  # aligne sur proxy_deno/core/supervisor_intention.ts:22

# Interdit strict : NokidoGraph (:7474) est DISABLED par choix owner (services.toml:884-889).
FORBIDDEN_SERVICES: frozenset[str] = frozenset({
    "nokidograph",
    "graph_7474",
    "graph7474",
})

# Services du tronc ou portail jamais endormis par la fermeture d'une page.
_CORE_ESSENTIAL_NAMES: frozenset[str] = frozenset({
    "hub",
    "webhub",
    "nokidomcp",
    "nokidowebhub",
    "nokidodenoproxy",
    "nokidodenowebhub",
    "nokidoollama",
    "nokidonetcfgmcp",
    "nokidonetcfgproxy",
})

# Alignement exact sur proxy_deno/core/supervisor_intention.ts:11-17
_DEP_INTENT_FLAGS: dict[int, str] = {
    8099: "embed.wanted",
    8100: "rerank.wanted",
    8091: "llama.wanted",
    8080: "llama.wanted",
    1234: "lmstudio.wanted",
}

ON_DEMAND_SERVICES: dict[str, dict[str, Any]] = {
    "graph": {
        "slug": "graph",
        "label": "Graph Studio",
        "desc": "Explorateur de graphe de connaissances (NokidoGraphExplorer :7420).",
        "target": "/graph/",
        "port": 7420,
        "health_path": "/",
        "service_name": "NokidoGraphExplorer",
        "ensure_key": "graph",
        "launcher_mod": "graph",
        "proxied": True,
    },
    "tui": {
        "slug": "tui",
        "label": "TUI",
        "desc": "Interface terminal web (NokidoTuiBridge :7440).",
        "target": "/tui/",
        "port": 7440,
        "health_path": "/",
        "service_name": "NokidoTuiBridge",
        "ensure_key": "tui",
        "launcher_mod": "tui_bridge",
        "proxied": True,
    },
    "llamacpp_chat": {
        "slug": "llamacpp_chat",
        "label": "LLM Chat (llama.cpp)",
        "desc": "Interface chat locale Vulkan (NokidoLlamaNative :8091, ≈4,3 Go).",
        "target": "http://127.0.0.1:8091",
        "port": 8091,
        "health_path": "/health",
        "service_name": "NokidoLlamaNative",
        "ensure_key": "llamacpp_chat",
        "launcher_mod": None,
        "proxied": False,
    },
    "llamacpp_api": {
        "slug": "llamacpp_api",
        "label": "LLM API (Swagger)",
        "desc": "API OpenAI-compatible CPU (NokidoLlamaPython :8090, ≈4,3 Go).",
        "target": "http://127.0.0.1:8090/docs",
        "port": 8090,
        "health_path": "/health",
        "service_name": "NokidoLlamaPython",
        "ensure_key": "llamacpp_api",
        "launcher_mod": None,
        "proxied": False,
    },
    "opencode": {
        "slug": "opencode",
        "label": "opencode",
        "desc": "Agent de code web sur :4096 (démarré à la demande).",
        "target": "http://127.0.0.1:4096/",
        "port": 4096,
        "health_path": None,
        "service_name": None,
        "ensure_key": None,
        "launcher_mod": "opencode",
        "proxied": False,
    },
    "recon": {
        "slug": "recon",
        "label": "Recon Silo",
        "desc": "Reconnaissance réseau déportée (NokidoRecon :7410, opt-in).",
        "target": "/recon/",
        "port": 7410,
        "health_path": "/ping",
        "service_name": "NokidoRecon",
        "ensure_key": "NokidoRecon",
        "launcher_mod": None,
        "proxied": True,
        "opt_in": "redteam",
    },
    # CTF (N6, 23/11) : l'entree « CTF » du menu commun pointait /ctf/ -> 404 depuis que
    # app/ctf_web est parti en zone lab (2026-08-22). Le seul service CTF du registre est
    # NokidoCTFBrowserMCP (:8771, MCP headless, services.toml) ; il reste opt-in redteam.
    # Sans laforge-redteam, la page N3 dit « non installe » au lieu d'une 404.
    "ctf": {
        "slug": "ctf",
        "label": "CTF",
        "desc": "Outillage CTF (NokidoCTFBrowserMCP :8771, MCP headless, opt-in laforge-redteam).",
        "target": "/ctf/",
        "port": 8771,
        "health_path": None,
        "service_name": "NokidoCTFBrowserMCP",
        "ensure_key": "NokidoCTFBrowserMCP",
        "launcher_mod": None,
        "proxied": False,
        "opt_in": "redteam",
    },
}


def _redteam_installed() -> bool:
    return (ROOT.parent / "laforge-redteam").is_dir()


def _load_toml_services(toml_path: Path) -> dict[str, dict[str, Any]]:
    try:
        data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        return {
            str(item["name"]): item
            for item in data.get("service", [])
            if isinstance(item, dict) and item.get("name")
        }
    except Exception as exc:  # noqa: BLE001
        log.warning("[service_intention] lecture services.toml impossible (%s)", type(exc).__name__)
        return {}


def _default_probe(slug: str) -> bool:
    spec = ON_DEMAND_SERVICES.get(slug)
    if not spec:
        return False
    port = int(spec["port"])
    health_path = spec.get("health_path")
    if health_path:
        url = f"http://127.0.0.1:{port}{health_path}"
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=0.25) as resp:
                return int(getattr(resp, "status", 200)) < 500
        except urllib.error.HTTPError as he:
            return he.code < 500
        except Exception:  # noqa: BLE001
            return False
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.15):
            return True
    except OSError:
        return False


def _ensure_sys_paths() -> None:
    for p in (str(ROOT), str(ROOT / "tools")):
        if p not in sys.path:
            sys.path.insert(0, p)


def _default_wake(slug: str) -> dict[str, Any]:
    spec = ON_DEMAND_SERVICES.get(slug)
    if not spec:
        return {"ok": False, "error": "service_inconnu"}
    service_name = spec.get("service_name")
    if service_name and service_name.lower() in FORBIDDEN_SERVICES:
        return {"ok": False, "error": "disabled_by_owner"}
    ensure_key = spec.get("ensure_key")
    launcher_mod = spec.get("launcher_mod")
    if ensure_key:
        _ensure_sys_paths()
        from tools.forge_ensure_service import ensure

        return ensure(ensure_key, "running")
    if launcher_mod:
        from app.web_hub import launcher

        return asyncio.run(launcher.start(launcher_mod, subject="intention_page"))
    return {"ok": False, "error": "aucun_effecteur"}


def _default_sleep(slug: str) -> dict[str, Any]:
    spec = ON_DEMAND_SERVICES.get(slug)
    if not spec:
        return {"ok": False, "error": "service_inconnu"}
    service_name = spec.get("service_name")
    ensure_key = spec.get("ensure_key")
    launcher_mod = spec.get("launcher_mod")
    if service_name:
        _ensure_sys_paths()
        try:
            from nokido_agent.app.forge_python_bin import LAFORGE_PYTHON
        except Exception:  # noqa: BLE001
            LAFORGE_PYTHON = sys.executable
        try:
            proc = subprocess.run(
                [LAFORGE_PYTHON, str(ROOT / "tools" / "forge_supervisor_ctl.py"), "sleep", service_name],
                capture_output=True,
                text=True,
                errors="replace",
                timeout=30,
            )
            if proc.returncode == 0:
                if ensure_key:
                    from tools.forge_ensure_service import clore_reveil

                    clore_reveil(ensure_key)
                return {"ok": True, "action": "sleep", "service": service_name}
        except Exception as exc:  # noqa: BLE001
            log.warning("[service_intention] ctl sleep %s echoue (%s)", service_name, type(exc).__name__)
        if ensure_key:
            from tools.forge_ensure_service import ensure

            return ensure(ensure_key, "stopped")
        return {"ok": False, "action": "sleep", "service": service_name}
    if launcher_mod:
        from app.web_hub import launcher

        return asyncio.run(launcher.stop(launcher_mod, subject="intention_expired"))
    return {"ok": False, "error": "aucun_effecteur"}


def _default_external_holders(slug: str, sandbox_dir: Path) -> list[str]:
    spec = ON_DEMAND_SERVICES.get(slug)
    if not spec:
        return []
    holders: list[str] = []
    port = spec.get("port")
    flag = _DEP_INTENT_FLAGS.get(int(port)) if port is not None else None
    if flag:
        fpath = sandbox_dir / flag
        try:
            if fpath.exists() and (time.time() - fpath.stat().st_mtime) < _INTENTION_FLAG_TTL_S:
                holders.append(f"wanted:{flag}")
        except OSError:
            pass
    service_name = spec.get("service_name")
    if service_name:
        try:
            from nokido_agent.app import forge_resource_manager as rm

            if hasattr(rm, "services_tenus_par_un_bail"):
                # Un bail prioritaire actif sur une capacite partagee protege aussi contre un arret intempestif
                if service_name in (rm.services_tenus_par_un_bail() or set()):
                    holders.append("resource_lease")
        except Exception:  # noqa: BLE001
            pass
    return holders


class ServiceIntentionManager:
    """Gere les intentions a bail court des pages web vers les services a la demande."""

    def __init__(
        self,
        *,
        services_toml_path: Path | None = None,
        sandbox_dir: Path | None = None,
        now_fn: Callable[[], float] | None = None,
        probe_fn: Callable[[str], bool] | None = None,
        wake_fn: Callable[[str], dict[str, Any]] | None = None,
        sleep_fn: Callable[[str], dict[str, Any]] | None = None,
        external_holders_fn: Callable[[str], list[str]] | None = None,
        redteam_installed_fn: Callable[[], bool] | None = None,
        default_ttl_s: float = DEFAULT_LEASE_TTL_S,
        async_wake: bool = True,
    ) -> None:
        self._toml_path = services_toml_path or DEFAULT_TOML
        self._sandbox_dir = sandbox_dir or DEFAULT_SANDBOX
        self._now = now_fn or time.monotonic
        self._probe = probe_fn or _default_probe
        self._wake = wake_fn or _default_wake
        self._sleep = sleep_fn or _default_sleep
        self._ext_holders = external_holders_fn or (
            lambda s: _default_external_holders(s, self._sandbox_dir)
        )
        self._redteam_ok = redteam_installed_fn or _redteam_installed
        self.default_ttl_s = float(default_ttl_s)
        self._async_wake = bool(async_wake)
        self._lock = threading.RLock()
        self._leases: dict[tuple[str, str], dict[str, Any]] = {}
        self._last_wake_ts: dict[str, float] = {}
        self._last_wake_error: dict[str, str] = {}  # service -> motif du dernier refus de reveil
        self._grace: dict[str, float] = {}  # service -> fin du delai de grace apres fermeture
        self._derniere_fermeture: dict[str, float] = {}  # service -> derniere page fermee proprement

    def _service_available(self, slug: str) -> bool:
        spec = ON_DEMAND_SERVICES.get(slug)
        if not spec:
            return False
        if spec.get("opt_in") == "redteam":
            return bool(self._redteam_ok())
        return True

    def is_essential(self, service_id: str) -> bool:
        """True si le service est essentiel ou porte une intention permanente au TOML."""
        raw = str(service_id or "").strip()
        if not raw:
            return False
        low = raw.lower()
        if low in _CORE_ESSENTIAL_NAMES:
            return True
        spec = ON_DEMAND_SERVICES.get(raw)
        toml_name = spec.get("service_name") if spec else raw
        if toml_name and toml_name.lower() in _CORE_ESSENTIAL_NAMES:
            return True
        if not toml_name:
            return False
        svcs = _load_toml_services(self._toml_path)
        entry = svcs.get(toml_name)
        if not entry:
            return False
        return bool(entry.get("essential")) or bool(entry.get("intention"))

    def active_holders_for(self, service_id: str, now: float | None = None) -> list[str]:
        t = self._now() if now is None else float(now)
        with self._lock:
            return sorted(
                lease["porteur"]
                for (svc, _), lease in self._leases.items()
                if svc == service_id and lease["expires_at"] > t
            )

    def _clamp_ttl(self, ttl_s: float | None) -> float:
        val = self.default_ttl_s if ttl_s is None else float(ttl_s)
        return max(MIN_LEASE_TTL_S, min(MAX_LEASE_TTL_S, val))

    def _trigger_wake(self, slug: str, now: float) -> bool:
        last = self._last_wake_ts.get(slug)
        if last is not None and (now - last) < _WAKE_COALESCE_S:
            return False
        self._last_wake_ts[slug] = now
        if self._async_wake:
            threading.Thread(
                target=self._run_wake_safe,
                args=(slug,),
                name=f"wake-{slug}",
                daemon=True,
            ).start()
            return True
        self._run_wake_safe(slug)
        return True

    def _run_wake_safe(self, slug: str) -> None:
        """Lance le reveil et JOURNALISE son issue (ok ou refus + motif + duree).

        Un refus (valeur non ok ou exception) efface `_last_wake_ts` : le prochain
        battement retente sans attendre la fenetre de coalescence, et le motif est
        garde pour l'etat rendu a la page (`last_wake_error`).
        """
        t0 = time.monotonic()
        motif = ""
        try:
            res = self._wake(slug)
            if isinstance(res, dict):
                ok = bool(res.get("ok", res.get("success")))  # `ensure` rend `success`, le lanceur `ok`
                if not ok:
                    motif = " : ".join(str(v) for v in (res.get("refus"), res.get("error") or res.get("detail")
                                                        or res.get("reason")) if v) or "refus_sans_motif"
            else:
                ok = bool(res)
                if not ok:
                    motif = "refus_sans_motif"
        except Exception as exc:  # noqa: BLE001
            ok = False
            motif = f"exception:{type(exc).__name__}"
        duree = time.monotonic() - t0
        if ok:
            self._last_wake_error.pop(slug, None)
            log.info("[service_intention] reveil %s ok (%.1f s)", slug, duree)
            return
        self._last_wake_error[slug] = motif[:200]
        with self._lock:
            self._last_wake_ts.pop(slug, None)
        log.warning("[service_intention] reveil %s REFUSE (%s) en %.1f s", slug, motif[:200], duree)

    def _purge_expired_for_locked(self, service_id: str, now: float) -> list[dict[str, Any]]:
        expired = [
            key
            for key, lease in self._leases.items()
            if key[0] == service_id and lease["expires_at"] <= now
        ]
        removed = []
        for key in expired:
            removed.append(self._leases.pop(key))
        return removed

    def sleep_if_unused(self, service_id: str, now: float | None = None) -> dict[str, Any]:
        """Endort `service_id` uniquement s'il n'est ni essentiel ni tenu par un porteur."""
        if self.is_essential(service_id):
            return {"slept": False, "reason": "essential", "service_id": service_id}
        t = self._now() if now is None else float(now)
        with self._lock:
            self._purge_expired_for_locked(service_id, t)
            holders = self.active_holders_for(service_id, now=t)
            if holders:
                return {
                    "slept": False,
                    "reason": f"other_holder_active:{','.join(holders)}",
                    "service_id": service_id,
                    "active_holders": holders,
                }
        ext = self._ext_holders(service_id)
        if ext:
            return {
                "slept": False,
                "reason": f"external_holder_active:{','.join(ext)}",
                "service_id": service_id,
                "external_holders": ext,
            }
        if service_id not in ON_DEMAND_SERVICES:
            return {"slept": False, "reason": "not_on_demand", "service_id": service_id}
        res = self._sleep(service_id)
        with self._lock:
            self._last_wake_ts.pop(service_id, None)
        return {
            "slept": bool(res.get("ok", True)),
            "reason": "no_active_intention",
            "service_id": service_id,
            "detail": res,
        }

    def declare_intention(
        self,
        service_id: str,
        porteur: str,
        ttl_s: float | None = None,
    ) -> dict[str, Any]:
        """Declare une intention (bail court) pour `service_id` au nom de `porteur`."""
        sid = str(service_id or "").strip()
        if sid.lower() in FORBIDDEN_SERVICES:
            return {
                "ok": False,
                "error": "disabled_by_owner",
                "detail": "NokidoGraph :7474 est desactive par choix owner (jamais reveille).",
            }
        if sid not in ON_DEMAND_SERVICES:
            return {"ok": False, "error": "unknown_service", "detail": f"service inconnu: {sid}"}
        if not self._service_available(sid):
            return {"ok": False, "error": "opt_in_required", "detail": f"{sid} non installe"}
        holder = str(porteur or "").strip()
        if not holder:
            return {"ok": False, "error": "invalid_porteur", "detail": "porteur requis"}

        ttl = self._clamp_ttl(ttl_s)
        now = float(self._now())
        with self._lock:
            self._purge_expired_for_locked(sid, now)
            self._grace.pop(sid, None)  # nouveau bail : l'extinction differee est annulee
            existing = self._leases.get((sid, holder))
            created_at = existing["created_at"] if existing else now
            self._leases[(sid, holder)] = {
                "service_id": sid,
                "porteur": holder,
                "ttl_s": ttl,
                "created_at": created_at,
                "renewed_at": now,
                "expires_at": now + ttl,
            }
            holders = self.active_holders_for(sid, now=now)

        ready = bool(self._probe(sid))
        wake_triggered = False
        if not ready:
            with self._lock:
                wake_triggered = self._trigger_wake(sid, now)
            # Re-sonde rapide en mode synchrone si le wake a rendu le service pret immediatement
            if not self._async_wake and wake_triggered:
                ready = bool(self._probe(sid))
        return {
            "ok": True,
            "service_id": sid,
            "porteur": holder,
            "state": "prêt" if ready else "démarrage…",
            "ready": ready,
            "wake_triggered": wake_triggered,
            "ttl_s": ttl,
            "expires_at": now + ttl,
            "active_holders": len(holders),
        }

    def heartbeat_intention(
        self,
        service_id: str,
        porteur: str,
        ttl_s: float | None = None,
    ) -> dict[str, Any]:
        """Renouvelle le bail court tant que la page porteur est visible."""
        return self.declare_intention(service_id, porteur, ttl_s=ttl_s)

    def _grace_ou_sommeil(self, sid: str, now: float) -> dict[str, Any]:
        """Dernier porteur parti : delai de grace si le service serait endormi, sinon decision habituelle."""
        if (
            sid in ON_DEMAND_SERVICES
            and not self.is_essential(sid)
            and not self.active_holders_for(sid, now=now)
            and not self._ext_holders(sid)
        ):
            with self._lock:
                self._grace[sid] = now + RELEASE_GRACE_S
            return {"slept": False, "reason": "grace", "service_id": sid}
        return self.sleep_if_unused(sid, now=now)

    def release_intention(
        self,
        service_id: str,
        porteur: str,
        *,
        reason: str = "closed",
    ) -> dict[str, Any]:
        """Relache l'intention d'un porteur ; endort le service s'il n'en reste plus."""
        sid = str(service_id or "").strip()
        holder = str(porteur or "").strip()
        if sid.lower() in FORBIDDEN_SERVICES:
            return {"ok": False, "error": "disabled_by_owner"}
        now = float(self._now())
        with self._lock:
            removed = self._leases.pop((sid, holder), None) is not None
            if removed:
                self._derniere_fermeture[sid] = now
        sleep_res = self._grace_ou_sommeil(sid, now)
        return {
            "ok": True,
            "service_id": sid,
            "porteur": holder,
            "released": removed,
            "release_reason": reason,
            "slept": bool(sleep_res.get("slept")),
            "reason": sleep_res.get("reason", ""),
        }

    def expire_intentions(self, now: float | None = None) -> list[dict[str, Any]]:
        """Purge les baux expires et endort tout service desormais sans intention."""
        t = self._now() if now is None else float(now)
        expired_items: list[dict[str, Any]] = []
        affected_services: list[str] = []
        grace_items: list[str] = []
        with self._lock:
            keys = [k for k, lease in self._leases.items() if lease["expires_at"] <= t]
            for k in keys:
                lease = self._leases.pop(k)
                expired_items.append(lease)
                # Bail d'une page morte : il ne raccourcit pas la grace due a une page fermee entre-temps.
                fin = self._derniere_fermeture.get(k[0], float("-inf")) + RELEASE_GRACE_S
                if fin > t:
                    self._grace[k[0]] = max(fin, self._grace.get(k[0], fin))
                elif k[0] not in affected_services:
                    affected_services.append(k[0])
            for sid in [s for s, fin in self._grace.items() if fin <= t]:
                self._grace.pop(sid, None)
                if sid not in affected_services:
                    affected_services.append(sid)
                    grace_items.append(sid)
        sleep_by_svc: dict[str, dict[str, Any]] = {}
        for sid in affected_services:
            sleep_by_svc[sid] = self.sleep_if_unused(sid, now=t)
        for sid in grace_items:
            expired_items.append({"service_id": sid, "porteur": ""})
        return [
            {
                "service_id": item["service_id"],
                "porteur": item["porteur"],
                "expired": True,
                "slept": bool(sleep_by_svc.get(item["service_id"], {}).get("slept")),
                "reason": sleep_by_svc.get(item["service_id"], {"reason": "grace"}).get("reason", ""),
            }
            for item in expired_items
        ]

    def get_service_state(self, service_id: str) -> dict[str, Any]:
        """Etat en direct (`éteint` | `démarrage…` | `prêt`), SANS jamais demarrer."""
        sid = str(service_id or "").strip()
        spec = ON_DEMAND_SERVICES.get(sid)
        if not spec:
            return {"slug": sid, "state": "éteint", "ready": False, "available": False}
        now = float(self._now())
        self.expire_intentions(now=now)
        available = self._service_available(sid)
        ready = bool(self._probe(sid)) if available else False
        holders = self.active_holders_for(sid, now=now)
        if ready:
            state = "prêt"
        elif holders:
            state = "démarrage…"
        else:
            state = "éteint"
        return {
            "slug": sid,
            "label": spec["label"],
            "desc": spec["desc"],
            "target": spec["target"],
            "port": spec["port"],
            "service_name": spec.get("service_name"),
            "proxied": bool(spec.get("proxied")),
            "available": available,
            "state": state,
            "ready": ready,
            "active_holders": len(holders),
            "last_wake_error": self._last_wake_error.get(sid),
        }

    def list_services_status(self) -> list[dict[str, Any]]:
        """Etat en direct de tous les services a la demande (sondes paralleles)."""
        now = float(self._now())
        self.expire_intentions(now=now)
        slugs = [s for s in ON_DEMAND_SERVICES if self._service_available(s)]
        if not slugs:
            return []
        ready_map: dict[str, bool] = {}
        if len(slugs) > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(slugs))) as pool:
                futs = {pool.submit(self._probe, s): s for s in slugs}
                for fut, s in futs.items():
                    try:
                        ready_map[s] = bool(fut.result(timeout=1.0))
                    except Exception:  # noqa: BLE001
                        ready_map[s] = False
        else:
            ready_map[slugs[0]] = bool(self._probe(slugs[0]))

        out: list[dict[str, Any]] = []
        for sid in slugs:
            spec = ON_DEMAND_SERVICES[sid]
            ready = ready_map.get(sid, False)
            holders = self.active_holders_for(sid, now=now)
            state = "prêt" if ready else ("démarrage…" if holders else "éteint")
            out.append({
                "slug": sid,
                "label": spec["label"],
                "desc": spec["desc"],
                "target": spec["target"],
                "port": spec["port"],
                "service_name": spec.get("service_name"),
                "proxied": bool(spec.get("proxied")),
                "available": True,
                "state": state,
                "ready": ready,
                "active_holders": len(holders),
            })
        return out


_MANAGER: ServiceIntentionManager | None = None
_MANAGER_LOCK = threading.Lock()


def get_manager() -> ServiceIntentionManager:
    global _MANAGER
    with _MANAGER_LOCK:
        if _MANAGER is None:
            _MANAGER = ServiceIntentionManager(async_wake=True)
        return _MANAGER


def declare_intention(service_id: str, porteur: str, ttl_s: float | None = None) -> dict[str, Any]:
    return get_manager().declare_intention(service_id, porteur, ttl_s=ttl_s)


def heartbeat_intention(service_id: str, porteur: str, ttl_s: float | None = None) -> dict[str, Any]:
    return get_manager().heartbeat_intention(service_id, porteur, ttl_s=ttl_s)


def release_intention(service_id: str, porteur: str, *, reason: str = "closed") -> dict[str, Any]:
    return get_manager().release_intention(service_id, porteur, reason=reason)


def expire_intentions(now: float | None = None) -> list[dict[str, Any]]:
    return get_manager().expire_intentions(now=now)


def get_service_state(service_id: str) -> dict[str, Any]:
    return get_manager().get_service_state(service_id)


def list_services_status() -> list[dict[str, Any]]:
    return get_manager().list_services_status()


def is_service_ready(service_id: str) -> bool:
    return bool(get_manager().get_service_state(service_id).get("ready"))


def is_essential_service(service_id: str) -> bool:
    return get_manager().is_essential(service_id)


def active_holders_for(service_id: str) -> list[str]:
    return get_manager().active_holders_for(service_id)
