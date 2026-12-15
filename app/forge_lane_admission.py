#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""forge_lane_admission.py — Admission control souverain avec prévention d'embolie.

Évolution v2 : Conscience Biométrique.
Ce module régule l'accès aux ressources LOURDES (GPU, CPU, RAM).
Avant d'admettre un job, il vérifie les 'signes vitaux' du système via forge_inspector.
Si le système est en pré-embolie (RAM > 85%, CPU saturé), il refuse l'admission locale
et force un repli vers le Cloud pour protéger l'intégrité du Hub.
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

__FORGE_COLOR__ = "vegetatif/resource : admission control souverain, prevention d'embolie (lanes)"  # organe declare le 2026-09-06 (audit de raccordement)

# Homologue biologique (owner 3/11, debat 1 tour 2, proposition Q3).
__FORGE_HOMOLOGUE__ = {
    "mecanisme": "autoregulation renale (tubuloglomerular feedback)",
    "nature": "controle",
    "termes": "renal autoregulation tubuloglomerular feedback myogenic mechanism",
    "sources": ["openstax:m46597"],
    "invariant": "l'admission exclusive refuse une allocation concurrente et protege les ressources",
    "nr": "tests/nr/test_lane_admission_ip007_nr.py",
}

import sqlite3
import os
import re
import time
import logging
from pathlib import Path

log = logging.getLogger(__name__)

# Configuration des chemins
def _envf(key: str, default: str) -> float:
    """Parse défensif d'un float d'env (audit 2026-06-15 : env malformé -> ValueError
    à l'import = module inimportable)."""
    try:
        return float(os.environ.get(key, default))
    except (TypeError, ValueError):
        return float(default)


_DB_PATH = Path(os.environ.get("LAFORGE_LANES_DB", "C:/tmp/laforge_lanes.db"))
DEFAULT_TTL = _envf("LAFORGE_LANE_TTL", "7200")
ALT_LOCAL = os.environ.get("LAFORGE_LANE_ALT_LOCAL", "ollama:qwen2.5-coder:1.5b")
ALT_CLOUD = os.environ.get("LAFORGE_LANE_ALT_CLOUD", "openrouter:free")

# Seuils de sécurité pour éviter l'embolie
MAX_RAM_PCT = 85.0
MAX_CPU_PCT = 90.0
# GB de RAM libre vises quand l'admission tente de faire de la place avant de
# refuser un job lourd (meme cible que l'auto-eviction du sampler).
RESERVE_GB = _envf("LAFORGE_LANE_RESERVE_GB", "4")

# Duree de mesure du CPU. Constante NOMMEE, et >= 0.5 s : un echantillon de
# 100 ms est domine par le bruit d'ordonnancement, or c'est sur lui qu'on refuse
# une admission. Mesure du 2026-09-08 : un refus « CPU 100 % » est tombe pile au
# demarrage d'une CI collectant 8815 tests, pendant que la machine tenait 21-26 %
# avec UN SEUL coeur sur 16 charge. L'owner l'a vue a 13 %. Les deux etaient
# vraies : l'une est un pic, l'autre le regime. On decide sur le regime.
FENETRE_CPU_S = float(_envf("LAFORGE_LANE_FENETRE_CPU_S", "0.6"))
# Age MAXIMAL du CPU lu dans l'instantane du sampler de forge_resource_manager (tick
# ~3 s). Au-dela, le sampler est fige ou absent : retour a la mesure directe.
CPU_SAMPLER_MAX_AGE_S = float(_envf("LAFORGE_LANE_CPU_SAMPLER_MAX_AGE_S", "10"))


_MARQUES_CI = ("ci_local.py", "forge_ci_reference.py")


def ci_en_cours(exclure_ancetres: bool = True):
    """Une CI tourne-t-elle sur CE poste ? Rend sa description (« pid N <marque> »), ou None.

    Le runner GitHub est AUTO-HEBERGE sur le poste de l'owner : toute charge ajoutee pendant une CI la
    ralentit, et pytest-timeout (methode thread sous Windows) TUE alors la suite entiere. Paye 5 fois
    (29/09 x2, 02/10, 14/10, 08/12 : run 48102930618, pytest-pur fige 44 min a 99 % puis annule au
    plafond, pendant que 12 run_job et 4 campagnes Playwright tournaient). La regle vivait en memoire
    de l'agent (feedback_aucune_charge_pendant_une_ci) : elle vit desormais dans l'organe d'admission.

    Marques : `Runner.Worker` (job du runner GitHub en cours), `ci_local.py`, `forge_ci_reference.py`.
    `exclure_ancetres` : un processus lance PAR la CI (la suite pure elle-meme) n'est pas « une autre
    charge » -- sans cette exclusion, la CI se refuserait ses propres jobs. psutil absent = None, dit.
    """
    try:
        import psutil
    except ImportError:
        log.warning("[admission] psutil absent : presence d'une CI NON MESUREE")
        return None
    ancetres = set()
    if exclure_ancetres:
        try:
            ancetres = {p.pid for p in psutil.Process().parents()}
        except Exception as e:  # noqa: BLE001 -- ascendance illisible : on ne s'exclut de rien, c'est dit
            log.debug("[admission] ascendance illisible (%s)", type(e).__name__)
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if p.info["pid"] in ancetres:
                continue
            nom = str(p.info.get("name") or "")
            if nom.lower().startswith("runner.worker"):
                return "pid %s Runner.Worker (job CI GitHub)" % p.info["pid"]
            argv = [str(a) for a in (p.info.get("cmdline") or [])]
        except Exception:  # noqa: BLE001  # muet-ok : processus disparu ou d'un autre compte pendant l'iteration
            continue
        # 13/12 (owner « trouve qui a lance la CI pid 21660 ») : la marque etait cherchee en SOUS-CHAINE de toute
        # ligne de commande ; agy.exe, dont la consigne citait tools/ci_local.py, bloquait tous les jobs de test
        # comme « CI en cours ». N'est une CI qu'un interpreteur Python dont un ARGUMENT est le script lui-meme.
        if not nom.lower().startswith(("python", "py.exe", "pythonw")):
            continue
        noms_args = {a.strip("\"'").replace("\\", "/").rsplit("/", 1)[-1] for a in argv[1:]}
        for marque in _MARQUES_CI:
            if marque in noms_args:
                return "pid %s %s%s" % (p.info["pid"], marque, _filiation_ci(p))
    return None


_NOMS_LANCEURS = ("runner.worker", "runner.listener", "pwsh", "powershell", "cmd.exe", "windowsterminal",
                  "explorer", "services.exe", "svchost", "nssm", "claude", "code.exe", "bash", "conhost")


_CHARGE_CI_RE = re.compile(r"\bpytest\b|ci_local\.py|forge_ci_reference|forge_mutation", re.IGNORECASE)


def code_charge_ci(code: str) -> bool:
    """13/12 (owner « la CI doit vivre de son cote ») : un code Python est une CHARGE DE CI s'il EXECUTE pytest,
    ci_local ou forge_ci_reference (import de pytest, appel dont le texte les nomme), pas s'il les CITE dans une
    chaine. SOURCE UNIQUE : l'admission des jobs (forge_job_runner) et le hook de l'agent (hook_capability_gate)
    l'appellent. Code illisible -> recherche sur tout le texte (fermee par defaut)."""
    import ast
    try:
        arbre = ast.parse(code or "")
    except (SyntaxError, ValueError):
        return bool(_CHARGE_CI_RE.search(code or ""))
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import) and any(a.name.split(".")[0] == "pytest" for a in n.names):
            return True
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "pytest":
            return True
        if isinstance(n, ast.Call):
            try:
                if _CHARGE_CI_RE.search(ast.unparse(n)):
                    return True
            except Exception:  # noqa: BLE001
                return True
    return False


def script_charge_ci(chemin: str, args: str = "") -> bool:
    """Un job est une charge de CI si son NOM, ses ARGUMENTS ou son CODE en lancent une. Script absent,
    illisible ou non Python -> charge (fermee par defaut : on ne sait pas ce qu'il lance)."""
    chemin = str(chemin or "")
    # Le NOM du script, pas tout le chemin : le dossier temporaire de pytest (« pytest-of-<compte> ») faisait de
    # TOUT script qui y vit une charge de CI (mesure : NR job_90ed76e2aaaf).
    nom = chemin.replace("\\", "/").rsplit("/", 1)[-1]
    if not chemin or _CHARGE_CI_RE.search(nom) or _CHARGE_CI_RE.search(str(args or "")):
        return True
    p = Path(chemin)
    if not p.is_absolute():
        p = Path(__file__).resolve().parent.parent / chemin
    if p.suffix.lower() != ".py":
        return True
    try:
        source = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return True
    return code_charge_ci(source)


