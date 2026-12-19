"""Ressources MCP du hub (revision 2026-07-28) et flux `subscriptions/listen`.

POURQUOI UN MODULE NEUF (choix owner 03/12 « Ajouter au hub »). Le hub ne servait AUCUNE ressource (resources/* n'existait
que dans tools/forge_mcp_proxy.py, qui RELAIE ceux d'un autre serveur) et n'annoncait que `tools`. forge_mcp_protocole
porte la NEGOCIATION (versions, en-tetes), pas un catalogue ni un flux : on n'y ajoute pas une responsabilite etrangere.
Ce module est de la logique pure, testee sans hub ; tools/nokido_hub.py ne fait qu'aiguiller vers lui.

Doctrine ([[decision_roadmap_nod_portes_g0_g7]]) :
- le registre est la verite ; une notification est un SIGNAL « a change », jamais une file : le client RELIT l'etat ;
- autorisation PAR URI (ring_max) pour la liste, la lecture ET l'abonnement ; une URI interdite est inconnue ;
- une source muette n'est jamais « rien » : ABSENT, ILLISIBLE, PERIME sont dits dans la ressource.
Forme filaire alignee sur le SDK TS v2 (@modelcontextprotocol/server, listenRouter) contre lequel Nod est teste.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import sqlite3
import time
from pathlib import Path

__FORGE_COLOR__ = "reseau/ressources MCP du hub et flux subscriptions/listen"

SUB_META = "io.modelcontextprotocol/subscriptionId"
SERVER_META = "io.modelcontextprotocol/serverInfo"
URI_BESOINS = "nokido://besoins"
SOURCE_BESOINS = Path(__file__).resolve().parent.parent / "sandbox" / "health_diagnostic.json"
PERIME_APRES_S = 3600.0        # le diagnostic est produit ~toutes les 15 min : 1 h sans lui = PERIME, dit tel quel
ECHAPPEMENT_S = 30.0           # periode de secours quand le coeur ne bat pas
KEEPALIVE_S = 15.0


def projeter_besoins(chemin: Path | None = None, perime_apres_s: float = PERIME_APRES_S) -> dict:
    """Projection versionnee des besoins : producteur forge_health_diagnostic (sandbox/health_diagnostic.json)."""
    p = Path(chemin or SOURCE_BESOINS)
    base = {"source": "sandbox/health_diagnostic.json", "producteur": "app/forge_health_diagnostic.py"}
    try:
        mtime = p.stat().st_mtime
    except OSError:
        return dict(base, etat="ABSENT")
    try:
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(d, dict):
            raise ValueError("racine non objet")
    except (OSError, ValueError):
        return dict(base, etat="ILLISIBLE")
    age = max(0.0, time.time() - mtime)
    return dict(base, etat="PERIME" if age > perime_apres_s else "FRAIS", produit_a=d.get("ts"),
                age_s=round(age), score=d.get("score"), confiance=d.get("confiance"),
                lacunes=[str(g) for g in (d.get("gaps") or [])])


def version_besoins(projection: dict) -> str:
    """Empreinte du CONTENU (pas de l'age, qui change sans cesse) : etat, date de production, score, lacunes."""
    cle = {k: projection.get(k) for k in ("etat", "produit_a", "score", "confiance", "lacunes")}
    return hashlib.sha256(json.dumps(cle, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


# 07/12 decision owner (MCP 2026 + heartbeat Moltbook, NR test_moltbook_battement_ressource_nr) : index des reponses
# Moltbook captees, en POINTEURS (jamais le texte tiers, decision « Organe seul lit le brut »), versionne -> abonnable.
URI_MOLTBOOK = "nokido://moltbook/reponses"
DOSSIER_REPONSES_MOLTBOOK = Path(__file__).resolve().parent.parent / "sandbox" / "moltbook" / "reponses"
CATALOGUE = {
    URI_BESOINS: {"name": "besoins", "title": "Besoins de Nokido (soin, soif) projetes depuis le diagnostic de sante",
                  "mimeType": "application/json", "ring_max": 1},
    URI_MOLTBOOK: {"name": "moltbook-reponses", "title": "Reponses Moltbook captees (pointeurs seuls, Ring 3 non rendu)",
                   "mimeType": "application/json", "ring_max": 1},
}
# 08/12 decision owner (NR test_mcp_ressources_etat_nr) : ETAT abonnable -> le client est notifie au lieu de sonder.
# Toutes les projections sont locales (ni LLM, ni reseau) et en lecture ; version_de les rejoue a chaque tick.
URI_TACHES = "nokido://taches"
URI_JOBS = "nokido://jobs"
URI_ABONNEMENTS = "nokido://abonnements"
URI_CORPS = "nokido://corps"
CATALOGUE.update({
    uri: {"name": nom, "title": titre, "mimeType": "application/json", "ring_max": 1}
    for uri, nom, titre in (
        (URI_TACHES, "taches", "Taches non terminales et dernieres transitions"),
        (URI_JOBS, "jobs", "Jobs run_job : statut, code de retour, cause de fin"),
        (URI_ABONNEMENTS, "abonnements", "Abonnements fournisseurs : disponible, a sec, exclu, inconnu"),
        (URI_CORPS, "corps", "Etat du corps : hormones actives et score de sante"),
    )
})
# 16/12 lot 2 (DLG-010..012, pas de module neuf : meme doctrine « une source muette est dite ») : FICHE DE DECISION de
# delegation, projection assemblee A LA LECTURE depuis les autorites (previol de l'executeur, protocole RSI). Aucune
# base, aucune copie : rien n'est ecrit. URI parametree : nokido://body/delegation-context?agent=X&mode=Y&classe=Z.
URI_DELEGATION = "nokido://body/delegation-context"
CATALOGUE[URI_DELEGATION] = {"name": "delegation-context",
                             "title": "Fiche de decision de delegation (mode, executants, essai RSI, decision admissible)",
                             "mimeType": "application/json", "ring_max": 1}
_ORGANE_PREVIOL = "tools/forge_task_executor._previol_agent"
_ORGANE_ESSAI = "tools/forge_rsi_adaptateur_routage.ESSAI_PROSPECTIF"


def _previol_de(agent: str) -> dict:
    """Autorite : previol de l'executeur. Source muette -> ILLISIBLE, jamais DISPONIBLE."""
    try:
        try:
            from nokido_agent.tools import forge_task_executor as te
        except ImportError:
            import forge_task_executor as te  # type: ignore[no-redef]
        return dict(te._previol_agent(agent))
    except Exception as ex:  # noqa: BLE001 - muet-ok : dit dans le champ, pas avale
        return {"etat": "ILLISIBLE", "motif": "previol muet (%s)" % type(ex).__name__}


def _essai_de() -> dict | None:
    """Autorite : protocole d'essai RSI charge. None = illisible."""
    try:
        try:
            from nokido_agent.tools import forge_rsi_adaptateur_routage as rsi
        except ImportError:
            import forge_rsi_adaptateur_routage as rsi  # type: ignore[no-redef]
        return dict(rsi.ESSAI_PROSPECTIF)
    except Exception:  # noqa: BLE001 - muet-ok : rendu ILLISIBLE par l'appelant
        return None


def _candidat(agent: str, role: str, mesure) -> dict:
    t0 = time.time()
    pv = mesure(agent)
    etat = pv.get("etat") if isinstance(pv, dict) else None
    if etat not in ("DISPONIBLE", "INDISPONIBLE", "ILLISIBLE"):
        pv, etat = {"motif": "etat non reconnu : %r" % (etat,)}, "ILLISIBLE"
    return {"agent": agent, "role": role, "etat": etat, "motif": pv.get("motif"),
            "provenance": _ORGANE_PREVIOL, "age_mesure_s": round(max(0.0, time.time() - t0), 3)}


def fiche_delegation(agent: str, mode: str = "OPTIMIZE", classe: str | None = None) -> dict:
    """DLG-010/011/012 : la decision admissible pour (agent demande, classe de tache). Lecture pure."""
    agent = str(agent or "").upper()
    mode = "OWNER_DIRECTED" if str(mode or "").upper() == "OWNER_DIRECTED" else "OPTIMIZE"
    cands = [_candidat(agent, "demande", _previol_de)] if agent and agent != "AUTO" else []
    essai = _essai_de()
    if mode == "OWNER_DIRECTED":
        rsi = {"applicable": False, "pourquoi": "mode OWNER_DIRECTED : la destination demandee n'est jamais remplacee "
               "par un tirage", "provenance": "app/forge_mcp_registry.handle_task_assign", "age_mesure_s": 0.0}
    elif essai is None:
        rsi = {"applicable": False, "etat": "ILLISIBLE", "pourquoi": "protocole d'essai illisible",
               "provenance": _ORGANE_ESSAI, "age_mesure_s": None}
    else:
        bras = [_candidat(b, "bras_essai", _previol_de) for b in essai.get("bras", ())]
        cands += [b for b in bras if b["agent"] not in {c["agent"] for c in cands}]
        hors = [b["agent"] for b in bras if b["etat"] == "INDISPONIBLE"]
        if classe and classe != essai.get("classe"):
            ok, pq = False, "classe %s != classe %s de l'essai" % (classe, essai.get("classe"))
        elif not classe:
            ok, pq = False, "classe de tache non fournie : applicabilite non jugee"
        elif hors:
            ok, pq = False, "bras indisponible(s) %s : tirage refuse" % hors
        else:
            ok, pq = True, "classe %s, bras sans indisponibilite connue (budget et date juges au tirage)" % classe
        rsi = {"applicable": ok, "pourquoi": pq, "essai": essai.get("id"), "essai_version": essai.get("id"),
               "bras": list(essai.get("bras", ())), "provenance": _ORGANE_ESSAI, "age_mesure_s": 0.0}
    cible = cands[0] if cands and cands[0]["role"] == "demande" else None
    if mode == "OWNER_DIRECTED":
        if cible is None:
            d = "REFUS : aucune destination demandee"
        elif cible["etat"] == "INDISPONIBLE":
            d = "REFUS de %s (%s) : passer en OPTIMIZE ou rejouer avec accepter_indisponible" % (agent, cible["motif"])
        elif cible["etat"] == "ILLISIBLE":
            d = "ASSIGNER %s avec reserve : etat illisible (%s)" % (agent, cible["motif"])
        else:
            d = "ASSIGNER %s" % agent
    else:
        d = ("TIRAGE essai RSI parmi les bras DISPONIBLES" if rsi.get("applicable")
             else "ROUTAGE nominal (essai non applicable : %s)" % rsi.get("pourquoi"))
    return {"mode": mode, "agent_demande": agent, "classe": classe, "candidats": cands, "essai_rsi": rsi,
            "decision_admissible": {"decision": d, "provenance": "assemblage fiche_delegation", "age_mesure_s": 0.0},
            "epistemique": "projection a la lecture, rien de persiste"}


def _fiche_depuis_uri(uri: str) -> str:
    from urllib.parse import parse_qs, urlsplit
    q = {k: v[0] for k, v in parse_qs(urlsplit(uri).query).items() if v}
    return json.dumps(fiche_delegation(q.get("agent", ""), q.get("mode", "OPTIMIZE"), q.get("classe")),
                      ensure_ascii=False)


_RACINE = Path(__file__).resolve().parent.parent
try:  # 10/12 : cliquet racine des donnees (test_cliquet_racine_donnees_nr) -- donnees via racine_donnees()
    from nokido_agent.app.forge_db_path import racine_donnees as _racine_donnees
except ImportError:
    from app.forge_db_path import racine_donnees as _racine_donnees
SOURCE_TACHES = _racine_donnees() / "sandbox" / "tasks.db"
# SB-3 statebus : producteur tools/forge_task_executor.py::_executer_agy_flux (agy_<tache>.etat.json, remplace)
DOSSIER_ETAT_AGY = _racine_donnees() / "sandbox" / "jobs"
SOURCE_SURFACES = _racine_donnees() / "sandbox" / "surfaces_indisponibles.json"
# `done` = hub, `completed` = executeur (_mark_done) ; le reste = forge_task_executor._STATUTS_SONDE_OK/KO.
# needs_human et a_revoir restent listes : ils attendent un geste.
_STATUTS_TERMINAUX = frozenset({"done", "completed", "success", "failed", "error", "cancelled", "canceled",
                                "rejected", "killed"})
MAX_JOBS = 50  # qualifier_fin lit des queues de journaux : fenetre bornee, `total` dit le reste


def _empreinte(cle) -> str:
    return hashlib.sha256(json.dumps(cle, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def _etat_agy(id_tache, dossier: Path) -> dict | None:
    """SB-3 (docs/gouvernance/CONTRAT_STATEBUS_AGY_STREAM_2026-12-15.md) : etat publie par l'executeur PENDANT une
    session agy, lu tel quel, au nom que lui donne le producteur. Absent = None (pas de session agy : rien d'invente) ;
    corrompu = ILLISIBLE, jamais avale. `age_s` dit l'age du dernier signe sans conclure : ancien = STALE, pas mort."""
    nom = "agy_%s.etat.json" % re.sub(r"[^A-Za-z0-9_-]", "_", str(id_tache))[:80]
    try:
        etat = json.loads((Path(dossier) / nom).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        return {"etat": "ILLISIBLE", "motif": type(e).__name__}
    if not isinstance(etat, dict):
        return {"etat": "ILLISIBLE", "motif": "pas un objet"}
    signe = etat.get("dernier_signe")
    nombre = isinstance(signe, (int, float)) and not isinstance(signe, bool)
    etat["age_s"] = round(time.time() - signe, 1) if nombre else "UNKNOWN"
    return etat


def projeter_taches(db: Path | None = None, transitions: bool = True, dossier_agy: Path | None = None) -> dict:
    """`transitions=False` (calcul de version) : evite le tri sur updated_at, qui balaie toute la table.
    Une tache vivante qu'une session agy sert porte `statebus` (SB-3), lu dans `dossier_agy`."""
    p = Path(db or SOURCE_TACHES)
    base = {"source": "sandbox/tasks.db"}
    if not p.exists():
        return dict(base, etat="ABSENT")
    try:
        c = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
        try:
            colonnes = {r[1] for r in c.execute("PRAGMA table_info(tasks)")}
            job = "COALESCE(job_id, id)" if "job_id" in colonnes else "id"
            depend = "depend_de" if "depend_de" in colonnes else "NULL"
            # statuts lus par l'index, puis egalite : jamais un NOT IN qui lirait toutes les lignes
            vivants = [s for (s,) in c.execute("SELECT DISTINCT status FROM tasks")
                       if s is not None and s not in _STATUTS_TERMINAUX]
            lignes = c.execute(
                "SELECT %s, agent, status, %s, id FROM tasks WHERE status IN (%s) OR status IS NULL"
                % (job, depend, ",".join("?" * len(vivants))), vivants).fetchall()
            d_agy = Path(dossier_agy or DOSSIER_ETAT_AGY)
            taches = []
            for j, a, s, d, ident in lignes:
                t = {"job_id": j, "agent": a, "status": s, "depend_de": d}
                sb = _etat_agy(ident, d_agy)  # l'executeur nomme l'etat par tasks.id, pas par job_id
                if sb is not None:
                    t["statebus"] = sb
                taches.append(t)
            out = dict(base, etat="FRAIS", taches=taches)
            if transitions:
                out["transitions"] = [
                    {"job_id": j, "status": s, "updated_at": u} for j, s, u in c.execute(
                        "SELECT %s, status, updated_at FROM tasks ORDER BY updated_at DESC LIMIT 20" % job)]
        finally:
            c.close()
    except sqlite3.Error as e:
        return dict(base, etat="ILLISIBLE", motif=type(e).__name__)
    return out


def version_taches(projection: dict) -> str:
    """(job_id, status, progression agy) des taches non terminales, triees : ni updated_at ni l'ordre ne comptent.
    La progression statebus (etat, n_outils, etape, statut) compte ; `dernier_signe`/`age_s` non (bruit a chaque tick)."""
    def _progression(sb):
        if not isinstance(sb, dict):
            return ""
        return "|".join(str(sb.get(k)) for k in ("etat", "n_outils", "etape_courante", "statut"))
    return _empreinte([projection.get("etat")] + sorted(
        (str(t["job_id"]), str(t["status"]), _progression(t.get("statebus")))
        for t in projection.get("taches") or []))


def _pid_disparu(pid) -> bool:
    try:
        import psutil

        return bool(pid) and not psutil.pid_exists(int(pid))
    except Exception:  # noqa: BLE001 - muet-ok : sans preuve de disparition le job reste `running`, comme read_job
        return False


def projeter_jobs(dossier: Path | None = None, maxi: int = MAX_JOBS) -> dict:
    """Fiches de forge_job_runner (celles que lit job_status), SANS read_job : lui reecrit la fiche."""
    base = {"source": "sandbox/jobs/*.json", "producteur": "app/forge_job_runner.py"}
    try:
        from nokido_agent.app import forge_job_runner as jr

        d = Path(dossier or jr.JOBS_DIR)
        if not d.exists():
            return dict(base, etat="ABSENT")
        # iterdir et non glob : glob rend vide, sans erreur, un dossier illisible
        fiches = sorted((f for f in d.iterdir() if f.suffix == ".json" and not f.name.endswith(".progress.json")),
                        key=lambda f: f.stat().st_mtime, reverse=True)
    except (ImportError, OSError) as e:
        return dict(base, etat="ILLISIBLE", motif=type(e).__name__)
    jobs, illisibles = [], 0
    for f in fiches[:maxi]:
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(rec, dict) or not rec.get("job_id"):
                raise ValueError("fiche sans job_id")
        except (OSError, ValueError):
            illisibles += 1
            continue
        fin = rec.get("fin")
        if not isinstance(fin, dict) or rec.get("timed_out") in (None, jr.INCONNU):
            fin = jr.qualifier_fin(rec, d)
        status, rc = rec.get("status", "running"), fin.get("rc")
        rc_f = Path(rec.get("rc_file") or d / ("%s.rc" % rec["job_id"]))
        if status != "killed" and rc_f.exists():
            status = "done"
        elif status == "running" and _pid_disparu(rec.get("pid")):
            status = "dead"
        jobs.append({"job_id": rec["job_id"], "status": status, "rc": rc, "cause": fin.get("cause")})
    if illisibles and not jobs:
        return dict(base, etat="ILLISIBLE", illisibles=illisibles)
    return dict(base, etat="FRAIS" if jobs else "VIDE", total=len(fiches), montrees=len(jobs),
                illisibles=illisibles, jobs=jobs)


def version_jobs(projection: dict) -> str:
    return _empreinte([projection.get("etat")] + sorted(
        (str(j["job_id"]), str(j["status"]), str(j["rc"])) for j in projection.get("jobs") or []))


def projeter_abonnements(registre: Path | None = None, agy=None, exclusions: dict | None = None) -> dict:
    """Sources FICHIERS seules : get_quota interrogerait embeddings.db a chaque tick. Priorite par surface :
    exclusion datee (parole owner) > registre des indisponibilites / quota AGY > capture d'en-tetes."""
    base = {"source": "surfaces_indisponibles.json, capacite_fournisseurs, forge_watch_agent",
            "flux_listen_ouverts": flux_ouverts()}  # hors version : un abonne ne se notifie pas lui-meme
    reg_p = Path(registre or SOURCE_SURFACES)
    surfaces, illisibles = {}, []

    def _poser(nom, etat, source, jusqu=None):
        surfaces[nom] = {"surface": nom, "etat": etat, "exclu_jusqu_au": jusqu, "source": source}

    try:
        from nokido_agent.app import forge_quota_tracker as qt
        from nokido_agent.app import forge_watch_agent as wa

        cap_d = Path(qt.CAPACITE_DIR)
        present = reg_p.exists() or cap_d.exists()
        if cap_d.exists():
            for f in (f for f in cap_d.iterdir() if f.suffix == ".json"):
                cap = qt.capacite_observee(f.stem)
                if str(cap.get("raison", "")).startswith("capture illisible"):
                    illisibles.append(f.name)
                    continue
                restants = [c["valeur"] for n, c in (cap.get("compteurs") or {}).items()
                            if n.startswith("restant_") and c["etat"] == qt.CONNU]
                etat = "INCONNU"  # capture perimee ou reinitialisee : ne prouve plus rien
                if cap["etat"] == qt.FRAICHE and restants:
                    etat = "a_sec" if min(restants) <= 0 else "disponible"
                _poser(f.stem, etat, "forge_quota_tracker.capacite_observee")
        if reg_p.exists():
            try:
                reg = json.loads(reg_p.read_text(encoding="utf-8"))
                if not isinstance(reg, dict):
                    raise ValueError("racine non objet")
            except (OSError, ValueError):
                illisibles.append(reg_p.name)
                reg = {}
            for nom, e in reg.items():
                try:
                    actif = time.time() < float(e["jusqu_a"])
                except (KeyError, TypeError, ValueError):
                    actif = False
                _poser(nom, "a_sec" if actif else "INCONNU", reg_p.name)
        for modele, info in (agy or qt._fetch_agy_models_quota)().items():
            etat = {"ok": "disponible", "quota_reached": "a_sec"}.get(info.get("status"), "INCONNU")
            surfaces.pop("AGY:%s" % modele.upper(), None)  # meme surface, lue par le rapport de quota
            _poser("agy:%s" % modele, etat, "forge_quota_tracker : quota AGY")
        for nom in (wa._EXCLUSIONS_DATEES if exclusions is None else exclusions):
            if exclusions is None:
                jusqu = wa._exclu_jusqu_au(nom)
            else:
                jusqu = exclusions[nom]
            if jusqu:
                _poser(nom, "exclu", "forge_watch_agent._exclu_jusqu_au", jusqu)
    except Exception as e:  # noqa: BLE001 - organe muet : DIT dans la ressource, jamais une liste vide
        return dict(base, etat="ILLISIBLE", motif=type(e).__name__)
    liste = [surfaces[n] for n in sorted(surfaces)]
    if illisibles:
        etat = "ILLISIBLE"
    else:
        etat = "FRAIS" if present else "ABSENT"
    out = dict(base, etat=etat, illisibles=illisibles)
    if liste:  # les exclusions datees restent connues meme sans fichier
        out["surfaces"] = liste
    return out


def version_abonnements(projection: dict) -> str:
    return _empreinte([projection.get("etat")] + [
        (s["surface"], s["etat"], s["exclu_jusqu_au"]) for s in projection.get("surfaces") or []])


def projeter_corps(lecteur=None, hormones=None, diag: Path | None = None) -> dict:
    """Hormones par forge_endocrine.read_full (cle primaire, jamais un balayage de V:) + score du diagnostic."""
    base = {"source": "forge_endocrine.read_full, sandbox/health_diagnostic.json",
            "perimetre": "hormones declarees seules ; une hormone emise sans etre declaree n'est pas lue"}
    d = projeter_besoins(diag)
    base.update(diagnostic=d["etat"], score=d.get("score"), confiance=d.get("confiance"))
    actives = []
    try:
        if lecteur is None or hormones is None:
            from nokido_agent.app import forge_endocrine as endo

            if lecteur is None:
                if not Path(endo.DB).exists():  # read_full creerait la base : l'absence se DIT
                    return dict(base, etat="ABSENT")
                lecteur = endo.read_full
            hormones = endo.DEFAULT_HALF_LIVES if hormones is None else hormones
        for h in sorted(hormones):
            r = lecteur(h)
            if r is not None and not r.expired:
                actives.append({"hormone": h, "niveau": round(r.level, 1), "source": r.source, "raison": r.reason})
    except Exception as e:  # noqa: BLE001 - base verrouillee ou organe muet : DIT, jamais « aucune hormone »
        return dict(base, etat="ILLISIBLE", motif=type(e).__name__)
    return dict(base, etat="FRAIS" if actives else "VIDE", hormones=actives)


def version_corps(projection: dict) -> str:
    """Niveau au DIXIEME : la decroissance est continue, plus fin = une notification par tick."""
    return _empreinte([projection.get(k) for k in ("etat", "diagnostic", "score")] + [
        (h["hormone"], h["niveau"], h["source"]) for h in projection.get("hormones") or []])


# uri -> (projection, version). besoins et moltbook gardent leurs fonctions.
PROJECTIONS = {
    URI_TACHES: (projeter_taches, version_taches),
    URI_JOBS: (projeter_jobs, version_jobs),
    URI_ABONNEMENTS: (projeter_abonnements, version_abonnements),
    URI_CORPS: (projeter_corps, version_corps),
}
_CHAMPS_REPONSE = ("id", "post_id", "parent_id", "auteur", "statut", "capte", "brouillon")


def projeter_reponses_moltbook(dossier: Path | None = None, maxi: int = 200) -> dict:
    """Index des reponses captees : identifiants, statut, empreinte, longueur. Le texte tiers n'en sort jamais.
    Au-dela de `maxi` fichiers, les plus anciens ne sont pas listes : `total` et `montrees` le disent."""
    d = Path(dossier or DOSSIER_REPONSES_MOLTBOOK)
    try:
        fichiers = sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return {"etat": "ILLISIBLE", "reponses": [], "total": None}
    if not d.is_dir():
        return {"etat": "ABSENT", "reponses": [], "total": 0}
    rep, illisibles = [], 0
    for f in fichiers[:maxi]:
        try:
            x = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            illisibles += 1
            continue
        e = {k: x.get(k) for k in _CHAMPS_REPONSE}
        e.update(sha12=str(x.get("sha256") or "")[:12], longueur=len(str(x.get("texte") or "")),
                 pointeur="moltbook:reponse/%s" % x.get("id"))
        rep.append(e)
    return {"etat": "FRAIS" if fichiers else "VIDE", "total": len(fichiers), "montrees": len(rep),
            "illisibles": illisibles, "reponses": rep,
            "note": "pointeurs seuls : le texte tiers (Ring 3) reste a l'organe (capter/rediger)"}


def version_reponses_moltbook(projection: dict) -> str:
    cle = [projection.get("etat")] + [(r.get("id"), r.get("statut"), r.get("sha12"))
                                      for r in projection.get("reponses") or []]
    return hashlib.sha256(json.dumps(cle, sort_keys=True).encode()).hexdigest()[:16]


# SOURCE UNIQUE des capacites serveur (04/12, revue du pair + test reel job_90de7798107f) : initialize (2025) ET
# server/discover (2026-07-28) la lisent. Le client MCP v2.4.0 en 2026 prend ses capacites dans discover ; le hub y
# annoncait {"tools": {}} seul -> resources=null cote client, ecoute abandonnee. N'annoncer que ce qui est servi :
# subscribe = listen honore une URI ; listChanged faux tant que filtre_honore ne l'honore jamais.
CAPACITES_SERVEUR = {"tools": {}, "resources": {"subscribe": True, "listChanged": False}}

# Listes 2026 : le client v2.4.0 exige ttlMs (nombre) et cacheScope (public|private) (job_fbd67b03d307). Catalogue
# fixe -> TTL long ; filtre par ring -> portee privee. Meme habillage que habiller_tools_list (forge_mcp_protocole).
TTL_LISTES_MS = 300_000
_LISTES = ("resources/list", "resources/templates/list", "skills/list")

# 08/12 consigne skills_servies_par_hub_mcp (extension io.modelcontextprotocol/skills, NR test_skills_servies_par_hub_nr).
# PROTOTYPE, OFF par defaut. SOURCE UNIQUE = docs/skills (canonique de forge_skill_sync) : lue a chaque appel, aucune
# copie ni cache. Une skill est une INSTRUCTION : servie octet pour octet, ou pas du tout.
EXTENSION_SKILLS = "io.modelcontextprotocol/skills"
INTERRUPTEUR_SKILLS = "NOKIDO_SKILLS_MCP"          # seul "1" allume
SOURCE_SKILLS = Path(__file__).resolve().parent.parent / "docs" / "skills"
MAX_SKILLS = 100                                    # limites du client Claude Code (mcp.md)
MAX_FICHIER_SKILL = 100 * 1024
MAX_SKILL = 400 * 1024
_journal = logging.getLogger(__name__)


def skills_actives() -> bool:
    return os.environ.get(INTERRUPTEUR_SKILLS) == "1"


def capacites_serveur() -> dict:
    """CAPACITES_SERVEUR, plus l'extension si allume. Le hub ne l'appelle pas encore : l'annoncer sans router
    skills/list et skills/get promettrait des methodes non servies."""
    if not skills_actives():
        return CAPACITES_SERVEUR
    return dict(CAPACITES_SERVEUR, extensions={EXTENSION_SKILLS: {}})


def _lire_skill(dossier: Path, ring, agent) -> tuple[dict, dict] | None:
    """(entree skills/list, {uri: texte}) ou None : non distribuee, ring, membrane, illisible ou hors limites."""
    slug = dossier.name
    try:
        ring = int(ring)
        if not agent:  # sans identite la membrane ne peut pas juger
            return None
        import yaml

        from nokido_agent.app.forge_skill_policy import skill_min_ring
        from nokido_agent.app.forge_sovereign_membrane import filtrer_sortie_agent
        from nokido_agent.tools.forge_skill_sync import _targets_for

        racine = dossier.resolve()
        if racine.parent != SOURCE_SKILLS.resolve():  # lien ou jonction qui sort de la source
            return None
        brut = (racine / "SKILL.md").read_bytes().decode("utf-8").replace("\r\n", "\n")
        if not brut.startswith("---\n"):
            raise ValueError("frontmatter absent")
        fm = yaml.safe_load(brut[4:brut.index("\n---", 3)])
        if not isinstance(fm, dict) or fm.get("name") != slug or not fm.get("description"):
            raise ValueError("name different du dossier ou description absente")
        # MEME politique de distribution que les copies : le consommateur de l'extension est Claude Code
        if "claude" not in _targets_for(slug, fm) or ring > skill_min_ring(slug, fm):
            return None
        textes, ressources, total = {}, [], 0
        for f in sorted(p for p in racine.rglob("*") if p.is_file()):
            relatif = f.relative_to(racine).as_posix()
            if not f.resolve().is_relative_to(racine):
                raise ValueError("fichier hors de la skill")
            if f.stat().st_size > MAX_FICHIER_SKILL:
                raise ValueError("fichier trop gros : %s" % relatif)
            octets = f.read_bytes()
            texte = octets.decode("utf-8")
            if filtrer_sortie_agent(texte, agent, {"path": "docs/skills/%s/%s" % (slug, relatif)}, ring) != texte:
                return None  # jamais une instruction caviardee
            total += len(octets)
            uri = "skill://%s/%s" % (slug, relatif)
            textes[uri] = texte
            ressources.append({"uri": uri, "digest": "sha256:" + hashlib.sha256(octets).hexdigest(),
                               "size": len(octets)})
        if total > MAX_SKILL:
            raise ValueError("skill trop grosse")
        fm = json.loads(json.dumps(fm, default=str))  # rendu JSON : une date YAML part en ISO
    except Exception as e:  # noqa: BLE001 - fail-closed : la skill n'est pas servie, et le motif est journalise
        _journal.warning("[mcp/skills] %s non servie (%s : %s)", slug, type(e).__name__, str(e)[:120])
        return None
    return {"uri": "skill://%s/SKILL.md" % slug, "frontmatter": fm, "resources": ressources}, textes


def lister_skills(ring, agent) -> dict:
    """skills/list, en une page (plafond client : 100 skills)."""
    if not skills_actives() or not SOURCE_SKILLS.is_dir():
        return {"skills": []}
    lues = (_lire_skill(d, ring, agent) for d in sorted(SOURCE_SKILLS.iterdir()) if d.is_dir())
    return {"skills": [s[0] for s in lues if s][:MAX_SKILLS]}


def _skill_de(uri: str, ring, agent) -> tuple[dict, dict] | None:
    """La skill qui PORTE cette URI. Seules les URI enumerees existent : aucun chemin n'est construit depuis l'URI."""
    if not skills_actives() or not uri.startswith("skill://") or not SOURCE_SKILLS.is_dir():
        return None
    slug = uri[len("skill://"):].split("/", 1)[0]
    dossier = next((d for d in SOURCE_SKILLS.iterdir() if d.name == slug and d.is_dir()), None)
    lue = _lire_skill(dossier, ring, agent) if dossier else None
    return lue if lue and uri in lue[1] else None


def obtenir_skill(uri: str, ring, agent) -> dict | None:
    """skills/get : None = inconnue OU interdite, l'appelant rend -32602."""
    lue = _skill_de(uri, ring, agent)
    return {"skill": lue[0]} if lue and uri == lue[0]["uri"] else None


# Lecture = contenu VIVANT (etat du corps, besoins) : cache court. 04/12, client v2.4.0 (job_30a2a6dc436a) :
# resources/read sans ttlMs rejete par le SDK en 2026-07-28 (« expected number, received undefined »).
TTL_LECTURE_MS = 30_000


def habiller_resultat(methode: str, resultat: dict, annonce_2026: bool) -> dict:
    """2025 : inchange. 2026 : resultType complete ; listes : + ttlMs + cacheScope privee ; lecture : TTL court."""
    if not annonce_2026:
        return resultat
    out = dict(resultat, resultType="complete")
    if methode in _LISTES:
        out.update(ttlMs=TTL_LISTES_MS, cacheScope="private")
    elif methode in ("resources/read", "skills/get"):
        out.update(ttlMs=TTL_LECTURE_MS, cacheScope="private")
    return out


def _autorisee(uri: str, ring) -> bool:
    """Ring absent ou illisible = refuse (UNKNOWN n'est pas autorise), jamais une TypeError en 500."""
    e = CATALOGUE.get(uri)
    try:
        return bool(e) and int(ring) <= e["ring_max"]
    except (TypeError, ValueError):
        return False


def lister(ring: int) -> dict:
    return {"resources": [{"uri": u, "name": e["name"], "title": e["title"], "mimeType": e["mimeType"]}
                          for u, e in CATALOGUE.items() if _autorisee(u, ring)]}


def lire(uri: str, ring: int, agent: str | None = None) -> dict | None:
    """None = inconnue OU interdite (pas de fuite d'existence) : l'appelant rend -32002."""
    if uri.startswith("skill://"):  # hors CATALOGUE : ni liste de ressources ni abonnement
        lue = _skill_de(uri, ring, agent)
        if lue is None:
            return None
        mime = "text/markdown" if uri.endswith(".md") else "text/plain"
        return {"contents": [{"uri": uri, "mimeType": mime, "text": lue[1][uri]}]}
    if uri.split("?", 1)[0] == URI_DELEGATION:
        if not _autorisee(URI_DELEGATION, ring):
            return None
        return {"contents": [{"uri": uri, "mimeType": "application/json", "text": _fiche_depuis_uri(uri)}]}
    if not _autorisee(uri, ring):
        return None
    if uri in PROJECTIONS:
        projeter, versionner = PROJECTIONS[uri]
        proj = projeter()
        texte = json.dumps(dict(proj, version=versionner(proj)), ensure_ascii=False)
        return {"contents": [{"uri": uri, "mimeType": CATALOGUE[uri]["mimeType"], "text": texte}]}
    if uri == URI_MOLTBOOK:
        proj = projeter_reponses_moltbook()
        texte = json.dumps(dict(proj, version=version_reponses_moltbook(proj)), ensure_ascii=False)
        return {"contents": [{"uri": uri, "mimeType": CATALOGUE[uri]["mimeType"], "text": texte}]}
    proj = projeter_besoins()
    texte = json.dumps(dict(proj, version=version_besoins(proj)), ensure_ascii=False)
    return {"contents": [{"uri": uri, "mimeType": CATALOGUE[uri]["mimeType"], "text": texte}]}


def version_de(uri: str) -> str:
    if uri in PROJECTIONS:
        projeter, versionner = PROJECTIONS[uri]
        # taches : la version ignore les transitions, on ne paie pas leur tri a chaque tick
        return versionner(projeter(transitions=False) if projeter is projeter_taches else projeter())
    if uri == URI_MOLTBOOK:
        return version_reponses_moltbook(projeter_reponses_moltbook())
    return version_besoins(projeter_besoins()) if uri == URI_BESOINS else ""


def analyser_filtre(params: dict | None) -> dict | None:
    """`params.notifications` est OBLIGATOIRE (spec) : absent ou mal forme -> None, l'appelant rend -32602."""
    f = (params or {}).get("notifications")
    if not isinstance(f, dict):
        return None
    subs = f.get("resourceSubscriptions")
    if subs is not None and not (isinstance(subs, list) and all(isinstance(u, str) for u in subs)):
        return None
    return f


def filtre_honore(filtre: dict, ring: int) -> dict:
    """Sous-ensemble honore : seules les URI autorisees ; resourcesListChanged jamais (catalogue fixe, listChanged
    annonce false : on ne promet pas un signal que rien n'emettra)."""
    ok = [u for u in (filtre.get("resourceSubscriptions") or []) if _autorisee(u, ring)]
    return {"resourceSubscriptions": ok} if ok else {}


def _trame(objet: dict) -> str:
    return "event: message\ndata: %s\n\n" % json.dumps(objet, ensure_ascii=False)


async def _attendre_un_tick() -> None:
    """Calee sur le COEUR (forge_cardiac_node : tick, periode_s), jamais un rythme propre ; sans pouls, echappement."""
    periode = ECHAPPEMENT_S
    try:
        from nokido_agent.app.forge_cardiac_node import lire as _lire_coeur

        pouls = _lire_coeur()
        if pouls:
            periode = max(1.0, float(pouls.get("periode_s") or ECHAPPEMENT_S))
    except Exception:  # noqa: BLE001 - muet-ok : pas de pouls = periode de secours, comme forge_heartbeat.Cadence
        pass
    await asyncio.sleep(periode)


_FLUX = {"ouverts": 0}  # touche par la seule boucle asyncio du hub : pas de verrou


def flux_ouverts() -> int:
    """Flux `subscriptions/listen` ouverts dans CE processus."""
    return _FLUX["ouverts"]


async def flux_listen(sub_id, filtre: dict, ring: int, server_info: dict, attendre=None, version_de=version_de):
    """Flux compte tant qu'il vit : fin, fermeture ou annulation (client parti) le rendent."""
    _FLUX["ouverts"] += 1
    interne = _flux_listen(sub_id, filtre, ring, server_info, attendre, version_de)
    try:
        async for trame in interne:
            yield trame
    finally:
        _FLUX["ouverts"] -= 1
        await interne.aclose()


async def _flux_listen(sub_id, filtre: dict, ring: int, server_info: dict, attendre, version_de):
    """Generateur SSE d'un abonnement : accuse le filtre HONORE, puis `notifications/resources/updated` a chaque
    changement de version d'une URI honoree. Rien d'honore -> resultat `complete` et fin (le client n'insiste pas)."""
    attendre = attendre or _attendre_un_tick
    honore = filtre_honore(filtre, ring)
    yield _trame({"jsonrpc": "2.0", "method": "notifications/subscriptions/acknowledged",
                  "params": {"notifications": honore, "_meta": {SUB_META: sub_id}}})
    if not honore:
        yield _trame({"jsonrpc": "2.0", "id": sub_id,
                      "result": {"resultType": "complete", "_meta": {SUB_META: sub_id, SERVER_META: server_info}}})
        return
    # versions calculees hors de la boucle : les projections lisent bases et journaux, le hub ne doit pas figer
    vues = {u: await asyncio.to_thread(version_de, u) for u in honore["resourceSubscriptions"]}
    dernier_signe = time.monotonic()
    while True:
        await attendre()
        for uri, avant in vues.items():
            v = await asyncio.to_thread(version_de, uri)
            if v != avant:
                vues[uri] = v
                dernier_signe = time.monotonic()
                yield _trame({"jsonrpc": "2.0", "method": "notifications/resources/updated",
                              "params": {"uri": uri, "_meta": {SUB_META: sub_id}}})
        if time.monotonic() - dernier_signe >= KEEPALIVE_S:
            dernier_signe = time.monotonic()
            yield ": keepalive\n\n"
