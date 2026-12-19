"""Surveille un job detache et EMET ses transitions sur stdout.

__FORGE_COLOR__ = "vegetatif/heartbeat : emet les transitions d'un job long vers la boucle du client"

Pourquoi ce module existe (2026-09-13). L'outil `Monitor` du client reveille sa
boucle en transformant chaque ligne de stdout en evenement -- une notification
deposee dans l'inbox ne le fait PAS (mesure du 2026-09-09). Mais `Monitor`
execute du shell NATIF : il echappait a `bash_guard`, donc a toute la politique
d'execution. C'etait un passe-droit, releve et ferme sur directive owner.

Ce CLI est la seule forme de surveillance que `bash_guard` accepte pour
`Monitor` : un script git-tracke, en LECTURE SEULE, dont le comportement est
revu. Le shell libre n'y a plus sa place.

Frere de `tools/forge_job_watch_notify.py`, qui vise l'INBOX (asynchrone, ne
reveille pas la boucle). Les deux coexistent a dessein : meme surveillance,
deux destinataires.

COUVERTURE. Le silence n'est pas un succes : un moniteur qui n'emet que sur le
chemin heureux reste muet sur un crash, et le mutisme ressemble a « ca tourne ».
Trois sorties sont donc emises -- fin (`.rc` present), GEL (le journal cesse de
grossir), DEPASSEMENT. Et jamais `kill -0` : sous Git Bash il interroge la table
de PID MSYS, pas Windows, et a deja declare morte une CI bien vivante.

  LAFORGE_PYTHON tools/forge_job_watch_cli.py --job job_xxx [--gel-s 300]
  LAFORGE_PYTHON tools/forge_job_watch_cli.py --delegations --listen --de <AGENT>   (PUSH, `ecouter_delegations`)

API ajoutee depuis le 2026-09-22 (premiere ligne de la docstring de chaque symbole) :
- `lire_bilan` — Etat GRADUE d'un job fini : ECHEC · ARRET_GARDE · VIDE · DECLARE · TERMINE_NON_VERIFIE · INCONNU. Jamais VERIFIED.
- `delegations_en_vol` / `transitions` / `ligne_evenement` / `alertes_gel` — suivi des delegations (owner 22/10) : la vue des taches en vol lue dans `tasks.db`, les transitions DEDUITES de deux lectures (statut ou agent change), les gels signales UNE fois chacun. `--delegations [--une-fois]` rend la vue a TOUT CLI, par le `run` du hub.

  LAFORGE_PYTHON tools/forge_job_watch_cli.py --delegations --une-fois --de <AGENT>
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JOBS = ROOT / "sandbox" / "jobs"


def _mtime(p: Path):
    """mtime, ou None si illisible. None n'est PAS 'pas de progres'."""
    try:
        return p.stat().st_mtime
    except OSError:
        return None