def _filiation_ci(p) -> str:
    """Suffixe lisible : age, et ORPHELIN probable quand la lignee remonte a un parent MORT sans lanceur vivant.

    08/12 (verrou d'admission, 1er refus reel) : `ci_local.py` pid 21056 + node + chrome Playwright vivaient sans
    Runner.Worker ni CI GitHub en cours -- reste du job ui-acceptance annule, charge pendant pytest-pur. Le refus
    restait juste (la charge est reelle), mais « CI en cours » envoyait attendre un verdict qui ne viendrait jamais.
    INCERTAIN n'est pas NON : ascendance illisible = rien d'affirme, seulement l'age s'il se lit."""
    import time as _t

    morceaux = []
    try:
        morceaux.append("age %d min" % ((_t.time() - p.create_time()) / 60))
    except Exception as e:  # noqa: BLE001 -- age illisible : on ne l'invente pas
        log.debug("[admission] age CI illisible (%s)", type(e).__name__)
    try:
        lignee = p.parents()
        noms = [str(q.name() or "").lower() for q in lignee]
        haut = lignee[-1] if lignee else p
        if not any(n.startswith(_NOMS_LANCEURS) for n in noms):
            ppid = haut.ppid()
            import psutil as _ps

            if ppid and not _ps.pid_exists(ppid):
                morceaux.append("ORPHELIN probable : lignee sans lanceur, parent %s mort -- a arreter (owner)" % ppid)
    except Exception as e:  # noqa: BLE001 -- ascendance illisible : INCERTAIN, rien d'affirme
        log.debug("[admission] filiation CI illisible (%s)", type(e).__name__)
    return (" (" + " ; ".join(morceaux) + ")") if morceaux else ""


def _journaliser_refus(motif: str, sante: dict, lane: str = "") -> None:
    """Trace d'un refus d'admission — un garde sans trace n'est pas auditable.

    Mesure du 2026-09-08 : ZERO occurrence de « EMBOLIE CPU » dans 8736 journaux
    alors qu'un refus venait d'etre emis. L'incident a donc ete IRRECUPERABLE :
    impossible de dire apres coup si la mesure etait vraie, degradee ou sentinelle.

    Ce journal NE LEVE JAMAIS. Un garde agit d'abord et journalise ensuite ; le
    2026-09-08 un autre garde est mort sur l'ouverture de son propre journal,
    laissant un job « running » a vie.
    """
    try:
        import datetime as _dt

        ligne = "%s\tREFUS\tlane=%s\tsource=%s\tcpu=%s\tram=%s\tdegraded=%s\t%s\n" % (
            _dt.datetime.now().isoformat(timespec="seconds"),
            lane or "-",
            sante.get("source", "?"),
            sante.get("cpu_pct"),
            sante.get("ram_pct"),
            bool(sante.get("degraded")),
            motif,
        )
        # `ROOT` n'existe pas ici : la racine est `_RACINE_AMORCE` (L18), une CHAINE.
        # Mesure 2026-09-19 : ce `NameError` etait avale par le `except` muet-ok
        # juste en dessous -- donc `lane_admission.log` n'a JAMAIS ete ecrit, en
        # silence. Un journal qui ne s'ecrit pas ne se distingue pas d'un organe
        # qui n'a rien a dire.
        journal = _Path_amorce(_RACINE_AMORCE) / "logs" / "lane_admission.log"
        journal.parent.mkdir(parents=True, exist_ok=True)
        with open(journal, "a", encoding="utf-8", errors="replace") as fh:
            fh.write(ligne)
    except Exception:  # muet-ok : journaliser ne doit jamais casser une decision
        pass


def _get_system_health() -> dict:
    """Signes vitaux via forge_inspector ou psutil. FAIL-CLOSED (audit 2026-06-15) :
    si la mesure échoue, on retourne des sentinelles saturées (degraded) -> l'admission
    lourde se replie sur le cloud au lieu d'ouvrir grand. Normalise aussi les clés
    (l'inspecteur peut exposer cpu/cpu_percent/ram_percent...)."""
    # LE SAMPLER D'ABORD (2026-10-01). Journal de forge_loop_sentinel sur 7 jours : 292 gels,
    # 567 s de boucle du hub figee -- 77 % du total -- venaient d'ICI, via handle_run :
    # `_sys_metrics` dort 1 s dans `cpu_percent(interval=1)` puis enumere les sockets, et
    # jusqu'a 5,5 s quand `_try_reserve` re-mesure. Le sampler de forge_resource_manager
    # mesure DEJA le CPU sur la fenetre de son tick, hors de toute boucle, et le publie : on
    # le LIT. Seulement s'il est FRAIS et PORTE un CPU (l'amorce a froid l'exclut expres :
    # 0.0 au premier appel serait un mensonge). La RAM est lue EN DIRECT (microsecondes,
    # exacte a l'instant) : la reserve absolue en Go garde sa precision. Sinon : chemin
    # historique ci-dessous, inchange.
    try:
        from nokido_agent.app.forge_resource_manager import get_snapshot as _snap
        import psutil as _ps

        _s = _snap() or {}
        _age = time.time() - float(_s.get("ts") or 0.0)
        if _s.get("cpu_pct") is not None and 0.0 <= _age <= CPU_SAMPLER_MAX_AGE_S:
            _vm = _ps.virtual_memory()
            _h = {"cpu_pct": float(_s["cpu_pct"]), "ram_pct": _vm.percent,
                  "ram_dispo_gb": _vm.available / 1e9, "source": "sampler",
                  "fenetre_s": "tick du sampler", "cpu_age_s": round(_age, 1)}
            # 25/11 (owner « CPU a 93 % = pas du tout ! », NR test_admission_cpu_contre_mesure_nr) : un tick HAUT ne
            # decide plus seul -- refus a 93 % alors que psutil mesurait 15-24 %. Contre-mesure directe (0,5 s, payee
            # seulement au-dessus du seuil) ; le MINIMUM des deux observateurs fait foi : la saturation doit etre vue
            # par les deux (RULES_SONDE_UNIQUE). Contre-mesure illisible : le tick reste, comme avant.
            if _h["cpu_pct"] >= 85.0:
                try:
                    _direct = float(_ps.cpu_percent(interval=0.5))
                    _h.update(cpu_sampler_pct=_h["cpu_pct"], cpu_direct_pct=_direct,
                              cpu_pct=min(_h["cpu_pct"], _direct), source="sampler+contre_mesure")
                except Exception:  # noqa: BLE001 - muet-ok : sans 2e observateur, le tick du sampler reste la mesure
                    pass
                # 02/12 (NR test_admission_cpu_fenetre_nr) : tick et contre-mesure de 0,5 s lisaient le MEME pic de
                # lancement (97,6 % ; owner : 20 %). Le plancher de la fenetre du sampler (15 s) entre dans le minimum :
                # la saturation doit avoir TENU la fenetre. Couverture trop courte : la fenetre ne decide pas.
                _pl, _cv = _s.get("cpu_pct_plancher_fenetre"), _s.get("cpu_fenetre_couverture_s")
                if _pl is not None and _cv is not None and float(_cv) >= 8.0:
                    _h.update(cpu_plancher_fenetre_pct=float(_pl), cpu_pct=min(_h["cpu_pct"], float(_pl)),
                              source=_h["source"] + "+fenetre", fenetre_s="fenetre 15 s (couverture %.0f s)" % float(_cv))
            # 3/11 : debit disque (ior + iow, Mo/s). Le snapshot NE le porte PAS (preuve 22:47, io_mo_s null) :
            # emetteur reel = dernier_debit_disque, publie a l'ecriture de l'historique des vitaux. Perime : cle absente.
            try:
                from nokido_agent.app.forge_resource_manager import dernier_debit_disque as _debit
                _io = _debit(90.0)
                if _io is not None:
                    _h["io_mo_s"] = float(_io)
            except Exception:  # noqa: BLE001 - muet-ok : debit illisible -> decision_disque le dit ILLISIBLE
                pass
            # 24/11 : pagination et latence disque du meme emetteur, pour le diagnostic. Le
            # VERDICT se prend sur la fenetre soutenue (decision_pagination_latence), pas ici.
            try:
                from nokido_agent.app.forge_resource_manager import (
                    dernier_pagination_disque as _pag, derniere_latence_disque as _lat)
                _p = _pag(90.0)
                if _p is not None:
                    _h["pages_disque_s"] = float(_p)
                _l = _lat(90.0)
                if _l is not None:
                    _h["latence_disque_ms"] = float(_l)
            except Exception:  # noqa: BLE001 - muet-ok : canaux illisibles -> la fenetre le dira
                pass
            return _h
    except Exception:  # noqa: BLE001  # muet-ok : repli sur la mesure directe juste dessous
        pass
    # forge_inspector : except LARGE (pas seulement ImportError) — une erreur runtime
    # de l'inspecteur ne doit pas faire crasher acquire/admit, ni passer en silence.
    try:
        from app.forge_inspector import _sys_metrics
        m = _sys_metrics() or {}
        cpu = m.get("cpu_pct", m.get("cpu", m.get("cpu_percent")))
        ram = m.get("ram_pct", m.get("ram", m.get("ram_percent", m.get("mem_pct"))))
        if cpu is not None and ram is not None:
            try:
                import psutil as _ps
                _dispo = _ps.virtual_memory().available / 1e9
            except Exception:  # noqa: BLE001
                _dispo = None
            return {"cpu_pct": float(cpu), "ram_pct": float(ram),
                    "ram_dispo_gb": _dispo, "source": "inspecteur"}
    except Exception:  # noqa: BLE001 - inspecteur indispo/clé absente -> psutil direct
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_lane_admission.py', 142, exc_info=True)
    try:
        import psutil
        # interval=0.1 : sans intervalle, le 1er cpu_percent d'un process retourne
        # TOUJOURS 0.0 -> le check d'embolie CPU ne se déclenchait jamais.
        _vm = psutil.virtual_memory()
        return {"cpu_pct": psutil.cpu_percent(interval=FENETRE_CPU_S),
                "ram_pct": _vm.percent, "ram_dispo_gb": _vm.available / 1e9,
                "source": "psutil"}
    except Exception:  # noqa: BLE001 - mesure impossible -> FAIL-CLOSED (saturé)
        # Sentinelle, PAS une mesure. `source` la rend discernable : sans elle,
        # 100.0 se lit comme une charge reelle et envoie chercher une saturation
        # qui n'existe pas -- UNKNOWN presente comme NO.
        return {"cpu_pct": 100.0, "ram_pct": 100.0, "ram_dispo_gb": 0.0,
                "degraded": True, "source": "indisponible"}


