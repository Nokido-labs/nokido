"""forge_job_runner.py — backend partagé des jobs détachés longue-durée.

POURQUOI un module (et pas juste les endpoints REST `/admin/run_job`) :
la logique de lancement vivait dans une *closure* request-bound de
`tools/nokido_hub.py::admin_run_job` — non appelable depuis le registre MCP
(`forge_mcp_registry.handle_run`). On l'extrait ici pour la partager entre le
verbe MCP `run.run_job` / `run.job_status` ET l'endpoint REST. Aucune nouvelle
primitive : réutilise `forge_sandbox_exec.spawn_as_sandbox_detached` (même
privilège que `run network:true`, AUCUNE escalade).

Un job = un script .py lancé DÉTACHÉ comme l'utilisateur sandbox. État 100 %
sur disque sous C:/tmp/nokido_jobs/{job_id}.{log,err,rc,json} → survit au
restart du hub et à la déconnexion du client. **Resumability** : il n'y a rien
à « reprendre » côté flux — on re-`read_job(job_id)` (l'état est sur disque),
ce qui est strictement plus robuste qu'un SSE `Last-Event-ID` (un blip réseau
ne perd rien). Découple durée-tâche de durée-connexion : le pattern « OS ».
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import uuid
import re
from datetime import datetime
from pathlib import Path

try:
    from nokido_agent.app.forge_oauth_route import emettre_jeton_sujet
except ImportError:
    from app.forge_oauth_route import emettre_jeton_sujet

# Owner 2026-07-28 : PLUS AUCUNE ecriture dans C:/tmp. Les logs de jobs vivent
# desormais SOUS LE REPO (sandbox/jobs), avec le cap de taille du wrapper en garde.
# L'incident du jour (3 logs de 70 Go dans C:/tmp/nokido_jobs -> disque plein) a
# montre que /tmp etait la zone d'explosion. Override possible par env si besoin.
JOBS_DIR = Path(os.environ.get(
    "LAFORGE_JOBS_DIR",
    str(Path(__file__).resolve().parent.parent / "sandbox" / "jobs")))


def _root() -> Path:
    # app/forge_job_runner.py -> racine repo = parent.parent
    return Path(__file__).resolve().parent.parent


def params_depuis_corps(body: dict) -> dict:
    """Traduit un corps de requete HTTP en arguments de `launch_job`.

    POURQUOI ICI, et pas dans le hub : la traduction appartient a l'organe qui
    LANCE, sinon chaque appelant relit le corps a sa facon et l'un d'eux oublie
    un champ. C'est exactement l'etat mesure le 2026-09-21 --
    `tools/nokido_hub.py::admin_run_job` lisait `script` et `online`, et
    IGNORAIT `lane` : l'anti-saturation ne pouvait donc pas s'appliquer, quoi
    que demande l'appelant.

    PURE et sans effet : testable sans demarrer le hub.
    """
    body = body or {}
    cap = body.get("rss_cap_mb")
    try:
        cap = int(cap) if cap else None
    except (TypeError, ValueError):
        cap = None
    return {
        "script": str(body.get("script", "")),
        "online": bool(body.get("online", False)),
        "lane": str(body.get("lane") or ""),
        "script_args": str(body.get("script_args") or ""),
        "rss_cap_mb": cap,
    }


# POIDS DECLARE (owner 29/10, point 1 de l'homeostasie). Physiologie : un parametre a un POINT DE CONSIGNE et une
# PLAGE NORMALE ; une petite deviation dans la plage ne mobilise pas la retroaction (OpenStax A&P 2e, m45989). Un job
# DECLARE leger reste dans la plage : il est admis si la RAM disponible couvre son plafond + une marge, sous un plafond
# absolu ; sa declaration devient son plafond RSS REEL (le gardien du wrapper tue un menteur : PLAFOND_RSS). Sans
# declaration, ou au-dessus de LEGER_MAX_MB : admission lourde INCHANGEE (reserve absolue de forge_lane_admission).
log = logging.getLogger("Nokido.JobRunner")
LEGER_MAX_MB = 1024
LEGER_MARGE_GO = float(os.environ.get("LAFORGE_LEGER_MARGE_GO", "1.0"))
LEGER_PLAFOND_PCT = float(os.environ.get("LAFORGE_LEGER_PLAFOND_PCT", "92"))
_RE_POIDS = re.compile(r"^#\s*nokido-poids:\s*leger\s+(\d+)\s*$", re.I)


def poids_declare(script) -> dict | None:
    """`# nokido-poids: leger <Mo>` dans les 40 premieres lignes, <= LEGER_MAX_MB ; sinon None (job lourd)."""
    try:
        with open(script, encoding="utf-8", errors="replace") as f:
            for _, ligne in zip(range(40), f):
                m = _RE_POIDS.match(ligne.strip())
                if m:
                    mb = int(m.group(1))
                    return {"classe": "leger", "rss_max_mb": mb} if 0 < mb <= LEGER_MAX_MB else None
    except OSError:
        return None
    return None


def plafond_effectif(script, rss_cap_mb) -> int | None:
    """Plafond RSS du job : le plus strict entre l'explicite et la declaration legere (None = defaut du wrapper)."""
    p = poids_declare(script)
    if not p:
        return rss_cap_mb
    return min(int(rss_cap_mb), p["rss_max_mb"]) if rss_cap_mb else p["rss_max_mb"]


def _la_module():
    from nokido_agent.app import forge_lane_admission as _la
    return _la


def _ram_instant() -> tuple[float, float]:
    import psutil
    vm = psutil.virtual_memory()
    return float(vm.percent), vm.available / 2 ** 30


