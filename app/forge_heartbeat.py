# -*- coding: utf-8 -*-
"""
FORGE INTELLIGENCE v3 [GREEN]
DATE:2026-03-25 | VER:v_batch_forge_heartbeat
#FORGE:[score:80|agent:batch-hd-injector|temp:0.00|risk:0.30|ast:KO|test:KO|lint:KO|color:GREEN|attempt:1]
CONTRAINTE: header HD batch — statut initial
"""
from __future__ import annotations
__FORGE_COLOR__ = "GREEN"
__FORGE_TAGS__ = (
    "#FORGE:[score:80|agent:batch-hd-injector|temp:0.00|risk:0.30|ast:KO|test:KO|lint:KO|color:GREEN|attempt:1]"
)
"""
forge_heartbeat.py v2 — Heartbeat temps réel via live_bridge
============================================================
Architecture :
  - beat()         → live_bridge.json_set() — mmap, <50µs, zéro disque
  - read_heartbeat → live_bridge.json_get() — mmap, <50µs
  - heartbeat.json → écrit en background (thread daemon), jamais sur le hot path
  - _rag_stats     → forge_db persistante (pas de connect/close)

Plus aucun sqlite3.connect() ni fichier I/O sur le thread MCP stdio.
"""


import json
import logging
import os
import time
import threading
from pathlib import Path

logger = logging.getLogger("Nokido.Heartbeat")

_ROOT = Path(__file__).resolve().parent.parent
_HB_PATH = _ROOT / "sandbox" / "heartbeat.json"
_STATE_PATH = _ROOT / "sandbox" / "bridge_state.json"
_LOCK = threading.Lock()

STALE_THRESHOLD_SEC = 60


# ── Helpers légers ────────────────────────────────────────────────────────────


# HEAD du depot lu au PREMIER pouls du process (~ demarrage) ; [] = pas encore lu, [None] = ILLISIBLE.
_GIT_HEAD_DEMARRAGE: list = []


