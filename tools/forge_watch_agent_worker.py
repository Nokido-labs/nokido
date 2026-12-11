"""
forge_watch_agent_worker.py — daemon supervisor pour la veille active.

Wraps `ChainExecutor.execute_pending()` dans un loop poll. Pick tous les
nodes pending de `agent_chain_nodes` (créés par `forge_watch_agent.create_job`)
et les drive séquentiellement étape par étape.

Architecture :
  client (Claude/Gemini/skill) → push_job via /api/watch/create
                              → INSERT watch_jobs + agent_chain_nodes (status=pending)
  ce daemon                   → poll all 30s, exécute chaque node
                              → ingest RAG, store biblio_raw
  client (au besoin)          → poll /api/watch/status/<chain_id>

Ségrégation organes : le daemon ne pilote pas le client. Le client n'orchestre
pas la veille. La queue SQLite (agent_chain_nodes) = membrane découplée.
Heartbeat sandbox/watch_agent_worker.heartbeat lu par supervisor.

Cf [[roadmap-supervisor-autodiagnostic]] pour la future surface métrique.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

# stdout/stderr UTF-8 forcé : évite UnicodeEncodeError cp1252 sur les logs
# (incident 2026-06-02 : caractère '→' -> fatal 'charmap' codec, worker mort).
# Couvre TOUS les chemins de lancement (service, run_job, manuel), au-delà de
# PYTHONIOENCODING/PYTHONUTF8 qui ne sont pas garantis selon le launcher.
# JAMAIS sous pytest : reconfigurer le flux de CAPTURE le referme pour les tests
# suivants du meme worker xdist (mesure 2026-09-04). Le worker reel, lui, en a
# besoin -- d'ou la garde plutot que la suppression.
if "pytest" not in sys.modules:
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_watch_agent_worker.py', 45, exc_info=True)

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
sys.path.insert(0, str(APP))
# 27/10 : lance PAR CHEMIN (superviseur), sys.path[0] = tools/ -> `nokido_agent` introuvable, crash en boucle,
# 8 chaines de veille restees pending sans consommateur. La racine resout l'espace de noms.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nokido_agent.app.forge_chain_executor import ChainExecutor  # noqa: E402
from nokido_agent.app.forge_heartbeat import Cadence, beat_daemon  # noqa: E402

DB = ROOT / "RAG" / "embeddings.db"
SANDBOX = ROOT / "sandbox"
HEARTBEAT = SANDBOX / "watch_agent_worker.heartbeat"
INTERVAL_S = 30
# 03/12 (owner : « le rythme du pouls est trop lent ! », « caler le pouls sur les ticks ») : le pouls ne bat plus
# seulement en fin de tour (premier tour long apres relance = pouls vieux de 5646 s, processus vivant). Il suit
# `forge_heartbeat.Cadence` : tick du COEUR, `travail_en_cours` declare a l'entree en travail. Jamais de timer propre
# (doctrine 03/09 : « sept pacemakers qui derivent »).
NOM_POULS = "watch_agent_worker"  # -> sandbox/watch_agent_worker.heartbeat, lu par le superviseur

_STOP = False


def _ts() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _log(msg: str) -> None:
    print(f"[{_ts()}] watch_worker: {msg}", flush=True)


def _heartbeat(state: dict) -> None:
    """Chemin UNIQUE des pouls (beat_daemon : atomique, perfusion du coeur), plus d'ecriture maison."""
    beat_daemon(NOM_POULS, **state)


def _cadence() -> Cadence:
    """Tick du coeur ; le travail (execute_pending) est du toutes les INTERVAL_S secondes."""
    return Cadence(NOM_POULS, cycle_s=INTERVAL_S)