def admettre_lancement(script: str, online: bool = False, lane: str = "", rss_cap_mb: int | None = None) -> dict:
    """Admission d'un job detache -- la MEME pour toutes les voies (MCP `run_job`, POST /admin/run_job).

    Mesure 2026-10-16 (signale par claude.ai, verifie sur alpha c781664df) : la voie REST lancait
    sans AUCUN des trois controles de la voie MCP. Un garde qu'on franchit en changeant de porte ne
    garde rien : le controle vit ici, dans l'organe qui lance.

    1. LANE DEDUITE (2026-08-29) : sans lane, l'anti-stacking ne s'armait pas -- cinq jobs lourds
       empiles le meme jour ont sature la RAM et fait tomber le hub. La lane porte le NOM DU FICHIER :
       deux lancements du meme travail s'excluent, des fichiers differents restent paralleles (swarm
       et fan-out intacts). `@online` : meme fichier, AUTRE compte, pas le meme travail (2026-09-27).
    2. EMBOLIE (2026-08-02) : un job relance a 96 % de RAM a gonfle jusqu'a la famine memoire (dwm.exe
       tue, bureau fige). `check_ressources` est FAIL-CLOSED et tente de LIBERER avant de refuser.
    3. LANE OCCUPEE : refus reactif (router ailleurs), pas d'empilement.

    BLOQUANT (mesure CPU, liberation puis re-mesure) : un appelant async le passe a
    `asyncio.to_thread` -- appele dans la boucle du hub, ce controle l'a figee 567 s en 7 jours
    (2026-10-01). Rend {ok: True, lane} ou {ok: False, admit: False, lane, reason, ...}.
    """
    if not lane:
        src = str(script or "").replace("\\", "/")
        lane = "auto:%s" % (src.rsplit("/", 1)[-1] or "job")
        if online:
            lane += "@online"
    try:
        _la = _la_module()
    except ImportError:
        return {"ok": True, "lane": lane}  # muet-ok: module du depot absent -> on ne bloque pas le hub
    # 4. CI EN COURS (2026-12-09, owner « inadmissible, apprends de tes erreurs ») : le runner GitHub tourne
    # sur ce poste ; un job ajoute pendant une CI la fait annuler au plafond (5 recidives, la derniere :
    # run 48102930618). 13/12 (owner « la CI doit vivre de son cote ») : le refus EN BLOC gelait tout le poste
    # (un calcul d'empreinte de 1 ms mure ~1 h). Desormais seule une CHARGE DE CI (pytest, ci_local,
    # forge_ci_reference : forge_lane_admission.script_charge_ci) est refusee ; tout autre job passe l'admission
    # RAM/CPU/disque ci-dessous, qui garde la place de la CI. Interrupteur lu a chaque appel :
    # LAFORGE_ADMISSION_CI_MODE = charge (defaut) | ferme (ancien refus en bloc, et toute valeur inconnue)
    # | observe (admet, journalise).
    import os as _os
    _ci_fn = getattr(_la, "ci_en_cours", None)
    if _ci_fn is not None:
        try:
            _ci = _ci_fn()
        except Exception as e:  # noqa: BLE001 -- detection illisible : dit, n'invente pas une CI
            _ci = None
            log.warning("[admission] detection de CI illisible (%s)", type(e).__name__)
        if _ci:
            _mode_ci = _os.environ.get("LAFORGE_ADMISSION_CI_MODE", "charge").lower().strip()
            _charge_fn = getattr(_la, "script_charge_ci", None)
            try:
                _est_charge = True if _charge_fn is None else bool(_charge_fn(script))
            except Exception as e:  # noqa: BLE001 -- jugement illisible : charge (ferme par defaut)
                _est_charge = True
                log.warning("[admission] jugement de charge illisible (%s) : refus par precaution", type(e).__name__)
            if _mode_ci == "observe":
                log.warning("[admission] CI en cours (%s) -- job ADMIS en mode observe : %s", _ci, lane)
            elif _mode_ci == "charge" and not _est_charge:
                log.info("[admission] CI en cours (%s) -- %s n'est pas une charge de CI : admission ressources", _ci, lane)
            else:
                return {"ok": False, "admit": False, "lane": lane, "ci": _ci,
                        "reason": ("CI en cours sur ce poste (%s) : aucune charge de CI ajoutee pendant une CI%s" % (
                            _ci, " (ce job lance pytest, ci_local ou forge_ci_reference)" if _mode_ci == "charge"
                            else " (mode %s : refus en bloc)" % _mode_ci)),
                        "react": ("attendre le verdict de la CI (gh run view / forge_job_watch_cli) puis relancer ; "
                                  "pendant une CI : ecrire et lire seulement, jamais run_job ni Playwright ni pytest")}
    # CI-RAM-ADMISSION-004 : un `rss_cap_mb` explicite EST un poids declare (le gardien du wrapper l'impose,
    # cf. launch_job) ; sans en-tete, un job de 200 Mo etait juge a la seule pression et refuse.
    poids = poids_declare(script)
    if rss_cap_mb:
        cap = min(int(rss_cap_mb), poids["rss_max_mb"]) if poids else int(rss_cap_mb)
        poids = {"classe": "declare", "rss_max_mb": cap}
    if poids:
        try:
            pct, dispo = _ram_instant()
        except Exception as e:  # noqa: BLE001 -- RAM illisible : la plage normale ne se prouve pas -> voie lourde
            pct, dispo = 100.0, 0.0
            log.warning("[admission] RAM illisible (%s) : job leger renvoye a l'admission lourde", type(e).__name__)
        besoin = poids["rss_max_mb"] / 1024 + LEGER_MARGE_GO
        if pct < LEGER_PLAFOND_PCT and dispo >= besoin:
            occupe = _la.current(lane)
            if not occupe:
                motif = "plage normale : %.2f Go dispo >= %.2f Go (plafond %d Mo + marge)" % (
                    dispo, besoin, poids["rss_max_mb"])
                # Point 4 (29/10 soir) : la voie legere nourrit aussi l'observation PI -- sinon elle ne voyait que
                # les admissions lourdes (7 en 2 h). Observation seule, sans effet sur le verdict.
                _obs = getattr(_la, "observer_decision", None)
                if _obs:
                    try:
                        _obs({"ok": True, "reason": motif, "voie": "legere", "lane": lane})
                    except Exception as e:  # noqa: BLE001 -- un observateur ne bloque jamais une admission
                        log.debug("[admission] observation PI non ecrite (%s)", type(e).__name__)
                return {"ok": True, "lane": lane, "poids": poids, "motif": motif}
    try:  # 29/10 soir : la lane nourrit l'observation PI (jointure du juge de rejeu) ; ancienne signature toleree
        res = _la.check_ressources(heavy=True, lane=lane)
    except TypeError:
        res = _la.check_ressources(heavy=True)
    if not res.get("ok"):
        return {"ok": False, "admit": False, "lane": lane, "reason": res.get("reason"),
                "reserve": res.get("reserve"), "freed_gb": res.get("freed_gb"),
                "alt_cloud": res.get("alt"),
                # Owner 26/10 : un refus contourne par un pytest « de 15 s » en appel direct. Le message le dit a TOUS.
                "react": ("machine saturee : alleger, attendre, ou router cloud :free -- JAMAIS relancer le meme "
                          "travail en appel direct (run shell/python) pour passer le garde : mesurer qui tient la RAM, "
                          "attendre ou liberer, puis relancer en job")}
    occupe = _la.current(lane)
    if occupe:
        return {"ok": False, "admit": False, "lane": lane, "busy_by": occupe.get("holder"),
                "reason": f"lane '{lane}' occupee (1 job lourd/lane)",
                "alt_cloud": getattr(_la, "ALT_CLOUD", None),
                "react": "ne pas empiler : router cloud :free / autre lane / attendre"}
    return {"ok": True, "lane": lane}


async def liberer_lane_a_la_fin(job_id: str, lane: str, pas_s: float = 3.0, cap_s: float = 7200.0) -> bool:
    """Rend le bail de lane quand le job a ecrit son `.rc` (cap 2 h = TTL du bail).

    `launch_job` enregistre la lane sans prendre de bail ; l'appelant le prend apres le lancement.
    Sans ce veilleur, un bail pris n'est rendu qu'a l'expiration : le meme travail reste refuse 2 h.
    """
    import asyncio

    rcf = JOBS_DIR / f"{job_id}.rc"
    attendu = 0.0
    while not rcf.exists() and attendu < cap_s:
        await asyncio.sleep(pas_s)
        attendu += pas_s
    try:
        from nokido_agent.app import forge_lane_admission as _la

        _la.release(lane, job_id)
        return True
    except Exception as e:  # noqa: BLE001
        import logging

        logging.getLogger("Nokido.JobRunner").warning(
            "[lane] bail NON rendu sur %s (%s) | consequence: le meme travail reste refuse jusqu'au TTL",
            lane, type(e).__name__)
        return False


_VEILLEURS: set = set()