def _sauvegarder_etat_json(etat_dict: dict, chemin_json=None):
    """Ecrit l'avancement dans sandbox/job_watch_etat.json (ou chemin specifie) pour un terminal voisin."""
    import json
    cible = Path(chemin_json) if chemin_json else (ROOT / "sandbox" / "job_watch_etat.json")
    try:
        cible.parent.mkdir(parents=True, exist_ok=True)
        tmp = cible.with_suffix(".tmp")
        tmp.write_text(json.dumps(etat_dict, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(cible)
    except OSError as exc:
        print("[job_watch] etat de veille non ecrit (%s) : avancement non persiste" % type(exc).__name__,
              file=sys.stderr)


def _succes_et_a_revoir(vue, gels_vus, echecs_vus) -> tuple:
    """(nombre de succes, ids a revoir) d'un lot. 21/11 (NR test_guet_barriere_a_revoir_nr) : liste BLANCHE -- n'est
    reussi qu'un `done` dont la livraison canonique est SUCCESS ; tout autre `done` hors gels et echecs (A_REVOIR,
    PARTIEL, [ILLISIBLE]...) est A REVOIR, ni succes ni echec. L'ancien compte (tout `done` hors echecs) annoncait
    reussie une livraison illisible."""
    succes, a_revoir = 0, []
    for t in vue or []:
        tid = t.get("task_id")
        if (t.get("statut") or "") != "done" or tid in gels_vus or tid in echecs_vus:
            continue
        if _livraison(t.get("result"), "done") == "SUCCESS":
            succes += 1
        else:
            a_revoir.append(tid)
    return succes, sorted(a_revoir)


def _formater_ligne_barriere(termines: int, echecs: list[str], gels: list[str],
                             expire: bool, pointeur: str, hub_redemarre=None, a_revoir=None) -> str:
    """Produit UNE seule ligne JSON de 500 caracteres au plus. `a_revoir` n'apparait que non vide (format inchange)."""
    import json
    d = {
        "termines": int(termines),
        "echecs": [_id_court(x) for x in echecs],
        "gels": [_id_court(x) for x in gels],
        "expire": bool(expire),
        "pointeur": str(pointeur),
        "hub_redemarre": list(hub_redemarre) if hub_redemarre else [],
    }
    if a_revoir:
        d["a_revoir"] = [_id_court(x) for x in a_revoir]
    ligne = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    if len(ligne) > 500:
        d["pointeur"] = d["pointeur"][:100] + "..."
        ligne = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    if len(ligne) > 500:
        d["echecs"] = d["echecs"][:10]
        d["gels"] = d["gels"][:10]
        if "a_revoir" in d:
            d["a_revoir"] = d["a_revoir"][:10]
        ligne = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    return ligne[:500]


TACHES = ROOT / "sandbox" / "tasks.db"
_TERMINAUX = ("done", "completed", "failed", "error", "cancelled", "timeout")
_MARQUE_DEBUT_BILAN = "=== BILAN DE RENDU "
_MARQUE_FIN_BILAN = "=== FIN BILAN ==="


def _extraire_bilan_rendu(result_txt: str | None) -> str | None:
    """Extrait le bilan de rendu automatique d'un tasks.result (texte en tete ou JSON {bilan: ...})."""
    if not result_txt:
        return None
    txt = str(result_txt)
    s = txt.lstrip()
    if s.startswith("{"):
        try:
            import json
            obj = json.loads(s)
            if isinstance(obj, dict) and isinstance(obj.get("bilan"), str) and obj["bilan"].strip():
                return obj["bilan"].strip()
        except Exception:  # noqa: BLE001 - pas du JSON : lecture texte ci-dessous
            pass
    i = txt.find(_MARQUE_DEBUT_BILAN)
    if i < 0:
        i = txt.find("BILAN DE RENDU ")
    if i < 0:
        return None
    j = txt.find(_MARQUE_FIN_BILAN, i)
    if j >= 0:
        return txt[i:j + len(_MARQUE_FIN_BILAN)].strip()
    return txt[i:].strip()


def _etat_tache(task_id: str, db=None):
    """(status, longueur_du_result, cause_echec, result_texte) — `(None, 0, None, None)` si illisible ou inconnue.

    `None`, jamais une chaine : une base verrouillee ou une tache absente ne
    doivent pas se lire comme un statut. ILLISIBLE != PAS_LA != EN_COURS.
    """
    import sqlite3
    chemin = Path(db) if db else TACHES
    if not chemin.exists():
        return None, 0, None, None
    try:
        c = sqlite3.connect("file:%s?mode=ro" % chemin.as_posix(), uri=True, timeout=3)
        try:
            colonnes = {r[1] for r in c.execute("PRAGMA table_info(tasks)")}
            cols = ["status", "COALESCE(LENGTH(result), 0)"]
            if "cause_echec" in colonnes:
                cols.append("cause_echec")
            else:
                cols.append("NULL")
            if "result" in colonnes:
                cols.append("result")
            else:
                cols.append("NULL")
            ligne = c.execute(
                "SELECT %s FROM tasks WHERE id = ?" % ", ".join(cols),
                (task_id,)).fetchone()
        finally:
            c.close()
    except Exception as e:  # noqa: BLE001 — muet-ok : l'appelant recoit None et le DIT (_CAUSE_ILLISIBLE)
        global _CAUSE_ILLISIBLE
        _CAUSE_ILLISIBLE = "%s: %s" % (type(e).__name__, str(e)[:120])
        return None, 0, None, None
    if not ligne:
        _CAUSE_ILLISIBLE = "id absent de %s" % chemin.name
    return (ligne[0], ligne[1], ligne[2], ligne[3]) if ligne else (None, 0, None, None)


# 29/11 (NR test_veilleur_tache_illisible_dit_nr) : derniere cause d'un statut illisible, DITE par surveiller_tache.
_CAUSE_ILLISIBLE = None


def _est_echec_delegue(statut: str | None, cause_echec: str | None = None, result=None) -> bool:
    """Dit si une delegation doit compter dans echecs :
    statut en echec, ou done avec cause_echec non nul, ou rendu portant status_code FAILURE, ou [RIEN PRODUIT].
    """
    if statut in ("failed", "error", "cancelled", "timeout"):
        return True
    if statut in ("done", "completed"):
        if cause_echec:
            return True
        if result:
            txt = str(result)
            if "[RIEN PRODUIT]" in txt:
                return True
            if _livraison(result, statut) == "FAILURE":
                return True
    return False


def _tache_devant(task_id: str, db=None) -> "str | None":
    """Id d'une AUTRE tache `running` du meme agent : la tache `pending` attend son tour (EN_FILE), elle n'est pas
    figee. None = rien devant (ou illisible) : le gel reste a juger. 27/11 : 3 explorateurs du panel AGY dits FIGEE
    apres 15 min de file. NR : tests/nr/test_veilleur_tache_en_file_nr.py."""
    import sqlite3
    chemin = Path(db) if db else TACHES
    if not chemin.exists():
        return None
    try:
        c = sqlite3.connect("file:%s?mode=ro" % chemin.as_posix(), uri=True, timeout=3)
        try:
            ligne = c.execute("SELECT agent FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not ligne or not ligne[0]:
                return None
            autre = c.execute("SELECT id FROM tasks WHERE agent = ? AND status = 'running' AND id != ? LIMIT 1",
                              (ligne[0], task_id)).fetchone()
        finally:
            c.close()
    except Exception:  # noqa: BLE001 — muet-ok : None = rien de prouve devant, le gel reste juge et dit
        return None
    return str(autre[0]) if autre else None


def _progres_tache(task_id: str, db=None):
    """`tasks.progress_at` tel que l'executeur le DECLARE (battement de delegation), ou None si absent ou illisible.
    Un progres qui avance repousse le gel : STALE n'est pas DEAD (P2 du 17/10)."""
    import sqlite3
    chemin = Path(db) if db else TACHES
    if not chemin.exists():
        return None
    try:
        c = sqlite3.connect("file:%s?mode=ro" % chemin.as_posix(), uri=True, timeout=3)
        try:
            ligne = c.execute("SELECT progress_at FROM tasks WHERE id = ?", (task_id,)).fetchone()
        finally:
            c.close()
    except Exception:  # noqa: BLE001 — muet-ok : l'appelant recoit None et le DIT (progres ILLISIBLE)
        return None
    return str(ligne[0]) if ligne and ligne[0] else None


_POULS_EMISSION_S = 600   # une ligne « EN COURS » au plus toutes les 10 min : visible sans inonder la boucle


def _pouls_executeur(task_id: str, dossier: Path):
    """`travail_depuis_s` du pouls d'un executeur qui DECLARE travailler sur CETTE tache, sinon None.

    Mesure du 2026-10-18 : une surveillance a expire 30 min sans un evenement pendant que l'executeur
    travaillait -- le statut de la table ne bougeait pas, et ce guetteur ne lisait que lui. Un pouls
    illisible est ignore (on ne conclut rien d'un fichier qu'on ne sait pas lire)."""
    import json as _json
    try:
        candidats = sorted(Path(dossier).glob("task_executor_*.heartbeat"))
    except OSError:
        return None
    for f in candidats:
        try:
            d = _json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_job_watch_cli.py', 112, exc_info=True)
            continue
        if isinstance(d, dict) and d.get("tache") == task_id and d.get("travail_en_cours"):
            try:
                return float(d.get("travail_depuis_s") or 0)
            except (TypeError, ValueError):
                return 0.0
    return None


def _depend_de_tache(task_id: str, db=None):
    """Entrees de la colonne `depend_de` (liste JSON d'ids) : [] si absente/vide, None si illisible.

    19/11 : une tache pending qui attend sa dependance n'est pas FIGEE. Illisible n'est pas « sans dependance »."""
    import json as _json
    import sqlite3
    chemin = Path(db) if db else TACHES
    if not chemin.exists():
        return None
    try:
        c = sqlite3.connect("file:%s?mode=ro" % chemin.as_posix(), uri=True, timeout=3)
        try:
            colonnes = {r[1] for r in c.execute("PRAGMA table_info(tasks)")}
            if "depend_de" not in colonnes:
                return []
            ligne = c.execute("SELECT depend_de FROM tasks WHERE id = ?", (task_id,)).fetchone()
        finally:
            c.close()
    except Exception:  # noqa: BLE001 -- muet-ok : None = ILLISIBLE, dit par l'appelant
        return None
    if ligne is None:
        return None
    if not ligne[0]:
        return []
    try:
        entrees = _json.loads(ligne[0])
    except (TypeError, ValueError):
        return None
    if not isinstance(entrees, list):
        return None
    return [str(x) for x in entrees]


_ENTREES_PERDUES = ("failed", "error", "cancelled", "timeout")


def _evaluer_dependances(task_id: str, db, maintenant: float, suivi: dict, gel_s: int, dossier_pouls):
    """(verdict, cible, detail) pour une tache pending. Verdicts :
    LIBRE (rien ne la retient) · ATTENTE (entrees running/pending qui progressent) · PERDUE (une entree
    echouee, evenement terminal) · GEL_DEP (entree sans progres au-dela du seuil) · ILLISIBLE (on ne conclut pas).
    `suivi` : {entree: (progres_vu, depuis)} -- le meme principe que le gel de la tache elle-meme."""
    entrees = _depend_de_tache(task_id, db)
    if entrees is None:
        return ("ILLISIBLE", task_id, "depend_de illisible dans tasks.db")
    attente, illisibles = [], []
    for dep in entrees:
        statut_dep = _etat_tache(dep, db)[0]
        if statut_dep == "done":
            continue
        if statut_dep in _ENTREES_PERDUES:
            return ("PERDUE", dep, statut_dep)
        if statut_dep is None:
            illisibles.append(dep)
            continue
        prog = _progres_tache(dep, db)
        if dep not in suivi or suivi[dep][0] != prog or _pouls_executeur(dep, dossier_pouls) is not None:
            suivi[dep] = (prog, maintenant)
        depuis = suivi[dep][1]
        if maintenant - depuis > gel_s:
            return ("GEL_DEP", dep, "%s, progres inchanges depuis %d min" % (statut_dep, int((maintenant - depuis) / 60)))
        attente.append((dep, statut_dep, int((maintenant - depuis) / 60)))
    if illisibles:
        return ("ILLISIBLE", illisibles[0], "statut de la dependance illisible")
    if attente:
        return ("ATTENTE", attente, "")
    return ("LIBRE", None, "")


_JOURNAUX = ROOT / "logs"
# Owner 27/11 : DeepSeek puis MiMo ont touche leur limite gratuite (-32603) et tourne de modele sans qu'une ligne
# ne remonte -- `--task` ne lisait que le statut. Evenements du journal d'executeur qui changent la suite :
_EVT_JOURNAL = (r"(?i)limite gratuite|INDISPONIBLE|modele suivant|\b429\b|-32603|rate.?limit|quota|tour \d+/\d+|"
                r"timeout|erreur|exception|refus|coupe-circuit")
_EVT_PAR_TOUR = 5


def _agent_tache(task_id: str, db=None):
    """Agent proprietaire de la tache, None si illisible (jamais un agent invente)."""
    import sqlite3
    chemin = Path(db) if db else TACHES
    try:
        c = sqlite3.connect("file:%s?mode=ro" % chemin.as_posix(), uri=True, timeout=3)
        try:
            ligne = c.execute("SELECT agent FROM tasks WHERE id = ?", (task_id,)).fetchone()
        finally:
            c.close()
    except Exception:  # noqa: BLE001 — muet-ok : sans agent, pas de journal suivi, et rien n'est affirme
        return None
    return ligne[0] if ligne and ligne[0] else None


def _lignes_neuves(chemin: Path, position: int):
    """(lignes ajoutees depuis `position`, nouvelle position). Journal tronque/tourne : repart de 0. Absent : ([], 0)."""
    try:
        taille = chemin.stat().st_size
    except OSError:
        return [], 0
    if taille < position:
        position = 0
    if taille == position:
        return [], position
    try:
        with chemin.open("rb") as f:
            f.seek(position)
            brut = f.read(taille - position)
    except OSError:
        return [], position
    fin = brut.rfind(b"\n")
    if fin < 0:
        return [], position          # ligne en cours d'ecriture : attendre sa fin
    texte = brut[:fin + 1].decode("utf-8", errors="replace")
    return texte.splitlines(), position + fin + 1


def surveiller_tache(task_id: str, gel_s: int, max_s: int, intervalle: int,
                     ecrire=print, db=None, horloge=time.time, dormir=time.sleep, pouls_dir=None,
                     barriere: bool = False, etat_json=None, journaux_dir=None) -> int:
    """Surveille une TACHE M2M (`tasks.db`) comme `surveiller` suit un job.

    POURQUOI. Une reponse deposee dans l'inbox ne REVEILLE PAS la boucle du
    client. Le 2026-09-22, une tache confiee a ANTIGRAVITY a repondu en
    quelques minutes : vue au tour suivant, par hasard. Le meme jour, le
    verdict d'une CI distante est reste trois heures non lu.

    CE QU'ON N'ANNONCE JAMAIS. Le statut d'une tache dit ce que l'agent
    AFFIRME, pas ce qu'il a PRODUIT. Mesure du meme jour :

        status=done  intent=OK_DONE  status_code=SUCCESS
        detail="Je suis EN TRAIN d'executer... J'ATTENDS le premier lot."

    et l'artefact visé n'avait pas bouge depuis un mois. L'emission renvoie
    donc toujours a l'artefact, et ne dit jamais « reussi ».

        ACCEPTED DECLARE ACHIEVED — c'est le faux calme qu'on refuse de relayer.
    """
    debut = horloge()
    vu, _, _, _ = _etat_tache(task_id, db)
    progres_vu = _progres_tache(task_id, db)
    dernier_changement = debut
    dossier_pouls = Path(pouls_dir) if pouls_dir else (Path(db).parent if db else TACHES.parent)
    dernier_pouls_emis = debut - _POULS_EMISSION_S
    suivi_dep, blocage_dit = {}, None   # progres des entrees attendues ; derniere attente annoncee
    agent = _agent_tache(task_id, db)
    journal = (Path(journaux_dir) if journaux_dir else _JOURNAUX) / ("task_executor_%s.log" % agent.lower()) \
        if agent else None
    pos_journal = _lignes_neuves(journal, 0)[1] if journal else 0   # le PASSE du journal n'est pas un evenement
    cle_journal, evt_journal, evt_vus = task_id[:24], re.compile(_EVT_JOURNAL), set()
    if not barriere and vu is not None:
        ecrire("TACHE %s statut=%s — un statut dit ce que l'agent AFFIRME ; "
               "l'effet se lit sur l'ARTEFACT vise" % (task_id, vu))
    # 29/11 (NR test_veilleur_tache_illisible_dit_nr) : 30 min de SILENCE sur D1 / essais / H1 -- un statut illisible
    # ne produisait aucune ligne. UNKNOWN n'est pas du silence : il se dit, au depart puis a chaque periode de pouls.
    dernier_illisible_emis = debut
    if not barriere and vu is None:
        ecrire("TACHE %s statut ILLISIBLE au depart (%s) — ni absent ni en cours prouve : ne pas conclure"
               % (task_id, _CAUSE_ILLISIBLE or "cause inconnue"))

    while True:
        statut, taille, cause_echec, result_txt = _etat_tache(task_id, db)
        maintenant = horloge()

        if journal is not None and not barriere:
            neuves, pos_journal = _lignes_neuves(journal, pos_journal)
            emises = 0
            for ligne in neuves:
                if cle_journal in ligne and evt_journal.search(ligne) and ligne not in evt_vus:
                    evt_vus.add(ligne)
                    if emises < _EVT_PAR_TOUR:
                        ecrire("TACHE %s JOURNAL %s : %s" % (cle_journal, agent, ligne.strip()[:260]))
                    emises += 1
            if emises > _EVT_PAR_TOUR:
                ecrire("TACHE %s JOURNAL %s : +%d evenement(s) non affiches ce tour (%s)"
                       % (cle_journal, agent, emises - _EVT_PAR_TOUR, journal))

        progres = _progres_tache(task_id, db)
        if progres is not None and progres != progres_vu:
            progres_vu, dernier_changement = progres, maintenant   # l'executeur declare du travail : pas de gel

        pouls = _pouls_executeur(task_id, dossier_pouls)
        if pouls is not None:
            dernier_changement = maintenant   # un executeur DECLARE travailler sur cette tache : pas un gel
            if not barriere and maintenant - dernier_pouls_emis >= _POULS_EMISSION_S:
                dernier_pouls_emis = maintenant
                ecrire("TACHE %s EN COURS — pouls de l'executeur : travail depuis %d min (statut %s) ; "
                       "un pouls DECLARE, pas un effet" % (task_id, int(pouls / 60), vu if vu is not None
                                                            else "ILLISIBLE"))

        if statut is None and not barriere and maintenant - dernier_illisible_emis >= _POULS_EMISSION_S:
            dernier_illisible_emis = maintenant
            ecrire("TACHE %s statut toujours ILLISIBLE (%s) — ne pas conclure"
                   % (task_id, _CAUSE_ILLISIBLE or "cause inconnue"))

        if statut is not None and statut != vu:
            vu, dernier_changement = statut, maintenant
            if not barriere:
                ecrire("TACHE %s -> %s (result %d o) — statut AFFIRME, pas effet "
                       "constate : relire l'ARTEFACT vise par la tache"
                       % (task_id, statut, taille))

        if barriere:
            _sauvegarder_etat_json({
                "mode": "task",
                "task_id": task_id,
                "statut": statut,
                "depuis_s": int(maintenant - debut),
            }, chemin_json=etat_json)

        if statut in _TERMINAUX:
            if barriere:
                echecs = [task_id] if _est_echec_delegue(statut, cause_echec, result_txt) else []
                termines = 0 if echecs else 1
                ligne = _formater_ligne_barriere(
                    termines=termines,
                    echecs=echecs,
                    gels=[],
                    expire=False,
                    pointeur=str(db or TACHES) + "#" + task_id,
                )
                ecrire(ligne)
            else:
                ecrire("TACHE %s TERMINALE statut=%s — ne pas conclure sur OK_DONE : "
                       "l'ARTEFACT tranche (mesure 2026-09-22 : un done/SUCCESS "
                       "n'avait rien produit)" % (task_id, statut))
                bilan = _extraire_bilan_rendu(result_txt)
                if bilan:
                    ecrire(bilan)
            return 0

        if vu == "pending":
            verdict, cible, detail = _evaluer_dependances(task_id, db, maintenant, suivi_dep, gel_s, dossier_pouls)
            if verdict == "PERDUE":
                if barriere:
                    ecrire(_formater_ligne_barriere(termines=0, echecs=[task_id], gels=[], expire=False,
                                                    pointeur=str(db or TACHES) + "#" + task_id))
                else:
                    ecrire("TACHE %s -- dependance perdue : l'entree %s est %s, la tache ne partira pas"
                           % (task_id, _id_court(cible), detail))
                return 0
            if verdict == "GEL_DEP":
                if barriere:
                    ecrire(_formater_ligne_barriere(termines=0, echecs=[], gels=[task_id], expire=False,
                                                    pointeur=str(db or TACHES) + "#" + task_id))
                else:
                    ecrire("TACHE %s FIGEE — son entree %s est sans progres (%s)"
                           % (task_id, _id_court(cible), detail))
                return 0
            if verdict in ("ATTENTE", "ILLISIBLE"):
                # Attendre n'est pas figer : le gel de la tache elle-meme ne se conclut pas pendant l'attente.
                dernier_changement = maintenant
                # une ligne par CHANGEMENT d'attente (entree, statut) : pas une ligne par tour
                signature = (verdict, str([(d, s) for d, s, _m in cible]) if verdict == "ATTENTE" else str(detail))
                if signature != blocage_dit and not barriere:
                    if verdict == "ATTENTE":
                        ecrire("TACHE %s BLOQUEE_PAR_DEPENDANCE -- attend %s"
                               % (task_id, ", ".join("%s (%s, progres il y a %d min)" % (_id_court(d), s, m)
                                                    for d, s, m in cible)))
                    else:
                        ecrire("TACHE %s BLOQUEE_PAR_DEPENDANCE -- dependance ILLISIBLE (%s) : ne pas conclure"
                               % (task_id, detail))
                blocage_dit = signature
            else:
                devant = _tache_devant(task_id, db)
                if devant:
                    dernier_changement = maintenant   # attendre son tour derriere l'agent n'est pas figer
                    signature = ("EN_FILE", devant)
                    if signature != blocage_dit and not barriere:
                        ecrire("TACHE %s EN_FILE -- l'agent traite %s ; attendre son tour n'est pas figer"
                               % (task_id, _id_court(devant)))
                    blocage_dit = signature

        if maintenant - dernier_changement > gel_s:
            if barriere:
                ligne = _formater_ligne_barriere(
                    termines=0,
                    echecs=[],
                    gels=[task_id],
                    expire=False,
                    pointeur=str(db or TACHES) + "#" + task_id,
                )
                ecrire(ligne)
            else:
                ecrire("TACHE %s FIGEE — statut %s et progres inchanges depuis %d min ; %s"
                       % (task_id, vu if vu is not None else "ILLISIBLE",
                          int((maintenant - dernier_changement) / 60),
                          ("dernier progres declare %s" % progres_vu) if progres_vu
                          else "progres ILLISIBLE (aucun progress_at lu)"))
            return 0

        if maintenant - debut > max_s:
            if barriere:
                ligne = _formater_ligne_barriere(
                    termines=0,
                    echecs=[],
                    gels=[],
                    expire=True,
                    pointeur=str(db or TACHES) + "#" + task_id,
                )
                ecrire(ligne)
            else:
                ecrire("TACHE %s TOUJOURS EN COURS apres %d min — ni fin ni gel"
                       % (task_id, int((maintenant - debut) / 60)))
            return 0

        dormir(intervalle)


# BILAN GRADUE (fiche de veille V2, 2026-09-23). Ce CLI rappelait que le rc n'est
# qu'un signal... puis s'arretait la. Payes le meme jour : vague 5 finie rc=0 sans
# bilan, un rc=0 a 0 chunk, un arret de garde disque (rc=5) a relire a la main.
# Il lit donc le BILAN que le producteur ecrit. `DECLARE` = l'affirmation du
# producteur, JAMAIS `VERIFIED` : la preuve independante (compte en base par
# source) est hors de portee d'un notifieur en lecture seule. NR :
# tests/nr/test_job_watch_bilan_gradue_nr.py
import re as _re

_QUEUE_OCTETS = 256 * 1024
# Un arret de garde TERMINE le job : il est en QUEUE de journal. Un « ARRET » suivi de travail est
# la sortie d'autre chose -- mesure 2026-09-26 : une CI verte (12 462 tests, 0 echec) annoncee
# ARRET_GARDE sur une ligne imprimee par un NR de ci-attente qui simule des admissions.
_QUEUE_ARRET = 30
_BILANS = (_re.compile(r"TOTAL\s+(\d+)\s+chunks"),
           _re.compile(r"=== RAG : \+(\d+) chunks"),
           # bilan JSON de tools/forge_ingest_github_repo.py (« index.inserted ») -- lu « sans bilan » le 18/10
           _re.compile(r'"inserted":\s*(\d+)'))
# 30/11 (NR test_job_watch_bilan_reactives_nr) : `"reactives": N` (correctif 70bc063e9) S'AJOUTE au bilan d'ingestion ;
# lu seul comme dernier bilan, une reactivation de 89 chunks passait pour « VIDE(0) » (job_4ca261a8c216).
_BILAN_REACTIVES = _re.compile(r'"reactives":\s*(\d+)')
# Le bilan d'une CI (`tools/ci_local.py`) est sa ligne `[preuve]`, calculee sur le JUnit. Mesure
# 2026-09-26 : la CI de reference job_e073b2edba52 (12 496 executes, 0 echec, SUITE_COMPLETE)
# annoncee ECHEC -- 13 Traceback IMPRIMES par des tests qui passent, et faute de bilan
# d'ingestion le premier suffisait. Meme famille que ARRET_GARDE : la sortie d'un test n'est
# pas la fin du job.
_DEFAILLANCES_CI = ("echecs", "erreurs", "timeouts")
# 10/11 : les scripts de verification et de diagnostic finissent par `BILAN ...` / `=== BILAN ...` ;
# le guet les annoncait « sans ligne de bilan » (job_6841505421b8). Lu comme DECLARE, jamais VERIFIED.
_BILAN_DECLARE = _re.compile(r"^\s*(?:=+\s*)?BILAN\b")
_ANSI = _re.compile(r"\x1b\[[0-9;]*m")

# Le bruit TECHNIQUE de l'exportateur OTLP et de la fermeture des clients HTTP n'est pas un
# verdict. Mesure 2026-10-24 (job_b039a2b4f7ca, rc=0, mesure valide) : le .err ne portait que
# « Failed to export spans batch ... WinError 10061 » et des Traceback « Event loop is closed »
# de httpx -> le bilan disait ECHEC. Ces lignes sont ecartees de la recherche du motif ; un rc
# non nul reste un echec, et un vrai Traceback applicatif reste lisible.
# Seul le bruit qui NOMME l'exportateur est ecarte (relecture 24/10) : « Max retries exceeded », « ConnectionRefusedError »
# ou « WinError 10061 » seuls peuvent venir d'une vraie panne (hub :8766 eteint) dont le motif doit rester lisible.
# Un Traceback de l'exportateur reste ecarte en bloc : ses frames nomment `opentelemetry`.
_BRUIT_OTLP = _re.compile(
    r"(Failed to export spans|opentelemetry|OTLP|/v1/traces|:4318\b|port=4318\b)",
    _re.IGNORECASE)
_BRUIT_FERMETURE = _re.compile(
    r"^(Task exception was never retrieved|future: <Task finished|"
    r"RuntimeError: Event loop is closed)")


def _sans_bruit_technique(lignes: list) -> list:
    """Lignes SANS le bruit de l'exportateur OTLP ni des fermetures httpx/asyncio.

    Un bloc `Traceback` est ecarte ENTIEREMENT s'il porte une marque de ce bruit (frame
    opentelemetry, connexion refusee, « Event loop is closed »). Un vrai Traceback applicatif
    n'en porte aucune : son motif reste lisible, et un rc non nul reste un ECHEC.
    """
    bruit = {i for i, l in enumerate(lignes)
             if _BRUIT_OTLP.search(l) or _BRUIT_FERMETURE.search(l)}
    i, n = 0, len(lignes)
    while i < n:
        if lignes[i].strip().startswith("Traceback"):
            j = i + 1
            while j < n and lignes[j].strip():
                j += 1
            if any(k in bruit for k in range(i, j)):
                bruit.update(range(i, j))
            i = j
            continue
        i += 1
    return [l for k, l in enumerate(lignes) if k not in bruit]


def _depots_pair(depuis_iso: str, client: str | None, m2m=None) -> list | None:
    """[(id, from_agent, method, intent, created_at)] des depots de pairs recus APRES `depuis_iso`
    dans la boite OWNER_APPROBATION ; None si la base est illisible (jamais « aucun depot »)."""
    import json as _json
    import sqlite3 as _sq

    try:
        if m2m is None:
            import sys as _sys

            _racine = str(Path(__file__).resolve().parents[1])
            if _racine not in _sys.path:
                _sys.path.insert(0, _racine)
            from nokido_agent.tools.forge_pair_quarantaine import chemin_m2m

            m2m = chemin_m2m()
        con = _sq.connect("file:%s?mode=ro" % m2m, uri=True, timeout=10)
        try:
            lignes = con.execute(
                "SELECT id, from_agent, method, payload, created_at FROM agent_messages "
                "WHERE to_agent='OWNER_APPROBATION' AND created_at > ? AND from_agent LIKE ? "
                "ORDER BY created_at", (depuis_iso, ("PAIR:%s%%" % client) if client else "PAIR:%")).fetchall()
        finally:
            con.close()
    except Exception:  # noqa: BLE001 - illisible : dit par None, jamais lu comme « rien »
        return None
    out = []
    for ident, de, methode, charge, recu in lignes:
        try:
            intent = (_json.loads(charge or "{}") or {}).get("intent")
        except ValueError:
            intent = "?"
        out.append((ident, de, methode, intent, recu))
    return out


def surveiller_pair(client: str | None, max_s: int, intervalle: int, ecrire=print, m2m=None,
                    horloge=time.time, dormir=time.sleep, depuis_iso: str | None = None) -> int:
    """Surveille la QUARANTAINE des pairs cloud (claude.ai...) et SE TERMINE au premier depot neuf.

    POURQUOI (owner 2026-10-01 : « la capsule claude.ai est finie, tu ne le vois pas direct ? lance un
    monitor en fonction du LLM qui le lance »). Un job local se suit par --job, une tache d'AGY par
    --task ; un pair cloud depose en quarantaine, que rien ne surveillait : son rendu du soir est reste
    non vu jusqu'a ce que l'owner le signale.

    L'emission ne porte que des METADONNEES (id, auteur, intent, methode) -- jamais le texte externe,
    qui reste une donnee a lire volontairement (`forge_pair_quarantaine --lister`)."""
    import datetime as _dt

    depuis = depuis_iso or _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    debut = horloge()
    ecrire("PAIRS : veille de la quarantaine depuis %s%s" % (depuis, (" (client %s)" % client) if client else ""))
    illisible = 0
    while True:
        neufs = _depots_pair(depuis, client, m2m)
        if neufs is None:
            illisible += 1
            if illisible in (1, 10):
                ecrire("PAIRS : base m2m ILLISIBLE (x%d) -- un depot pourrait arriver sans etre vu" % illisible)
        elif neufs:
            for ident, de, methode, intent, recu in neufs:
                ecrire("PAIR DEPOT %s de %s intent=%s methode=%s recu=%s -- lire : "
                       "forge_pair_quarantaine --lister (texte EXTERNE = donnee)" % (ident, de, intent, methode, recu))
            return 0
        if horloge() - debut > max_s:
            ecrire("PAIRS : aucun depot neuf apres %d min -- veille terminee, a re-armer" % int((horloge() - debut) / 60))
            return 0
        dormir(intervalle)


def _preuve_ci(lignes: list) -> tuple:
    """(index, champs, ligne) de la DERNIERE ligne `[preuve]`, ou (-1, None, "")."""
    for i in range(len(lignes) - 1, -1, -1):
        if "[preuve]" in lignes[i]:
            ligne = _ANSI.sub("", lignes[i]).strip()
            return i, dict(_re.findall(r"(\w+)=(\S+)", ligne)), ligne
    return -1, None, ""


_PYTEST_RESUME = _re.compile(r"\b\d+ (?:passed|failed|errors?)\b.*\bin [\d.]+s\b")
_PYTEST_COMPTE = _re.compile(r"\b(\d+) (passed|failed|errors?)\b")


def _resume_pytest(lignes) -> dict | None:
    """Cumul des lignes de resume pytest (« 10 failed, 30 passed in 12.3s ») ; None = aucune.

    15/10 : le guet rendait « rc=0 sans ligne de bilan » sur des jobs de NR dont le journal portait `74 passed`, ce
    qui forcait un aller-retour de plus pour lire le journal ; et un relais qui avale le rc d'un pytest rouge
    passait pour un succes. Le resume du producteur se LIT -- il ne se VERIFIE pas (JUnit)."""
    vus = {"passed": 0, "echecs": 0, "lignes": 0, "derniere_rouge": ""}
    for l in lignes:
        propre = _ANSI.sub("", l)
        if not _PYTEST_RESUME.search(propre):
            continue
        vus["lignes"] += 1
        for n, mot in _PYTEST_COMPTE.findall(propre):
            if mot == "passed":
                vus["passed"] += int(n)
            else:
                vus["echecs"] += int(n)
                vus["derniere_rouge"] = propre.strip()
    return vus if vus["lignes"] else None


def lire_bilan(texte: str, rc: str) -> dict:
    """Etat GRADUE d'un job fini : ECHEC · ARRET_GARDE · VIDE · DECLARE ·
    TERMINE_NON_VERIFIE · INCONNU. Jamais VERIFIED (voir plus haut)."""
    rc = (rc or "").strip()
    if not rc.lstrip("-").isdigit():
        return {"etat": "INCONNU", "motif": "rc illisible : %s" % rc[:80]}
    lignes = _sans_bruit_technique((texte or "").splitlines())
    dernier_bilan, n_chunks = -1, None
    i_declare, ligne_declare = -1, ""
    for i, l in enumerate(lignes):
        for motif in _BILANS:
            m = motif.search(l)
            if m:
                dernier_bilan, n_chunks = i, int(m.group(1))
        m_r = _BILAN_REACTIVES.search(l)
        if m_r and n_chunks is not None:
            dernier_bilan, n_chunks = i, n_chunks + int(m_r.group(1))
        if _BILAN_DECLARE.match(l):
            i_declare, ligne_declare = i, l.strip()
    i_preuve, preuve, ligne_preuve = _preuve_ci(lignes)
    non_vides = [l.strip() for l in lignes if l.strip()]
    # 22/11 : mot entier (ARRET, ARRET_<X>, ARRETEE) -- « ARRETE-TOI » cite dans un rapport n'est pas un garde
    # (NR test_une_demande_citee_arrete_toi_n_est_pas_un_arret_de_garde).
    arret = [l for l in non_vides[-_QUEUE_ARRET:] if _re.search(r"\bARRET(?:EE|_[A-Z]+)?\b", l)]
    if arret:
        return {"etat": "ARRET_GARDE", "motif": arret[-1][:240]}
    # 11/11, job_470dcd142930 : pre-vol VERT annonce « bilan ECHEC ». La trace reseau de pip-audit (gate UNKNOWN,
    # supplee) est imprimee APRES la ligne [preuve] ; toute trace posterieure valait echec. Le verdict FINAL de
    # la CI (« Tous les gates bloquants passent »), ecrit apres la trace, la domine. Une trace APRES lui (crash a
    # la sortie) reste un ECHEC. Le verdict rouge (« N gate(s) bloquant(s) en echec ») passe par rc != 0.
    i_ci_vert = max((i for i, l in enumerate(lignes) if "Tous les gates bloquants passent" in l), default=-1)
    tb = [i for i, l in enumerate(lignes) if l.startswith("Traceback")]
    if tb and tb[-1] > max(dernier_bilan, i_preuve, i_declare, i_ci_vert):
        fin = [l.strip() for l in lignes[tb[-1]:] if l.strip()]
        return {"etat": "ECHEC", "motif": (fin[-1] if fin else "Traceback")[:240]}
    if rc != "0":
        if preuve is not None:
            return {"etat": "ECHEC", "motif": "rc=%s %s" % (rc, ligne_preuve[:200])}
        # Sans Traceback ni preuve, la cause est souvent une ligne de verdict DEJA ecrite (gate ❌, FAIL, ERROR) :
        # « sans motif lisible » la taisait (pre-controles du 13/10, rouges sur des gates nommees dans le journal).
        parlantes = [l for l in non_vides if "❌" in l or _re.search(r"\b(FAIL|FAILED|ERROR|Error|ERREUR)\b", l)]
        return {"etat": "ECHEC", "motif": "rc=%s %s" % (
            rc, _ANSI.sub("", parlantes[-1])[:200] if parlantes else "sans motif lisible dans le journal ni le .err")}
    if preuve is not None:
        if any(preuve.get(k, "0") != "0" for k in _DEFAILLANCES_CI):
            return {"etat": "ECHEC", "motif": ligne_preuve[:240]}
        if preuve.get("etat") != "SUITE_COMPLETE":
            return {"etat": "TERMINE_NON_VERIFIE", "motif": "suite incomplete : " + ligne_preuve[:200]}
        return {"etat": "DECLARE",
                "motif": "preuve CI du producteur, NON verifiee (JUnit) : " + ligne_preuve[:200]}
    pyt = _resume_pytest(lignes)
    if pyt is not None and pyt["echecs"]:
        return {"etat": "ECHEC", "motif": "rc=0 MAIS %d echec(s)/erreur(s) pytest : %s"
                % (pyt["echecs"], pyt["derniere_rouge"][:200])}
    if pyt is not None and n_chunks is None:
        return {"etat": "DECLARE", "motif": "resume pytest du producteur : %d verts sur %d resume(s), NON verifie (JUnit)"
                % (pyt["passed"], pyt["lignes"])}
    if n_chunks is None and i_declare >= 0:
        return {"etat": "DECLARE", "motif": "bilan du producteur, NON verifie : " + ligne_declare[:200]}
    if n_chunks is None:
        return {"etat": "TERMINE_NON_VERIFIE", "motif": "rc=0 sans ligne de bilan : le silence n'est pas un succes"}
    if n_chunks == 0:
        return {"etat": "VIDE", "chunks": 0, "motif": "bilan a 0 chunk"}
    return {"etat": "DECLARE", "chunks": n_chunks,
            "motif": "bilan du producteur, NON verifie en base"}


def _queue_du_journal(log: Path) -> tuple[str, str]:
    """Les derniers octets du journal, et DIT s'il a ete tronque (borne annoncee)."""
    try:
        taille = log.stat().st_size
        with log.open("rb") as f:
            if taille > _QUEUE_OCTETS:
                f.seek(taille - _QUEUE_OCTETS)
            brut = f.read()
    except OSError as e:
        return "", "journal illisible (%s)" % type(e).__name__
    note = "" if taille <= _QUEUE_OCTETS else "lu sur les %d Ko de fin" % (_QUEUE_OCTETS // 1024)
    return brut.decode("utf-8", errors="replace"), note


def _activite_arbre(pid):
    """(cpu_s, octets_io, operations_io) cumules du process ET de ses enfants. None = ILLISIBLE -- jamais « inactif ».

    2026-10-13 : un cycle de soif a ete declare FIGE apres 15 min de journal muet, alors que son ENFANT lisait
    37 Mo/s dans la base (balayage de 45 Go, qui ne journalise rien). Le wrapper de run_job reste a 0 % pendant que
    l'enfant travaille : seul l'ARBRE dit la verite (« le CPU du wrapper n'est pas celui de l'enfant »).

    2026-10-15 : le pack natif a ete declare FIGE alors que son enfant ATTENDAIT l'embedder :8099 (connexion etablie,
    CPU du serveur en hausse). Sous Windows, le reseau se compte dans `other_bytes`/`other_count`, pas dans
    read/write : mesure sur 15 s, enfant +667 operations et +31 Ko « other », 0 octet lu ou ecrit ; temoin inactif,
    0 operation. Le travail d'un client se fait dans le serveur : seules ses operations d'E/S le trahissent."""
    if not pid:
        return None
    try:
        import psutil

        p = psutil.Process(int(pid))
        procs = [p] + p.children(recursive=True)
    except Exception:  # noqa: BLE001 -- muet-ok : None = ILLISIBLE, dit par l'appelant
        return None
    cpu, io, ops, lus = 0.0, 0, 0, 0
    for q in procs:
        try:
            t = q.cpu_times()
            c = q.io_counters()
        except Exception:  # noqa: BLE001 -- muet-ok : process illisible ou parti, compte par `lus`
            continue
        cpu += t.user + t.system
        # `other_*` n'existe que sous Windows (reseau, peripheriques) : absent = 0, pas une erreur.
        io += c.read_bytes + c.write_bytes + getattr(c, "other_bytes", 0)
        ops += c.read_count + c.write_count + getattr(c, "other_count", 0)
        lus += 1
    return (cpu, io, ops) if lus else None


SEUIL_OPS = 50  # operations d'E/S par intervalle : temoin inactif mesure a 0, client en attente d'un serveur a ~2 700/min


def _arbre_progresse(act, ref) -> bool:
    """L'arbre a-t-il progresse depuis `ref` ? CPU > 0,5 s, OU E/S > 1 Mo, OU plus de SEUIL_OPS operations.
    Une mesure a deux champs (ancienne forme, injectee par les NR) se juge sur CPU et octets seuls."""
    if act[0] - ref[0] > 0.5 or act[1] - ref[1] > 1_000_000:
        return True
    return len(act) > 2 and len(ref) > 2 and act[2] - ref[2] > SEUIL_OPS


def _pid_du_job(base: Path, job: str):
    try:
        import json

        return json.loads((base / ("%s.json" % job)).read_text(encoding="utf-8")).get("pid")
    except Exception:  # noqa: BLE001 -- muet-ok : pid inconnu = activite ILLISIBLE, dite au verdict
        return None


PLAFOND_RESULTAT = 1500


def _lignes_resultat(texte: str, plafond: int = PLAFOND_RESULTAT) -> str:
    """Lignes RESULTAT du journal, plafonnees. 5/11 (owner, tokens) : la fin de job porte son verdict, sans `job_status`."""
    garde, total, taille = [], 0, 0
    for ligne in texte.splitlines():
        if not ligne.startswith("RESULTAT"):
            continue
        total += 1
        if taille + len(ligne) + 1 <= plafond:
            garde.append(ligne)
            taille += len(ligne) + 1
    if total > len(garde):
        garde.append("[tronque : %d ligne(s) RESULTAT de plus dans le journal]" % (total - len(garde)))
    return "\n".join(garde)


def surveiller(job: str, gel_s: int, max_s: int, intervalle: int, ecrire=print,
               jobs_dir=None, horloge=time.time, dormir=time.sleep, activite=None,
               barriere: bool = False, etat_json=None, battement_s: int = 0,
               depart_job: float | None = None) -> int:
    """Surveille un job. `jobs_dir`/`horloge`/`dormir` existent pour le NR.

    Une constante figee a l'import ne se redirige pas : sans ce parametre, le
    test ne pourrait pas fabriquer un job temoin, et le module resterait
    verifie seulement « par lecture ». Defaut paye ailleurs le meme jour --
    une redirection qui court-circuite le point d'injection casse d'abord la
    testabilite.
    """
    base = Path(jobs_dir) if jobs_dir else JOBS
    rc = base / ("%s.rc" % job)
    log = base / ("%s.log" % job)
    debut = horloge()
    dernier_vu = None
    dernier_progres = debut
    activite = activite or _activite_arbre
    act_ref, arbre_dit = None, False
    dernier_battement = None

    while True:
        if rc.exists():
            try:
                code = rc.read_text(encoding="utf-8", errors="replace").strip()
            except OSError as e:
                code = "ILLISIBLE (%s)" % type(e).__name__
            # Les Traceback partent sur STDERR (`.err`), pas dans le `.log` : sans lui,
            # un echec etait note ECHEC mais SANS son motif (controle du 2026-09-23).
            texte, note = _queue_du_journal(log)
            texte_err, _ = _queue_du_journal(base / ("%s.err" % job))
            b = lire_bilan(texte + "\n" + texte_err, code)
            resultat = _lignes_resultat(texte)
            if barriere:
                echec = (code != "0") or (b.get("etat") in ("ECHEC", "ARRET_GARDE"))
                echecs = [job] if echec else []
                termines = 0 if echecs else 1
                ligne = _formater_ligne_barriere(
                    termines=termines,
                    echecs=echecs,
                    gels=[],
                    expire=False,
                    pointeur=str(rc),
                )
                ecrire(ligne)
            else:
                ecrire("JOB %s TERMINE rc=%s — le rc est un SIGNAL, le verdict se lit "
                       "sur l'artefact (JUnit, rapport), jamais sur lui | bilan %s%s : %s%s%s"
                       % (job, code, b["etat"],
                          "(%d)" % b["chunks"] if b.get("chunks") is not None else "",
                          b["motif"], (" [%s]" % note) if note else "",
                          ("\n" + resultat) if resultat else ""))
            return 0

        m = _mtime(log)
        maintenant = horloge()
        if m is None:
            # Journal pas encore cree, ou illisible : on ne conclut pas.
            dernier_progres = maintenant if dernier_vu is None else dernier_progres
        elif m != dernier_vu:
            dernier_vu = m
            dernier_progres = maintenant

        # L'ARBRE du job progresse-t-il (CPU, octets ou operations d'E/S depuis la reference) ? Alors ce n'est pas
        # un gel, meme si le journal se tait.
        act = activite(_pid_du_job(base, job))
        if act is not None and act_ref is not None and _arbre_progresse(act, act_ref):
            if not barriere and maintenant - dernier_progres > intervalle and not arbre_dit:
                ecrire("JOB %s journal muet depuis %d min MAIS son arbre travaille (CPU +%.1f s, I/O +%.1f Mo%s) -- pas FIGE"
                       % (job, int((maintenant - dernier_progres) / 60), act[0] - act_ref[0],
                          (act[1] - act_ref[1]) / 1e6,
                          ", %d operations" % (act[2] - act_ref[2]) if len(act) > 2 and len(act_ref) > 2 else ""))
                arbre_dit = True
            dernier_progres = maintenant
        if act is not None:
            act_ref = act

        # DECOMPTE (owner 08/12 « tu peux pas afficher un decompte de temps dans monitor ? ») : l'ecoule se compte
        # depuis le DEPART DU JOB (creation de son journal), jamais depuis le debut de la veille, et l'heure vient de
        # l'horloge -- pas d'une estimation. NR test_job_watch_battement_nr.
        if battement_s and not barriere and (dernier_battement is None or maintenant - dernier_battement >= battement_s):
            dernier_battement = maintenant
            ecrire(_ligne_battement(job, log, maintenant, depart_job, debut))

        if barriere:
            _sauvegarder_etat_json({
                "mode": "job",
                "job": job,
                "depuis_s": int(maintenant - debut),
            }, chemin_json=etat_json)

        if maintenant - dernier_progres > gel_s:
            if barriere:
                ligne = _formater_ligne_barriere(
                    termines=0,
                    echecs=[],
                    gels=[job],
                    expire=False,
                    pointeur=str(log),
                )
                ecrire(ligne)
            else:
                ecrire("JOB %s FIGE — journal sans ecriture depuis %d min, aucun .rc, et son arbre %s"
                       % (job, int((maintenant - dernier_progres) / 60),
                          "INACTIF (CPU, octets et operations d'E/S stables)" if act is not None
                          else "ILLISIBLE (activite non lue : verdict tire du seul journal)"))
            return 0

        if maintenant - debut > max_s:
            if barriere:
                ligne = _formater_ligne_barriere(
                    termines=0,
                    echecs=[],
                    gels=[],
                    expire=True,
                    pointeur=str(log),
                )
                ecrire(ligne)
            else:
                ecrire("JOB %s TOUJOURS EN COURS apres %d min — ni fin ni gel detecte"
                       % (job, int((maintenant - debut) / 60)))
            return 0

        dormir(intervalle)


def _ligne_battement(job, log, maintenant, depart_job, debut):
    """Une ligne de decompte : heure locale, ecoule depuis le depart du job, derniere ligne du journal."""
    depart, source = depart_job, "job"
    if depart is None:
        try:
            depart = log.stat().st_ctime   # Windows : date de CREATION du journal = depart du job
        except OSError:
            depart, source = debut, "veille"   # journal pas encore cree : dit, pas deguise
    ecoule = max(0, int(maintenant - depart))
    texte, _ = _queue_du_journal(log)
    derniere = next((l.strip() for l in reversed((texte or "").splitlines()) if l.strip()), "(journal vide)")
    return "[%s] JOB %s en cours depuis %d min %d s (depart %s %s) | %s" % (
        time.strftime("%H:%M:%S", time.localtime(maintenant)), job, ecoule // 60, ecoule % 60, source,
        time.strftime("%H:%M:%S", time.localtime(depart)), derniere[:160])


def _ecouteur_hub(port: int = 8766):
    """(pid, create_time) du processus en LISTEN sur `port` ; None si personne ; "ILLISIBLE" si refusé."""
    try:
        import psutil

        for c in psutil.net_connections(kind="tcp"):
            if c.status == psutil.CONN_LISTEN and c.laddr and c.laddr.port == port:
                # Hub sous un autre compte (10/11) : LISTEN visible, pid masque -> ILLISIBLE, jamais « personne ».
                if not c.pid:
                    return "ILLISIBLE"
                return c.pid, psutil.Process(c.pid).create_time()
        return None
    except Exception:  # noqa: BLE001 - muet-ok : rendu comme ILLISIBLE, jamais comme absence
        return "ILLISIBLE"


def _hub_sain(port: int = 8766) -> bool:
    try:
        import urllib.request

        with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=5) as r:
            return r.status == 200 and b'"ok"' in r.read(400)
    except Exception:  # noqa: BLE001 - muet-ok : un hub qui ne repond pas n'est pas sain, on re-sonde
        return False


JOURNAL_ORDRES = Path(__file__).resolve().parent.parent / "logs" / "ordres_bureau.jsonl"
_FENETRE_ORDRE_S = 180.0  # un ordre restart vit 120 s au tray ; le moniteur peut etre arme apres le boot


def _boot_atteint_journal(t_min: float, t_max: float | None = None):
    """(pid, boot_ts) du dernier ordre restart(-hub) ATTEINT dont le boot est dans [t_min, t_max], sinon None.
    Preuve ecrite par le hub NEUF au boot (forge_ordres_bureau.solder_redemarrages). Un boot posterieur a
    l'horloge de la veille est incoherent (horloge factice, journal d'un autre temps) : il ne prouve rien."""
    import json

    try:
        lignes = JOURNAL_ORDRES.read_text(encoding="utf-8", errors="replace").splitlines()[-300:]
    except OSError:  # muet-ok : journal illisible = pas de preuve ; l'ecouteur et la borne max_s tranchent
        return None
    # 23/11 (owner « tu devrais capter seul les reboot ») : l'`atteint` de l'ordre PRECEDENT, encore dans la fenetre,
    # etait pris pour la relance attendue (faux « HUB RELANCE pid=2708 » x2). Seul l'atteint de l'ordre de
    # redemarrage le plus recemment DEPOSE prouve la relance. NR test_veille_hub_restart_ordre_courant_nr.
    evts = []
    for ligne in lignes:
        try:
            evts.append(json.loads(ligne))
        except ValueError:  # muet-ok : ligne tronquee ignoree, les autres preuves restent lues
            continue
    redem = [e for e in evts if e.get("action") in ("restart", "restart-hub")]
    deposes = [e for e in redem if e.get("evenement") == "depose"]
    courant = deposes[-1].get("id") if deposes else None
    for e in reversed(redem):
        if courant is not None and e.get("id") != courant:
            continue
        if e.get("evenement") == "atteint":
            p = e.get("preuve") or {}
            boot = float(p.get("boot_hub_ts") or 0)
            if boot >= t_min and (t_max is None or boot <= t_max):
                return p.get("pid"), boot
    return None


def surveiller_hub_restart(max_s: int, intervalle: int, port: int = 8766,
                           _horloge=time.time, _dormir=time.sleep) -> int:
    """Après `demander_ordre ordre=restart-hub` : rend la main quand un processus NÉ APRÈS le début de
    la veille écoute `port` ET répond à /health (owner 9/11 : « tu es censé récupérer automatiquement »).

    Une seule ligne finale, toutes issues dites : HUB RELANCE (rc 0), HUB NON_RELANCE (borne atteinte :
    ordre refusé, expiré, ou hub resté l'ancien ; rc 1), HUB ILLISIBLE (écouteur jamais lisible ; rc 2).
    REQUESTED != ACHIEVED : seul le nouveau processus sain prouve la relance.
    """
    t0 = _horloge()
    illisible_seul = True
    while True:
        vu = _ecouteur_hub(port)
        if vu != "ILLISIBLE":
            illisible_seul = False
        ne_pendant_la_veille = isinstance(vu, tuple) and vu[1] >= t0 - 2
        if ne_pendant_la_veille and _hub_sain(port):
            print("HUB RELANCE pid=%s ne=%+.0fs apres le debut de la veille : constater l'effet du nouveau code"
                  % (vu[0], vu[1] - t0), flush=True)
            return 0
        # Second observateur (10/11) : ecouteur ILLISIBLE (hub sous un autre compte) -> l'evenement `atteint` du
        # journal des ordres, ecrit par le hub NEUF, avec /health sain.
        # 20/11 (ordre-ffe482879887) : le Oui au tray peut PRECEDER le demarrage de la veille -> hub neuf ne avant
        # t0, ecouteur LISIBLE, jamais vu. La voie du journal s'ouvre donc aussi a un ecouteur ne avant la veille,
        # a condition que les deux observateurs nomment le MEME pid (sinon ils se contredisent : rien de prouve).
        if not ne_pendant_la_veille:
            j = _boot_atteint_journal(t0 - _FENETRE_ORDRE_S, _horloge() + 5)
            if isinstance(vu, tuple) and j and str(j[0]) != str(vu[0]):
                j = None
            if j and _hub_sain(port):
                print("HUB RELANCE pid=%s (journal des ordres : atteint, boot %+.0fs) : constater l'effet du nouveau "
                      "code" % (j[0], j[1] - t0), flush=True)
                return 0
        if _horloge() - t0 >= max_s:
            if illisible_seul:
                print("HUB ILLISIBLE : ecouteur :%d jamais lisible en %ds (droits ?) -- ni relance ni echec prouves"
                      % (port, max_s), flush=True)
                return 2
            print("HUB NON_RELANCE en %ds : ordre refuse, expire, ou ancien processus toujours la (%s)"
                  % (max_s, vu), flush=True)
            return 1
        _dormir(intervalle)


def _module_veille():
    """forge_watch_agent porte la base, la lecture des etapes et le verdict : on le reutilise (pas de second systeme)."""
    racine = Path(__file__).resolve().parents[1]
    for p in (str(racine.parent), str(racine), str(racine / "app")):
        if p not in sys.path:
            sys.path.insert(0, p)
    try:
        from nokido_agent.app import forge_watch_agent as wa
    except Exception:  # noqa: BLE001 - arbre sans paquet nokido_agent
        import forge_watch_agent as wa
    return wa


def _etat_veille(wa, db, chain_id) -> tuple:
    """(verdict, step, status, n_stored) d'une chaine, lu en mode=ro ; verdict `indetermine` si illisible,
    `absente` si la ligne watch_jobs n'existe pas (une purge efface aussi : absente n'est pas echouee)."""
    import sqlite3
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % Path(db).as_posix(), uri=True, timeout=5)
    except Exception:  # noqa: BLE001
        return ("indetermine", "", "", 0)
    try:
        row = conn.execute("SELECT status, step, n_stored FROM watch_jobs WHERE id=?", (chain_id,)).fetchone()
        if row is None:
            return ("absente", "", "", 0)
        stored = int(row[2] or 0)
        return (wa.verdict_chaine(wa._nodes_du_job(conn, chain_id), stored), row[1] or "", row[0] or "", stored)
    except Exception:  # noqa: BLE001 - illisible n'est ni vide ni echoue
        return ("indetermine", "", "", 0)
    finally:
        conn.close()


def surveiller_veilles(ids, max_s, intervalle, gel_s, db=None, ecrire=None, horloge=time.time,
                       dormir=time.sleep) -> int:
    """Monitor gratuit des chaines de veille (owner 16/11). Une ligne par CHANGEMENT d'etat ; rend 0 quand
    toutes ont un verdict terminal, 1 a l'expiration (verdicts en cours cites), une ligne GEL apres gel_s muets."""
    ecrire = ecrire or (lambda s: print(s, flush=True))
    wa = _module_veille()
    db = db or str(wa.DB)
    t0 = horloge()
    vus, dernier, gel_dit = {}, t0, False
    while True:
        etats = {i: _etat_veille(wa, db, i) for i in ids}
        for i, e in etats.items():
            if e != vus.get(i):
                ecrire("VEILLE %s verdict=%s step=%s status=%s stored=%d" % (i, *e))
                vus[i], dernier, gel_dit = e, horloge(), False
        if all(e[0] not in ("en_cours", "indetermine") for e in etats.values()):
            ecrire("BILAN veilles " + " ".join("%s=%s(%d)" % (i, e[0], e[3]) for i, e in etats.items())
                   + " -- verdict deduit des etapes ; le contenu se lit dans biblio_raw et le RAG")
            return 0
        if horloge() - t0 >= max_s:
            ecrire("EXPIRE veilles apres %ds : " % max_s
                   + " ".join("%s=%s/%s" % (i, e[0], e[1]) for i, e in etats.items()))
            return 1
        if not gel_dit and horloge() - dernier >= gel_s:
            ecrire("GEL veilles : aucun changement depuis %ds (satiete RAM ? consommateur NokidoWatchAgent ?)"
                   % int(horloge() - dernier))
            gel_dit = True
        dormir(intervalle)


_ORDRE_EN_ATTENTE = frozenset({"depose", "pris"})


def surveiller_ordre(ordre_id, max_s=900, intervalle=2, journal=None, ecrire=print, horloge=time.time,
                     dormir=time.sleep) -> int:
    """Owner 13/12 « tu devrais le monitorer a chaque fois » : suit UNE decision deposee au tray dans
    logs/ordres_bureau.jsonl. Chaque evenement neuf de l'ordre = une ligne ; le premier evenement qui n'est plus
    une attente (depose, pris) est la decision : on l'imprime et on rend la main. Journal illisible : dit, jamais
    lu comme « pas de decision ». NR tests/nr/test_job_watch_ordre_nr.py."""
    import json as _json

    chemin = Path(journal) if journal else Path(__file__).resolve().parents[1] / "logs" / "ordres_bureau.jsonl"
    vus, debut, illisible_dit = 0, horloge(), False
    while True:
        try:
            lignes = chemin.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            if not illisible_dit:
                ecrire("ORDRE %s : journal ILLISIBLE (%s) -- l'absence de decision n'est pas prouvee"
                       % (ordre_id, type(exc).__name__))
                illisible_dit = True
            lignes = []
        evts = []
        for brut in lignes:
            if ordre_id not in brut:
                continue
            try:
                e = _json.loads(brut)
            except ValueError:  # muet-ok : ligne tronquee en cours d'ecriture, relue au tour suivant
                continue
            if ordre_id in (e.get("id"), e.get("ordre")):
                evts.append(e)
        for e in evts[vus:]:
            nom = str(e.get("evenement") or "?")
            extra = " ".join("%s=%s" % (k, e[k]) for k in ("action", "consommateur", "oui", "motif") if k in e)
            ecrire("ORDRE %s %s %s" % (ordre_id, nom, extra))
            if nom.lower() not in _ORDRE_EN_ATTENTE:
                return 0
        vus = len(evts)
        if horloge() - debut >= max_s:
            ecrire("ORDRE %s : AUCUNE decision en %d s (en attente au tray)" % (ordre_id, max_s))
            return 3
        dormir(intervalle)


_COMMANDE_FINIE = ("faite", "annulee")


def _lire_commandes():
    """Evenements du journal des commandes du tray, par la lecture de l'organe (meme chemin, meme parseur)."""
    racine = str(Path(__file__).resolve().parents[1])
    if racine not in sys.path:
        sys.path.insert(0, racine)
    from app import forge_ordres_bureau as _ob  # noqa: PLC0415 -- import tardif : le veilleur reste leger

    return _ob._evenements_commandes()  # pylint: disable=protected-access


def surveiller_commande(cmd_id, max_s=1800, intervalle=3, lire=None, ecrire=print, horloge=time.time,
                        dormir=time.sleep) -> int:
    """17/12 : suit UNE commande deposee au tray (cmd-<hex>) jusqu'a `faite` ou `annulee` ; imprime l'extrait
    rendu par l'owner. Journal illisible : DIT, jamais lu comme « pas encore faite ». rc 0 = fin, 3 = delai.
    NR tests/nr/test_job_watch_commande_nr.py."""
    lire = lire or _lire_commandes
    debut, illisible_dit = horloge(), False
    while True:
        try:
            evts = [e for e in (lire() or []) if isinstance(e, dict) and e.get("id") == cmd_id]
        except Exception as exc:  # noqa: BLE001 -- illisible n'est pas « en attente »
            if not illisible_dit:
                ecrire("COMMANDE %s : journal ILLISIBLE (%s) -- l'absence de fin n'est pas prouvee"
                       % (cmd_id, type(exc).__name__))
                illisible_dit = True
            evts = []
        fin = next((e for e in evts if e.get("evt") in _COMMANDE_FINIE), None)
        if fin is not None:
            extrait = str(fin.get("texte") or fin.get("sortie") or "")[:600]
            ecrire("COMMANDE %s %s %s" % (cmd_id, fin.get("evt"), extrait))
            return 0
        if horloge() - debut >= max_s:
            ecrire("COMMANDE %s : pas de fin en %d s (en attente au tray)" % (cmd_id, max_s))
            return 3
        dormir(intervalle)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # `--job` et `--task` s'excluent : un seul sujet par surveillance. Sans
    # `required`, oublier les deux rendrait un usage, pas un plantage.
    cible = ap.add_mutually_exclusive_group(required=True)
    cible.add_argument("--job", help="job_id rendu par run_job")
    cible.add_argument("--task", help="task_id d'une tache M2M (tasks.db)")
    cible.add_argument("--pair", nargs="?", const="", metavar="CLIENT",
                       help="quarantaine des pairs cloud (claude.ai...) : premier depot neuf ; CLIENT optionnel")
    cible.add_argument("--delegations", action="store_true",
                       help="suit les delegations du demandeur (tasks.db) : transitions et gels")
    cible.add_argument("--hub-restart", action="store_true",
                       help="apres un ordre restart-hub : rend la main quand un NOUVEAU hub ecoute :8766 et repond")
    cible.add_argument("--ordre", metavar="ORDRE_ID",
                       help="decision deposee au tray (ordre-<hex>) : evenements, rend la main a la decision")
    cible.add_argument("--veille", metavar="WJ_IDS",
                       help="chaines de veille approfondie wj_a[,wj_b] : changements d'etat, verdict final")
    ap.add_argument("--listen", action="store_true",
                    help="avec --delegations : PUSH par subscriptions/listen, repli sondage")
    ap.add_argument("--gel-s", "--gel", type=int, default=300,
                    help="silence (journal, ou progression d'une delegation) au-dela duquel on declare un GEL")
    ap.add_argument("--max-s", "--max", type=int, default=4800, help="borne dure")
    ap.add_argument("--intervalle", type=int, default=20)
    ap.add_argument("--battement", type=int, default=0, metavar="S",
                    help="--job : toutes les S secondes, heure + ecoule depuis le depart du job + derniere ligne")
    ap.add_argument("--de", default=None,
                    help="demandeur : filtre sur from_agent (insensible a la casse)")
    ap.add_argument("--une-fois", action="store_true",
                    help="une seule lecture : on imprime la vue et on rend la main")
    ap.add_argument("--db", default=None,
                    help="base des delegations (defaut sandbox/tasks.db)")
    ap.add_argument("--barriere", action="store_true", default=None,
                    help="mode barriere : aucun stdout avant la fin ou max-s, avancement dans job_watch_etat.json, 1 ligne JSON finale")
    ap.add_argument("--flux", action="store_true",
                    help="mode flux : conserve ou force l'ancien flux d'evenements ligne par ligne")
    a = ap.parse_args(argv)
    if a.listen:
        if not a.delegations or a.barriere or a.une_fois:
            print("REFUS : --listen va avec --delegations seul (ni --barriere ni --une-fois)")
            return 2
        return ecouter_delegations(db=a.db, de=a.de, gel_s=a.gel_s, max_s=a.max_s, intervalle=a.intervalle)
    if a.veille:
        ids = [x for x in a.veille.split(",") if x]
        if not ids or any(not _re.fullmatch(r"wj_[0-9a-f]+", x) for x in ids):
            print("REFUS : --veille attend des identifiants wj_<hex> separes par des virgules")
            return 2
        return surveiller_veilles(ids, a.max_s, a.intervalle, a.gel_s, db=a.db)
    if a.ordre:
        if _re.fullmatch(r"cmd-[0-9a-f]{6,32}", a.ordre):  # 17/12 : commande deposee au tray
            return surveiller_commande(a.ordre, max_s=min(a.max_s, 1800), intervalle=min(a.intervalle, 3))
        if not _re.fullmatch(r"ordre-[0-9a-f]{6,32}", a.ordre):
            print("REFUS : --ordre attend un identifiant ordre-<hex> ou cmd-<hex>")
            return 2
        return surveiller_ordre(a.ordre, max_s=min(a.max_s, 1800), intervalle=min(a.intervalle, 3))
    if a.hub_restart:
        return surveiller_hub_restart(max_s=min(a.max_s, 900), intervalle=min(a.intervalle, 5))
    if a.delegations:
        mode_barriere = False if a.flux else True
        if a.barriere is not None:
            mode_barriere = a.barriere
        return suivre_delegations(db=a.db, de=a.de, gel_s=a.gel_s, max_s=a.max_s,
                                  intervalle=a.intervalle, une_fois=a.une_fois,
                                  barriere=mode_barriere)
    if a.pair is not None:
        if any(c in a.pair for c in "/\\%_") or ".." in a.pair:
            print("REFUS : --pair attend un identifiant de client, pas un motif")
            return 2
        return surveiller_pair(a.pair or None, a.max_s, a.intervalle)
    sujet = a.job or a.task
    if "/" in sujet or "\\" in sujet or ".." in sujet:
        print("REFUS : --job/--task est un identifiant, pas un chemin")
        return 2
    mode_barriere = bool(a.barriere) and not bool(a.flux)
    if a.task:
        return surveiller_tache(a.task, a.gel_s, a.max_s, a.intervalle, db=a.db,
                                barriere=mode_barriere)
    return surveiller(a.job, a.gel_s, a.max_s, a.intervalle,
                      barriere=mode_barriere, battement_s=max(0, a.battement))


# ── SUIVI DES DELEGATIONS (owner 22/10) ──────────────────────────────────────
# Une delegation confiee a un autre agent vit dans `sandbox/tasks.db` : c'est la
# source UNIQUE (agent, statut, progression, reaffectations). Ce module la LIT --
# il n'invente ni table ni emetteur : une transition se DEDUIT de deux lectures
# (le statut ou l'agent a change).
#
# LECTURE SEULE (`mode=ro`) : un suiveur n'ecrit jamais dans l'etat qu'il observe.

_EN_VOL = ("pending", "running", "claimed", "assigned")
_LIMITE_DEFAUT = 200


def _ts_epoch(brut, fuseau=None):
    """Instant (epoch UTC, float) d'un horodatage `tasks`, ou None si illisible.

    Deux formes coexistent : l'ISO TEXT ecrit par le producteur
    (`2026-10-21T22:35:35.211392`) et l'epoch REAL (les tests). Une date SANS
    fuseau est lue en UTC (le contrat du suivi) ; le producteur ecrit en heure
    LOCALE, d'ou le repli de `_age_s`.
    """
    import datetime as _dt
    if brut is None or isinstance(brut, bool):
        return None
    if isinstance(brut, (int, float)):
        return float(brut)
    texte = str(brut).strip()
    if not texte:
        return None
    try:
        return float(texte)
    except ValueError:  # muet-ok : essai suivant (formats iso/strptime)
        pass
    moment = None
    try:
        moment = _dt.datetime.fromisoformat(texte.replace("Z", "+00:00"))
    except ValueError:  # muet-ok : essai suivant (formats strptime)
        for forme in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                moment = _dt.datetime.strptime(texte, forme)
                break
            except ValueError:  # muet-ok : format non correspondant
                continue
    if moment is None:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=fuseau or _dt.timezone.utc)
    return moment.timestamp()


def _age_s(maintenant, brut):
    """Age en secondes (int) d'un horodatage, ou None s'il est illisible ou futur.

    Lecture UTC d'abord -- c'est le contrat. Si elle donne un FUTUR, on relit en
    heure locale : le producteur ecrit l'heure locale (forge_mcp_registry), et un
    age negatif ne veut rien dire (une lecture qui ment non plus). Un horodatage
    encore futur apres les deux lectures vaut INCONNU (None), pas un age negatif.
    """
    import datetime as _dt
    epoch = _ts_epoch(brut)
    if epoch is None or maintenant is None:
        return None
    age = int(maintenant - epoch)
    if age >= 0:
        return age
    local = _ts_epoch(brut, _dt.datetime.now().astimezone().tzinfo)
    if local is not None and maintenant - local >= 0:
        return int(maintenant - local)
    return None


def _nb_reaffectations(brut):
    """Nombre de reaffectations tracees, ou None si la trace est illisible.

    `reaffectations` porte une LISTE JSON ([{de, vers, motif, quand}]) : ce qu'on
    lit, c'est le nombre. Une trace illisible vaut None (INCONNU) -- jamais 0,
    qui dirait « aucune reaffectation » alors qu'on n'a rien lu.
    """
    if brut is None:
        return None
    if isinstance(brut, (list, tuple)):
        return len(brut)
    texte = str(brut).strip()
    if not texte:
        return None
    import json as _json
    try:
        trace = _json.loads(texte)
    except (ValueError, TypeError):
        return None
    return len(trace) if isinstance(trace, list) else None


def _lire_taches(db=None, maintenant=None, de=None, statuts=None, limite=_LIMITE_DEFAUT):
    """(taches, motif) -- les taches lues dans `tasks.db`, ou le motif de l'echec.

    LECTURE SEULE (`mode=ro`), comme `_etat_tache`. Une base absente ou
    illisible ne rend JAMAIS « aucune tache » : elle rend un MOTIF, que l'appelant
    DIT (ILLISIBLE != PAS_LA). Les colonnes absentes d'un schema ancien sont
    ignorees, pas fatales ; seule l'absence de `id` ou de `from_agent` (quand on
    filtre dessus) est signalee.
    """
    import sqlite3
    chemin = Path(db) if db else TACHES
    if not chemin.exists():
        return [], "base absente (%s)" % chemin
    try:
        con = sqlite3.connect("file:%s?mode=ro" % chemin.as_posix(), uri=True, timeout=3)
    except Exception as e:  # noqa: BLE001 -- muet-ok : le motif est rendu au caller
        return [], "base ILLISIBLE (%s: %s)" % (type(e).__name__, e)
    try:
        try:
            colonnes = {r[1] for r in con.execute("PRAGMA table_info(tasks)")}
        except Exception as e:  # noqa: BLE001
            return [], "schema ILLISIBLE (%s: %s)" % (type(e).__name__, e)
        if not colonnes:
            return [], "table `tasks` absente (%s)" % chemin
        if "id" not in colonnes:
            return [], "table `tasks` sans `id` (%s)" % chemin
        if de and "from_agent" not in colonnes:
            return [], "colonne `from_agent` absente : filtre `de` inapplicable (%s)" % chemin
        vues = ("id", "agent", "status", "from_agent", "created_at", "progress_at", "reaffectations", "result",
                "cause_echec", "lourdeur", "motif_attente")
        dispo = [c for c in vues if c in colonnes]
        requete = "SELECT %s FROM tasks" % ", ".join(dispo)
        params = []
        clauses = []
        if statuts:
            clauses.append("status IN (%s)" % ",".join("?" * len(statuts)))
            params.extend(statuts)
        if de:
            # `from_agent` porte le delegant : `agt_claude` doit matcher `claude`.
            clauses.append("(LOWER(from_agent) = LOWER(?) OR LOWER(from_agent) LIKE ?)")
            params.extend([de, "%_" + str(de).lower()])
        if clauses:
            requete += " WHERE " + " AND ".join(clauses)
        if "created_at" in colonnes:
            requete += " ORDER BY created_at DESC"
        if limite:
            requete += " LIMIT %d" % int(limite)
        try:
            lignes = con.execute(requete, params).fetchall()
        except Exception as e:  # noqa: BLE001
            return [], "lecture ILLISIBLE (%s: %s)" % (type(e).__name__, e)
    finally:
        con.close()
    taches = []
    for ligne in lignes:
        d = dict(zip(dispo, ligne))
        st_val = d.get("status")
        taches.append({
            "task_id": d.get("id"),
            "agent": d.get("agent"),
            "statut": st_val,
            "de": d.get("from_agent"),
            "age_s": _age_s(maintenant, d.get("created_at")),
            "depuis_progres_s": _age_s(maintenant, d.get("progress_at")),
            "reaffectations": _nb_reaffectations(d.get("reaffectations")),
            "result": d.get("result"),
            "cause_echec": d.get("cause_echec"),
            "lourdeur": d.get("lourdeur"),
            "motif_attente": d.get("motif_attente") if st_val == "pending" else None,
        })
    return taches, None


def delegations_en_vol(db=None, maintenant=None, de=None):
    """Les delegations EN VOL (pending, running, claimed, assigned) vues depuis `tasks.db`.

    [{task_id, agent, statut, de, age_s (int ou None), depuis_progres_s (int ou
    None), reaffectations (int ou None)}] -- `age_s` = maintenant - created_at
    (UTC) ; `depuis_progres_s` = maintenant - progress_at, None si absent (un
    progres ILLISIBLE n'est pas un gel) ; `reaffectations` = nombre de
    reaffectations tracees, None si la trace est illisible. `de` filtre le
    demandeur (`from_agent`), insensible a la casse.
    """
    if maintenant is None:
        maintenant = time.time()
    taches, _motif = _lire_taches(db=db, maintenant=maintenant, de=de, statuts=_EN_VOL, limite=None)
    return taches


def transitions(avant, apres):
    """Evenements DEDUITS de deux lectures : NOUVELLE · STATUT · REAFFECTEE.

    Un changement d'AGENT est une REAFFECTEE (la tache passe a un autre
    executeur) ; un changement de STATUT est un STATUT ; une tache vue pour la
    premiere fois est NOUVELLE. Aucun changement -> aucun evenement : le
    silence est l'absence de changement, pas une panne.
    """
    ev = []
    avant = avant or {}
    for tid, etat_apres in (apres or {}).items():
        etat_avant = avant.get(tid) or {}
        agent_avant = etat_avant.get("agent")
        agent_apres = etat_apres.get("agent")
        statut_avant = etat_avant.get("statut")
        statut_apres = etat_apres.get("statut")
        if not etat_avant:
            ev.append({"task_id": tid, "genre": "NOUVELLE", "de": None,
                       "vers": statut_apres, "agent": agent_apres})
            continue
        if agent_avant is not None and agent_apres is not None and agent_avant != agent_apres:
            ev.append({"task_id": tid, "genre": "REAFFECTEE", "de": agent_avant,
                       "vers": agent_apres, "statut": statut_apres})
        if statut_avant != statut_apres:
            e = {"task_id": tid, "genre": "STATUT", "de": statut_avant, "vers": statut_apres, "agent": agent_apres}
            if statut_apres in ("done", "failed"):
                e["livraison"] = _livraison(etat_apres.get("result"), statut_apres)
            ev.append(e)
    return ev


def _livraison(result, statut) -> str:
    """Livraison d'une tache close, par la fonction CANONIQUE de l'executeur (`_statut_livraison`) -- jamais un
    classement reinvente (30/10 : « done » cachait un commit REFUSE, « failed » cachait 2 fichiers ecrits).
    Resultat absent ou fonction illisible -> ILLISIBLE, jamais rien."""
    if not result:
        return "ILLISIBLE"
    # Un status_code EXPLICITE dans le resultat (cloture manuelle : CANCELLED, ...) prime sur la deduction.
    m = _re.search(r'"status_code"\s*:\s*"([A-Z_]+)"', str(result))
    if m:
        return m.group(1)
    try:
        try:
            from nokido_agent.tools.forge_task_executor import _statut_livraison
        except ImportError:  # repli checkout : le pont nokido_agent n'existe pas
            from forge_task_executor import _statut_livraison
        # 6/11 (job_2e450653) : `statut == "done"` fait ok=True ; le verdict reel (artefact ABSENT, recopie...) se lit
        # dans le texte de l'effet, que `_statut_livraison` refuse desormais de promouvoir en SUCCESS.
        return _statut_livraison(statut == "done", str(result)) or "ILLISIBLE"
    except Exception:  # noqa: BLE001 - muet-ok : rendu ILLISIBLE sur la ligne de l'owner, donc dit
        return "ILLISIBLE"


def ligne_evenement(e):
    """Ligne courte d'un evenement : « [12:04:05] job_a REAFFECTEE A -> B ».

    Vide si l'evenement est inconnu : une ligne vide ne se lit pas comme un
    succes, elle ne se lit pas du tout.
    """
    import datetime as _dt
    if not e:
        return ""
    genre = e.get("genre")
    tid = e.get("task_id")
    if not genre or not tid:
        return ""
    horodatage = "[%s]" % _dt.datetime.now().strftime("%H:%M:%S")
    if genre == "REAFFECTEE":
        return "%s %s REAFFECTEE %s -> %s" % (horodatage, tid, e.get("de"), e.get("vers"))
    if genre == "STATUT":
        livraison = (" [%s]" % e["livraison"]) if e.get("livraison") else ""
        return "%s %s STATUT %s -> %s%s" % (horodatage, tid, e.get("de"), e.get("vers"), livraison)
    if genre == "NOUVELLE":
        return "%s %s NOUVELLE %s statut=%s" % (horodatage, tid, e.get("agent") or "?", e.get("vers"))
    return ""


def alertes_gel(vue, gel_s, deja):
    """Alertes de GEL : les taches `running` sans progression depuis plus de `gel_s`.

    Chacune UNE SEULE fois (`deja` est memoise sur place). Une progression
    ILLISIBLE (None) n'est JAMAIS un gel : INCONNU n'est pas NO.
    """
    alertes = []
    for t in vue or []:
        if (t.get("statut") or "") != "running":
            continue
        depuis = t.get("depuis_progres_s")
        if depuis is None:
            continue
        tid = t.get("task_id")
        if depuis > gel_s and tid not in deja:
            deja.add(tid)
            alertes.append({"task_id": tid, "agent": t.get("agent"), "statut": t.get("statut"),
                            "age_s": t.get("age_s"), "depuis_progres_s": depuis})
    return alertes


def _ecrire_ligne(ligne):
    """Ecrit UNE ligne sur stdout et la FLUSH immediatement : un Monitor qui reveille
    sa boucle sur chaque ligne ne peut pas attendre un tampon plein."""
    print(ligne, flush=True)


def _id_court(task_id):
    """Identifiant court : les deux premiers segments (`job_15787c78_...` -> `job_15787c78`).

    Le demandeur et l'horodatage du suffixe sont du bruit pour une vue ; les
    evenements, eux, gardent l'identifiant COMPLET (c'est lui qu'on relit).
    """
    if not task_id:
        return "?"
    morceaux = str(task_id).split("_")
    return "_".join(morceaux[:2]) if len(morceaux) > 1 else str(task_id)


def _ligne_vue(t):
    """Ligne de vue d'une delegation : id court, agent, statut, age, progres, reaff."""
    age = t.get("age_s")
    prog = t.get("depuis_progres_s")
    reaff = t.get("reaffectations")
    agent_brut = t.get("agent") or "?"
    try:
        import os
        import sys
        repo_root = os.getenv("REPO_ROOT") or str(Path(__file__).resolve().parents[1])
        if repo_root and repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from nokido_agent.tools.forge_presence import nom_lisible
        agent_aff = nom_lisible(agent_brut) if agent_brut != "?" else "?"
    except Exception:  # noqa: BLE001  # muet-ok : repli identifiant brut
        agent_aff = agent_brut
    base = "%s %s %s age=%s progres=%s reaff=%s" % (
        _id_court(t.get("task_id")),
        agent_aff,
        t.get("statut") or "?",
        ("%ds" % age) if age is not None else "INCONNU",
        ("%ds" % prog) if prog is not None else "INCONNU",
        str(reaff) if reaff is not None else "INCONNU")
    if t.get("lourdeur"):
        base += " lourdeur=%s" % t["lourdeur"]
    if t.get("motif_attente") and (t.get("statut") or "") == "pending":
        base += " | %s" % t["motif_attente"]
    return base


def _ligne_gel(a):
    """Ligne d'alerte de GEL : une delegation sans battement depuis trop longtemps."""
    import datetime as _dt
    return "[%s] %s GEL %ds sans progres (statut %s) -- une delegation muette n'est pas " \
           "finie : la relancer ou la relire" % (
               _dt.datetime.now().strftime("%H:%M:%S"), a.get("task_id"),
               a.get("depuis_progres_s") or 0, a.get("statut") or "?")


def pid_hub_depuis(services) -> int | None:
    """Pid du service qui ecoute :8766 ; None si le superviseur ne le dit pas : ILLISIBLE, pas un restart."""
    if not isinstance(services, dict):
        return None
    for sv in services.values():
        if isinstance(sv, dict) and sv.get("port") == 8766 and sv.get("pid"):
            return sv["pid"]
    return None


def lire_pid_hub() -> int | None:
    """Lecture au superviseur :8765. Muet = None ; le hub lui-meme n'est jamais sonde pour ca."""
    import json
    import urllib.request

    try:
        with urllib.request.urlopen("http://127.0.0.1:8765/supervisor/status", timeout=5) as f:
            d = json.loads(f.read().decode("utf-8", "replace"))
    except Exception:  # noqa: BLE001  # muet-ok : superviseur muet = pid INCONNU, ligne_hub ne conclut rien
        return None
    return pid_hub_depuis(d.get("services", d) if isinstance(d, dict) else None)


def ligne_hub(avant, apres) -> str | None:
    """Une ligne seulement si deux pids LUS different : le silence du superviseur ne prouve aucun restart."""
    if avant is None or apres is None or avant == apres:
        return None
    return "HUB REDEMARRE : pid %s -> %s" % (avant, apres)


def suivre_delegations(db=None, de=None, gel_s=900, max_s=4800, intervalle=20,
                        une_fois=False, ecrire=None, horloge=time.time, dormir=time.sleep,
                        barriere: bool = True, etat_json=None):
    """Suit les delegations du DEMANDEUR : n'emet que ce qui CHANGE ou ce qui GEL.

    A chaque lecture on prend TOUTES les taches du demandeur -- terminees
    comprises, sinon un `done`/`failed` ne serait JAMAIS vu. Les transitions se
    DEDUISENT de deux lectures (statut ou agent change) ; un gel est une tache
    `running` sans progression depuis plus de `gel_s`, signalee UNE fois chacune.

    `une_fois` : une lecture, la vue imprimee (une ligne par tache), rc 0.
    Sinon : boucle, une ligne par evenement, vidage immediatement (consommable
    par un Monitor), fin sur `max_s`.

    Le silence n'est pas un succes : une base ILLISIBLE est DITE, jamais lue
    comme « aucune delegation ».
    """
    if ecrire is None:
        ecrire = _ecrire_ligne
    chemin = Path(db) if db else TACHES
    if une_fois:
        vue, motif = _lire_taches(db=db, maintenant=time.time(), de=de, statuts=_EN_VOL, limite=None)
        if motif:
            ecrire("DELEGATIONS : %s" % motif)
            return 0
        if not vue:
            ecrire("DELEGATIONS : aucune tache en vol (%s)" % chemin)
            return 0
        for t in vue:
            ecrire(_ligne_vue(t))
        return 0

    debut = horloge()
    etat = {}
    reference = False
    deja = set()
    illisible = 0
    pid_hub = None
    gels_vus = set()
    echecs_vus = set()

    hub_redemarres = []
    while True:
        maintenant = horloge()
        lu = lire_pid_hub()
        ligne = ligne_hub(pid_hub, lu)
        if ligne:
            if not barriere:
                ecrire(ligne)
            else:
                hub_redemarres.append(ligne)
        pid_hub = lu if lu is not None else pid_hub  # un silence garde le dernier pid connu
        vue, motif = _lire_taches(db=db, maintenant=maintenant, de=de, statuts=None,
                                   limite=_LIMITE_DEFAUT)
        if motif:
            illisible += 1
            if not barriere and illisible in (1, 10):
                ecrire("DELEGATIONS : %s -- une delegation pourrait etre en vol sans etre vue" % motif)
        else:
            illisible = 0
            apres = {t["task_id"]: {"agent": t.get("agent"), "statut": t.get("statut"), "result": t.get("result")}
                     for t in vue}
            if reference:
                for e in transitions(etat, apres):
                    if not barriere:
                        l = ligne_evenement(e)
                        if l:
                            ecrire(l)
            else:
                # La premiere lecture POSE la reference : sans elle, tout serait NOUVELLE.
                reference = True
                if barriere and vue and not de:
                    # 18/11 : une barriere SANS --de (toute la base, autres agents en vol) est restee muette 30 min :
                    # son lot ne finit qu'avec TOUS les agents. Ce piege seul est DIT ; avec --de, le contrat
                    # « une seule ligne JSON » de la barriere reste intact (test_watch_hub_restart_nr).
                    # NR tests/nr/test_veille_delegations_barriere_annonce_nr.py
                    en_vol = sum(1 for t in vue if (t.get("statut") or "") in _EN_VOL)
                    ecrire("DELEGATIONS barriere SANS --de : %d tache(s) de toute la base suivies, %d en vol -- le lot "
                           "ne finira qu'avec TOUS les agents (ou a %d s) ; donner --de <demandeur> ou --flux" % (
                               len(vue), en_vol, int(max_s)))
            etat = apres

            nouvelles_alertes = alertes_gel(vue, gel_s, deja)
            for a in nouvelles_alertes:
                gels_vus.add(a["task_id"])
                if not barriere:
                    ecrire(_ligne_gel(a))

            # Mise a jour des echecs
            for t in vue:
                st = t.get("statut")
                tid = t.get("task_id")
                if _est_echec_delegue(st, t.get("cause_echec"), t.get("result")):
                    echecs_vus.add(tid)

            # Verification de fin de lot en mode barriere
            if barriere and vue:
                nb_total = len(vue)
                nb_term = sum(1 for t in vue if (t.get("statut") or "") in _TERMINAUX)
                if nb_term == nb_total:
                    # Tout le lot est termine
                    # Un job gele ou un echec n'est jamais annonce comme termine
                    term_succes, a_revoir = _succes_et_a_revoir(vue, gels_vus, echecs_vus)
                    ligne = _formater_ligne_barriere(
                        termines=term_succes,
                        echecs=sorted(echecs_vus),
                        gels=sorted(gels_vus),
                        expire=False,
                        pointeur=str(chemin),
                        hub_redemarre=hub_redemarres,
                        a_revoir=a_revoir,
                    )
                    ecrire(ligne)
                    return 0

        if barriere:
            _sauvegarder_etat_json({
                "mode": "delegations",
                "total": len(vue) if vue else 0,
                "termines": sum(1 for t in vue if (t.get("statut") or "") in _TERMINAUX) if vue else 0,
                "echecs": sorted(echecs_vus),
                "gels": sorted(gels_vus),
                "depuis_s": int(maintenant - debut),
            }, chemin_json=etat_json)

        if maintenant - debut > max_s:
            if barriere:
                term_succes, a_revoir = _succes_et_a_revoir(vue, gels_vus, echecs_vus)
                ligne = _formater_ligne_barriere(
                    termines=term_succes,
                    echecs=sorted(echecs_vus),
                    gels=sorted(gels_vus),
                    expire=True,
                    pointeur=str(chemin),
                    hub_redemarre=hub_redemarres,
                    a_revoir=a_revoir,
                )
                ecrire(ligne)
            else:
                ecrire("DELEGATIONS : fin de veille apres %d s -- a re-armer" % int(maintenant - debut))
            return 0
        dormir(intervalle)


# ── VEILLE EN PUSH (owner 08/12) ─────────────────────────────────────────────
# UN flux `subscriptions/listen` sur nokido://taches. La notification est un SIGNAL : on RELIT la ressource, puis les
# lignes se deduisent de tasks.db (sa source) -- la ressource ne porte ni `result` ni `from_agent` et ecarte les taches
# terminales de sa liste vivante. NR : tests/nr/test_job_watch_listen_nr.py

_PUSH_URL = "http://127.0.0.1:8766/mcp"
_PUSH_URI = "nokido://taches"
_PUSH_ESSAIS = 3             # ouvertures de flux avant de rester sur le sondage
_PUSH_DELAI_LECTURE_S = 120  # le hub bat au plus toutes les 45 s : au-dela, le flux est coupe


class _PushIndisponible(Exception):
    """Cause redigee ICI : la seule dont le texte est affiche (jamais celui d'une exception tierce)."""


def _poster_hub(methode: str, params: dict, delai: int):
    import json
    import os
    import urllib.request

    racine = str(ROOT)
    if racine not in sys.path:
        sys.path.insert(0, racine)
    from nokido_agent.app.forge_hub_client import entetes_organe

    entetes = entetes_organe(os.environ.get("NOKIDO_IDENTITE") or "CLAUDE")
    entetes["Accept"] = "application/json, text/event-stream"
    corps = json.dumps({"jsonrpc": "2.0", "id": 1, "method": methode, "params": params}).encode()
    return urllib.request.urlopen(urllib.request.Request(_PUSH_URL, data=corps, headers=entetes, method="POST"),
                                  timeout=delai)


def _ouvrir_flux_hub():
    """Lignes du flux SSE `subscriptions/listen`."""
    filtre = {"notifications": {"resourceSubscriptions": [_PUSH_URI]}}
    with _poster_hub("subscriptions/listen", filtre, _PUSH_DELAI_LECTURE_S) as r:
        for brut in r:
            yield brut.decode("utf-8", "replace")


def _relire_taches_hub() -> dict:
    import json

    with _poster_hub("resources/read", {"uri": _PUSH_URI}, 15) as r:
        d = json.loads(r.read())
    if "error" in d:
        raise _PushIndisponible("lecture de %s refusee (%s)" % (_PUSH_URI, d["error"].get("code")))
    return json.loads(d["result"]["contents"][0]["text"])


def _cause_push(e: Exception, indisponible: type | None = None) -> str:
    """Cause lisible d'un echec de voie push ; `indisponible` = classe de l'appelant (forge_tui_textual),
    une seule definition (cliquet clones 08/12)."""
    if isinstance(e, indisponible or _PushIndisponible):
        return str(e)
    code = getattr(e, "code", None)
    return "HTTP %d" % code if isinstance(code, int) else type(e).__name__


def ecouter_delegations(db=None, de=None, gel_s=300, max_s=4800, intervalle=20, ecrire=None, horloge=time.time,
                        dormir=time.sleep, ouvrir_flux=None, relire=None) -> int:
    """`--delegations --listen` : memes lignes que le sondage en flux, declenchees par le hub.

    Flux refuse, coupe ou ressource absente : « PUSH indisponible : <cause> », puis sondage ; apres `_PUSH_ESSAIS`
    echecs sans notification servie, sondage seul. Le gel est juge ici, a chaque trame recue."""
    import json

    ecrire = ecrire or _ecrire_ligne
    ouvrir_flux = ouvrir_flux or _ouvrir_flux_hub
    relire = relire or _relire_taches_hub
    debut = horloge()
    etat, deja = None, set()
    illisible = echecs = 0

    def lire(dire_transitions=True):
        nonlocal etat, illisible
        vue, motif = _lire_taches(db=db, maintenant=horloge(), de=de, limite=_LIMITE_DEFAUT)
        if motif:
            illisible += 1
            if illisible in (1, 10):
                ecrire("DELEGATIONS : %s -- une delegation pourrait etre en vol sans etre vue" % motif)
            return
        illisible = 0
        if dire_transitions:
            apres = {t["task_id"]: {"agent": t.get("agent"), "statut": t.get("statut"), "result": t.get("result")}
                     for t in vue}
            if etat is not None:   # la premiere lecture POSE la reference
                for e in transitions(etat, apres):
                    ecrire(ligne_evenement(e))
            etat = apres
        for a in alertes_gel(vue, gel_s, deja):
            ecrire(_ligne_gel(a))

    def expire():
        return horloge() - debut > max_s

    def relire_ressource():
        lu = relire().get("etat")
        if lu != "FRAIS":
            raise _PushIndisponible("ressource %s %s" % (_PUSH_URI, lu))
        lire()

    lire()
    while not expire() and echecs < _PUSH_ESSAIS:
        try:
            for brut in ouvrir_flux():
                trame = brut.strip()
                if trame.startswith("data:") or trame.startswith("{"):
                    msg = json.loads(trame[5:] if trame.startswith("data:") else trame)
                    methode, params = msg.get("method"), msg.get("params") or {}
                    if "error" in msg:
                        raise _PushIndisponible("refus JSON-RPC %s" % msg["error"].get("code"))
                    if methode == "notifications/subscriptions/acknowledged":
                        if _PUSH_URI not in (params.get("notifications") or {}).get("resourceSubscriptions", []):
                            raise _PushIndisponible("ressource non honoree (%s : droits insuffisants ou absente)"
                                                    % _PUSH_URI)
                        relire_ressource()   # rattrape ce qui a change avant l'abonnement
                    elif methode == "notifications/resources/updated" and params.get("uri") == _PUSH_URI:
                        relire_ressource()
                        echecs = 0
                lire(dire_transitions=False)
                if expire():
                    break
            else:
                raise _PushIndisponible("flux clos par le hub")
        except Exception as e:  # noqa: BLE001 -- toute panne du flux est DITE puis couverte par le sondage
            echecs += 1
            ecrire("PUSH indisponible : %s -- repli sondage %d s" % (_cause_push(e), intervalle))
            if echecs < _PUSH_ESSAIS:
                dormir(intervalle)
                lire()

    if echecs >= _PUSH_ESSAIS and not expire():
        ecrire("PUSH abandonne apres %d echecs : sondage seul toutes les %d s" % (echecs, intervalle))
        while not expire():
            dormir(intervalle)
            lire()
    ecrire("DELEGATIONS : fin de veille apres %d s -- a re-armer" % int(horloge() - debut))
    return 0


if __name__ == "__main__":
    # Sortie UTF-8 : elle est lue par Monitor, qui affichait « TERMINE rc=0 � le rc » en cp1252
    # (audit des prompts du 15/10, constat 1).
    # line_buffering (14/12) : lu par un TUBE, stdout est tamponne par blocs ; `surveiller` ecrit par `print` nu, et
    # le Monitor tue le veilleur a son echeance -> tampon PERDU : 2 x 30 min muets pendant la CI 948cf68cd, puis tout
    # livre d'un bloc a la fin du job. Chaque ligne doit partir a l'instant ou elle est ecrite.
    for _flux in (sys.stdout, sys.stderr):
        if hasattr(_flux, "reconfigure"):
            _flux.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    raise SystemExit(main())