def _conn() -> sqlite3.Connection:
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    # timeout=5.0 pour réduire SQLITE_BUSY sous contention (Audit 2026-06-15)
    c = sqlite3.connect(str(_DB_PATH), timeout=5.0, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL;")
    c.execute("PRAGMA synchronous=NORMAL;")
    c.execute("PRAGMA busy_timeout=5000;")
    c.execute('''
        CREATE TABLE IF NOT EXISTS lane_leases (
            lane TEXT PRIMARY KEY,
            holder TEXT NOT NULL,
            acquired REAL NOT NULL,
            expiry REAL NOT NULL
        )
    ''')
    return c

def _holder_termine(holder: str) -> bool:
    """Le detenteur du bail est-il un job DEJA fini ?

    Mesure 2026-08-16 : un job stoppe par la MORT DU HUB (rc=3) a garde sa lane
    plus d'une heure — `run_job` refusait toute relance (« lane occupee,
    busy_by=job_... ») au profit d'un process inexistant, et il a fallu un
    `job_kill force=true` a la main. Le TTL du bail est taille pour un job
    VIVANT ; il ne couvre pas le cas ou l'hote meurt au milieu, justement celui
    ou la reprise presse le plus.

    Fail-SAFE : tout doute rend False (bail conserve). Liberer a tort ferait
    tourner deux jobs lourds ensemble — precisement ce que la lane empeche.
    """
    if not holder or not str(holder).startswith("job_"):
        return False
    try:
        import sys as _s

        _app = str(Path(__file__).resolve().parent)
        if _app not in _s.path:
            _s.path.insert(0, _app)
        from nokido_agent.app.forge_job_runner import read_job

        r = read_job(str(holder), tail=0)
    except Exception:  # noqa: BLE001 - fail-safe : on ne libere pas sur un doute
        return False
    # `dead` = fiche `running` dont le pid N'EXISTE PLUS (psutil.pid_exists False, preuve sure ;
    # un pid recycle rend True, donc reste `running`). Mesure 25/10 : CI tuee par taskkill,
    # lane tenue jusqu'au TTL par un mort.
    return bool(r.get("ok")) and r.get("status") in ("done", "killed", "dead")


def current(lane: str) -> dict | None:
    try:
        c = _conn()
    except sqlite3.Error:
        return None  # DB indispo -> on ne sait pas, ne pas prétendre 'libre'
    try:
        row = c.execute("SELECT holder, acquired, expiry FROM lane_leases WHERE lane=?", (lane,)).fetchone()
        if not row: return None
        if row[2] <= time.time():
            c.execute("DELETE FROM lane_leases WHERE lane=?", (lane,))
            return None
        # Reconciliation avec le reel : un bail jeune est cru sur parole (le job
        # vient de demarrer), un bail age est confronte a l'etat du job.
        if (time.time() - float(row[1] or 0)) > 60 and _holder_termine(row[0]):
            c.execute("DELETE FROM lane_leases WHERE lane=?", (lane,))
            logging.getLogger("Nokido.LaneAdmission").info(
                "lane %s liberee : detenteur %s deja termine", lane, row[0])
            return None
        return {"holder": row[0], "lane": lane, "acquired": row[1], "expiry": row[2]}
    except sqlite3.OperationalError:
        return None  # SQLITE_BUSY sous contention
    finally:
        try:
            c.close()
        except Exception:  # noqa: BLE001
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_lane_admission.py', 230, exc_info=True)

def acquire(lane: str, holder: str, ttl: float = DEFAULT_TTL) -> bool:
    """Tente d'acquérir la lane avec vérification anti-embolie."""
    ttl = max(1.0, float(ttl))  # ttl<=0 -> lease morte instantanée (acquisition fantôme)
    # 1. Vérification des signes vitaux (fail-closed via _get_system_health)
    health = _get_system_health()
    if health.get("ram_pct", 0) > MAX_RAM_PCT:
        return False  # Embolie RAM (ou mesure dégradée) : admission refusée

    try:
        c = _conn()
    except sqlite3.Error:
        return False  # DB indispo/lock -> fail-closed (pas d'admission locale)
    try:
        now = time.time()
        c.execute("DELETE FROM lane_leases WHERE lane=? AND expiry <= ?", (lane, now))
        try:
            c.execute("INSERT INTO lane_leases (lane, holder, acquired, expiry) VALUES (?, ?, ?, ?)",
                      (lane, holder, now, now + ttl))
            return True
        except sqlite3.IntegrityError:
            row = c.execute("SELECT holder FROM lane_leases WHERE lane=?", (lane,)).fetchone()
            if row and row[0] == holder:
                c.execute("UPDATE lane_leases SET expiry=? WHERE lane=?", (now + ttl, lane))
                return True
            return False
    except sqlite3.OperationalError:
        return False  # SQLITE_BUSY sous contention -> refus propre (audit 2026-06-15)
    finally:
        try:
            c.close()
        except Exception:  # noqa: BLE001
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_lane_admission.py', 263, exc_info=True)

def release(lane: str, holder: str) -> None:
    c = _conn()
    try:
        c.execute("DELETE FROM lane_leases WHERE lane=? AND holder=?", (lane, holder))
    finally:
        c.close()

def _try_reserve(needed_gb: float = RESERVE_GB) -> dict:
    """Demande au corps de FAIRE DE LA PLACE. Jamais de kill.

    Delegue a forge_resource_manager.request_resources, dont l'echelle
    d'eviction ne touche que des charges rechargeables : modeles Ollama (LRU),
    llama-server :8091, pause Docker hors organes de perception (searxng /
    crawl4ai). Un process tiers n'est JAMAIS tue — s'il tient la RAM,
    l'admission refuse et renvoie vers le cloud, ce qui est le comportement
    voulu (cf. doctrine : interrompre un travail en cours = destructif).

    Ne leve jamais. Retourne le plan d'eviction (diagnostic) ou {} si indispo.

    3/11 (debat 2) : l'effecteur MESURE ce qu'il a rendu (`gain_mesure_go`), et si la RAM reste sous le besoin, il appelle
    l'effecteur de SUBSTRAT (Docker vivant sans intention), en arriere-plan : un `docker desktop stop` ne doit jamais
    geler le hub. Mesure 3/11 : request_resources ne connait que les modeles et rendait 0 Go pendant qu'une carcasse
    Docker/WSL tenait ~5,5 Go.
    """
    try:
        from nokido_agent.app.forge_resource_manager import besoin_admission, request_resources
    except ImportError:
        try:
            from app.forge_resource_manager import besoin_admission, request_resources  # type: ignore
        except ImportError:
            return {}
    # 30/11 (NR test_liberer_ram_seuil_pct_nr) : demander ce qu'il faut pour que l'admission ACCEPTE (reserve ET seuil %),
    # pas la seule reserve -- a 86 % et 4,7 Go libres la reserve de 4 Go rendait noop pendant que le garde refusait.
    try:
        needed_gb = besoin_admission(needed_gb)
    except Exception:  # noqa: BLE001 - besoin illisible : on garde la demande d'origine, et on le dit
        logging.getLogger(__name__).warning("_try_reserve : besoin d'admission illisible", exc_info=True)
    avant = _ram_dispo_go()
    try:
        out = dict(request_resources(needed_ram_gb=needed_gb, allow_evict=True) or {})
    except Exception:  # noqa: BLE001 - la reservation ne doit jamais casser l'admission
        out = {}
    apres = _ram_dispo_go()
    if None not in (avant, apres):
        out["gain_mesure_go"] = round(apres - avant, 2)
    if apres is None or apres < needed_gb:
        out.update(_relacher_substrat_async())
    return out


def _ram_dispo_go():
    """RAM reellement disponible (Go) ; None si illisible (jamais 0)."""
    try:
        import psutil

        return psutil.virtual_memory().available / 1e9
    except Exception:  # noqa: BLE001  # muet-ok : illisible -> None, traite comme INCONNU par l'appelant
        return None


def _relacher_substrat_async() -> dict:
    """Effecteur de substrat (forge_docker_keeper.relacher_substrat_sans_intention) dans un fil d'arriere-plan. Le refus
    courant reste un refus ; la place rendue profite a l'admission suivante."""
    import threading
    import time as _t

    def _faire():
        try:
            from nokido_agent.tools.forge_docker_keeper import relacher_substrat_sans_intention

            relacher_substrat_sans_intention(_t.monotonic())
        except Exception as e:  # noqa: BLE001 - un effecteur en panne ne casse pas l'admission ; journalise
            import logging as _lg

            _lg.getLogger(__name__).warning("effecteur de substrat en echec : %s", type(e).__name__)

    try:
        threading.Thread(target=_faire, name="relache-substrat", daemon=True).start()
        return {"substrat": "relache_demandee"}
    except RuntimeError as e:
        return {"substrat": "non_demandee (%s)" % type(e).__name__}


def _ram_saturee(h: dict) -> bool:
    # Refuse aussi sur la RESERVE ABSOLUE en Go, pas seulement le % : le %
    # instantane laissait empiler deux jobs admis a 81% qui montaient ENSEMBLE
    # a 95% (dispo 1.25 Go), rendant le HUB injoignable par thrash (incident
    # 2026-08-28). La reserve absolue protege la RAM du hub contre l'empilement.
    return (h.get("ram_pct", 0) > MAX_RAM_PCT
            or (h.get("ram_dispo_gb") is not None and h["ram_dispo_gb"] < RESERVE_GB))


RAM_FRAICHE_S = 10.0       # une lecture plus jeune l'emporte sur une plus vieille
RAM_ECART_PTS = 10.0       # au-dela, deux observateurs se contredisent : on re-mesure
RAM_RETRY_APRES_S = 15


def _obs_sature(o: dict) -> bool:
    return _ram_saturee({"ram_pct": o.get("ram_pct", 0), "ram_dispo_gb": o.get("ram_dispo_gb")})


def _lire_snapshot_ram() -> dict | None:
    """Second observateur : l'instantane publie du sampler, AVEC son age. None si indisponible."""
    try:
        from nokido_agent.app.forge_resource_manager import get_snapshot as _snap
        s = _snap() or {}
        if s.get("ram_pct") is None:
            return None
        return {"ram_pct": float(s["ram_pct"]), "ram_dispo_gb": s.get("ram_free_gb"),
                "age_s": max(0.0, time.time() - float(s.get("ts") or 0.0)), "source": "sampler"}
    except Exception:  # noqa: BLE001  # muet-ok : un seul observateur reste
        return None


def _mesure_directe_ram() -> dict | None:
    try:
        import psutil as _ps
        vm = _ps.virtual_memory()
        return {"ram_pct": float(vm.percent), "ram_dispo_gb": vm.available / 1e9,
                "age_s": 0.0, "source": "psutil"}
    except Exception:  # noqa: BLE001  # muet-ok
        return None


def _qui_tient(attribuer=None) -> str:
    """9/11 (owner « visibilite parfaite, sinon pas d'autoregulation ») : QUI tient la memoire, en une ligne
    (attribution SOI/NON_SOI par organe, cache 60 s). Illisible -> DIT, jamais tu."""
    try:
        from nokido_agent.app.forge_resource_manager import resume_attribution
        if attribuer is None:
            from nokido_agent.app.forge_resource_manager import attribuer_pression as attribuer
        return resume_attribution(attribuer())
    except Exception as e:  # noqa: BLE001 - muet-ok : l'echec est rendu dans le motif, jamais avale
        return "attribution ILLISIBLE (%s)" % type(e).__name__


def arbitrer_ram(observations: list, remesurer=_mesure_directe_ram, attribuer=None) -> dict:
    """Politique a deux observateurs. Jamais relachee : une lecture FRAICHE saturee refuse.
    -> {ok, ram_desaccord, observations, retry_after, source, age_s, motif}"""
    obs = [o for o in observations if o]
    if len(obs) >= 2 and (max(o["ram_pct"] for o in obs) - min(o["ram_pct"] for o in obs)) > RAM_ECART_PTS:
        r = remesurer()
        if r:
            obs.append(r)
    fraiches = [o for o in obs if o.get("age_s", 0.0) < RAM_FRAICHE_S]
    pivot = fraiches or obs
    desaccord = len(fraiches) >= 2 and (
        max(o["ram_pct"] for o in fraiches) - min(o["ram_pct"] for o in fraiches)) > RAM_ECART_PTS
    sat = [o for o in pivot if _obs_sature(o)]
    out = {"ok": not sat, "ram_desaccord": desaccord and bool(sat), "observations": obs}
    if sat:
        w = max(sat, key=lambda o: o["ram_pct"])
        out.update(source=w.get("source"), age_s=round(w.get("age_s", 0.0), 1),
                   retry_after=RAM_RETRY_APRES_S)
        out["motif"] = ("RISQUE EMBOLIE RAM (%s%% > %s%% ou dispo %s Go < reserve %s Go ; source %s, age %s s)"
                        % (w["ram_pct"], MAX_RAM_PCT, w.get("ram_dispo_gb"), RESERVE_GB,
                           w.get("source"), out["age_s"]))
        out["motif"] += " ; tient : " + _qui_tient(attribuer)
        if out["ram_desaccord"]:
            out["motif"] += " ; ram_desaccord " + ", ".join(
                "%s=%s%%@%ss" % (o.get("source"), o["ram_pct"], round(o.get("age_s", 0.0), 1)) for o in obs)
            _journaliser_refus("ram_desaccord " + out["motif"], {"observations": obs})
    return out


def _ram_decision(health: dict) -> dict:
    live = {"ram_pct": health.get("ram_pct", 0), "ram_dispo_gb": health.get("ram_dispo_gb"),
            "age_s": 0.0, "source": health.get("source", "?")}
    return arbitrer_ram([live, _lire_snapshot_ram()])


def etat_ressources(heavy: bool = True) -> dict:
    """Verdict d'embolie SANS EFFET (19/10, relecture pair_0891188ab09db024) : meme mesure et meme seuil que
    check_ressources, mais ni eviction (_try_reserve) ni journal de refus -- pour qui doit SAVOIR sans AGIR (bilan,
    reconciliation au boot). {sature: True|False|None, motif} ; None = mesure indisponible (INCONNU, jamais NON)."""
    if not heavy:
        return {"sature": False, "motif": "leger"}
    health = _get_system_health()
    if health.get("degraded"):
        return {"sature": None, "motif": "MESURE INDISPONIBLE (signes vitaux illisibles)"}
    # Liste BLANCHE (pair_4892a3ef0987bab5) : un `ram_pct` absent ou nul n'est pas une RAM libre,
    # c'est une mesure absente -- INCONNU, jamais « non sature ».
    if not (float(health.get("ram_pct") or 0) > 0):
        return {"sature": None, "motif": "MESURE NON PROUVEE (ram_pct absent ou nul)"}
    if _ram_saturee(health):
        return {"sature": True, "motif": "RISQUE EMBOLIE RAM (%s%% > %s%% ou dispo %s Go < reserve %s Go)" % (
            health.get("ram_pct"), MAX_RAM_PCT, health.get("ram_dispo_gb"), RESERVE_GB)}
    if health.get("cpu_pct", 0) > MAX_CPU_PCT:
        return {"sature": True, "motif": "RISQUE EMBOLIE CPU (%s%% > %s%%)" % (health.get("cpu_pct"), MAX_CPU_PCT)}
    return {"sature": False, "motif": ""}


# CONTROLEUR PI D'ADMISSION, EN OBSERVATION (owner 29/10, point 4 de l'homeostasie). Technique : senpai (boucle
# fermee, avance lente / recul rapide, terme integral). Physiologie : retroaction negative autour d'un point de consigne
# (OpenStax A&P 2e, m45989). La decision PI est JOURNALISEE a cote du verdict actuel et n'en change RIEN tant que
# l'owner n'a pas compare les deux sur mesure (doctrine : observer avant d'enforcer).
import json
import math as _math

PI_CONSIGNE_GO = RESERVE_GB
PI_KP = 1.0
PI_KI = 0.05
PI_AVANCE = 0.1          # poids de la marge POSITIVE dans l'integrale (avance prudente)
PI_RECUL = 1.0           # poids du DEFICIT (recul rapide, x10)
PI_FUITE_TAU_S = 120.0   # memoire de l'integrale (fuite exponentielle)
PI_INTEGRALE_MAX = 10.0
PI_PAS_DEFAUT_S = 5.0
_PI_ETAT: dict = {"I": 0.0, "t": None}
_FICHIER_OBSERVATION_PI = Path(__file__).resolve().parent.parent / "sandbox" / "workspace" / \
    "admission_pi_observation.jsonl"


def decision_pi(etat: dict, libre_go: float, t: float, consigne_go: float = PI_CONSIGNE_GO) -> tuple:
    """Decision PURE : (admettre, nouvel_etat). Erreur = marge a la consigne ; integrale a fuite, bornee, asymetrique."""
    dt = PI_PAS_DEFAUT_S if etat.get("t") is None else max(0.0, min(60.0, t - etat["t"]))
    e = float(libre_go) - float(consigne_go)
    poids = PI_AVANCE if e > 0 else PI_RECUL
    integrale = etat.get("I", 0.0) * _math.exp(-dt / PI_FUITE_TAU_S) + e * dt * poids
    integrale = max(-PI_INTEGRALE_MAX, min(PI_INTEGRALE_MAX, integrale))
    u = PI_KP * e + PI_KI * integrale
    return u > 0, {"I": integrale, "t": t, "u": u, "e": e}


def _libre_instant_go() -> float:
    import psutil
    return psutil.virtual_memory().available / 2 ** 30


def _observer_pi(res: dict) -> None:
    """Journalise la decision PI a cote du verdict actuel. Ne leve JAMAIS, ne modifie JAMAIS `res`."""
    global _PI_ETAT
    try:
        libre = _libre_instant_go()
        adm, _PI_ETAT = decision_pi(_PI_ETAT, libre, time.time())
        f = Path(_FICHIER_OBSERVATION_PI)
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.exists() and f.stat().st_size > 5 * 2 ** 20:
            f.replace(f.with_suffix(".jsonl.1"))
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "libre_go": round(libre, 3),
                                 "decision_actuelle": bool(res.get("ok")), "decision_pi": bool(adm),
                                 "u": round(_PI_ETAT["u"], 4), "I": round(_PI_ETAT["I"], 4),
                                 "motif_actuel": str(res.get("reason") or "")[:120],
                                 "voie": str(res.get("voie") or "lourde"),
                                 # 29/10 soir : cle de jointure du juge de rejeu (observation <-> fiche du job)
                                 "lane": str(res.get("lane") or "")}) + "\n")
    except Exception as e:  # noqa: BLE001 -- un observateur ne casse jamais le verdict qu'il observe
        logging.getLogger(__name__).debug("[admission-pi] observation non ecrite (%s)", type(e).__name__)