def veiller_liberation(job_id: str, lane: str):
    """Programme `liberer_lane_a_la_fin` dans la boucle courante en GARDANT une reference : une tache
    asyncio sans reference peut etre ramassee avant sa fin, et le bail ne serait jamais rendu."""
    import asyncio

    t = asyncio.get_running_loop().create_task(liberer_lane_a_la_fin(job_id, lane))
    _VEILLEURS.add(t)
    t.add_done_callback(_VEILLEURS.discard)
    return t


def refus_script(sp: Path, root: Path, provenance: dict | None = None) -> str | None:
    """Motif de refus du script `sp` (chemin RESOLU), ou None s'il peut etre lance.

    Racines historiques : C:/tmp et la racine Nokido. 19/11 (decision owner, choix multiple « Etendre run_job a son
    worktree ») : un agent peut aussi lancer un script de SON worktree -- `nokido_worktrees/taches/<agent>_<id>/...` ou le
    worktree dedie `nokido_worktrees/<agent>/...`. Codex ne pouvait executer aucun test (shell interdit dans son worktree,
    run_job ferme a ce chemin) : ERR_INTERNAL, 88 369 jetons pour rien (job_be901266).
    Borne : CONTROL != OWNERSHIP. Le nom du dossier doit etre EXACTEMENT l'agent ou `<agent>_<suite>` ; un prefixe de nom
    n'est pas une identite, et sans identite d'appelant aucun worktree n'est ouvert.
    """
    def _sous(p: Path, base: Path) -> bool:
        return str(p) == str(base) or str(p).startswith(str(base) + os.sep)

    racine = Path(root).resolve()
    if _sous(sp, Path("C:/tmp").resolve()) or _sous(sp, racine):
        return None
    wt = (racine.parent / "nokido_worktrees").resolve()
    if _sous(sp, wt):
        agent = str((provenance or {}).get("LAFORGE_AGENT") or "").strip().lower()
        if agent.startswith("agt_"):
            agent = agent[4:]
        # 12/12 (decision owner « ACL + cablage ») : le worktree de CHANTIER declare (branche chantier/*) est celui de
        # l'owner -- son code se lance, sinon un chantier ne peut jamais tester ce qu'il ecrit. Un EXECUTEUR delegue
        # n'y a pas droit (CONTROL != OWNERSHIP) ; regle illisible = refus. Source unique : forge_worktree.
        try:
            from nokido_agent.tools import forge_worktree as _fwt
        except Exception:  # noqa: BLE001  # muet-ok : sans la regle, le chantier n'est pas reconnu -> refus ci-dessous
            _fwt = None
        if _fwt is not None and _fwt.racine_chantier_declare(sp) is not None:
            if agent and not _fwt.est_surface_executeur(agent):
                return None
            return ("script d'un worktree de chantier : reserve a l'owner, refuse a l'appelant %s (executeur ou "
                    "anonyme)" % (agent or "inconnu"))
        parties = sp.relative_to(wt).parts
        dossier = (parties[1] if parties[0] == "taches" and len(parties) > 2 else parties[0]).lower() if parties else ""
        if agent and dossier and (dossier == agent or dossier.startswith(agent + "_")):
            return None
        return ("script d'un worktree qui n'est pas celui de l'appelant (appelant=%s, worktree=%s) : "
                "un agent ne lance que le code de SON worktree" % (agent or "inconnu", dossier or "?"))
    return "script must be under C:/tmp or Nokido root"


_RE_REDIR = re.compile(r"^(?:\d*|&)>>?(.*)$")
_OPTS_CHEMIN_GIT = ("-C", "--git-dir", "--work-tree")


def _canon(p) -> str:
    return os.path.normcase(str(Path(p).resolve()))


def _est_absolu(s: str) -> bool:
    return bool(re.match(r"^[A-Za-z]:[\\/]", s)) or s.startswith(("/", "\\")) or Path(s).is_absolute()


def refus_arguments(sp: Path, script_args: str, provenance: dict | None) -> str | None:
    """Lot 2b (point owner 20/11 : « le cwd ne suffit pas comme garde »). Pour un DELEGUE (provenance portant
    LAFORGE_WORKTREE = racine de SON worktree) refuse : script hors worktree ; argument chemin absolu hors worktree ;
    `git -C|--git-dir|--work-tree <hors>` ; redirection `>`/`>>`/`2>` vers l'exterieur. L'owner (sans LAFORGE_WORKTREE)
    n'est pas affecte. Le motif nomme la regle et l'argument fautif.
    LIMITE : un script Python lance ouvre n'importe quel chemin a l'execution ; la frontiere restante est le compte du
    bac a sable (compte Windows de spawn_as_sandbox_detached), pas cette garde."""
    wt_brut = str((provenance or {}).get("LAFORGE_WORKTREE") or "").strip()
    if not wt_brut:
        return None
    try:
        wt = _canon(wt_brut)

        def dedans(c: str) -> bool:
            n = _canon(c)
            return n == wt or n.startswith(wt + os.sep)

        if not dedans(sp):
            return "run_job[script_hors_worktree] : %s hors du worktree %s, refus" % (sp, wt)
        import shlex
        toks = [t.strip("\"'") for t in shlex.split(script_args or "", posix=False)]
        base = Path(wt_brut)
        for i, t in enumerate(toks):
            m = _RE_REDIR.match(t)
            if m:
                cible = m.group(1) or (toks[i + 1] if i + 1 < len(toks) else "")
                cible = cible.strip("\"'")
                if cible and not dedans(cible if _est_absolu(cible) else str(base / cible)):
                    return "run_job[redirection_hors_worktree] : redirection vers %r hors du worktree, refus" % cible
                continue
            if t in _OPTS_CHEMIN_GIT and i + 1 < len(toks):
                v = toks[i + 1]
                if not dedans(v if _est_absolu(v) else str(base / v)):
                    return "run_job[git_C_hors_worktree] : `%s %s` hors du worktree, refus" % (t, v)
                continue
            for v in (t.split("=", 1)[1:] or [t]) if t.startswith("-") else [t]:
                if _est_absolu(v) and not dedans(v):
                    return "run_job[chemin_absolu_hors_worktree] : argument %r hors du worktree, refus" % v
    except Exception as e:  # noqa: BLE001 - illisible : refus (echec ferme)
        return "run_job[arguments_illisibles] : %s, refus" % type(e).__name__
    return None