def _git_head(racine) -> "str | None":
    """sha12 du commit HEAD lu dans `.git` SANS subprocess (depot, ou sous-module `gitdir:`), None si ILLISIBLE --
    jamais une chaine vide. Aucun lecteur equivalent au depot (forge_retrieval_sweep git_head, 06/12)."""
    try:
        g = racine / ".git"
        if g.is_file():
            t = g.read_text(encoding="utf-8").strip()
            if not t.startswith("gitdir:"):
                return None
            g = (racine / t.split(":", 1)[1].strip()).resolve()
        head = (g / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref:"):
            return head[:12] or None
        ref = head.split(":", 1)[1].strip()
        if (g / ref).exists():
            return (g / ref).read_text(encoding="utf-8").strip()[:12] or None
        for ligne in (g / "packed-refs").read_text(encoding="utf-8").splitlines():
            if ligne.endswith(" " + ref):
                return ligne.split(" ", 1)[0][:12] or None
        return None
    except OSError:
        return None


def _identite_du_code() -> dict:
    """06/12 (5e critique ChatGPT item 5, NR test_pouls_identite_du_code_nr) : QUEL code bat. Cinq keepers seulement
    fusionnaient forge_code_identity.fields() ; les autres daemons (WatchAgent compris) ne disaient pas quel code ils
    executaient -- « committe » et « execute » restaient indiscernables (REQUESTED != ACHIEVED). Script principal :
    code_sha (au demarrage), code_sha_now, code_stale (None = ILLISIBLE). git_head_demarrage : HEAD au premier pouls,
    APPROXIMATION du commit charge (un module importe plus tard peut differer) ; code_sha fait foi pour le script."""
    import sys as _sys

    if not _GIT_HEAD_DEMARRAGE:
        _GIT_HEAD_DEMARRAGE.append(_git_head(_ROOT))
    out = {"git_head_demarrage": _GIT_HEAD_DEMARRAGE[0]}
    main = getattr(_sys.modules.get("__main__"), "__file__", None)
    if main:
        from nokido_agent.tools.forge_code_identity import fields

        out.update(fields(main))
        out["code_fichier"] = os.path.basename(str(main))
    return out


def beat_daemon(name: str, **extra) -> bool:
    """Pouls d'un DAEMON (distinct du heartbeat mmap du bridge MCP ci-dessous).

    Ecrit `sandbox/<name>.heartbeat`, le format que lit le superviseur via la clef
    `heartbeat` de services.toml et que scrute `forge_health_diagnostic`.

    POURQUOI ICI. Recensement du 2026-07-28 : **39 modules** avaient chacun
    reimplemente ce geste (`_heartbeat`, `_write_heartbeat`, `write_heartbeat`,
    `_save_heartbeat`...). Onze daemons SANS PORT n'en avaient aucun — leur mort est
    donc totalement silencieuse, et c'est exactement ainsi que le daemon epistemique
    a pu mourir 13 h sans temoin le meme jour. Ajouter onze implementations de plus
    aurait porte le total a cinquante : on cable sur UN seul chemin.

    A appeler APRES un cycle reussi, jamais au demarrage : le pouls doit attester du
    TRAVAIL, pas de la simple existence. Un daemon vivant mais incapable de faire son
    tour doit voir son pouls geler, pour que le superviseur le releve.

    Ne leve jamais : un pouls qui casse son porteur serait pire que pas de pouls.
    """
    try:
        p = _ROOT / "sandbox" / ("%s.heartbeat" % name)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "pid": os.getpid()}
        # PERFUSION (owner 18/11, « un battement de coeur n'est jamais aussi lent », « synchro entre LLM ») : le pouls
        # de chaque organe EST l'onde du coeur. Inventaire job_12f604429482 : 10 pouls sur 73 portaient tick_coeur
        # (Cadence), aucun executeur de modele. Lu EN DIRECT (forge_cardiac_node.phase_courante, interoception) ; une
        # Cadence qui porte deja le sien le garde ; le coeur ne se lit pas lui-meme ; coeur illisible = aucun champ.
        if name != "cardiac_node" and "tick_coeur" not in extra:
            try:
                from nokido_agent.app.forge_cardiac_node import phase_courante

                payload.update(phase_courante())
            except Exception:  # noqa: BLE001
                pass  # muet-ok : un coeur illisible ne coute jamais le pouls de l'organe perfuse
        # IDENTITE DU CODE (NR test_pouls_identite_du_code_nr) : un keeper qui porte deja la sienne la garde ;
        # identite illisible = DITE, jamais un pouls perdu.
        try:
            if "code_sha" not in extra:
                payload.update(_identite_du_code())
            elif "git_head_demarrage" not in extra:
                if not _GIT_HEAD_DEMARRAGE:
                    _GIT_HEAD_DEMARRAGE.append(_git_head(_ROOT))
                payload["git_head_demarrage"] = _GIT_HEAD_DEMARRAGE[0]
        except Exception as exc:  # noqa: BLE001
            payload["identite_code"] = "ILLISIBLE %s" % type(exc).__name__
        payload.update(extra)
        # `default=str` : plusieurs implementations maison serialisaient ainsi, et
        # leurs charges portent des valeurs non JSON (dates, objets). Sans lui, la
        # migration vers ce chemin unique ferait lever `json.dumps`, donc `return
        # False`, donc un pouls PERDU EN SILENCE — le superviseur y lirait une mort.
        # Le canon doit accepter ce que les variantes acceptaient, sinon centraliser
        # degrade.
        texte = json.dumps(payload, ensure_ascii=False, default=str)
        # ATOMIQUE (19/10, CI de reference e6642dcf1) : write_text tronque PUIS ecrit -- un lecteur concurrent lisait
        # un pouls VIDE (JSONDecodeError), qu'un superviseur lirait comme une mort. Cible tenue par un lecteur
        # (partage refuse sous Windows) : ecriture directe, comme avant -- jamais un pouls perdu.
        tmp = p.with_name("%s.%d.tmp" % (p.name, os.getpid()))
        try:
            tmp.write_text(texte, encoding="utf-8")
            for _essai in range(5):
                try:
                    os.replace(tmp, p)
                    break
                except PermissionError:
                    # 20/10 (CI de reference 63a63a812) : partage refuse quelques ms par un lecteur ou l'antivirus --
                    # REESSAYER avant le repli qui tronque ; un pouls vide se lit comme une mort
                    time.sleep(0.01 * (_essai + 1))
            else:
                raise PermissionError("replace du pouls refuse 5 fois")
        except OSError:
            p.write_text(texte, encoding="utf-8")
            try:
                tmp.unlink()
            except OSError:  # le temporaire n'existait pas ou reste tenu ; le pouls, lui, est ecrit
                logging.getLogger(__name__).debug("temporaire de pouls non retire (%s)", tmp, exc_info=True)
        # CONSTATER l'emission. Ce point est le chemin UNIQUE d'ecriture des pouls
        # (39 reimplementations unifiees ici le 2026-07-28), donc l'instrumenter rend
        # mesurable la famille ENTIERE — la ou l'analyse statique ne voit qu'un nom
        # DYNAMIQUE et fabrique des artefacts (`s.heartbeat`, mesure 2026-09-04).
        #
        # Try IMBRIQUE et non partage avec l'ecriture : une base de couplage
        # verrouillee ne doit pas faire echouer le pouls, ce qui se lirait comme une
        # MORT. La sonde ne met jamais son porteur en peril.
        try:
            from nokido_agent.app.forge_signal_coupling import emit_signal

            emit_signal("%s.heartbeat" % name, emitter="forge_heartbeat.beat_daemon")
        except Exception:  # noqa: BLE001 - muet-ok : sonde, jamais un porteur
            pass
        return True
    except Exception:  # noqa: BLE001
        return False