def observer_decision(res: dict) -> None:
    """Point d'entree PUBLIC de l'observation PI pour les autres voies d'admission (29/10 soir : la voie legere de
    forge_job_runner admettait sans passer par check_ressources -- 7 observations seulement en 2 h). Sans effet."""
    _observer_pi(res)


def check_ressources(heavy: bool = True, lane: str | None = None) -> dict:
    """Verdict d'embolie (voir _check_ressources_brut) + observation PI a cote, sans effet sur le verdict.
    `lane` ne sert qu'a l'observation (cle de jointure du juge de rejeu), jamais au verdict."""
    res = _check_ressources_brut(heavy)
    if heavy:
        _observer_pi(dict(res, lane=lane) if lane else res)
    return res


# 3/11 (owner « des garde-fous E/S sur le disque avaient ete mis en place, pourquoi ca a ete contourne ? ») : l'admission
# ne regardait que RAM et CPU ; quatre jobs ont parcouru plus d'un million de fichiers sur C: sans qu'aucun garde les voie
# (regulation_disque ne couvre que les services supervises). Debit du sampler (ior + iow) : OBSERVE d'abord, BLOQUANT sur
# LAFORGE_ADMISSION_DISQUE=bloquant. Seuil PROVISOIRE (pics mesures 50-135 Mo/s le 3/11) : a calibrer sur l'observation.
MAX_IO_MO_S = _envf("LAFORGE_ADMISSION_IO_MAX_MO_S", 60.0)
MODE_DISQUE = os.environ.get("LAFORGE_ADMISSION_DISQUE", "observer").strip().lower()
_FICHIER_OBSERVATION_DISQUE = str(Path(__file__).resolve().parent.parent / "sandbox" / "workspace"
                                  / "admission_disque_observation.jsonl")