def launch_job(script: str, online: bool = False, lane: str = "",
               rss_cap_mb: int | None = None, script_args: str = "",
               jeton_factory=None, provenance: dict | None = None) -> dict:
    """Lance `script` (.py) détaché. Retourne {ok, job_id, pid} ou {ok:False,error}.

    `script` doit être un .py existant sous C:/tmp ou la racine Nokido.
    `online=True` -> sandbox-online (réseau sortant), sinon offline.
    `script_args` : arguments CLI de la cible, chaîne style shell (parsée via
    shlex), symétrique de `trusted_script`. MANQUE MESURE 2026-08-20 : sans lui
    un `--once` était silencieusement perdu et un drain one-shot repartait en
    `daemon infini` — un job détaché qui ne peut PAS recevoir de mode ne peut
    pas non plus s'arrêter tout seul.
    """
    try:
        sp = Path(script).resolve()
    except Exception:
        return {"ok": False, "error": "bad script path"}
    root = _root()
    _motif = refus_script(sp, root, provenance)
    if _motif:
        return {"ok": False, "error": _motif}
    _motif = refus_arguments(sp, script_args, provenance)
    if _motif:
        return {"ok": False, "error": _motif}
    if not sp.is_file() or sp.suffix != ".py":
        return {"ok": False, "error": "script must be an existing .py file"}

    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    job_id = "job_" + uuid.uuid4().hex[:12]
    # Signature d'appartenance (decision owner 2026-08-21) : chaque spawn porte
    # run_id + service_id et s'inscrit au registre superviseur (pid+start_time).
    try:
        from nokido_agent.app.forge_process_identity import get_hub_run_id, record as _pid_record
        _rid = get_hub_run_id()
    except Exception:  # muet-ok : l'identite ne bloque jamais un spawn
        _rid, _pid_record = "", None
    _svc = "job." + sp.stem
    log_f = JOBS_DIR / f"{job_id}.log"
    err_f = JOBS_DIR / f"{job_id}.err"
    rc_f = JOBS_DIR / f"{job_id}.rc"
    wrap_f = JOBS_DIR / f"{job_id}_wrap.py"
    rec_f = JOBS_DIR / f"{job_id}.json"
    fin_f = JOBS_DIR / f"{job_id}.fin"
    py = sys.executable
    # Liste d'arguments : jamais de shell, donc pas d'injection possible ; shlex
    # respecte les guillemets pour les chemins à espaces (« Script python IA »).
    import shlex as _shlex

    try:
        _extra = _shlex.split(script_args or "")
    except ValueError as _e:
        return {"ok": False, "error": f"script_args illisible: {_e}"}
    # GARDE MEMOIRE (incident 2026-08-02) : le wrapper bornait la taille du LOG, mais
    # RIEN ne bornait la RAM. Un decoupeur en boucle a gonfle a 15 Go par URL, x12 ->
    # famine RAM, dwm.exe tue par l'iGPU (sa VRAM est prise dans la RAM), bureau fige,
    # redemarrage manuel de l'owner. Cap explicite > env LAFORGE_JOB_RSS_CAP_MB > 6000.
    rss_cap_mb = plafond_effectif(sp, rss_cap_mb)  # un job DECLARE leger est borne a sa declaration
    _cap_mb = int(rss_cap_mb) if rss_cap_mb else int(
        os.environ.get("LAFORGE_JOB_RSS_CAP_MB", "6000")
    )
    # Wrapper : exécute la cible + GARDE DE TAILLE sur le log. Mesure 2026-07-28 :
    # trois jobs ont ecrit 70 Go CHACUN (« SSH_HOST obligatoire » en boucle infinie,
    # stdout capture sans limite) -> 211 Go, disque plein, hub mort. Un log de job
    # legitime ne depasse jamais quelques Mo ; au-dela de LOG_CAP c'est une boucle
    # folle qu'on TUE au lieu de la laisser remplir le disque.
    wrap_f.write_text(
        "import subprocess, threading, os, time\n"
        "LOG_CAP = int(os.environ.get('LAFORGE_JOB_LOG_CAP_MB', '200')) * 1024 * 1024\n"
        f"RSS_CAP = {_cap_mb} * 1024 * 1024\n"
        "try:\n"
        "    import psutil\n"
        "except Exception:\n"
        "    psutil = None\n"
        "_tue = False\n"
        f"_log = r'{log_f}'\n"
        f"_err = r'{err_f}'\n"
        f"_rc = r'{rc_f}'\n"
        f"_fin = r'{fin_f}'\n"
        # L'enfant herite de l'env : le script du job peut emettre sa progression
        # (forge_job_progress.emit) sous SON id, jointe ensuite par read_job.
        f"os.environ['LAFORGE_JOB_ID'] = '{job_id}'\n"
        f"os.environ['NOKIDO_HUB_RUN_ID'] = '{_rid}'\n"
        f"os.environ['NOKIDO_SERVICE_ID'] = '{_svc}'\n"
        f"_p = subprocess.Popen([r'{py}', r'{sp}'] + {_extra!r})\n"
        "def _dire(_m):\n"
        "    # Le .err est le stderr HERITE du hub : l'ouvrir par chemin peut rendre\n"
        "    # PermissionError (mesure 2026-09-05, job_18467ae0f9a1). Le garde mourait\n"
        "    # la-dessus AVANT d'ecrire le .rc : job tue mais 'running' a vie, lane\n"
        "    # jamais relachee, motif perdu. sys.stderr d'abord, le chemin ensuite,\n"
        "    # et JAMAIS d'exception : un journal qui echoue ne desarme pas un garde.\n"
        "    import sys as _s\n"
        "    for _f in (lambda: (_s.stderr.write(_m), _s.stderr.flush()),\n"
        "               lambda: open(_err, 'a', encoding='utf-8').write(_m)):\n"
        "        try:\n"
        "            _f()\n"
        "            return\n"
        "        except Exception:\n"
        "            pass\n"
        # Dette D (2026-10-02) : le .fin dit POURQUOI le job a fini, a cote du .rc
        # qui ne dit que COMMENT. Observation seule ; ne leve jamais (meme regle que
        # `_dire`) : un capteur qui echoue ne change pas le sort du job.
        "def _noter_fin(_cause, _code):\n"
        "    try:\n"
        "        import json as _j\n"
        "        open(_fin, 'w', encoding='utf-8').write(_j.dumps(\n"
        "            {'cause': _cause, 'rc': _code, 'fin_le': time.time()}))\n"
        "    except Exception:\n"
        "        pass\n"
        "def _tuer_enfants():\n"
        # `Popen.kill()` ne tue que LE process vise : sous Windows un petit-enfant
        # ne recoit rien. Mesure 2026-09-13 : le pytest du lot pur (8,6 Go) a
        # SURVECU au kill de son wrapper (50 Mo) -- rc 137 ecrit, job compte mort,
        # memoire jamais rendue, et le run suivant demarre sur une machine deja
        # chargee. Le garde bornait la memoire sur le papier : il tuait le petit et
        # laissait le gros. Meme doctrine que `forge_job_stop._arreter_arbre`, qui
        # porte deja cette regle pour l'arret manuel : enfants d'abord, parent
        # ensuite. Ne leve JAMAIS : un garde ne se desarme pas sur l'echec de son
        # propre nettoyage (meme raison que `_dire`).
        "    if psutil is None:\n"
        "        return\n"
        "    try:\n"
        "        _enfants = psutil.Process(_p.pid).children(recursive=True)\n"
        "    except Exception:\n"
        "        return\n"
        "    for _c in _enfants:\n"
        "        try:\n"
        "            _c.kill()\n"
        "        except Exception:\n"
        "            pass\n"
        "def _guard():\n"
        "    global _tue\n"
        "    _dit = False\n"
        "    while _p.poll() is None:\n"
        "        try:\n"
        # ORDRE SANS COURSE (2026-10-02, CI de reference f340e9ca4) : _tue AVANT le kill (sinon
        # le thread principal, reveille par la mort du process, ecrivait SON rc), puis .fin et
        # motif AVANT le .rc -- le .rc est le signal de fin : un lecteur qui le voit doit deja
        # trouver la cause. Avant, read_job lisait « 137 sans motif » et figeait INCONNU.
        "            if os.path.exists(_log) and os.path.getsize(_log) > LOG_CAP:\n"
        "                _tue = True\n"
        "                _noter_fin('PLAFOND_LOG', 137)\n"
        "                _dire("
        "'\\n[job_runner] TUE : log > %d Mo (boucle probable)\\n' % (LOG_CAP // 1048576))\n"
        "                open(_rc, 'w').write('137')\n"
        "                _tuer_enfants()\n"
        "                _p.kill()\n"
        "                return\n"
        "        except Exception:\n"
        "            pass\n"
        "        if psutil is None:\n"
        "            if not _dit:\n"
        "                _dit = True\n"
        "                _dire("
        "'[job_runner] GARDE RSS INACTIF : psutil absent, ce job n est PAS borne en memoire\\n')\n"
        "        else:\n"
        "            try:\n"
        "                _pr = psutil.Process(_p.pid)\n"
        "                _rss = _pr.memory_info().rss\n"
        "                for _c in _pr.children(recursive=True):\n"
        "                    try:\n"
        "                        _rss += _c.memory_info().rss\n"
        "                    except Exception:\n"
        "                        pass\n"
        "                if _rss > RSS_CAP:\n"
        "                    _tue = True\n"
        "                    _noter_fin('PLAFOND_RSS', 137)\n"
        "                    _dire("
        "'\\n[job_runner] TUE : RSS %d Mo > cap %d Mo (fuite memoire)\\n'"
        " % (_rss // 1048576, RSS_CAP // 1048576))\n"
        "                    open(_rc, 'w').write('137')\n"
        "                    _tuer_enfants()\n"
        "                    _p.kill()\n"
        "                    return\n"
        "            except psutil.NoSuchProcess:\n"
        "                pass\n"
        "            except Exception as _e:\n"
        "                if not _dit:\n"
        "                    _dit = True\n"
        "                    _dire("
        "'[job_runner] GARDE RSS EN DEFAUT (%s) : memoire NON bornee\\n' % type(_e).__name__)\n"
        "        time.sleep(2)\n"
        "threading.Thread(target=_guard, daemon=True).start()\n"
        "rc = _p.wait()\n"
        # Le garde a deja ecrit 137 + le motif dans le .err : ne PAS l'ecraser par le
        # code de sortie du process tue (mesure 2026-08-02 : 1 sous Windows), sinon un
        # kill de regulation devient indistinguable d'une erreur applicative.
        "if not _tue:\n"
        "    _noter_fin('SORTIE', rc)\n"
        "    open(_rc, 'w').write(str(rc))\n",
        encoding="utf-8",
    )
    # Jeton de job : par l'ENVIRONNEMENT de l'enfant uniquement (jamais un fichier : tous les jobs
    # partagent le meme compte bac). Echec d'emission = job lance sans jeton, dit, jamais valeur.
    _env_extra = None
    if jeton_factory is not None:
        try:
            # 30/10 (owner, option B) : l'identite du job suit SON script (forge_oauth_route.IDENTITES_PAR_SCRIPT).
            # Fabrique ancienne sans `script` : jeton d'identite JOB, et c'est dit.
            try:
                _sujet = jeton_factory(job_id, script=str(script))
            except TypeError:
                import logging as _lg
                _lg.getLogger("Nokido.JobRunner").warning(
                    "fabrique de jeton sans parametre script : identite JOB par defaut")
                _sujet = jeton_factory(job_id)
            _env_extra = {"NOKIDO_JOB_SUBJECT_TOKEN": _sujet, "NOKIDO_JOB_ID": job_id}
        except Exception as _e:  # noqa: BLE001
            import logging as _lg
            _lg.getLogger("Nokido.JobRunner").warning(
                "jeton de job NON emis (%s) : le job tourne sans", type(_e).__name__)
    if provenance:
        _prov_filtre = {k: str(v) for k, v in provenance.items()
                        if k in ("LAFORGE_AGENT", "LAFORGE_AGENT_CHANNEL") and v}
        if _prov_filtre:
            _env_extra = {**(_env_extra or {}), **_prov_filtre}
    try:
        sys.path.insert(0, str(root))
        from nokido_agent.app.forge_sandbox_exec import spawn_as_sandbox_detached

        _kw = {"env_extra": _env_extra} if _env_extra else {}
        res = spawn_as_sandbox_detached(
            f'"{py}" "{wrap_f}"', str(log_f), str(err_f), online=online, **_kw
        )
    except Exception as e:
        return {"ok": False, "error": f"spawn failed: {str(e)[:200]}"}

    if _pid_record and res.get("pid"):
        _pid_record(res["pid"], _svc, extra={"job_id": job_id})
    rec = {
        "job_id": job_id,
        "hub_run_id": _rid,
        "script": str(sp),
        "online": online,
        "lane": lane or "",
        "rss_cap_mb": _cap_mb,
        "pid": res.get("pid"),
        "log": str(log_f),
        "rc_file": str(rc_f),
        "started": datetime.now().isoformat(),
        # 06/12 (critique externe P1, NR test_test_verified_recu_nr) : le code EXACT sous lequel le job a tourne ; un
        # recu TEST_VERIFIED n'est valable que si test et code n'ont pas change depuis ce SHA. None = illisible.
        "head_sha": _head_sha(root),
        "status": "running",
        # HAMILTON (19/10, carte AGY d50229242) : un job detache est admis heavy=True -> DIFFERABLE, decide cote hub ;
        # reconcile_jobs le lit (survivant sous saturation = A_SUSPENDRE, jamais de kill).
        "classe": "DIFFERABLE",
    }
    rec_f.write_text(json.dumps(rec), encoding="utf-8")
    return {"ok": True, "job_id": job_id, "pid": res.get("pid")}