def _queue_stats() -> dict:
    """Snapshot état queue agent_chain_nodes pour heartbeat."""
    try:
        conn = sqlite3.connect(str(DB), timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            rows = conn.execute(
                "SELECT status, COUNT(*) FROM agent_chain_nodes GROUP BY status"
            ).fetchall()
            by_status = {s: c for s, c in rows}
            pending_chains = conn.execute(
                "SELECT COUNT(DISTINCT chain_id) FROM agent_chain_nodes WHERE status='pending'"
            ).fetchone()[0]
            return {"by_status": by_status, "pending_chains": pending_chains}
        finally:
            conn.close()
    except Exception as e:
        return {"error": str(e)[:200]}


def _handle_signal(signum, _frame):
    global _STOP
    _STOP = True
    _log(f"signal {signum} reçu -> stop demandé")


def _check_deps() -> dict:
    """Healthcheck deps optionnelles (searxng, ollama). Log warning si down,
    PAS de crash : pipeline degrade gracieusement (search renvoie [], LLM
    fallback Groq, etc)."""
    import urllib.request as _ur

    out = {}
    for name, url in (
        ("searxng", "http://127.0.0.1:8080/"),
        ("ollama", "http://127.0.0.1:11434/api/version"),
    ):
        try:
            with _ur.urlopen(url, timeout=3) as _:
                out[name] = "ok"
        except Exception as e:
            out[name] = f"DOWN ({type(e).__name__})"
            _log(f"WARN dep {name} down: pipeline degradera ce step (continue)")
    return out


# SANTE DU WORKER et CAPACITE DE VEILLE sont deux choses distinctes, et les
# confondre a une consequence precise : le daemon ecrivait `health: ok` des lors
# que `execute_pending` n'avait pas leve, moteur de recherche a terre ou non.
# Pire, mesure 2026-08-30 : `_check_deps` n'etait appele QU'UNE FOIS, au demarrage
# de la boucle. Une dependance tombee APRES le boot n'etait donc jamais revue, et
# le worker pouvait tourner des jours en se declarant sain. On mesure desormais a
# intervalle borne, et on publie la capacite A COTE de la sante, jamais dedans.
_CAP_INTERVALLE_S = 300
_cap_dernier_ts = 0.0
_cap_etat: dict = {"capacite": "inconnue", "deps": {}}


def _capacite_veille(force: bool = False) -> dict:
    """Etat des dependances de veille, re-mesure au plus toutes les 5 minutes.

    TROIS etats, jamais deux : `complete` (toutes joignables), `reduite` (au moins
    une a terre) et `inconnue` (jamais mesuree). Une capacite qu'on n'a pas pu
    mesurer n'est pas une capacite intacte.

    `reduite` et non `aveugle` : SearXNG a terre, `_call_search` interroge encore
    l'academique OpenAlex/arXiv, qui ne depend pas de Docker. La veille voit moins,
    elle ne cesse pas de voir -- c'est cette nuance qui interdit de bloquer la
    chaine des qu'une dependance tombe.
    """
    global _cap_dernier_ts, _cap_etat
    if force or (time.time() - _cap_dernier_ts) >= _CAP_INTERVALLE_S:
        deps = _check_deps()
        _cap_dernier_ts = time.time()
        _cap_etat = {
            "capacite": "complete" if all(v == "ok" for v in deps.values()) else "reduite",
            "deps": deps,
        }
    return {**_cap_etat,
            "capacite_mesuree_il_y_a_s": round(time.time() - _cap_dernier_ts, 1)}


# ── DIGESTION NOCTURNE PAR L'ORGANE (decision owner 2026-12-03) ─────────────────────────────
# Mesure : 51 veilles ingere_non_digere, digestion avancee UNIQUEMENT par des lots manuels. La
# nuit (phase circadienne NREM1/NREM3/REM), le worker joue lui-meme un lot DETERMINISTE (sans LLM,
# doctrine du 30/11 : jamais « completed » sur un retour LLM) : candidats puis promotion, sous
# admission CPU/RAM fail-closed, au plus une fois par periode. NR :
# tests/nr/test_digestion_nocturne_worker_nr.py.
DIGESTION_NUIT_LIMITE = int(os.environ.get("LAFORGE_DIGESTION_NUIT_LIMITE", "4"))
DIGESTION_NUIT_PERIODE_S = float(os.environ.get("LAFORGE_DIGESTION_NUIT_PERIODE_S", 3600))
_PHASES_NUIT = ("NREM1", "NREM3", "REM")


def _marque_digestion() -> Path:
    return Path(__file__).resolve().parent.parent / "sandbox" / "digestion_nocturne.last"


def _phase_nuit(now=None):
    """True/False selon la phase circadienne ; None si ILLISIBLE (aucun lot alors)."""
    try:
        from nokido_agent.app.forge_circadian import current_phase
        ph = current_phase(now)
        return str(getattr(ph, "value", ph)) in _PHASES_NUIT
    except Exception:  # noqa: BLE001 - illisible = PHASE_ILLISIBLE, rendu par l'appelant
        return None


def _admission_lourde() -> dict:
    from nokido_agent.app.forge_lane_admission import admettre_tache_lourde
    return admettre_tache_lourde(True)


def _candidats_deterministes(limite: int) -> dict:
    from nokido_agent.app.forge_watch_agent import candidat_deterministe, vague_candidats
    r = vague_candidats(limite=limite, candidat_fn=candidat_deterministe)
    bilan: dict = {}
    for x in r.get("resultats") or ():
        bilan[x.get("statut")] = bilan.get(x.get("statut"), 0) + 1
    bilan["ecartes"] = len(r.get("ecartes") or ())
    return bilan


def _promouvoir(limite: int) -> dict:
    try:
        from nokido_agent.tools.forge_veille_redigerer import promouvoir_derniers
    except ImportError:
        from forge_veille_redigerer import promouvoir_derniers  # lance depuis tools/
    return promouvoir_derniers(limite=limite, imprimer=lambda *_a, **_k: None)


def _tick_digestion_nocturne(now=None, nuit_fn=None, admission_fn=None, candidats_fn=None,
                             promouvoir_fn=None, marque=None) -> dict:
    nuit = (nuit_fn or _phase_nuit)(now)
    if nuit is not True:
        return {"etat": "JOUR" if nuit is False else "PHASE_ILLISIBLE"}
    m = marque or _marque_digestion()
    t = time.time()
    try:
        if t - m.stat().st_mtime < DIGESTION_NUIT_PERIODE_S:
            return {"etat": "REFRACTAIRE"}
    except FileNotFoundError:
        pass  # muet-ok : aucune digestion nocturne encore jouee
    except OSError as e:
        return {"etat": "ILLISIBLE", "motif": "marque %s" % type(e).__name__}
    adm = (admission_fn or _admission_lourde)() or {}
    if not adm.get("admit"):
        return {"etat": "DIFFERE", "motif": str(adm.get("motif"))}
    # La marque precede le lot : un lot qui casse ne se rejoue pas a chaque tour de boucle.
    m.parent.mkdir(parents=True, exist_ok=True)
    m.write_text(str(t), encoding="utf-8")
    res: dict = {"etat": "FAIT"}
    try:
        res["candidats"] = (candidats_fn or _candidats_deterministes)(DIGESTION_NUIT_LIMITE)
    except Exception as e:  # noqa: BLE001 - nomme, et la promotion des candidats deja faits continue
        res["candidats"] = "ERREUR %s: %s" % (type(e).__name__, str(e)[:160])
    try:
        res["promotion"] = (promouvoir_fn or _promouvoir)(DIGESTION_NUIT_LIMITE)
    except Exception as e:  # noqa: BLE001
        res["promotion"] = "ERREUR %s: %s" % (type(e).__name__, str(e)[:160])
    return res


# 04/12 (owner : « go rattrape toutes les veilles depuis mars », NR test_rattrapage_veilles_depuis_nr) : le rattrapage
# est une DEMANDE durable (sandbox/veille_rattrapage.wanted, {"depuis": "AAAA-MM-JJ"}), deroulee par l'organe dans la
# tache de fond deja en place (a2b0304d7), jour compris, sous admission lourde : brouillons -> candidats (tri
# deterministe + escalade LLM, vague idempotente 303e5bc56) -> promotion. Un lot sans aucun progres = TERMINE.
RATTRAPAGE_PERIODE_S = 300
RATTRAPAGE_LIMITE = 20


def _flag_rattrapage() -> Path:
    return Path(__file__).resolve().parent.parent / "sandbox" / "veille_rattrapage.wanted"


# 05/12 soir (owner « intention par drapeau de service » ; NR test_rattrapage_tient_intention_veille_nr) : le delestage
# RAM du superviseur a endormi ce worker en plein lot (laforge-master.log 22:25:43) -- un service sans port n'avait
# aucune intention. Le worker TIENT veille.wanted (proxy_deno/core/supervisor_intention.ts SERVICE_INTENT, TTL 900 s)
# tant que le rattrapage est demande, a chaque etape et a chaque element d'un lot ; il le REND au rattrapage TERMINE.
_intention_courante: "Path | None" = None


def _tenir_intention() -> None:
    p = _intention_courante
    if p is None:
        return
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(str(time.time()), encoding="utf-8")
    except OSError as e:
        _log("intention veille ILLISIBLE (%s) : le superviseur peut endormir le lot" % type(e).__name__)


def _etape_brouillons(depuis: str, limite: int) -> dict:
    from nokido_agent.app import forge_watch_agent as W
    _tenir_intention()
    # 05/12 soir (critique ChatGPT P1) : renouvelee a CHAQUE veille, un lot long depassait le bail de 900 s
    r = W.redigerer_ingeres(limite=limite, depuis=depuis, apres_chacun=lambda: _tenir_intention())
    if r.get("refus"):
        raise RuntimeError("refus garde RAG : %s" % str(r["refus"])[:160])
    return {"faits": len(r.get("regeneres") or ()), "echecs": len(r.get("echecs") or ()),
            "echecs_ids": [e.get("job_id") for e in (r.get("echecs") or ())][:10]}


def _etape_candidats(depuis: str, limite: int) -> dict:
    from nokido_agent.app import forge_watch_agent as W
    def _candidat_tenu(*a, **k):  # chaque tri rafraichit l'intention
        _tenir_intention()
        return W.candidat_deterministe(*a, **k)

    def _escalade_tenue(*a, **k):  # 05/12 soir (critique P1) : l'escalade grand modele aussi
        _tenir_intention()
        return W._escalade_llm_defaut(*a, **k)
    r = W.vague_candidats(limite=limite, candidat_fn=_candidat_tenu, escalade_fn=_escalade_tenue, depuis=depuis)
    bilan: dict = {"faits": len(r.get("resultats") or ())}
    for x in r.get("resultats") or ():
        bilan[x.get("statut")] = bilan.get(x.get("statut"), 0) + 1
        esc = (x.get("escalade") or {}).get("statut")
        if esc:
            bilan["escalade_" + str(esc)] = bilan.get("escalade_" + str(esc), 0) + 1
    # 05/12 soir (critique : motifs perdus au journal) : les ecartes sont comptes PAR MOTIF
    motifs: dict = {}
    for e in r.get("ecartes") or ():
        motifs[e.get("motif")] = motifs.get(e.get("motif"), 0) + 1
    if motifs:
        bilan["ecartes"] = motifs
    return bilan


def _restants_rattrapage(depuis: str):
    """05/12 soir (critique ChatGPT P0, NR test_rattrapage_cycle_de_vie_nr) : lecture AUTORITAIRE de la file avant tout
    TERMINE -> [(job_id, motif)] des veilles rattrapables SANS disposition terminale, ou None si illisible. Disposition
    terminale = tri terminal (ECARTE_PAR_TRI) ou voie 2 ; tout le reste (sans brouillon, analyse attendue, analyse
    faite non promue) reste DU."""
    try:
        from nokido_agent.app import forge_watch_agent as W
        racine = W._racine_depot()
        rep = racine / "docs" / "veilles" / "brouillons"
        rep_cand = racine / "docs" / "veilles" / "candidats"
        c = W._get_conn()
        try:
            rows = W.veilles_rattrapables(c, depuis, racine=racine)
        finally:
            c.close()
        out = []
        for jid, theme in rows:
            if W._RE_VOIE2.search(theme or ""):
                continue
            fichiers = sorted(rep.glob(f"brouillon_{jid}_*.md"), key=lambda p: p.stat().st_mtime) if rep.is_dir() \
                else []
            if not fichiers:
                out.append((jid, "SANS_BROUILLON"))
                continue
            etat = W._etat_analyse(rep_cand, fichiers[-1])
            if etat == "ECARTE_PAR_TRI":
                continue
            out.append((jid, etat or "SANS_CANDIDAT"))
        return out
    except Exception as e:  # noqa: BLE001 - file illisible : jamais TERMINE sur une incertitude
        _log("rattrapage : file ILLISIBLE (%s: %s)" % (type(e).__name__, str(e)[:120]))
        return None


def _etape_promotion(depuis: str, limite: int) -> dict:
    try:
        from nokido_agent.tools.forge_veille_redigerer import promouvoir_derniers
    except ImportError:
        from forge_veille_redigerer import promouvoir_derniers  # lance depuis tools/
    _tenir_intention()
    # 06/12 (critique : motifs de refus perdus ; canari 3 INCOMPLET sans raison lisible) : chaque ligne de l'organe
    # est journalisee en plus de tenir l'intention
    def _imprimer(*a, **_k):
        _tenir_intention()
        _log(("promotion : " + " ".join(str(x) for x in a))[:400])
    compte = promouvoir_derniers(limite=limite, imprimer=_imprimer, depuis=depuis) or {}
    # 06/12 (choix owner « commit + signal ») : une fiche promue non commitee est invisible au RAG (POST_COMMIT)
    from nokido_agent.app import forge_watch_agent as W
    # 07/12 (choix owner « Lien retour ») : la canonique apprend ses versions ; rattrape les paires anterieures
    try:
        lr = W.poser_liens_retour_manquants()
        if lr.get("POSE") or lr.get("ILLISIBLE"):
            _log("promotion : liens retour poses %s ; illisibles %s" % (lr.get("POSE"), lr.get("ILLISIBLE")))
    except Exception as exc:  # noqa: BLE001 - la promotion reste faite ; l'echec est dit
        _log("promotion : liens retour ILLISIBLE (%s: %s)" % (type(exc).__name__, str(exc)[:120]))
    nc = W.fiches_non_commitees()
    if nc:
        _log("promotion : %d fiche(s) promue(s) NON commitee(s), invisibles au RAG : %s" % (len(nc), ", ".join(nc[:5])))
    return {"faits": sum(n for s, n in compte.items() if str(s).upper().startswith("PROMU")), **compte,
            "fiches_non_commitees": len(nc) if nc is not None else "ILLISIBLE"}


def _etape_calibration(depuis: str, limite: int) -> dict:
    """06/12 (critique ChatGPT P2 ; NR test_calibration_tri_nr) : une veille ecartee_par_tri relue par un grand modele
    par lot, echantillon borne (W.CALIBRATION_CIBLE). Une MESURE : jamais comptee comme progres du lot."""
    from nokido_agent.app import forge_watch_agent as W
    _tenir_intention()
    r = W.calibrer_tri(n=1) or {}
    _log(("calibration du tri : " + json.dumps(r, ensure_ascii=False))[:400])
    return r


_ETAPES_RATTRAPAGE = (("brouillons", _etape_brouillons), ("candidats", _etape_candidats),
                      ("promotion", _etape_promotion), ("calibration", _etape_calibration))


def _tick_rattrapage(flag=None, marque=None, admission_fn=None, etapes=None, limite: int = RATTRAPAGE_LIMITE,
                     restants_fn=None) -> dict:
    f = flag or _flag_rattrapage()
    if not f.exists():
        return {"etat": "AUCUNE_DEMANDE"}
    try:
        demande = json.loads(f.read_text(encoding="utf-8") or "{}")
        depuis = str(demande.get("depuis") or "")
        # 05/12 soir (canari, owner « suspendre, corriger, canari ») : la demande peut borner le lot
        if demande.get("limite"):
            limite = max(1, int(demande["limite"]))
    except (OSError, ValueError, TypeError) as e:
        return {"etat": "ILLISIBLE", "motif": "demande %s" % type(e).__name__}
    if not depuis:
        return {"etat": "ILLISIBLE", "motif": "demande sans 'depuis'"}
    global _intention_courante
    _intention_courante = f.with_name("veille.wanted")  # a cote de la demande (sandbox/ en vrai, tmp en test)
    _tenir_intention()  # demande durable = intention, meme entre deux lots
    m = marque or f.with_suffix(".last")
    t = time.time()
    try:
        if t - m.stat().st_mtime < RATTRAPAGE_PERIODE_S:
            return {"etat": "REFRACTAIRE"}
    except FileNotFoundError:
        pass  # muet-ok : premier lot du rattrapage
    except OSError as e:
        return {"etat": "ILLISIBLE", "motif": "marque %s" % type(e).__name__}
    adm = (admission_fn or _admission_lourde)() or {}
    if not adm.get("admit"):
        return {"etat": "DIFFERE", "motif": str(adm.get("motif"))}
    m.parent.mkdir(parents=True, exist_ok=True)
    m.write_text(str(t), encoding="utf-8")  # la marque precede le lot : un lot qui casse ne se rejoue pas en boucle
    res: dict = {"etat": "EN_COURS", "depuis": depuis}
    progres = 0
    erreur = False
    table = etapes if etapes is not None else dict(_ETAPES_RATTRAPAGE)
    for nom in ("brouillons", "candidats", "promotion", "calibration"):
        fn = table.get(nom)
        if fn is None:
            continue
        try:
            r = fn(depuis, limite) or {}
            res[nom] = r
            if nom != "calibration":  # une mesure n'est pas un progres : sans cela, le TERMINE n'arrivait jamais
                progres += int(r.get("faits") or 0)
        except Exception as e:  # noqa: BLE001 - nomme ; les etapes suivantes continuent
            erreur = True
            res[nom] = "ERREUR %s: %s" % (type(e).__name__, str(e)[:160])
    restants = None
    if progres == 0 and not erreur and table:
        # 05/12 soir (critique ChatGPT P0, NR test_rattrapage_cycle_de_vie_nr) : « aucun progres » ne prouve pas « tout
        # est fait ». La file est RELUE ; des veilles sans disposition terminale (ou une file illisible) = BLOQUE, la
        # demande est gardee et les restants sont nommes.
        restants = (restants_fn or _restants_rattrapage)(depuis)
        if restants is None or restants:
            res["etat"] = "BLOQUE"
            res["restants"] = None if restants is None else len(restants)
            res["exemples"] = (restants or [])[:10]
    if progres == 0 and not erreur and table and restants == []:
        f.unlink(missing_ok=True)
        res["etat"] = "TERMINE"
        try:  # ce qu'on reveille, on le rend : plus de rattrapage, plus d'intention
            _intention_courante.unlink(missing_ok=True)
        except OSError as e:
            _log("intention veille non rendue (%s) : expire seule apres 900 s" % type(e).__name__)
        _intention_courante = None
    else:
        _tenir_intention()
    return res


def _tick_de_fond(now=None) -> dict:
    """Tache de fond du worker : digestion nocturne, puis lot de rattrapage s'il est demande."""
    res = _tick_digestion_nocturne(now)
    try:
        res["rattrapage"] = _tick_rattrapage()
    except Exception as e:  # noqa: BLE001
        res["rattrapage"] = {"etat": "ERREUR", "motif": "%s: %s" % (type(e).__name__, str(e)[:160])}
    # 05/12 soir (NR test_promotion_saute_candidats_mecaniques_nr) : le bilan d'un lot n'etait JAMAIS journalise --
    # 48 candidats, 0 fiche, cause invisible. Un lot joue (ou en erreur) se dit ; pas de bruit entre deux lots.
    if (res.get("rattrapage") or {}).get("etat") not in ("AUCUNE_DEMANDE", "REFRACTAIRE"):
        _log("rattrapage : %s" % json.dumps(res["rattrapage"], ensure_ascii=False, default=str)[:900])
    return res


async def _travailler_en_battant(cad, coro):
    """Attend `coro` par tranches d'UN tick du coeur et bat entre deux (Cadence.pouls_de_tick) : un tour long ne fige
    plus le pouls (owner 03/12). Pas de thread : une boucle asyncio bloquee n'emet rien, le blocage reste visible."""
    travail = asyncio.ensure_future(coro)
    while not travail.done():
        await asyncio.wait({travail}, timeout=max(0.01, float(cad.tick_s)))
        if not travail.done():
            cad.pouls_de_tick()
    return await travail


def _relever_digestion(tache) -> None:
    """Journalise l'issue d'un lot de digestion termine ; une erreur ne remonte jamais dans la boucle de veille."""
    try:
        dig = tache.result()
        if isinstance(dig, dict) and dig.get("etat") in ("FAIT", "ILLISIBLE"):
            _log(f"digestion nocturne : {dig}")
        rat = dig.get("rattrapage") if isinstance(dig, dict) else None
        if isinstance(rat, dict) and rat.get("etat") not in (None, "AUCUNE_DEMANDE", "REFRACTAIRE"):
            _log(f"rattrapage veilles : {rat}")
    except Exception as e:  # noqa: BLE001 - la digestion ne tue jamais la boucle de veille
        _log(f"digestion nocturne KO: {type(e).__name__}: {e}")


def _lancer_digestion(tache, tick_fn=None):
    """03/12 (owner : « le travail nocturne ne doit pas empecher le travail diurne ! ») : la digestion tourne en
    TACHE DE FOND, un seul lot a la fois ; la boucle de veille n'attend jamais qu'elle finisse."""
    if tache is not None and not tache.done():
        return tache
    if tache is not None:
        _relever_digestion(tache)
    return asyncio.ensure_future(asyncio.to_thread(tick_fn or _tick_de_fond))


async def _loop():
    executor = ChainExecutor(db_path=DB)
    cap = _capacite_veille(force=True)
    _log(f"watch_agent_worker UP — interval {INTERVAL_S}s, db={DB}, "
         f"capacite={cap['capacite']} deps={cap['deps']}")
    cad = _cadence()
    digestion = None
    iter_ = 0
    while not _STOP:
        try:
            import sys
            sys.path.insert(0, "app")
            from nokido_agent.app.forge_endocrine_system import should_pause_worker
            if should_pause_worker("forge_watch_agent_worker", "background"):
                # En pause, le pouls continue au tick du coeur : pause != mort.
                await asyncio.to_thread(cad.dormir, lambda: _STOP)
                continue
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_watch_agent_worker.py', 177, exc_info=True)
        if cad.tour():  # declare travail_en_cours et bat AVANT le travail : occupe != fige
            iter_ += 1
            stats_before = _queue_stats()
            t0 = time.time()
            try:
                await _travailler_en_battant(cad, executor.execute_pending())
                elapsed = time.time() - t0
                stats_after = _queue_stats()
                cad.cycle_termine(
                    ok=True,
                    iter=iter_,
                    elapsed_s=round(elapsed, 2),
                    before=stats_before,
                    after=stats_after,
                    # SANTE DU WORKER : la boucle a tourne, `execute_pending` n'a
                    # pas leve. Ne dit RIEN de ce que la veille peut voir.
                    health="ok",
                    # CAPACITE DE VEILLE : publiee a cote, jamais fondue dedans.
                    **_capacite_veille(),
                )
                # Log seulement si quelque chose a bougé
                if stats_before.get("by_status") != stats_after.get("by_status"):
                    _log(f"iter={iter_} elapsed={elapsed:.1f}s queue={stats_after}")
            except Exception as e:
                _log(f"execute_pending failed iter={iter_}: {e}")
                cad.cycle_termine(ok=False, iter=iter_, health="degraded", error=str(e)[:200], **_capacite_veille())
        digestion = _lancer_digestion(digestion)
        # Pouls de fin de tick puis attente d'UN tick du coeur (interruptible par SIGTERM).
        await asyncio.to_thread(cad.dormir, lambda: _STOP)
    _log("loop stop")


def main() -> int:
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    try:
        asyncio.run(_loop())
        return 0
    except KeyboardInterrupt:
        _log("KeyboardInterrupt")
        return 0
    except Exception as e:
        _log(f"fatal: {e}")
        _heartbeat({"health": "crit", "fatal": str(e)[:300]})
        return 1


if __name__ == "__main__":
    sys.exit(main())