def decision_disque(health: dict) -> dict:
    """Decision PURE : {ok: True|False|None, io_mo_s, motif}. None = debit illisible (jamais un refus)."""
    io = (health or {}).get("io_mo_s")
    if not isinstance(io, (int, float)) or isinstance(io, bool):
        return {"ok": None, "io_mo_s": None, "motif": "debit disque ILLISIBLE (sampler muet ou perime)"}
    ok = float(io) <= MAX_IO_MO_S
    return {"ok": ok, "io_mo_s": round(float(io), 2),
            "motif": "debit disque %.1f Mo/s %s %.0f Mo/s" % (io, "<=" if ok else ">", MAX_IO_MO_S)}


def _observer_disque(d: dict, mode: str) -> None:
    """Journalise la decision disque (une ligne par admission lourde). Ne leve JAMAIS."""
    try:
        f = Path(_FICHIER_OBSERVATION_DISQUE)
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.exists() and f.stat().st_size > 5 * 2 ** 20:
            f.replace(f.with_suffix(".jsonl.1"))
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "mode": mode,
                                 "decision_disque": d.get("ok"), "io_mo_s": d.get("io_mo_s"),
                                 "seuil_mo_s": MAX_IO_MO_S}) + "\n")
    except Exception as e:  # noqa: BLE001 -- un observateur ne casse jamais le verdict qu'il observe
        logging.getLogger(__name__).debug("[admission-disque] observation non ecrite (%s)", type(e).__name__)


# 24/11 (consigne regulation_disque_pagination_20261124.md) : la pagination memoire->disque
# (mem.pages_disque_s) et la latence disque (disque.latence_max_ms) pesaient jusqu'a
# 74 000 pages/s et 3 308 ms (mesure job_f2de6a677c5b) SANS AUCUN consommateur. Elles entrent
# dans l'admission des jobs lourds sur un REGIME SOUTENU (mediane d'une fenetre glissante),
# pas sur un pic : les seuils sont une FRACTION des pics MESURES, pas une valeur inventee.
# OBSERVE d'abord (journalise le refus qu'il aurait fait), BLOQUANT sur
# LAFORGE_ADMISSION_PAGINATION=bloquant -- meme regime que le debit disque du 3/11.
# 24/11 CALIBRE (ordre owner ; NR test_admission_pagination_calibrage_nr ; mesure job_7863c261b036, OpenObserve
# 245 pts) : pagination p99 des medianes glissantes 41 645/s, 18 500 refusait 17,7 % du regime NORMAL -> 42 000.
# Latence : p99 des medianes 27,5 ms, 0 % > 330 -> 330 GARDE (aucune detresse mesuree pour le resserrer).
MAX_PAGINATION_SOUTENUE_S = _envf("LAFORGE_ADMISSION_PAGINATION_MAX_S", "42000")   # p99 medianes 41 645/s
MAX_LATENCE_SOUTENUE_MS = _envf("LAFORGE_ADMISSION_LATENCE_MAX_MS", "330")         # 3 308 ms / 10 (arrondi), garde
FENETRE_PAGINATION_S = _envf("LAFORGE_ADMISSION_PAGINATION_FENETRE_S", "60")
PAGINATION_ECHANTILLONS_MIN = int(_envf("LAFORGE_ADMISSION_PAGINATION_ECHANTILLONS_MIN", "3"))
MODE_PAGINATION = os.environ.get("LAFORGE_ADMISSION_PAGINATION", "observer").strip().lower()
_FICHIER_OBSERVATION_PAGINATION = str(Path(__file__).resolve().parent.parent / "sandbox" / "workspace"
                                      / "admission_pagination_observation.jsonl")


def _mediane(valeurs: list) -> float | None:
    """Mediane d'une liste de nombres ; None si vide (une mediane n'est pas un max)."""
    xs = sorted(float(v) for v in valeurs)
    if not xs:
        return None
    milieu = len(xs) // 2
    return xs[milieu] if len(xs) % 2 else (xs[milieu - 1] + xs[milieu]) / 2.0


def _fenetre_pagination_latence(fenetre_s: float | None = None) -> dict:
    """Fenetre des canaux disque lue chez l'emetteur REEL (forge_resource_manager).

    Point d'indirection unique : un test injecte ici, et un import casse rend une fenetre
    ILLISIBLE au lieu de faire tomber l'admission.
    """
    fenetre = FENETRE_PAGINATION_S if fenetre_s is None else float(fenetre_s)
    try:
        from nokido_agent.app.forge_resource_manager import fenetre_pagination_latence as _fen
    except ImportError:
        try:
            from app.forge_resource_manager import fenetre_pagination_latence as _fen  # type: ignore
        except ImportError:
            return {"n": 0, "mpgs": [], "dlm": [], "fenetre_s": fenetre}
    try:
        return dict(_fen(fenetre) or {})
    except Exception:  # noqa: BLE001 -- une fenetre illisible ne doit jamais casser l'admission
        return {"n": 0, "mpgs": [], "dlm": [], "fenetre_s": fenetre}