def demarrer_pouls_service_http(nom: str, url: str, intervalle_s: float | None = None,
                                timeout_s: float = 5.0, arret=None):
    """Pouls d'un SERVEUR HTTP, atteste par le fait qu'il SERT. Rend le thread.

    `beat_daemon` demande de battre APRES un cycle reussi, jamais au demarrage. Un
    serveur n'a pas de cycle : il attend des requetes. Deux facons de rater ce contrat :

    - battre a chaque requete recue -> un serveur SANS TRAFIC voit son pouls geler, et
      le superviseur lit une mort la ou il n'y a qu'un silence de l'utilisateur ;
    - battre depuis une boucle qui ne verifie rien -> on atteste l'EXISTENCE du process,
      pas sa capacite. C'est « SIGNAL != PREUVE DE VIE » : le pouls d'un serveur dont la
      boucle est bloquee continuerait, et couvrirait exactement la panne qu'on veut voir.

    D'ou cette forme : un fil de fond interroge le serveur sur SA propre URL et ne bat
    que si la reponse arrive. Le pouls atteste donc le chemin complet (boucle vivante +
    port accepte + reponse produite), c'est-a-dire l'APPLICATIF, pas seulement le
    TRANSPORT. Si le serveur se fige, la sonde echoue, le pouls GELE, le superviseur
    releve — ce qui est le comportement voulu.

    Le fil est `daemon` : il n'empeche jamais l'arret du porteur. Il ne leve jamais, et
    une sonde en echec est SILENCIEUSE par construction (c'est l'absence de battement
    qui parle, pas un journal).

    `arret` (threading.Event, optionnel) arrete le fil. Mesure 2026-10-13 : sans lui, les
    fils des tests survivaient a leur test ; un fil qui sondait un port LIBRE finissait par
    toucher un serveur d'un autre test sur ce port recycle, et battait avec le VRAI
    `beat_daemon` -- des organes « temoin_vivant/mort/exception » apparaissaient au corps
    comme censes tourner. En production, None = boucle a vie (inchange).

    `intervalle_s=None` (defaut, owner 2026-10-13 : « cadence coherente avec un rythme
    cardiaque ») : le pouls SUIT LE COEUR -- la periode est relue au noeud sinusal a chaque
    tour (`Cadence._accorder`), rythme d'echappement s'il se tait, et le battement DIT s'il
    etait perfuse (`rythme`, `tick_coeur`). Une montre propre a cet organe serait un
    pacemaker de plus ; un intervalle explicite reste possible (tests).
    """
    import threading as _th
    import urllib.request as _u

    _stop = arret if arret is not None else _th.Event()
    _cad = Cadence(nom, cycle_s=0) if intervalle_s is None else None

    def _boucle() -> None:
        while not _stop.is_set():
            perfusion = {}
            if _cad is not None:
                _cad._accorder()
                perfusion = {"rythme": _cad.rythme, "tick_coeur": _cad.tick_coeur, "tick_s": _cad.tick_s}
            try:
                requete = _u.Request(url, method="GET")
                with _u.urlopen(requete, timeout=timeout_s) as r:
                    # On ne rapatrie pas le corps : certaines pages pesent des dizaines
                    # de Ko et ce fil tourne en permanence. Le statut suffit a prouver
                    # que la reponse a ete PRODUITE.
                    if 200 <= r.status < 500:
                        beat_daemon(nom, sonde=url, statut=r.status, **perfusion)
            except Exception:  # noqa: BLE001 — muet-ok : l'absence de pouls EST le signal
                pass
            _stop.wait(max(5.0, _cad.tick_s if _cad is not None else float(intervalle_s)))

    fil = _th.Thread(target=_boucle, name="pouls-%s" % nom, daemon=True)
    fil.start()
    return fil


# Periode du RYTHME D'ECHAPPEMENT, utilisee UNIQUEMENT quand le noeud sinusal
# (`forge_cardiac_node`) est muet ou illisible. En physiologie, le noeud
# auriculo-ventriculaire prend le relais quand le sinusal defaille, a une frequence
# plus basse : le corps ralentit, il ne s'arrete pas. Reste SOUS le plus court seuil
# du superviseur (90 s, tier `fast`), sinon la defaillance du coeur ferait declarer
# figes tous les organes qu'il perfusait.
ECHAPPEMENT_S = 45


# --- E-003 (matrice bus) : LECTEUR UNIQUE des pouls `sandbox/*.heartbeat` ------------------------------------------
# Etude docs/gouvernance/ETUDE_E003_LECTEUR_UNIQUE_POULS_2026-12-16.md : 13 lecteurs, chacun son parseur et ses seuils.
# Ici les FAITS et un statut canon ; un consommateur garde sa politique (fenetre de cycle long) mais ne parse plus.
# Ecart assume a l'etude (constitution STALE != DEAD) : l'age seul ne rend jamais DEAD, DEAD = pid PROUVE mort.
POULS_FRESH_S = 300.0
POULS_OK_S = 3600.0