def _head_sha(root) -> "str | None":
    """HEAD du depot au lancement d'un job ; None si illisible (jamais un SHA invente)."""
    import subprocess
    try:
        out = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(root), "rev-parse", "HEAD"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):  # muet-ok : None rendu, le recu sera refuse (illisible)
        return None
    sha = (out.stdout or "").strip()
    return sha if out.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", sha) else None


# ══ CAPTEUR DE FIN (dette D, bb:dette_D_sans_capteur_2026-09-20) ══════════════════════
# Mesure du 20/09 : 1705 fiches, AUCUNE ne portait `timed_out` -- un job tue par un delai
# ne se distinguait pas d'un job rouge, et la dette « timeout intermittent du bloc pur »
# n'avait aucun capteur. On OBSERVE (regle « observer avant d'enforcer ») : rien ici ne
# change le sort d'un job ; on lit ce qu'il a laisse (.rc, .fin, .err, .log, fiche).
#
# TROIS etats pour `timed_out`, jamais deux : VRAI (un delai a coupe le job, preuve a
# l'appui), FAUX (la fin est LISIBLE et ce n'est pas un delai), INCONNU (la fin est
# illisible, ou la cause est muette : un arret externe, un signal). Une fin qu'on ne sait
# pas lire n'est JAMAIS FAUX.
VRAI, FAUX, INCONNU = "VRAI", "FAUX", "INCONNU"
# Signatures d'un DELAI depasse, en liste BLANCHE. Les deux premieres sont celles de
# `tools/ci_local._MARQUEURS_TIMEOUT` (bandeau de pytest-timeout : `terminal.sep("+",
# title="Timeout")`) ; la troisieme, un `subprocess.run(timeout=...)` non rattrape. Un
# `TimeoutError` reseau n'en est PAS une : il ne dit pas que le JOB a depasse son budget.
MARQUEURS_DELAI = ("+++ Timeout +++", "Timeout ++++", "subprocess.TimeoutExpired")
# Marqueurs ecrits par le garde du wrapper (fiches anterieures au .fin).
_MARQUEURS_GARDE = (("TUE : RSS", "PLAFOND_RSS"), ("TUE : log >", "PLAFOND_LOG"))
# Fins Windows par arret force (STATUS_CONTROL_C_EXIT, arret de console) : un signal, pas
# une sortie choisie par le programme.
_ARRETS_WINDOWS = {3221225786: "STATUS_CONTROL_C_EXIT", 3221225725: "STATUS_STACK_OVERFLOW"}
_QUEUE_OCTETS = 65536