def decision_pagination_latence(fenetre: dict) -> dict:
    """Decision PURE : {ok, n, mpgs_med, dlm_med, motif}. None = fenetre trop courte (jamais un refus).

    SOUTENU = MEDIANE de la fenetre. Un pic isole (74 000 pages/s, 3 308 ms mesures) ne
    declenche donc PAS ; un regime qui tient sur >= PAGINATION_ECHANTILLONS_MIN echantillons, si.
    """
    f = fenetre or {}
    n = int(f.get("n") or 0)
    mpgs = _mediane(f.get("mpgs") or [])
    dlm = _mediane(f.get("dlm") or [])
    if n < PAGINATION_ECHANTILLONS_MIN or mpgs is None or dlm is None:
        return {"ok": None, "n": n, "mpgs_med": mpgs, "dlm_med": dlm,
                "motif": ("fenetre disque ILLISIBLE (%d echantillon(s) < %d)"
                          % (n, PAGINATION_ECHANTILLONS_MIN))}
    sur_pagination = mpgs > MAX_PAGINATION_SOUTENUE_S
    sur_latence = dlm > MAX_LATENCE_SOUTENUE_MS
    motif = ("pagination soutenue %.0f pages/s %s %.0f ; latence soutenue %.0f ms %s %.0f "
             "(mediane de %d ech.)"
             % (mpgs, ">" if sur_pagination else "<=", MAX_PAGINATION_SOUTENUE_S,
                dlm, ">" if sur_latence else "<=", MAX_LATENCE_SOUTENUE_MS, n))
    return {"ok": not (sur_pagination or sur_latence), "n": n,
            "mpgs_med": round(mpgs, 1), "dlm_med": round(dlm, 1), "motif": motif}


def _observer_pagination(d: dict, mode: str) -> None:
    """Journalise la decision pagination/latence (une ligne par admission lourde). Ne leve JAMAIS."""
    try:
        f = Path(_FICHIER_OBSERVATION_PAGINATION)
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.exists() and f.stat().st_size > 5 * 2 ** 20:
            f.replace(f.with_suffix(".jsonl.1"))
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "mode": mode,
                                 "decision_pagination": d.get("ok"), "n": d.get("n"),
                                 "mpgs_med": d.get("mpgs_med"), "dlm_med": d.get("dlm_med"),
                                 "seuil_pages_s": MAX_PAGINATION_SOUTENUE_S,
                                 "seuil_latence_ms": MAX_LATENCE_SOUTENUE_MS,
                                 "fenetre_s": FENETRE_PAGINATION_S}) + "\n")
    except Exception as e:  # noqa: BLE001 -- un observateur ne casse jamais le verdict qu'il observe
        logging.getLogger(__name__).debug("[admission-pagination] observation non ecrite (%s)", type(e).__name__)


def _check_ressources_brut(heavy: bool = True) -> dict:
    """Verdict d'embolie SEUL, sans toucher aux baux de lane. {ok, reason, ...}

    Extrait d'`admit` (qui l'appelle toujours) parce qu'un appelant peut avoir
    besoin du controle SANS acquerir de lane : mesure 2026-08-02, le chemin
    `run_job` sans lane ne controlait RIEN, et un job relance sur une machine
    a 96 % de RAM a fini en famine memoire et gel du bureau. Acquerir une lane
    a sa place aurait serialise tous les jobs — le besoin est le verdict, pas
    l'exclusion mutuelle. FAIL-CLOSED via `_get_system_health`.
    """
    if not heavy:
        return {"ok": True, "reason": "leger"}
    health = _get_system_health()
    _sature = _ram_saturee
    if health.get("degraded"):
        # La mesure a ECHOUE. On reste fail-closed -- mais on le DIT, au lieu
        # d'accuser un CPU ou une RAM qu'on n'a pas pu observer.
        motif = ("MESURE INDISPONIBLE (signes vitaux illisibles) - refus par "
                 "precaution, pas sur une charge observee")
        _journaliser_refus(motif, health)
        return {"ok": False, "reason": motif, "alt": ALT_CLOUD,
                "source": health.get("source")}
    if _sature(health) or not _ram_decision(health)["ok"]:
        # RESERVER AVANT DE REFUSER : tenter de liberer, re-mesurer, refuser
        # seulement si la place manque VRAIMENT (politique a deux observateurs).
        plan = _try_reserve()
        health = _get_system_health()
        dec = _ram_decision(health)
        if not dec["ok"] or _sature(health):
            motif = dec.get("motif") or (
                f"RISQUE EMBOLIE RAM ({health.get('ram_pct')}% > {MAX_RAM_PCT}% ou dispo "
                f"{health.get('ram_dispo_gb', 0):.1f} Go < reserve {RESERVE_GB} Go ; "
                f"source {health.get('source')}, age 0.0 s)")
            _journaliser_refus(motif, health)
            return {
                "ok": False,
                "reason": motif,
                "alt": ALT_CLOUD,
                "reserve": plan.get("action") or "rien a liberer",
                "freed_gb": plan.get("freed_gb", 0.0),
                "source": dec.get("source") or health.get("source"),
                "age_s": dec.get("age_s", 0.0),
                "retry_after": dec.get("retry_after", RAM_RETRY_APRES_S),
                "ram_desaccord": dec.get("ram_desaccord", False),
            }
    if health.get("cpu_pct", 0) > MAX_CPU_PCT:
        motif = (f"RISQUE EMBOLIE CPU ({health['cpu_pct']}% > {MAX_CPU_PCT}%, "
                 f"mesure sur {health.get('fenetre_s', '%s s' % FENETRE_CPU_S)} "
                 f"via {health.get('source', '?')})")
        _journaliser_refus(motif, health)
        return {"ok": False, "reason": motif, "alt": ALT_CLOUD,
                "source": health.get("source")}
    d = decision_disque(health)
    _observer_disque(d, MODE_DISQUE)
    if d["ok"] is False and MODE_DISQUE == "bloquant":
        motif = "RISQUE EMBOLIE DISQUE (%s, source %s)" % (d["motif"], health.get("source"))
        _journaliser_refus(motif, health)
        return {"ok": False, "reason": motif, "alt": ALT_CLOUD, "source": health.get("source")}
    # 24/11 : pagination + latence SOUTENUES (fenetre, pas un pic). L'observation precede le
    # blocage ; par defaut (observer) elle journalise le refus qu'elle aurait fait et n'en fait rien.
    dp = decision_pagination_latence(_fenetre_pagination_latence())
    _observer_pagination(dp, MODE_PAGINATION)
    if dp["ok"] is False and MODE_PAGINATION == "bloquant":
        motif = "RISQUE EMBOLIE PAGINATION/LATENCE DISQUE (%s, source %s)" % (dp["motif"], health.get("source"))
        _journaliser_refus(motif, health)
        return {"ok": False, "reason": motif, "alt": ALT_CLOUD, "source": health.get("source")}
    return {"ok": True, "ram_pct": health.get("ram_pct"), "cpu_pct": health.get("cpu_pct"),
            "disque_observe": d, "pagination_observee": dp}


def admit(lane: str, holder: str, *, heavy: bool = True, ttl: float = DEFAULT_TTL) -> dict:
    """Décision d'admission avec diagnostic médical."""
    verdict = check_ressources(heavy)
    if not verdict.get("ok"):
        return {"admit": False, **{k: v for k, v in verdict.items() if k != "ok"}}

    if not heavy:
        return {"admit": True, "lane": lane, "reason": "léger admis"}
        
    if acquire(lane, holder, ttl):
        return {"admit": True, "lane": lane, "reason": "lane acquise"}
    
    busy = current(lane)
    return {"admit": False, "busy_by": (busy or {}).get("holder"), "alt": ALT_CLOUD, "reason": "lane occupée"}


# ── ADMISSION DES DELEGATIONS PAR LOURDEUR (N13, owner 23/11) ─────────────────
# 25/11 (choix owner « passer a 4 lourdes », haut de la fourchette 3-4 du 23/11 ; NR test_lourdeur_par_nature_nr).
MAX_LOURDES_EN_VOL = max(1, int(_envf("LAFORGE_MAX_HEAVY_IN_FLIGHT", "4")))
SEUIL_SCORE_LOURDE = 3

_RE_TAILLE_DECL = re.compile(r"(?<![A-Za-z])taille\s*[:=]?\s*([SML])\b", re.IGNORECASE)
_RE_SIG_PLAYWRIGHT = re.compile(
    r"\b(?:playwright|chromium|puppeteer|selenium|headless\s+browser|navigateur\s+headless)\b",
    re.IGNORECASE,
)
_RE_SIG_RAG = re.compile(
    r"\b(?:qdrant|embeddings\.db|rag_fts|rag_chunks|chromadb|index_embeddings|reindex(?:ation)?|rag)\b",
    re.IGNORECASE,
)
_RE_SIG_PYTEST = re.compile(
    r"\b(?:pytest|forge_nr_worktree|ci_local|sous[- ]processus|subprocess)\b",
    re.IGNORECASE,
)
_RE_SIG_FICHIER = re.compile(
    r"(?:[\w./\\-]+/)?[\w.-]+\.(?:py|ts|tsx|js|jsx|json|md|toml|yaml|yml|sql|html|css|ps1|sh)\b",
    re.IGNORECASE,
)
_RE_LOG_METRIC = re.compile(
    r"\[metrics\]\s+agent=([A-Za-z0-9_:-]+).*?duree_s=([0-9]+(?:\.[0-9]+)?|None)\s+rss_mo=([0-9]+(?:\.[0-9]+)?|None)"
)