def _pid_vivant(pid) -> bool | None:
    """True/False prouve par psutil ; None si illisible (pas de preuve, ni de vie ni de mort)."""
    try:
        import psutil

        return bool(psutil.pid_exists(int(pid)))
    except Exception:  # noqa: BLE001 - muet-ok : None EST le signal « illisible », rendu a l'appelant
        return None


def lire_pouls(nom: str) -> dict:
    """Lit `sandbox/<nom>.heartbeat`. Rend {nom, present, lisible, ts, age_s, pid, pid_vivant, statut, contenu}.

    statut : FRESH (< 300 s) | OK (< 3600 s) | STALE | DEAD (pid PROUVE mort) | UNKNOWN (absent ou illisible)."""
    f = _ROOT / "sandbox" / ("%s.heartbeat" % nom)
    r = {"nom": nom, "present": f.exists(), "lisible": False, "ts": None, "age_s": None, "pid": None,
         "pid_vivant": None, "statut": "UNKNOWN", "contenu": None}
    if not r["present"]:
        return r
    try:
        contenu = json.loads(f.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - muet-ok : illisible rendu explicitement (lisible=False, UNKNOWN)
        return r
    if not isinstance(contenu, dict):
        return r
    ts = None
    for cle in ("ts", "ts_unix", "timestamp"):
        v = contenu.get(cle)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            ts = float(v)
            break
        if isinstance(v, str) and v:
            # L'ECRIVAIN canonique (beat_daemon) date en ISO LOCAL "%Y-%m-%dT%H:%M:%S" : le lecteur canonique doit
            # le lire, sinon tout pouls du canon serait UNKNOWN (trou trouve par le NR E-002 de NEMOTRON, 16/12).
            try:
                from datetime import datetime as _dt
                d = _dt.fromisoformat(v.replace("Z", "+00:00"))
                ts = d.timestamp()  # naive = heure locale, comme l'ecrit beat_daemon
                break
            except ValueError:  # muet-ok : ts non ISO -> cle suivante ; aucun ts = lisible=False rendu (UNKNOWN)
                continue
    r["contenu"] = contenu
    if ts is None:
        return r
    r.update(lisible=True, ts=ts, age_s=max(0.0, time.time() - ts), pid=contenu.get("pid"))
    if r["pid"] is not None:
        r["pid_vivant"] = _pid_vivant(r["pid"])
    if r["pid_vivant"] is False:
        r["statut"] = "DEAD"
    elif r["age_s"] < POULS_FRESH_S:
        r["statut"] = "FRESH"
    elif r["age_s"] < POULS_OK_S:
        r["statut"] = "OK"
    else:
        r["statut"] = "STALE"
    return r


def lire_tous() -> list[dict]:
    """Tous les pouls du bac, par le lecteur unique."""
    return [lire_pouls(f.name[: -len(".heartbeat")]) for f in sorted((_ROOT / "sandbox").glob("*.heartbeat"))]


class Cadence:
    """Horloge d'un daemon : un TICK court porte le POULS, le travail lourd se
    declenche tous les N ticks.

    POURQUOI CETTE CLASSE (owner, 2026-09-03). Un daemon dont le cycle dure 6 h et
    qui ne bat qu'en fin de cycle cree DEUX temporalites : un metabolisme reel et un
    signe de vie beaucoup plus rare. Le superviseur, qui juge a 600 s, le declare
    fige et le relance -- mesure du jour : 765 relances de `forge_hebbian_linker`,
    2377 sorties de process, un organe qui refaisait son travail toutes les DIX
    MINUTES au lieu de quatre fois par jour et n'a jamais atteint la fin d'une
    attente. Les 6 h sont un rythme de MAINTENANCE, pas un rythme cardiaque.

    CE QU'ON NE CASSE PAS, et c'est le point delicat. La doctrine de `beat_daemon`
    (2026-07-28) dit : battre APRES un cycle reussi, jamais au demarrage, pour qu'un
    daemon incapable de faire son tour voie son pouls geler. Elle a raison, et elle
    n'est pas contournee ici : le pouls est emis a la FIN du tick, donc un travail
    qui bloque ou qui plante interrompt bien le pouls. Ce qu'elle ne pouvait pas
    exprimer, c'est qu'un cycle plus long que le seuil rend sa regle intenable.

    On separe donc DEUX signaux, plutot que d'en surcharger un seul -- la lecon
    `llama.wanted`, ou un drapeau disait a la fois « on me demande » et « je suis
    vivant », et produisait les deux pannes opposees :

      tick            -> LIVENESS : je tourne. Consomme par le superviseur.
      dernier_cycle_* -> PROGRESSION : mon travail avance. Consomme par le
                         diagnostic de sante, qui peut signaler un cycle en retard
                         SANS faire tuer l'organe.

    Usage :
        cad = Cadence("hebbian_linker", cycle_s=21600)
        while True:
            if cad.tour():                 # True quand le cycle est du
                out = run_cycle()
                cad.cycle_termine(resume=out)
            cad.dormir()                   # emet le pouls, puis attend un tick
    """

    def __init__(self, nom: str, cycle_s: float, echappement_s: float = ECHAPPEMENT_S, reprendre: bool = True) -> None:
        self.nom = nom
        self.cycle_s = max(0.0, float(cycle_s))
        # Periode de SECOURS. La periode NORMALE n'est pas ici : elle est imposee par
        # le coeur, lue a chaque tour. Un organe qui fixerait sa propre cadence serait
        # un pacemaker de plus -- c'est exactement ce qu'on retire.
        self.echappement_s = max(1.0, min(float(echappement_s),
                                          self.cycle_s or float(echappement_s)))
        self.tick_s = self.echappement_s      # derniere periode effectivement suivie
        self.tick = 0
        self.rythme = "inconnu"               # sinusal | echappement
        self.tick_coeur = None                # temps biologique commun, quand il existe
        self._du = True          # le premier tour travaille, comme avant
        self._pas_avant: float | None = None  # premier cycle differe (`differer`), sans progression fabriquee
        self._dernier_cycle_ts: float | None = None
        self._dernier_cycle_ok: bool | None = None
        self._travail_depuis: float | None = None
        self._extra: dict = {}
        if reprendre and self.cycle_s:
            self._reprendre_dernier_cycle()

    def _reprendre_dernier_cycle(self) -> None:
        """Au demarrage, relit le dernier cycle REUSSI publie dans `sandbox/<nom>.heartbeat`.

        31/10 : un daemon mis en sommeil par le delestage (RAM) puis reveille refaisait un cycle COMPLET -- NokidoRSSWatcher
        a 09:21, 09:35, 09:55 pour un intervalle de 360 min (reseau, ingestion, lecture du coffre) ; hebbian_linker et
        skill_curator idem. Un cycle reussi plus recent que `cycle_s` est REPRIS (ce n'est pas une progression fabriquee :
        il a eu lieu) ; un cycle echoue, absent ou illisible laisse le premier tour travailler, comme avant."""
        try:
            d = json.loads((_ROOT / "sandbox" / ("%s.heartbeat" % self.nom)).read_text(encoding="utf-8"))
            ts, ok = float(d.get("progres_ts") or 0), d.get("progres_ok")
        except Exception:  # noqa: BLE001 - muet-ok : pas de battement lisible = comportement d'avant (le tour travaille)
            return
        if ok is True and 0 <= time.time() - ts < self.cycle_s:
            self._du = False
            self._dernier_cycle_ts = ts
            self._dernier_cycle_ok = True

    def _accorder(self) -> None:
        """Se cale sur le coeur. A defaut, passe en echappement et le DIT.

        On ne conclut jamais « le coeur est mort » : on constate qu'on ne peut pas
        s'accorder. La cause appartient au diagnostic, pas a l'organe perfuse.
        """
        try:
            from nokido_agent.app.forge_cardiac_node import lire as _lire_coeur

            pouls = _lire_coeur()
        except Exception:  # noqa: BLE001  # muet-ok : l'echec de lecture est traite
            # juste en dessous comme une absence de pouls, etat explicite et publie.
            pouls = None
        avant = self.rythme
        if pouls:
            self.rythme = "sinusal"
            self.tick_coeur = pouls.get("tick")
            periode = float(pouls.get("periode_s") or self.echappement_s)
            self.tick_s = max(1.0, min(periode, self.cycle_s or periode))
        else:
            self.rythme = "echappement"
            self.tick_coeur = None
            self.tick_s = self.echappement_s
        if self.rythme != avant:
            self._declarer_rythme(avant)

    def _declarer_rythme(self, avant: str) -> None:
        """E-008 (matrice bus) : un participant prive du tick le DIT au journal du corps, et alerte.

        TRANSITIONS seules (jamais chaque tick). On constate qu'on ne peut pas s'accorder, jamais « coeur mort »
        (STALE != DEAD). L'incident COEUR_INACCESSIBLE a une charge constante : N organes prives du meme coeur
        font UN incident non traite (dedup de `persist`), pas N alertes. Un journal indisponible ne casse jamais
        la cadence : l'organe perfuse continue de battre en echappement."""
        if self.rythme == "echappement" and avant != "echappement":
            kind, constat = "RYTHME_ECHAPPEMENT", "impossible de s'accorder sur le tick central ; cause : diagnostic"
        elif self.rythme == "sinusal" and avant == "echappement":
            kind, constat = "RYTHME_SINUSAL_RETROUVE", "tick central retrouve"
        else:
            return
        try:
            from nokido_agent.app import forge_critical_events as _fce

            _fce.journaliser(kind, self.nom, {"avant": avant, "apres": self.rythme, "tick_s": self.tick_s,
                                              "constat": constat})
            if kind == "RYTHME_ECHAPPEMENT":
                _fce.persist("COEUR_INACCESSIBLE", "high",
                             {"constat": "au moins un organe ne peut pas s'accorder sur le tick central",
                              "lire": "journal_corps kind=RYTHME_ECHAPPEMENT (producer = organe)"})
        except Exception as e:  # noqa: BLE001
            import logging as _logging

            _logging.getLogger(__name__).warning("[E-008] rythme %s de %s NON journalise (%s)", self.rythme, self.nom,
                                                 type(e).__name__)

    def tour(self) -> bool:
        """Avance d'un tour. Rend True quand le travail lourd est du.

        Quand il rend True, l'organe DECLARE qu'il entre en travail, et l'ecrit
        immediatement. C'est ce qui permet a un lecteur de distinguer « occupe » de
        « mort » sans thread de battement : un crawl de quatre minutes laisse une
        trace `travail_en_cours` datee, la ou l'absence de pouls seule se lisait
        « organe fige ».
        """
        self.tick += 1
        du = False
        if self._du:
            self._du = False
            du = True
        elif self._pas_avant is not None and self._dernier_cycle_ts is None:
            du = time.time() >= self._pas_avant
        elif self.cycle_s and self._dernier_cycle_ts is not None:
            du = (time.time() - self._dernier_cycle_ts) >= self.cycle_s
        if du:
            self._travail_depuis = time.time()
            # S'accorder AVANT de declarer : sans cela, l'entree en travail publie
            # `rythme: inconnu` et `tick_coeur: null`, et un lecteur ne peut pas dire
            # si l'organe qui commence a travailler est perfuse. La declaration
            # perdrait precisement ce qu'elle sert a etablir.
            self._accorder()
            self.battre()
        return du

    def differer(self, attente_s: float) -> None:
        """Le premier cycle n'est du qu'apres `attente_s` ; le POULS, lui, bat des le premier tick.

        30/10 : le consolidateur de memoire reprenait un cycle deja enregistre par un `time.sleep` de 11 h sans pouls,
        lu « organe silencieux » par le demon epistemique. On ne fabrique aucune progression (`progres_ts` reste vide
        jusqu'au premier vrai cycle) : seule l'echeance du premier travail est reportee."""
        if attente_s and attente_s > 0:
            self._du = False
            self._pas_avant = time.time() + float(attente_s)

    def cycle_termine(self, ok: bool = True, **extra) -> None:
        """Enregistre la PROGRESSION -- un axe distinct du pouls.

        Un cycle en echec le DIT (`ok=False`) : c'est une information, pas un
        silence. Et la fin du travail est notee, pour qu'un organe au repos ne soit
        pas lu comme un organe occupe depuis des heures.
        """
        self._dernier_cycle_ts = time.time()
        self._dernier_cycle_ok = bool(ok)
        self._travail_depuis = None
        self._extra = extra

    def battre(self) -> bool:
        """Publie l'etat de l'organe sur TROIS axes qu'on ne confond jamais.

            POULS   suis-je encore perfuse ?      -> tick, tick_coeur, rythme
            PROGRES mon travail avance-t-il ?     -> progres_ts, progres_ok, progres_age_s
            TRAVAIL suis-je en train d'agir ?     -> travail_en_cours, travail_depuis_s

        INVARIANT (arbitrage owner 2026-09-03) : `heartbeat != work completed`,
        `heartbeat != healthy`, `heartbeat != progress`. Le pouls atteste de la
        PERFUSION, rien d'autre. Un cycle long ne doit donc plus se lire comme une
        mort -- c'est la lecture qui coutait 765 relances a l'organe hebbien.
        """
        charge = {"tick": self.tick, "tick_s": self.tick_s, "cycle_s": self.cycle_s,
                  "rythme": self.rythme, "tick_coeur": self.tick_coeur,
                  "travail_en_cours": self._travail_depuis is not None,
                  "progres_ok": self._dernier_cycle_ok}
        if self._travail_depuis is not None:
            charge["travail_depuis_s"] = round(time.time() - self._travail_depuis, 1)
        if self._dernier_cycle_ts is not None:
            charge["progres_ts"] = round(self._dernier_cycle_ts, 1)
            charge["progres_age_s"] = round(time.time() - self._dernier_cycle_ts, 1)
        charge.update(self._extra)
        return beat_daemon(self.nom, **charge)

    def pouls_de_tick(self) -> bool:
        """Pouls au tick du coeur PENDANT un travail long (owner 03/12 : « le rythme du pouls est trop lent ! »).

        `tour()` ne bat qu'a l'ENTREE en travail : un `execute_pending` de dix minutes laissait le pouls fige, lu STALE.
        L'appelant attend son travail par tranches de `tick_s` (periode du coeur) et appelle ceci entre deux : aucun
        thread, aucun timer propre, et une boucle bloquee n'emet toujours rien (le blocage reste visible).
        `travail_depuis_s` croit a chaque battement : occupe depuis longtemps != mort."""
        self._accorder()
        return self.battre()

    def dormir(self, stop=None) -> None:
        """Pouls de fin de tick, puis attente d'un tick.

        `stop` est un predicat optionnel consulte chaque seconde : un daemon qui
        gere SIGTERM doit rester interruptible, sinon la bascule sur le rythme du
        coeur (jusqu'a 45 s) transformerait un arret propre en attente de 45 s.

        L'ordre compte : battre APRES le travail du tick preserve la doctrine de
        `beat_daemon` -- un tick qui bloque n'emet rien, et le superviseur releve.

        La periode d'attente est celle que le COEUR impose, relue a chaque tour :
        c'est ainsi que l'adaptation du rythme (tachycardie sous pression, bradycardie
        au repos) se propage sans que le moindre organe ait a la calculer.
        """
        self._accorder()
        self.battre()
        if stop is None:
            time.sleep(self.tick_s)
            return
        fin = time.time() + self.tick_s
        while True:
            reste = fin - time.time()
            if reste <= 0 or stop():
                return
            time.sleep(min(1.0, reste))


def _now() -> str:
    """Now."""
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _ts() -> float:
    """Ts."""
    return time.time()


def _rag_stats_fast() -> dict:
    """forge_db persistante — zéro connect/close."""
    try:
        from nokido_agent.app.forge_db import db as _db

        # ORDRE DE GRANDEUR par seek (MAX(rowid)), jamais COUNT(*) (SCAN d'index sur ~2 M+ entrees).
        chunks = _db.scalar("SELECT MAX(rowid) FROM rag_chunks") or 0
        last = _db.scalar("SELECT MAX(timecode) FROM rag_snapshots") or ""
        return {"db_timestamp": last, "db_chunks": chunks}
    except Exception:
        return {"db_timestamp": "", "db_chunks": 0}


def _active_mode() -> str:
    """Active mode."""
    try:
        return json.loads(_STATE_PATH.read_text(encoding="utf-8")).get("active_mode", "AUTO")
    except Exception:
        return "AUTO"


def _get_bridge() -> object:
    """Retourne le singleton live_bridge — import lazy pour éviter les cycles."""
    from nokido_agent.app.live_bridge import bridge

    return bridge


# ── Écriture background heartbeat.json (non-bloquant) ─────────────────────────


def _write_hb_bg(hb: dict) -> None:
    """Flush heartbeat.json en daemon thread — ne bloque jamais le MCP."""

    def _do(data=hb) -> None:
        """Do.

        Args:
            data: Description.
        """
        try:
            _HB_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:  # noqa: BLE001 - un pouls non ecrit se lit comme une mort : le dire
            import logging as _lg
            _lg.getLogger(__name__).warning("pouls NON ecrit (%s) : %s: %s", _HB_PATH, type(exc).__name__, exc)

    threading.Thread(target=_do, daemon=True, name="HB-Flush").start()


# ── API publique ──────────────────────────────────────────────────────────────


def beat(agent: str, status: str = "idle", progress: int = 0, task: str = "") -> dict:
    """
    Hot path : met à jour le statut de l'agent dans live_bridge (mmap).
    Retourne le snapshot complet depuis mmap.
    Zéro I/O disque sur le hot path.
    """
    now_str = _now()
    now_ts = _ts()
    br = _get_bridge()

    agent_data = {
        "last_ping": now_str,
        "status": status,
        "pid": os.getpid(),
        "progress": progress,
        "task": task,
        "ts": now_ts,
        "drift_ms": 0,
    }

    with _LOCK:
        # Lire état courant depuis mmap
        hb = br.json_get("hb") or {}

        # Initialiser structure si absente
        if "agents" not in hb:
            hb["agents"] = {}
            hb["sync_vector"] = {}
            hb["warnings"] = []

        # Mettre à jour cet agent
        hb["agents"][agent] = agent_data
        hb["sync_vector"][agent] = hb["sync_vector"].get(agent, 0) + 1
        hb["generated_at"] = now_str
        hb["active_mode"] = _active_mode()

        # Calculer dérives sans I/O
        warnings = []
        for ag, info in hb["agents"].items():
            ag_ts = info.get("ts", 0)
            if ag_ts > 0:
                drift = round((now_ts - ag_ts) * 1000)
                hb["agents"][ag]["drift_ms"] = drift
                if drift > STALE_THRESHOLD_SEC * 1000 and ag != agent:
                    warnings.append(f"{ag} stale ({drift // 1000}s)")
        hb["warnings"] = warnings

        # Écrire dans mmap — hot path, <50µs
        br.json_set("hb", hb)

        # RAG stats + flush fichier en background (non-bloquant)
        _captured_hb = dict(hb)

        def _bg_flush() -> None:
            """Background flush of heartbeat snapshot + RAG stats."""
            h = _captured_hb
            try:
                rag = _rag_stats_fast()
                h["db_timestamp"] = rag["db_timestamp"]
                h["db_chunks"] = rag["db_chunks"]
                _write_hb_bg(h)
                br.json_set("rag", rag)
            except Exception as exc:  # noqa: BLE001 - statistiques RAG non rafraichies : le dire
                import logging as _lg
                _lg.getLogger(__name__).debug("stats RAG du pouls non rafraichies : %s: %s", type(exc).__name__, exc)

        threading.Thread(target=_bg_flush, daemon=True, name=f"HB-BG-{agent}").start()

    return hb


def read_heartbeat() -> dict:
    """Lit depuis mmap — fallback fichier si mmap vide."""
    try:
        br = _get_bridge()
        hb = br.json_get("hb")
        if hb:
            return hb
    except Exception:  # noqa: BLE001 - muet-ok : repli sur le fichier juste en dessous
        pass
    # Fallback fichier
    try:
        return json.loads(_HB_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def kill_stale_agents(stale_seconds: int = 120) -> list:
    """Détecte et tue les process Cline orphelins via PID enregistré dans mmap."""
    import subprocess as _sp

    killed = []
    hb = read_heartbeat()
    now = _ts()
    for agent, data in hb.get("agents", {}).items():
        if "CLINE" not in agent:
            continue
        pid = data.get("pid")
        ag_ts = data.get("ts", 0)
        drift_ms = round((now - ag_ts) * 1000) if ag_ts > 0 else -1
        if not pid or drift_ms < 0:
            continue
        if drift_ms > stale_seconds * 1000:
            # Audit Copilot 12/12 : `pid` vient du fichier de pouls d'un agent ; interpole dans une commande
            # shell=True, un pouls forge (« "pid": "1 & ... " ») executait ce qu'il voulait sous le compte du
            # heartbeat. Entier verifie, arguments en LISTE, aucun shell.
            try:
                pid = int(pid)
            except (TypeError, ValueError):
                __import__("logging").getLogger(__name__).warning(
                    "pouls %s : pid ILLISIBLE %r -- agent NON arrete", agent, str(pid)[:40])
                continue
            if pid <= 4:
                continue
            try:
                r = _sp.run(
                    ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                    capture_output=True, text=True, errors="replace", timeout=5,
                )
                if f'"{pid}"' in r.stdout:
                    _sp.Popen(["taskkill", "/PID", str(pid), "/T", "/F"], stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
                    killed.append(f"{agent} PID={pid} drift={drift_ms // 1000}s")
            except Exception as exc:  # noqa: BLE001 - un agent en derive NON arrete doit se lire
                import logging as _lg
                _lg.getLogger(__name__).warning("agent %s (PID %s) en derive NON arrete : %s: %s",
                                                agent, pid, type(exc).__name__, exc)
    return killed


def acquire_token(agent: str, timeout_sec: float = 5.0) -> bool:
    """Token d'écriture via mmap."""
    br = _get_bridge()
    deadline = _ts() + timeout_sec
    while _ts() < deadline:
        with _LOCK:
            holder = br.json_get("token")
            if holder is None or holder == agent:
                br.json_set("token", agent)
                return True
            # Forcer si holder stale
            hb = br.json_get("hb") or {}
            holder_ts = hb.get("agents", {}).get(holder, {}).get("ts", 0)
            if _ts() - holder_ts > STALE_THRESHOLD_SEC:
                br.json_set("token", agent)
                return True
        time.sleep(0.2)
    return False


def release_token(agent: str) -> None:
    """Release token.

    Args:
        agent: Description.
    """
    br = _get_bridge()
    with _LOCK:
        if br.json_get("token") == agent:
            br.json_set("token", None)


def get_drift(agent: str) -> int:
    """Get drift.

    Args:
        agent: Description.
    """
    hb = read_heartbeat()
    return hb.get("agents", {}).get(agent, {}).get("drift_ms", -1)


def is_in_sync(max_drift_ms: int = 5000) -> bool:
    """Is in sync.

    Args:
        max_drift_ms: Description.
    """
    hb = read_heartbeat()
    for info in hb.get("agents", {}).values():
        if info.get("status") in ("unknown", ""):
            continue
        if info.get("drift_ms", -1) > max_drift_ms:
            return False
    return True


def collab_summary() -> str:
    """Collab summary."""
    hb = read_heartbeat()
    lines = [
        f"Heartbeat Nokido — {hb.get('generated_at', '')}",
        f"Mode: {hb.get('active_mode', '?')} | DB: {hb.get('db_timestamp', '?')} ({hb.get('db_chunks', 0)} chunks)",
        f"Token: {hb.get('token_holder') or 'libre'}",
        "",
    ]
    for ag, info in hb.get("agents", {}).items():
        drift = info.get("drift_ms", -1)
        icon = "OK" if 0 <= drift < 30000 else "WARN" if drift >= 0 else "DEAD"
        lines.append(f"[{icon}] {ag} — {info.get('status', '?')} drift:{drift}ms")
    sv = hb.get("sync_vector", {})
    if sv:
        lines.append("SyncVec: " + " ".join(f"{a}={v}" for a, v in sv.items()))
    return "\n".join(lines)