def _queue(chemin) -> str | None:
    """Les derniers 64 Ko d'un journal, ou None s'il est absent ou illisible."""
    try:
        with open(chemin, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - _QUEUE_OCTETS))
            return fh.read().decode("utf-8", errors="replace")
    except OSError:
        return None


def qualifier_fin(rec, jobs_dir=None) -> dict:
    """{timed_out, cause, rc, signal, preuve} d'une fiche de job. Pur : n'ecrit rien.

    Causes : NORMALE · ERREUR · DELAI · PLAFOND_RSS · PLAFOND_LOG · SIGNAL · ARRET_EXTERNE ·
    TUE_137 · EN_COURS · DISPARU · FICHE_ILLISIBLE · RC_ILLISIBLE · JOURNAL_ILLISIBLE.
    """
    def _r(t, cause, rc=None, signal=None, preuve=""):
        return {"timed_out": t, "cause": cause, "rc": rc, "signal": signal, "preuve": preuve}

    if not isinstance(rec, dict) or not rec.get("job_id"):
        return _r(INCONNU, "FICHE_ILLISIBLE", preuve="fiche absente, tronquee ou sans job_id")
    base = Path(jobs_dir) if jobs_dir is not None else JOBS_DIR
    jid = rec["job_id"]
    rc_f = Path(rec.get("rc_file") or base / f"{jid}.rc")
    log_f = Path(rec.get("log") or base / f"{jid}.log")
    err_f, fin_f = log_f.with_suffix(".err"), log_f.with_suffix(".fin")
    if rec.get("status") == "killed":
        # Arrete par kill_job : on sait QUI, pas POURQUOI (un agent peut arreter un job
        # trop long comme un job errone).
        return _r(INCONNU, "ARRET_EXTERNE", rc=137, preuve="status killed (kill_job)")
    if not rc_f.exists():
        if rec.get("status") == "dead":
            return _r(INCONNU, "DISPARU", preuve="aucun .rc et process absent (reconcilie)")
        if rec.get("status") not in (None, "running"):
            return _r(INCONNU, "RC_ILLISIBLE", preuve="fiche %r mais aucun .rc sur disque"
                      % rec.get("status"))
        return _r(INCONNU, "EN_COURS", preuve="aucun .rc : le job n'a pas fini")
    try:
        rc = int(rc_f.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return _r(INCONNU, "RC_ILLISIBLE", preuve="%s illisible ou tronque" % rc_f.name)
    try:
        fin = json.loads(fin_f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        fin = None  # muet-ok : fiches anterieures au .fin, on retombe sur l'.err
    if isinstance(fin, dict) and fin.get("cause") in ("PLAFOND_RSS", "PLAFOND_LOG"):
        return _r(FAUX, fin["cause"], rc=rc, preuve="%s (garde du wrapper)" % fin_f.name)
    err, log = _queue(err_f), _queue(log_f)
    if rc == 137 and not isinstance(fin, dict):
        for marque, cause in _MARQUEURS_GARDE:
            if err and marque in err:
                return _r(FAUX, cause, rc=rc, preuve="%r dans %s" % (marque, err_f.name))
    if rc == 0:
        return _r(FAUX, "NORMALE", rc=0, preuve="rc 0")
    if err is None and log is None:
        return _r(INCONNU, "JOURNAL_ILLISIBLE", rc=rc,
                  preuve="rc %s mais ni .err ni .log lisibles : la cause ne se voit pas" % rc)
    for marque in MARQUEURS_DELAI:
        for nom, texte in ((err_f.name, err), (log_f.name, log)):
            if texte and marque in texte:
                return _r(VRAI, "DELAI", rc=rc, preuve="%r dans %s" % (marque, nom))
    if rc < 0:
        return _r(INCONNU, "SIGNAL", rc=rc, signal=-rc, preuve="tue par le signal %d" % -rc)
    if rc in _ARRETS_WINDOWS:
        return _r(INCONNU, "SIGNAL", rc=rc, signal=_ARRETS_WINDOWS[rc], preuve=_ARRETS_WINDOWS[rc])
    if rc == 137:
        return _r(INCONNU, "TUE_137", rc=rc, preuve="rc 137 sans motif du garde ni du lanceur")
    return _r(FAUX, "ERREUR", rc=rc, preuve="rc %s, aucune signature de delai" % rc)


def _annoter(rec: dict) -> dict:
    """Pose `timed_out` et `fin` sur la fiche (en memoire) pour une fin CONSTATEE."""
    f = qualifier_fin(rec)
    if f["cause"] not in ("EN_COURS",):
        rec["timed_out"] = f["timed_out"]
        rec["fin"] = f
    return f


def annoter_fiches(apply: bool = False, jobs_dir=None) -> dict:
    """Rattrapage : pose `timed_out` + `fin` sur les fiches TERMINEES qui ne l'ont pas.

    A blanc par defaut. Ne touche qu'aux fiches lisibles ; une fiche illisible est COMPTEE
    (INCONNU), jamais reecrite."""
    base = Path(jobs_dir) if jobs_dir is not None else JOBS_DIR
    out = {"vues": 0, "annotees": 0, "illisibles": 0, "en_cours": 0, "applique": apply,
           "par_cause": {}}
    for rec_f in sorted(base.glob("*.json")):
        out["vues"] += 1
        try:
            rec = json.loads(rec_f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out["illisibles"] += 1
            continue
        if "timed_out" in rec:
            continue
        f = qualifier_fin(rec, base)
        if f["cause"] == "EN_COURS":
            out["en_cours"] += 1
            continue
        out["par_cause"][f["cause"]] = out["par_cause"].get(f["cause"], 0) + 1
        out["annotees"] += 1
        if apply:
            rec["timed_out"], rec["fin"] = f["timed_out"], f
            try:
                rec_f.write_text(json.dumps(rec), encoding="utf-8")
            except OSError:
                out.setdefault("ecritures_refusees", []).append(rec_f.name)
    return out


def compteur_timeouts(n: int = 20, script: str | None = None, jobs_dir=None) -> dict:
    """Timeouts des N DERNIERS jobs de chaque script (fenetre, jamais une moyenne depuis
    toujours : un vieux timeout ne doit ni diluer ni masquer le present).

    Rend {script: {jobs, VRAI, FAUX, INCONNU, taux}} ; `taux` = VRAI / (VRAI + FAUX), None
    si rien n'est lisible -- les INCONNU ne sont ni des timeouts ni des fins propres.
    Les fiches illisibles sont comptees a part (elles n'ont pas de script lisible)."""
    base = Path(jobs_dir) if jobs_dir is not None else JOBS_DIR
    par_script: dict = {}
    illisibles = 0
    for rec_f in base.glob("*.json"):
        try:
            rec = json.loads(rec_f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            illisibles += 1
            continue
        nom = Path(str(rec.get("script") or "?")).stem
        if script and nom != script:
            continue
        f = rec.get("fin") if isinstance(rec.get("fin"), dict) else qualifier_fin(rec, base)
        if f.get("cause") == "EN_COURS":
            continue
        par_script.setdefault(nom, []).append((str(rec.get("started") or ""), f["timed_out"]))
    out = {}
    for nom, lignes in sorted(par_script.items()):
        fenetre = sorted(lignes, reverse=True)[:max(1, int(n))]
        c = {VRAI: 0, FAUX: 0, INCONNU: 0}
        for _, t in fenetre:
            c[t if t in c else INCONNU] += 1
        lisibles = c[VRAI] + c[FAUX]
        out[nom] = {"jobs": len(fenetre), **c,
                    "taux": round(c[VRAI] / lisibles, 3) if lisibles else None}
    return {"fenetre": int(n), "scripts": out, "fiches_illisibles": illisibles}


def read_job(job_id: str, tail: int = 4000) -> dict:
    """État d'un job : {ok, status(running|done), rc, pid, log_tail, started}.

    Idempotent, lit l'état disque -> sert de mécanisme de reprise (poll).
    """
    if not job_id or "/" in job_id or "\\" in job_id:
        return {"ok": False, "error": "bad job_id"}
    rec_f = JOBS_DIR / f"{job_id}.json"
    if not rec_f.exists():
        return {"ok": False, "error": "unknown job_id"}
    try:
        rec = json.loads(rec_f.read_text(encoding="utf-8"))
    except Exception:
        return {"ok": False, "error": "corrupt job record"}
    rc_f = Path(rec.get("rc_file", ""))
    log_f = Path(rec.get("log", ""))
    rc = None
    status = rec.get("status", "running")
    if rc_f.exists():
        status = "done"
        try:
            rc = int(rc_f.read_text(encoding="utf-8").strip())
        except Exception:
            rc = -1
        # PERSISTER la reconciliation. Mesure 2026-08-02 : le statut n'etait corrige
        # qu'en MEMOIRE, donc la fiche gardait `running` a vie — 51 fiches en cours
        # alors que leur `.rc` etait deja sur le disque. Tout ce qui balaye le dossier
        # (inventaires, audits) lisait un registre faux, et seul qui appelait read_job
        # voyait juste.
        # Une fin lue INCONNU peut l'avoir ete trop tot (avant le .fin) : on la requalifie au
        # lieu de figer le premier verdict ; VRAI et FAUX, eux, sont acquis.
        if rec.get("status") == "running" or rec.get("timed_out") in (None, INCONNU):
            if rec.get("status") == "running":
                rec["status"] = "done"
                rec["rc"] = rc
            _annoter(rec)
            try:
                rec_f.write_text(json.dumps(rec), encoding="utf-8")
            except OSError:  # muet-ok: lire un statut ne doit pas echouer sur une ecriture
                pass
    if rec.get("status") == "killed":
        status = "killed"
    # Un `running` sans rc_file dont le PID n'existe plus est un MENSONGE de
    # fiche (mesure 2026-08-21 : job tue par le restart du hub -> fiche
    # `running` a vie, lecteur induit en erreur). On le dit : `dead`.
    if status == "running":
        try:
            import psutil  # noqa: PLC0415
            if rec.get("pid") and not psutil.pid_exists(int(rec["pid"])):
                status = "dead"
        except Exception:  # muet-ok: enrichissement best-effort, jamais bloquant
            pass
    out = ""
    if log_f.exists():
        try:
            out = log_f.read_text(encoding="utf-8", errors="replace")[-tail:]
        except Exception:
            out = ""
    # STDERR du job (2026-10-13, owner : « capte-le et branche-le »). Un Traceback part sur `.err`, pas dans le
    # `.log` : job_status rendait rc=1 avec un log_tail VIDE, la cause etant ailleurs sur le disque.
    err_f = log_f.with_suffix(".err") if str(log_f) else None
    err = ""
    if err_f is not None and err_f.exists():
        try:
            err = err_f.read_text(encoding="utf-8", errors="replace")[-tail:]
        except OSError as e:
            err = "(.err ILLISIBLE : %s)" % type(e).__name__
    # Jointure PROGRESSION (forge_job_progress) : la barre vit dans un etat
    # partage dedie ; la joindre ici donne la MEME verite a tous les clients
    # (Claude/Gemini/Codex/Web) sans canal ni polling supplementaire.
    progress = None
    try:
        import sys as _s
        _tools = str(Path(__file__).resolve().parent.parent / "tools")
        if _tools not in _s.path:
            _s.path.insert(0, _tools)
        from nokido_agent.tools.forge_job_progress import read as _jp_read  # noqa: PLC0415
        progress = _jp_read(job_id)
    except Exception:  # muet-ok: enrichissement best-effort, jamais bloquant
        pass
    return {
        "ok": True,
        "job_id": job_id,
        "status": status,
        "rc": rc,
        "pid": rec.get("pid"),
        "started": rec.get("started"),
        "log_tail": out,
        "err_tail": err,
        "err_fichier": str(err_f) if err_f is not None else None,
        "progress": progress,
        "timed_out": rec.get("timed_out", INCONNU),
        "fin": rec.get("fin"),
    }


def reconcilier_au_boot() -> dict:
    """Reconciliation appliquee au DEMARRAGE du hub (derogation owner 19/10, spec Hamilton RED_4).

    Lancee dans un thread par nokido_hub.main : ne leve jamais -- un boot ne casse pas pour un bilan, et un bilan
    rate se DIT (`ok: False`, `erreur`). Rend le resume de reconcile_jobs(apply=True), sans le detail par fiche.
    """
    import logging as _lg

    try:
        r = reconcile_jobs(apply=True)
    except Exception as e:  # noqa: BLE001 - le boot continue, l'echec est rendu et journalise
        _lg.getLogger("Nokido.JobRunner").warning("reconciliation au boot ECHEC : %s", e)
        return {"ok": False, "erreur": "%s: %s" % (type(e).__name__, str(e)[:200])}
    resume = {k: v for k, v in r.items() if k != "details"}
    resume["ok"] = True
    # 19/10 (relecture pair_0891188ab09db024) : `details` retire, une ecriture refusee ou une lane non rendue
    # disparaissait du bilan -- elle y reste, nommee.
    resume["incidents"] = [d for d in r.get("details", [])
                           if d.get("ECRITURE_REFUSEE") or d.get("lane_release_error")]
    resume["a_suspendre_fiches"] = [d["fiche"] for d in r.get("details", []) if d.get("verdict") == "A_SUSPENDRE"]
    _lg.getLogger("Nokido.JobRunner").info("reconciliation au boot : %s", resume)
    return resume


def reconcile_jobs(apply: bool = False) -> dict:
    """Reconcilie les fiches de job avec le REEL. Ne supprime JAMAIS une fiche.

    Mesure 2026-08-02 : 51 fiches annoncaient `running`, la plupart avec leur `.rc`
    deja sur le disque — `read_job` corrigeait en memoire sans reecrire, et rien ne
    balayait le dossier.

    Trois etats, jamais deux : `done` (rc present), `dead` (pas de rc et le process
    n'est plus la), `indetermine` (on n'a PAS PU regarder — psutil absent, fiche
    illisible, process opaque). Un pid qui « existe » ne prouve rien : apres un
    redemarrage il est RECYCLE, donc on compare la naissance du process a la date de
    la fiche. Un job `dead` rend aussi sa lane, sinon le bail reste orphelin 2 h.
    """
    try:
        import psutil
    except Exception:
        psutil = None
    out: dict = {"vus": 0, "done": 0, "dead": 0, "vivants": 0, "indetermine": 0, "a_suspendre": 0,
                 "psutil_dispo": psutil is not None, "applique": apply, "details": []}
    sature: list = []  # HAMILTON RED_4 : mesure prise une fois, au premier DIFFERABLE vivant
    for rec_f in sorted(JOBS_DIR.glob("*.json")):
        out["vus"] += 1
        try:
            rec = json.loads(rec_f.read_text(encoding="utf-8"))
        except Exception:
            out["indetermine"] += 1
            out["details"].append({"fiche": rec_f.name, "verdict": "indetermine",
                                   "raison": "fiche illisible"})
            continue
        if rec.get("status") != "running":
            continue
        job_id = rec.get("job_id") or rec_f.stem
        rc_f = Path(rec.get("rc_file") or str(JOBS_DIR / f"{job_id}.rc"))
        if rc_f.exists():
            try:
                rec["rc"] = int(rc_f.read_text(encoding="utf-8").strip())
            except Exception:
                rec["rc"] = -1
            verdict, raison = "done", "rc=%s sur disque" % rec["rc"]
        elif psutil is None:
            out["indetermine"] += 1
            out["details"].append({"fiche": rec_f.name, "verdict": "indetermine",
                                   "raison": "psutil absent : vitalite non observable"})
            continue
        else:
            pid = rec.get("pid")
            vivant = "indetermine"
            try:
                if pid:
                    proc = psutil.Process(int(pid))
                    ref = None
                    try:
                        if rec.get("started"):
                            ref = datetime.fromisoformat(rec["started"]).timestamp()
                    except Exception:
                        ref = None
                    if ref is None:
                        ref = rec_f.stat().st_mtime
                    # ne APRES la fiche = pid RECYCLE par l'OS, ce n'est pas notre job
                    vivant = proc.create_time() <= ref + 60
                else:
                    vivant = False
            except psutil.NoSuchProcess:
                vivant = False
            except Exception as e:
                out["details"].append({"fiche": rec_f.name, "verdict": "indetermine",
                                       "raison": "process opaque (%s)" % type(e).__name__})
                out["indetermine"] += 1
                continue
            if vivant is True:
                out["vivants"] += 1
                # Survivant DIFFERABLE sous saturation = SIGNALE A_SUSPENDRE (owner 16/10 : suspension, jamais kill).
                # Mesure indisponible = saturation pour le seul DIFFERABLE ; classe absente = NORMAL, intact.
                if str(rec.get("classe") or "").upper() == "DIFFERABLE":
                    if not sature:
                        try:
                            # etat_ressources : MESURE SANS EFFET (19/10, relecture pair_0891188ab09db024) --
                            # check_ressources evincait (_try_reserve) et journalisait un refus, meme au boot.
                            from nokido_agent.app.forge_lane_admission import etat_ressources
                            er = etat_ressources(heavy=True) or {}
                            sature.append((er.get("sature") is not False, er.get("motif") or "mesure indisponible"))
                        except Exception as e:  # noqa: BLE001 - doctrine du doute : le differable ne passe pas
                            sature.append((True, "mesure indisponible (%s)" % type(e).__name__))
                    if sature[0][0]:
                        out["a_suspendre"] += 1
                        out["details"].append({"fiche": rec_f.name, "verdict": "A_SUSPENDRE",
                                               "motif": sature[0][1], "pid": pid})
                continue
            verdict, raison = "dead", "aucun rc, et le process n'est plus la (ou pid recycle)"
        rec["status"] = verdict
        rec["reconcilie_le"] = datetime.now().isoformat()
        rec["reconcilie_raison"] = raison
        _annoter(rec)
        out[verdict] += 1
        detail = {"fiche": rec_f.name, "verdict": verdict, "raison": raison}
        out["details"].append(detail)
        if apply:
            try:
                rec_f.write_text(json.dumps(rec), encoding="utf-8")
            except OSError as e:
                detail["ECRITURE_REFUSEE"] = type(e).__name__
                continue
            if verdict == "dead" and rec.get("lane"):
                try:
                    app_dir = str(_root() / "app")
                    if app_dir not in sys.path:
                        sys.path.insert(0, app_dir)
                    from nokido_agent.app.forge_lane_admission import release

                    release(rec["lane"], job_id)
                    detail["lane_liberee"] = rec["lane"]
                except Exception as e:
                    detail["lane_release_error"] = type(e).__name__
    return out


def kill_job(job_id: str, force: bool = False) -> dict:
    """Arrete un job detache DEPUIS LE HUB — son ancetre, seul compte qui le
    peut (AccessDenied mesure sous 4 formes cote clients, blocker SSoT).

    Reutilise tools/forge_job_stop.stop_job (gardes d'identification, arbre
    enfants PUIS wrapper), puis repare les deux mensonges connus post-kill :
    - fiche status=killed + rc 137 -> read_job cesse de dire 'running' ;
    - lane d'admission liberee -> pas de bail orphelin (TTL 2 h sinon).
    """
    if not job_id or "/" in job_id or "\\" in job_id:
        return {"ok": False, "error": "bad job_id"}
    tools_dir = str(_root() / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    try:
        from nokido_agent.tools.forge_job_stop import stop_job
    except Exception as e:
        return {"ok": False, "error": f"import forge_job_stop: {str(e)[:160]}"}
    res = stop_job(job_id, kill=True, force=force)
    rec_f = JOBS_DIR / f"{job_id}.json"
    rec: dict = {}
    try:
        if rec_f.exists():
            rec = json.loads(rec_f.read_text(encoding="utf-8"))
    except Exception:
        rec = {}
    if res.get("ok"):
        rc_f = Path(rec.get("rc_file") or str(JOBS_DIR / f"{job_id}.rc"))
        try:
            if not rc_f.exists():
                rc_f.write_text("137", encoding="utf-8")
        except Exception as e:
            res["rc_write_error"] = str(e)[:120]
        if rec:
            rec["status"] = "killed"
            rec["killed_at"] = datetime.now().isoformat()
            _annoter(rec)
            try:
                rec_f.write_text(json.dumps(rec), encoding="utf-8")
            except Exception as e:
                res["record_write_error"] = str(e)[:120]
        lane = rec.get("lane") or ""
        if lane:
            try:
                from nokido_agent.app.forge_lane_admission import release

                release(lane, job_id)
                res["lane_released"] = lane
            except Exception as e:
                res["lane_release_error"] = str(e)[:120]
    return res


def _main(argv=None) -> int:
    """CLI : `--timeouts` (compteur fenetre) et `--annoter` (rattrapage, a blanc par defaut)."""
    import argparse

    ap = argparse.ArgumentParser(description="Fiches de jobs detaches : capteur de fin")
    ap.add_argument("--timeouts", action="store_true", help="timeouts des N derniers jobs par script")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--script", default=None)
    ap.add_argument("--annoter", action="store_true", help="poser timed_out/fin sur les fiches finies")
    ap.add_argument("--appliquer", action="store_true", help="avec --annoter : ecrire (sinon a blanc)")
    a = ap.parse_args(argv)
    if a.annoter:
        r = annoter_fiches(apply=a.appliquer)
    else:
        r = compteur_timeouts(n=a.n, script=a.script)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