def _plafond_lourdes_en_vol(plafond: int | None = None) -> int:
    """Plafond dynamique de taches lourdes en vol (defaut 3, reglable par env ou MAX_LOURDES_EN_VOL)."""
    if plafond is not None:
        return max(1, int(plafond))
    raw = os.environ.get("LAFORGE_MAX_HEAVY_IN_FLIGHT")
    if raw is not None:
        try:
            return max(1, int(raw))
        except (TypeError, ValueError):
            log.warning(
                "LAFORGE_MAX_HEAVY_IN_FLIGHT=%r invalide — surcharge de plafond ignoree, repli sur MAX_LOURDES_EN_VOL=%s",
                raw,
                MAX_LOURDES_EN_VOL,
                exc_info=True,
            )
    return max(1, int(MAX_LOURDES_EN_VOL))


def _historique_agent(
    agent: str | None,
    conn: sqlite3.Connection | None = None,
    logs_dir: Path | str | None = None,
) -> dict | None:
    """Lit les durees (s) et RSS (Mo) MESURES des taches passees de l'agent dans tasks.db et/ou journaux."""
    if not agent:
        return None
    agent_u = str(agent).strip().upper()
    if not agent_u:
        return None
    durees: list[float] = []
    rss_vals: list[float] = []

    if conn is not None:
        try:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
            if {"agent", "status"} <= cols and ("duree_s" in cols or "rss_mo" in cols):
                sel = ["duree_s" if "duree_s" in cols else "NULL", "rss_mo" if "rss_mo" in cols else "NULL"]
                rows = conn.execute(
                    f"SELECT {', '.join(sel)} FROM tasks "
                    "WHERE upper(agent)=? AND status IN ('completed', 'done', 'failed') "
                    "ORDER BY rowid DESC LIMIT 20",
                    (agent_u,),
                ).fetchall()
                for d_val, r_val in rows:
                    if isinstance(d_val, (int, float)) and not isinstance(d_val, bool) and d_val >= 0:
                        durees.append(float(d_val))
                    if isinstance(r_val, (int, float)) and not isinstance(r_val, bool) and r_val > 0:
                        rss_vals.append(float(r_val))
        except sqlite3.Error:
            log.warning(
                "lecture historique tasks.db (duree_s/rss_mo) echouee pour agent=%s — estimation lourdeur sans metriques SQLite",
                agent_u,
                exc_info=True,
            )

    if logs_dir is not None:
        try:
            ld = Path(logs_dir)
            slug = "".join(c if c.isalnum() else "_" for c in agent_u.lower())
            for cand in (ld / f"task_executor_{slug}.log", ld / "task_executor.log"):
                if not cand.is_file():
                    continue
                try:
                    size = cand.stat().st_size
                    with open(cand, "r", encoding="utf-8", errors="replace") as fh:
                        if size > 65536:
                            fh.seek(size - 65536)
                        txt = fh.read()
                except OSError:
                    log.warning(
                        "lecture du journal %s impossible pour agent=%s — metriques [metrics] ignorees pour ce fichier",
                        cand,
                        agent_u,
                        exc_info=True,
                    )
                    continue
                for m in _RE_LOG_METRIC.finditer(txt):
                    if m.group(1).upper() != agent_u:
                        continue
                    if m.group(2) != "None":
                        durees.append(float(m.group(2)))
                    if m.group(3) != "None":
                        rss_vals.append(float(m.group(3)))
        except Exception:  # noqa: BLE001
            log.warning(
                "lecture historique journaux %r echouee pour agent=%s — metriques journaux perdues pour l'estimation de lourdeur",
                logs_dir,
                agent_u,
                exc_info=True,
            )

    if not durees and not rss_vals:
        return None
    return {
        "n_durees": len(durees),
        "duree_moy_s": round(sum(durees) / len(durees), 1) if durees else None,
        "n_rss": len(rss_vals),
        "rss_moy_mo": round(sum(rss_vals) / len(rss_vals), 1) if rss_vals else None,
    }


_RE_NATURE_LECTURE_SEULE = re.compile(r"lecture\s+seule|rapport\s+seul|0\s+code|aucun\s+code\s+modifi", re.I)


def estimer_lourdeur(
    description: str = "",
    agent: str | None = None,
    *,
    taille: str | None = None,
    conn: sqlite3.Connection | None = None,
    logs_dir: Path | str | None = None,
) -> dict:
    """Estime deterministement la lourdeur d'une tache et explique chaque raison.

    Signaux : taille declaree (S/M/L), mots-cles (Playwright/Chromium, RAG/Qdrant, pytest/sous-processus),
    nombre de fichiers cites, et historique MESURE de l'agent (duree et RSS dans tasks.db / journaux).
    Rend {lourdeur, est_lourde, score, seuil_lourde, taille, signaux, nb_fichiers, historique_agent, raisons}.
    """
    desc = str(description or "")
    score = 0
    raisons: list[str] = []
    signaux: list[str] = []

    taille_norm = str(taille).strip().upper() if taille and str(taille).strip().upper() in ("S", "M", "L") else None
    if not taille_norm:
        m_t = _RE_TAILLE_DECL.search(desc)
        if m_t:
            taille_norm = m_t.group(1).upper()

    if taille_norm == "L":
        score += 3
        raisons.append("taille declaree L (+3)")
    elif taille_norm == "M":
        score += 1
        raisons.append("taille declaree M (+1)")
    elif taille_norm == "S":
        raisons.append("taille declaree S (+0)")

    if _RE_SIG_PLAYWRIGHT.search(desc):
        score += 2
        signaux.append("playwright_chromium")
        raisons.append("consigne: Playwright/Chromium (+2)")
    if _RE_SIG_RAG.search(desc):
        score += 2
        signaux.append("rag_qdrant")
        raisons.append("consigne: RAG/Qdrant (+2)")
    if _RE_SIG_PYTEST.search(desc):
        score += 2
        signaux.append("pytest_subprocess")
        raisons.append("consigne: pytest/sous-processus (+2)")

    fichiers = {m.group(0).lower().replace("\\", "/") for m in _RE_SIG_FICHIER.finditer(desc)}
    nb_fichiers = len(fichiers)
    if nb_fichiers >= 5:
        score += 2
        signaux.append(f"fichiers:{nb_fichiers}")
        raisons.append(f"consigne: {nb_fichiers} fichiers cites (>= 5, +2)")
    elif nb_fichiers >= 3:
        score += 1
        signaux.append(f"fichiers:{nb_fichiers}")
        raisons.append(f"consigne: {nb_fichiers} fichiers cites (3-4, +1)")

    hist = _historique_agent(agent, conn=conn, logs_dir=logs_dir)
    if hist:
        ag_label = str(agent).upper()
        duree_moy = hist.get("duree_moy_s")
        rss_moy = hist.get("rss_moy_mo")
        if duree_moy is not None:
            if duree_moy >= 600.0:
                score += 2
                raisons.append(f"historique {ag_label}: duree moyenne {duree_moy:.0f}s (>= 600s, +2)")
            elif duree_moy >= 180.0:
                score += 1
                raisons.append(f"historique {ag_label}: duree moyenne {duree_moy:.0f}s (>= 180s, +1)")
        if rss_moy is not None:
            if rss_moy >= 1024.0:
                score += 2
                raisons.append(f"historique {ag_label}: RSS moyen {rss_moy:.0f} Mo (>= 1024 Mo, +2)")
            elif rss_moy >= 512.0:
                score += 1
                raisons.append(f"historique {ag_label}: RSS moyen {rss_moy:.0f} Mo (>= 512 Mo, +1)")

    est_lourde = score >= SEUIL_SCORE_LOURDE
    # 25/11 (choix owner « classer par nature », NR test_lourdeur_par_nature_nr) : une tache en LECTURE SEULE (rapport,
    # mesure sans code) ne compte jamais parmi les lourdes, quel que soit l'historique de l'executeur -- sinon un rapport
    # occupait une des places « lourdes » et bloquait la file (« 3/3 ») CPU a 20 %.
    if est_lourde and _RE_NATURE_LECTURE_SEULE.search(desc):
        est_lourde = False
        score = min(score, SEUIL_SCORE_LOURDE - 1)
        raisons.append("nature: lecture seule / rapport (plafonnee a moderee)")
    if est_lourde:
        lourdeur = "lourde"
    elif score >= 1:
        lourdeur = "moderee"
    else:
        lourdeur = "legere"
    if not raisons:
        raisons = ["aucun signal de lourdeur (+0)"]

    return {
        "lourdeur": lourdeur,
        "est_lourde": est_lourde,
        "score": score,
        "seuil_lourde": SEUIL_SCORE_LOURDE,
        "taille": taille_norm,
        "signaux": signaux,
        "nb_fichiers": nb_fichiers,
        "historique_agent": hist,
        "raisons": raisons,
    }


def compter_taches_lourdes_en_vol(
    conn: sqlite3.Connection,
    exclude_task_id: str | None = None,
) -> int:
    """Compte les taches lourdes actuellement en vol (running, claimed, assigned) dans tasks.db."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
    if not cols or "status" not in cols:
        return 0
    sel = [c for c in ("id", "description", "agent", "lourdeur", "taille") if c in cols]
    if not sel:
        return 0
    rows = conn.execute(
        f"SELECT {', '.join(sel)} FROM tasks WHERE status IN ('running', 'claimed', 'assigned')"
    ).fetchall()
    total = 0
    for r in rows:
        d = {col: r[i] for i, col in enumerate(sel)}
        if exclude_task_id is not None and d.get("id") == exclude_task_id:
            continue
        # 25/11 nuit (NR test_lourdeur_en_vol_recalculee_nr) : la colonne lourdeur est une photo de l'affectation ;
        # elle se perimait des qu'une regle changeait (lecture seule jamais lourde, aaa98dc70) et gardait la place
        # « lourde » d'un rapport. On reestime comme au claim ; la valeur stockee ne sert qu'en repli fail-closed.
        lourdeur_val = d.get("lourdeur")
        try:
            est = estimer_lourdeur(d.get("description") or "", d.get("agent"), taille=d.get("taille"), conn=conn)
            if est["est_lourde"]:
                total += 1
        except Exception:  # noqa: BLE001 — repli fail-closed trace
            log.warning("reestimation lourdeur en vol echouee pour %s — repli sur la valeur stockee %r",
                        d.get("id"), lourdeur_val, exc_info=True)
            if lourdeur_val in ("legere", "moderee"):
                continue
            total += 1
    return total


# ── PROFILS D'ADMISSION (T1c, 25/11) ──────────────────────────────────────────
PROFIL_REMOTE_WAIT = "remote-wait"  # attente reseau : RAM faible, ni plafond lourd ni budget CPU
CLASSE_CONTROL = "control"          # reservee (arret, annulation, supervision) : jamais refusee
REMOTE_WAIT_RESERVE_GB = _envf("LAFORGE_REMOTE_WAIT_RESERVE_GB", "1")
REMOTE_WAIT_MAX_RAM_PCT = _envf("LAFORGE_REMOTE_WAIT_MAX_RAM_PCT", "95")
RETRY_AFTER_MAX_S = 300


def _retry_after_s(depassement: float = 1.0) -> int:
    """Delai avant nouvel essai : une periode de base, plus une par unite de depassement (bornee)."""
    d = depassement if _math.isfinite(depassement) and depassement > 0 else 1.0
    return int(min(RETRY_AFTER_MAX_S, _math.ceil(RAM_RETRY_APRES_S * (1.0 + d))))


def _admettre_remote_wait(health: dict | None) -> dict:
    """Une attente reseau n'exige qu'une petite reserve de RAM, mais MESUREE (fail-closed)."""
    motif, delai, h = None, _retry_after_s(), {}
    try:
        h = health if health is not None else _get_system_health()
        ram_pct = float(h.get("ram_pct") or 0)
        dispo = h.get("ram_dispo_gb")
        dispo = float(dispo) if dispo is not None else None
        if h.get("degraded") or not (0 < ram_pct <= 100) or (dispo is not None and not _math.isfinite(dispo)):
            motif = "attente de capacité : mesure RAM non prouvée (remote-wait)"
        elif ram_pct > REMOTE_WAIT_MAX_RAM_PCT or (dispo is not None and dispo < REMOTE_WAIT_RESERVE_GB):
            motif = (f"attente de capacité : RAM {ram_pct}% > {REMOTE_WAIT_MAX_RAM_PCT}% "
                     f"ou dispo {dispo} Go < {REMOTE_WAIT_RESERVE_GB} Go (remote-wait)")
            manque_go = REMOTE_WAIT_RESERVE_GB - dispo if dispo is not None else 0.0
            delai = _retry_after_s(max(manque_go, (ram_pct - REMOTE_WAIT_MAX_RAM_PCT) / 5.0))
    except Exception as exc:  # noqa: BLE001 - fail-closed
        motif = f"attente de capacité : mesure système indisponible (fail-closed: {type(exc).__name__})"
    res = {"admit": motif is None, "lourde": False, "motif": motif, "profil": PROFIL_REMOTE_WAIT}
    if motif:
        res["retry_after_s"] = delai
        _journaliser_refus(motif, h if isinstance(h, dict) else {}, lane="task_remote_wait")
    return res


def admettre_tache_lourde(
    est_lourde: bool,
    en_vol_lourdes: int = 0,
    plafond: int | None = None,
    health: dict | None = None,
    *,
    profil: str | None = None,
    classe: str | None = None,
) -> dict:
    """Admission au claim : une tache legere passe ; une tache lourde exige plafond ET budget CPU/RAM (fail-closed).

    classe="control" passe toujours ; profil="remote-wait" suit son propre budget. Un profil inconnu reste
    traite comme du local lourd. Tout refus porte `retry_after_s`."""
    if str(classe or "").strip().lower() == CLASSE_CONTROL:
        return {"admit": True, "lourde": False, "motif": None, "classe": CLASSE_CONTROL}
    if str(profil or "").strip().lower() == PROFIL_REMOTE_WAIT:
        return _admettre_remote_wait(health)
    if not est_lourde:
        try:
            lim = _plafond_lourdes_en_vol(plafond)
        except Exception:  # noqa: BLE001
            lim = 3
        return {
            "admit": True,
            "lourde": False,
            "motif": None,
            "en_vol_lourdes": int(en_vol_lourdes or 0),
            "plafond_lourdes": lim,
        }

    h: dict = {}
    lim = 3
    en_vol = 0
    motif = None
    delai = _retry_after_s()  # mesure absente ou invalide : deux periodes de base
    try:
        lim = _plafond_lourdes_en_vol(plafond)
        en_vol = int(en_vol_lourdes)
        if en_vol >= lim:
            motif = f"attente de capacité : {en_vol}/{lim} tâches lourdes en vol"
            return {
                "admit": False,
                "lourde": True,
                "motif": motif,
                "en_vol_lourdes": en_vol,
                "plafond_lourdes": lim,
                "retry_after_s": _retry_after_s(en_vol - lim + 1),
            }

        h = health if health is not None else _get_system_health()
        if not isinstance(h, dict):
            raise ValueError("health_invalide")
        cpu_seuil = float(MAX_CPU_PCT if MAX_CPU_PCT != 90.0 else _envf("LAFORGE_CPU_THRESHOLD", str(MAX_CPU_PCT)))
        ram_seuil = float(MAX_RAM_PCT if MAX_RAM_PCT != 85.0 else _envf("LAFORGE_RAM_THRESHOLD", str(MAX_RAM_PCT)))
        reserve_gb = float(RESERVE_GB)
        if not (_math.isfinite(cpu_seuil) and _math.isfinite(ram_seuil) and _math.isfinite(reserve_gb)):
            raise ValueError("seuil_invalide")

        if h.get("degraded"):
            motif = "attente de capacité : mesure système indisponible (fail-closed)"
        else:
            ram_pct_raw = h.get("ram_pct")
            cpu_pct_raw = h.get("cpu_pct")
            ram_pct = float(ram_pct_raw) if ram_pct_raw is not None else 0.0
            if not _math.isfinite(ram_pct) or not (ram_pct > 0):
                motif = "attente de capacité : mesure RAM non prouvée"
            elif cpu_pct_raw is None or not _math.isfinite(float(cpu_pct_raw)):
                motif = "attente de capacité : mesure CPU non prouvée"
            else:
                cpu_pct = float(cpu_pct_raw)
                ram_dispo_raw = h.get("ram_dispo_gb")
                ram_dispo = float(ram_dispo_raw) if ram_dispo_raw is not None else None
                if ram_dispo is not None and not _math.isfinite(ram_dispo):
                    motif = "attente de capacité : mesure RAM disponible non prouvée"
                elif ram_pct > ram_seuil or (ram_dispo is not None and ram_dispo < reserve_gb):
                    motif = (
                        f"attente de capacité : RAM {ram_pct}% > {ram_seuil}% "
                        f"ou dispo {ram_dispo} Go < {reserve_gb} Go"
                    )
                    manque_go = reserve_gb - ram_dispo if ram_dispo is not None else 0.0
                    delai = _retry_after_s(max(manque_go, (ram_pct - ram_seuil) / 5.0))
                elif cpu_pct > cpu_seuil:
                    motif = f"attente de capacité : CPU {cpu_pct}% > {cpu_seuil}%"
                    delai = _retry_after_s((cpu_pct - cpu_seuil) / 5.0)
    except Exception as exc:  # noqa: BLE001 - fail-closed : toute exception de mesure ou seuil refuse la tache lourde
        motif = f"attente de capacité : mesure système indisponible (fail-closed: {type(exc).__name__})"

    if motif:
        _journaliser_refus(motif, h if isinstance(h, dict) else {}, lane="task_lourde")
        return {
            "admit": False,
            "lourde": True,
            "motif": motif,
            "en_vol_lourdes": en_vol,
            "plafond_lourdes": lim,
            "health": h if isinstance(h, dict) else {},
            "retry_after_s": delai,
        }
    return {
        "admit": True,
        "lourde": True,
        "motif": None,
        "en_vol_lourdes": en_vol,
        "plafond_lourdes": lim,
        "health": h,
    }


if __name__ == "__main__":
    h = _get_system_health()
    print(f"Signes vitaux : CPU {h.get('cpu_pct')}% | RAM {h.get('ram_pct')}%")
    print(f"Admission test (heavy) : {admit('selftest', 'gemini')}")
