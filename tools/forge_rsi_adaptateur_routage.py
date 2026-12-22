"""forge_rsi_adaptateur_routage -- adaptateur ROUTAGE LLM du noyau RSI generique (lot R, cloture : 2e espece).

POURQUOI CE MODULE (anti-dup 28/11 : introspect + forge_retrieval_sweep « routage_appris » et
« forge_rsi_adaptateur_routage » = ABSENT sur 8/8 surfaces) : aucun organe n'evalue une POLITIQUE de routage
{classe de tache -> surface} contre l'historique reel des delegations. Ce n'est PAS un noyau : c'est un adaptateur du
noyau existant (forge_autonomous_loops.submit_candidate / archive_*), au meme titre que l'adaptateur VLIW du take-home.
Il evalue, il ne decide ni n'ecrit le registre (verrou du noyau).

Genotype : dict {lourdeur: agent} (lourdeur de tasks.db : legere / moyenne / lourde).
Evaluation (HORS LIGNE, lecture seule de tasks.db) : parmi les taches terminales dont la classe est dans la politique et
dont l'agent est celui que la politique choisit, succes = status 'done' SANS cause_echec (un done avec cause est un faux
succes mesure). Metrique taux_succes (MAX) ; bruit = nombre d'echantillons ; < min_echantillons ou base illisible =
UNKNOWN (jamais un FAIL ni un PASS devine). NR tests/nr/test_rsi_adaptateur_routage_nr.py.
"""
from __future__ import annotations

__FORGE_COLOR__ = "metabolisme/rsi-adaptateur : evalue une politique de routage LLM sur l'historique tasks.db (noyau RSI)"

import hashlib
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_TERMINAUX = ("done", "failed", "error", "cancelled", "timeout")


class AdaptateurRoutage:
    nom = "routage_llm"

    def __init__(self, tasks_db=None, min_echantillons: int = 20, lignes=None):
        """`lignes` (agent, status, cause_echec, lourdeur) deja lues : evalue sur CE sous-ensemble (exploration ou
        validation du pilote) au lieu de relire tasks.db. `journal` garde en memoire chaque evaluation, dans l'ordre."""
        self.tasks_db = Path(tasks_db) if tasks_db is not None else ROOT / "sandbox" / "tasks.db"
        self.min_echantillons = int(min_echantillons)
        self.lignes = None if lignes is None else list(lignes)
        self.journal = []

    def phenotype(self, genotype):
        pol = {str(k): str(v) for k, v in dict(genotype or {}).items()}
        sha = hashlib.sha256(json.dumps(pol, sort_keys=True).encode()).hexdigest()[:16]
        return sha, pol

    def evaluer(self, politique) -> dict:
        ev = self._evaluer(politique)
        self.journal.append(ev)
        return ev

    def _evaluer(self, politique) -> dict:
        if self.lignes is not None:
            return self._noter(politique, self.lignes)
        try:
            if not self.tasks_db.is_file():
                raise FileNotFoundError(str(self.tasks_db))
            con = sqlite3.connect(f"file:{self.tasks_db}?mode=ro", uri=True, timeout=5)
            try:
                rows = con.execute("SELECT agent, status, cause_echec, lourdeur FROM tasks WHERE status IN (%s)"
                                   % ",".join("?" * len(_TERMINAUX)), _TERMINAUX).fetchall()
            finally:
                con.close()
        except (OSError, sqlite3.Error) as e:
            return {"statut": "UNKNOWN", "metriques": {}, "bruit": None, "illisible": f"{type(e).__name__}: {e}"}
        return self._noter(politique, rows)

    def _noter(self, politique, rows) -> dict:
        """Estimateur STRATIFIE (relecture externe 02/12) : l'ancien taux global ne comptait que les taches de
        l'agent choisi, donc chaque politique etait notee sur SA cohorte (melange de classes different) -- biais de
        selection. Ici : taux par classe de l'agent choisi, pondere par le poids de la classe dans TOUT l'ensemble
        evalue (poids communs a toutes les politiques). Support minimal PAR classe routee : une classe presente sous
        le seuil rend UNKNOWN. Reste un biais INTRA-classe (l'historique ne dit pas ce qu'un autre agent aurait fait
        d'une tache qu'il n'a pas recue) : un gain ici est une HYPOTHESE a valider en prospectif, jamais une preuve."""
        poids, n_c, ok_c = {}, {}, {}
        for agent, status, cause, lourdeur in rows:
            if lourdeur not in politique:
                continue
            poids[lourdeur] = poids.get(lourdeur, 0) + 1
            if agent == politique[lourdeur]:
                n_c[lourdeur] = n_c.get(lourdeur, 0) + 1
                ok_c[lourdeur] = ok_c.get(lourdeur, 0) + (1 if (status == "done" and not cause) else 0)
        support = {c: n_c.get(c, 0) for c in sorted(poids)}
        n = sum(support.values())
        total = sum(poids.values())
        faibles = [c for c, k in support.items() if k < self.min_echantillons]
        taux = (sum(poids[c] / total * ok_c[c] / n_c[c] for c in poids if n_c.get(c)) if total and not faibles
                else None)
        if not poids or faibles:
            return {"statut": "UNKNOWN", "metriques": {"taux_succes": (taux, "MAX")}, "bruit": n, "support": support,
                    "motif": (f"support < {self.min_echantillons} pour : " + ", ".join(
                        f"{c}={support[c]}" for c in faibles)) if faibles else "aucune classe routee dans l'ensemble"}
        return {"statut": "PASS", "metriques": {"taux_succes": (taux, "MAX")}, "bruit": n, "support": support}

    def descripteur(self, evaluation) -> tuple:
        n = (evaluation or {}).get("bruit") or 0
        return ("routage", "n<50" if n < 50 else "n<500" if n < 500 else "n>=500")

    def juge_empreinte(self) -> str:
        src = Path(__file__).read_bytes()
        return hashlib.sha256(src + str(self.min_echantillons).encode()).hexdigest()[:16]


# ── Pilote de campagne (diagnostic owner 02/12, P1) ─────────────────────────────────────────────────────────────────
# Le noyau (forge_autonomous_loops.campagne) et cet adaptateur n'etaient appeles QUE par leurs tests : aucune campagne
# reelle, aucune trace. Le pilote les fait tourner sur la VRAIE tasks.db, en OBSERVATION : rien n'est applique au
# routage. Politique initiale = politique OBSERVEE (l'agent le plus servi par lourdeur) : aucune table declarative
# {lourdeur -> agent} n'existe dans le corps (l'appelant de `task assign` choisit l'agent ; forge_palier_effort.TABLE
# mappe surface x taille -> modele, pas lourdeur -> agent). Exploration = taches ANCIENNES, validation = taches RECENTES
# jamais vues ; chaque evaluation (exploration ET validation) passe par submit_candidate, donc par la porte et le
# registre chaine du noyau. Une politique qui bat la base en validation est PROPOSEE a l'owner, jamais appliquee.
# NR tests/nr/test_rsi_pilote_routage_nr.py.
def _juge():
    try:
        from nokido_agent.app import forge_mutation_judge as juge
    except ImportError:
        import forge_mutation_judge as juge
    return juge


# Une politique de routage est un REGLAGE, pas une mutation de code : portee L1 de evolution_autorisee (la portee TOUT
# refusait la campagne reelle du 02/12, job_a0dd6d4f30fa, alors que l'owner a arme L1).
PORTEE_PORTE = "L1"


def _noyau():
    try:
        import forge_autonomous_loops as noyau  # meme objet module que les NR (app/ au sys.path)
    except ImportError:
        from nokido_agent.app import forge_autonomous_loops as noyau
    return noyau


def lire_terminaux(tasks_db) -> list:
    """(created_at, agent, status, cause_echec, lourdeur) des taches terminales ; tasks.db en LECTURE SEULE."""
    con = sqlite3.connect(f"file:{Path(tasks_db)}?mode=ro", uri=True, timeout=5)
    try:
        return con.execute("SELECT created_at, agent, status, cause_echec, lourdeur FROM tasks WHERE status IN (%s)"
                           % ",".join("?" * len(_TERMINAUX)), _TERMINAUX).fetchall()
    finally:
        con.close()


def scinder(lignes, part_validation: float = 0.3):
    """Exploration = les plus anciennes, validation = les `part_validation` plus recentes (ordre created_at)."""
    lignes = sorted(lignes, key=lambda r: str(r[0] or ""))
    n_val = int(len(lignes) * float(part_validation))
    return lignes[:len(lignes) - n_val], lignes[len(lignes) - n_val:]


def politique_observee(lignes) -> dict:
    from collections import Counter
    par = {}
    for _c, agent, _s, _cause, lourdeur in lignes:
        if lourdeur and agent:
            par.setdefault(lourdeur, Counter())[agent] += 1
    return {l: cpt.most_common(1)[0][0] for l, cpt in sorted(par.items())}


def agents_par_lourdeur(lignes) -> dict:
    par = {}
    for _c, agent, _s, _cause, lourdeur in lignes:
        if lourdeur and agent:
            par.setdefault(lourdeur, set()).add(agent)
    return {l: sorted(a) for l, a in sorted(par.items())}


# Essai PROSPECTIF de routage (jalon 3, armement choisi par l'owner le 02/12 ~11 h) : le PRE-ENREGISTREMENT vit ICI,
# fige avant la premiere tache ; le modifier en cours d'essai invalide l'essai (nouvel identifiant obligatoire).
# V1 FIGE tel qu'enregistre avant son 1er tirage (02/12 ~11 h) : 1 tirage (GPTOSS, echec), puis CLOS par amendement.
# Son rang 1 est une OBSERVATION, hors analyse de V2. Ne plus jamais le modifier.
ESSAI_PROSPECTIF_V1 = {
    "id": "rsi_routage_moderee_20261202",
    "classe": "moderee",
    "bras": ("OPENCODE_GLM", "OPENCODE_GPTOSS"),
    "budget_taches": 40,
    "fin": "2026-12-09T23:59:59",
    "critere": "livrable INTEGRE par le merge gate (run action=integrer) sans retouche",
    "analyse": "selon l'affectation INITIALE ; INDECIDABLE si precision insuffisante ; aucune politique appliquee",
    "clos": "2026-12-02T17:30:00 par amendement owner -> rsi_routage_moderee_20261202_v2",
}
# V2 : amendement owner 02/12 ~17 h 30 (AskUserQuestion), enregistre sous un NOUVEL id avant son 1er tirage
# (correction 02/12 ~18 h 40 : 7d09920df l'avait ecrit en place sous l'id de V1, contre la regle ci-dessus).
ESSAI_PROSPECTIF = {
    "id": "rsi_routage_moderee_20261202_v2",
    "classe": "moderee",
    "bras": ("OPENCODE_GLM", "OPENCODE_GPTOSS"),
    "budget_taches": 40,
    "fin": "2026-12-23T23:59:59",
    "critere": "livrable INTEGRE par le merge gate (run action=integrer) sans retouche",
    "analyse": "selon l'affectation INITIALE (ITT) ; ~20 taches par bras : seul un ecart de taux de succes d'environ "
               "0,4 ou plus est decidable, en deca INDECIDABLE ; aucune politique appliquee",
    "precede": "rsi_routage_moderee_20261202",
    "amendement": {"date": "2026-12-02T17:30:00", "par": "owner (AskUserQuestion)", "a_partir_du_rang": 1,
                   "taille_bloc": 4, "objet": "blocs permutes de 4 ; TTL verdict 72 h ; bras effectif au verdict ; "
                                              "fin 23/12 ; take-home exclu ; couture dispatcher"},
    "ttl_verdict_h": 72,
}
# Journal du tirage : HORS tasks.db (app/forge_mcp_registry.py est CRITICAL_FILE, refus du garde le 02/12 -- non
# contourne). La tache est creee ENSUITE avec task_id = celui du journal : la jointure se fait sur cet id.
JOURNAL_ESSAI = Path(__file__).resolve().parents[1] / "sandbox" / "rsi" / "essai_prospectif_routage.jsonl"


def _lignes_essai(journal: Path, essai_id: str) -> list[dict]:
    if not journal.exists():
        return []
    out = []
    for ligne in journal.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(ligne)
        except ValueError:
            continue  # muet-ok : ligne corrompue sans essai lisible, ne compte pour aucun essai (le jsonl reste la preuve)
        if d.get("essai") == essai_id:
            out.append(d)
    return out


def _classe_sans_agent(desc: str, resoudre=None) -> str | None:
    """Classe de lourdeur par la CONSIGNE seule (agent=None) : l'historique de l'executeur n'y entre pas.

    02/12, essai n°1 : la lourdeur posee par task assign valait « lourde » a cause de l'historique du bras TIRE (+2
    duree, +2 RSS de GPTOSS) -- une classe qui depend du bras est un effet du traitement, pas une strate.
    02/12 ~19 h : task assign ne developpe PAS un pointeur `consigne:<nom>.md@<sha12>` (il le valide seulement) ; classer
    les 113 caracteres du pointeur rendait « legere » et sortait de l'essai TOUTE delegation par pointeur. Le pointeur
    est remplace par le TEXTE DU .md depose (sandbox/consignes, empreinte sha12 du texte LF verifiee, recette de
    9d0a92d1c) ; irresolu ou empreinte fausse -> None (ILLISIBLE, refus). PAS la version resolue de l'executeur : elle
    insere l'etat COURANT des fichiers cites, qui derive pendant l'essai (strate non stationnaire ; mesure 02/12 :
    Kaggle md = moderee, resolue = lourde). Regle fixee avant le 1er tirage de V2."""
    if "consigne:" in (desc or ""):
        try:
            if resoudre is None:
                import hashlib as _hl
                import re as _re2

                def resoudre(d):
                    def _md(m):
                        t = (JOURNAL_ESSAI.parents[1] / "consignes" / m.group(1)).read_text(encoding="utf-8")
                        t = t.replace("\r\n", "\n")
                        if _hl.sha256(t.encode("utf-8")).hexdigest()[:12] != m.group(2):
                            raise ValueError("empreinte de consigne differente")
                        return t
                    return _re2.sub(r"consigne:([\w.\-]+\.md)@([0-9a-f]{12})", _md, d)
            desc = resoudre(desc)
        except Exception:  # noqa: BLE001 - pointeur illisible : ILLISIBLE, l'appelant refuse le tirage
            return None
    try:
        try:
            from nokido_agent.app.forge_lane_admission import estimer_lourdeur
        except ImportError:
            from app.forge_lane_admission import estimer_lourdeur  # type: ignore[no-redef]
        return estimer_lourdeur(desc, None).get("lourdeur")
    except Exception:  # noqa: BLE001 - ILLISIBLE : l'appelant refuse le tirage
        return None


def tirer_affectation_prospective(desc: str, args: dict, journal: Path | None = None, maintenant=None, alea=None,
                                  suspendu=None, classe_de=None, previol=None) -> tuple[str | None, dict | None, str | None]:
    """Tire le bras de l'essai pour une tache NEUVE, l'ECRIT au journal, rend (agent, affectation, erreur).

    Refus EXPLICITE (jamais de repli silencieux, il biaiserait l'essai) : tache critique ou reservee, essai clos
    (budget ou date), bras indisponible. `affectation` porte `task_id` : l'appelant cree la tache avec CET id
    (task assign task_id=...), apres l'ecriture du journal -- la probabilite precede toujours l'execution.
    """
    import uuid as _uuid
    import datetime as _dt
    import re as _re
    import secrets as _secrets

    e = ESSAI_PROSPECTIF
    now = maintenant or _dt.datetime.now()
    if args.get("allow_critical") or args.get("derogation_critique") or args.get("critique"):
        return None, None, "essai %s : tache CRITIQUE exclue (non critiques seules)" % e["id"]
    if _re.match(r"\s*RESERVE\s+A\s+", desc or "", _re.IGNORECASE):
        return None, None, "essai %s : tache RESERVEE exclue" % e["id"]
    # Amendement 02/12 : la couture du dispatcher voit TOUTES les assignations ; le take-home n'est jamais confie
    # aux gratuits (regle owner 28/11) -- exclu ici, au protocole, pas chez l'appelant.
    if _re.search(r"take[-_ ]?home|perf_takehome|defi_anthropic", desc or "", _re.IGNORECASE):
        return None, None, "essai %s : tache TAKE-HOME exclue (jamais aux gratuits)" % e["id"]
    # 16/12 (owner : « le RSI ne doit pas etre qu'un mecanisme de routage », NR test_essai_rsi_hors_essai_motive_nr) :
    # le mandant sort une tache de l'essai par une ligne `hors_essai: <motif>`. Jamais silencieux : l'exclusion est
    # ECRITE au journal (cle `essai_exclusion`, pas `essai` : le budget n'est pas entame), donnee pour l'analyse de
    # l'essai (combien de taches lui echappent, et pourquoi). Motif vide = pas d'exclusion.
    _m_hors = _re.search(r"^\s*hors_essai\s*:\s*(\S.*)$", desc or "", _re.IGNORECASE | _re.MULTILINE)
    if _m_hors:
        _motif_hors = _m_hors.group(1).strip()[:300]
        _j = journal or JOURNAL_ESSAI
        try:
            _j.parent.mkdir(parents=True, exist_ok=True)
            with _j.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"essai_exclusion": e["id"], "motif": _motif_hors,
                                    "timestamp": now.isoformat()}, ensure_ascii=False) + "\n")
        except OSError as ex:  # journal illisible : on n'exclut pas a l'insu de l'essai
            return None, None, "essai %s : exclusion demandee mais journal ILLISIBLE (%s) -- tirage refuse" % (
                e["id"], type(ex).__name__)
        return None, None, "essai %s : tache HORS ESSAI par le mandant (%s)" % (e["id"], _motif_hors)
    # `desc` = TEXTE COMPLET de la consigne (pas le pointeur) : c'est lui que lira l'executeur.
    classe = (classe_de or _classe_sans_agent)(desc)
    if classe != e["classe"]:
        return None, None, "essai %s : classe %s (consigne seule) != %s pre-enregistree -- tache hors essai" % (
            e["id"], classe or "ILLISIBLE", e["classe"])
    if now.isoformat() > e["fin"]:
        return None, None, "essai %s CLOS (date %s depassee)" % (e["id"], e["fin"])
    journal = journal or JOURNAL_ESSAI
    n = len(_lignes_essai(journal, e["id"]))
    if n >= e["budget_taches"]:
        return None, None, "essai %s CLOS (budget %d taches atteint)" % (e["id"], e["budget_taches"])
    suspendu_injecte = suspendu is not None
    if suspendu is None:
        try:
            try:
                from nokido_agent.tools import forge_task_executor as te
            except ImportError:
                import forge_task_executor as te  # type: ignore[no-redef]
            suspendu = te._executeur_suspendu
        except Exception as ex:  # noqa: BLE001 - ILLISIBLE : on ne tire pas a l'aveugle
            return None, None, "essai %s : disponibilite des bras ILLISIBLE (%s)" % (e["id"], type(ex).__name__)
    # DLG-002 : le tirage consulte le previol complet (quota connu epuise compris), pas seulement la suspension.
    # INDISPONIBLE -> ecarte ; ILLISIBLE -> ni sain ni exclu en silence : JOURNALISE (essai_bras_illisible).
    if previol is None and not suspendu_injecte:
        try:
            try:
                from nokido_agent.tools import forge_task_executor as _te2
            except ImportError:
                import forge_task_executor as _te2  # type: ignore[no-redef]
            previol = _te2._previol_agent
        except Exception:  # noqa: BLE001 - previol hors d'atteinte : repli sur la seule suspension, dit au journal
            previol = None
    hors = [b for b in e["bras"] if suspendu(b)]
    if previol is not None:
        for b in e["bras"]:
            if b in hors:
                continue
            try:
                pv = previol(b) or {}
            except Exception as ex:  # noqa: BLE001
                pv = {"etat": "ILLISIBLE", "motif": "previol en erreur (%s)" % type(ex).__name__}
            if pv.get("etat") == "INDISPONIBLE":
                hors.append(b)
            elif pv.get("etat") != "DISPONIBLE":
                try:
                    journal.parent.mkdir(parents=True, exist_ok=True)
                    with journal.open("a", encoding="utf-8") as f:
                        f.write(json.dumps({"essai_bras_illisible": e["id"], "bras": b, "motif": pv.get("motif"),
                                            "timestamp": now.isoformat()}, ensure_ascii=False) + "\n")
                except OSError:
                    return None, None, "essai %s : bras %s ILLISIBLE et journal ILLISIBLE -- tirage refuse" % (
                        e["id"], b)
    if hors:
        return None, None, "essai %s : bras indisponible(s) %s -- tirage refuse, pas de repli" % (e["id"], hors)
    bras = list(e["bras"])
    rang = n + 1
    am = e.get("amendement") or {}
    journal.parent.mkdir(parents=True, exist_ok=True)
    extra = {}
    if am and rang >= am["a_partir_du_rang"]:
        # Blocs permutes : l'ORDRE du bloc est ecrit au journal AVANT son premier usage (la probabilite precede
        # l'execution) ; chaque bras figure taille/len(bras) fois par bloc ; prob = part restante du bras dans le bloc.
        k = rang - am["a_partir_du_rang"]
        num, pos = divmod(k, am["taille_bloc"])
        ordre = _ordre_bloc(journal, e["id"], num)
        if ordre is None:
            ordre = [b for b in bras for _ in range(am["taille_bloc"] // len(bras))]
            if alea is not None:
                import random as _random
                _random.Random(alea).shuffle(ordre)
            else:
                _secrets.SystemRandom().shuffle(ordre)
            with journal.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"essai_bloc": e["id"], "bloc": num, "ordre": ordre,
                                    "timestamp": now.isoformat()}, ensure_ascii=False) + "\n")
        reste = ordre[pos:]
        tire = ordre[pos]
        probs = {b: reste.count(b) / len(reste) for b in bras}
        extra = {"bloc": num, "pos_bloc": pos, "randomisation": "bloc_permute_%d" % am["taille_bloc"]}
    else:
        tire = bras[(alea if alea is not None else _secrets.randbelow(len(bras)))]
        probs = {b: 1.0 / len(bras) for b in bras}
    aff = {"essai": e["id"], "task_id": "essai_%s" % _uuid.uuid4().hex[:16], "executant": tire, "prob": probs[tire],
           "bras": bras, "probs": probs, "rang_essai": rang, "timestamp": now.isoformat(),
           "classe_visee": e["classe"], "classe_avant_tirage": classe, **extra}
    with journal.open("a", encoding="utf-8") as f:
        f.write(json.dumps(aff, ensure_ascii=False) + "\n")
    return tire, aff, None


def _journal_brut(journal: Path) -> list[dict]:
    if not journal.exists():
        return []
    out = []
    for ligne in journal.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(ligne))
        except ValueError:
            continue  # muet-ok : ligne corrompue, ignoree par tous les lecteurs de l'essai (le jsonl reste la preuve)
    return out


def _ordre_bloc(journal: Path, essai_id: str, num: int) -> list | None:
    for d in _journal_brut(journal):
        if d.get("essai_bloc") == essai_id and d.get("bloc") == num:
            return list(d.get("ordre") or [])
    return None


def consigner_verdict(task_id: str, critere_atteint: bool, executant_reel: str, cause: str,
                      journal: Path | None = None, maintenant=None,
                      verdict_mission: str | None = None) -> tuple[bool, str | None]:
    """Ecrit le verdict d'une affectation (critere pre-enregistre) avec bras ASSIGNE et bras EFFECTIF (amendement 02/12).

    Refus explicite : task_id absent de l'essai, ou verdict deja ecrit (un verdict ne se reecrit pas)."""
    import datetime as _dt
    e = ESSAI_PROSPECTIF
    journal = journal or JOURNAL_ESSAI
    lignes = _journal_brut(journal)
    aff = next((d for d in lignes if d.get("essai") == e["id"] and d.get("task_id") == task_id), None)
    if aff is None:
        return False, "essai %s : %s inconnue (aucune affectation)" % (e["id"], task_id)
    if any(d.get("essai_verdict") == e["id"] and d.get("task_id") == task_id for d in lignes):
        return False, "essai %s : verdict de %s deja ecrit" % (e["id"], task_id)
    now = maintenant or _dt.datetime.now()
    # DLG-032 : la recompense se calcule sur le verdict de MISSION (jamais sur la sante de l'executant) ;
    # SUPERSEDED et UNKNOWN sont EXCLUS (ni succes ni echec).
    exclu = verdict_mission in ("SUPERSEDED", "UNKNOWN")
    if verdict_mission is not None and not exclu:
        critere_atteint = verdict_mission == "SUCCESS"
    with journal.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"essai_verdict": e["id"], "task_id": task_id, "executant_assigne": aff.get("executant"),
                            "executant_reel": executant_reel, "critere_atteint": None if exclu else bool(critere_atteint),
                            "verdict_mission": verdict_mission, "exclu": exclu,
                            "cause": cause, "ts": now.isoformat()}, ensure_ascii=False) + "\n")
    return True, None


def etat_essai(journal: Path | None = None, maintenant=None) -> dict:
    """Etat de l'essai selon l'affectation INITIALE (ITT) : par affectation SUCCES / ECHEC / EN_COURS /
    EXPIRE_SANS_VERDICT (TTL pre-enregistre) ; par bras : affectees, succes, echecs, expirees, bras effectif differe."""
    import datetime as _dt
    e = ESSAI_PROSPECTIF
    journal = journal or JOURNAL_ESSAI
    now = maintenant or _dt.datetime.now()
    lignes = _journal_brut(journal)
    verdicts = {d.get("task_id"): d for d in lignes if d.get("essai_verdict") == e["id"]}
    itt = {b: {"affectees": 0, "succes": 0, "echecs": 0, "expirees": 0, "bras_effectif_different": 0}
           for b in e["bras"]}
    affs = []
    for d in lignes:
        if d.get("essai") != e["id"] or not d.get("task_id"):
            continue
        b = d.get("executant")
        v = verdicts.get(d["task_id"])
        if v is not None and v.get("exclu"):
            statut = "EXCLU"
        elif v is not None:
            statut = "SUCCES" if v.get("critere_atteint") else "ECHEC"
        else:
            try:
                age_h = (now - _dt.datetime.fromisoformat(d.get("timestamp"))).total_seconds() / 3600
            except (TypeError, ValueError):
                age_h = None
            statut = "EXPIRE_SANS_VERDICT" if age_h is not None and age_h > e["ttl_verdict_h"] else "EN_COURS"
        affs.append({"task_id": d["task_id"], "executant": b, "rang": d.get("rang_essai"), "statut": statut})
        if b in itt:
            c = itt[b]
            c["affectees"] += 1
            c["succes"] += statut == "SUCCES"
            c["echecs"] += statut == "ECHEC"
            c["expirees"] += statut == "EXPIRE_SANS_VERDICT"
            c["exclus"] = c.get("exclus", 0) + (statut == "EXCLU")
            if v is not None and v.get("executant_reel") and v.get("executant_reel") != b:
                c["bras_effectif_different"] += 1
    return {"essai": e["id"], "fin": e["fin"], "budget": e["budget_taches"], "affectations": affs, "itt": itt}


def _registre_executeurs() -> dict | None:
    """Identites delegables selon l'executeur (forge_task_executor.agents_executables) ; None = ILLISIBLE."""
    try:
        try:
            from nokido_agent.tools import forge_task_executor as te
        except ImportError:
            import forge_task_executor as te  # type: ignore[no-redef]
        # Campagne 02/12 (run_20261202_093005) : ANTIGRAVITY (suspendu par l'owner) et CLAUDE_HEADLESS (escalade
        # ciblee seule, _JAMAIS_EN_REPLI) restaient candidats. Une politique de routage ne propose ni l'un ni l'autre.
        jamais = {str(a).upper() for a in getattr(te, "_JAMAIS_EN_REPLI", ())}
        return {a: f for a, f in te.agents_executables().items()
                if a.upper() not in jamais and not te._executeur_suspendu(a)}
    except Exception:  # noqa: BLE001 - ILLISIBLE dit par l'appelant, jamais « tous admis »
        return None


def piloter_campagne(tasks_db, sortie, *, plafond_eval: int = 40, stop_sans_progres: int = 15,
                     part_validation: float = 0.3, min_echantillons: int = 20, marge: float = 0.05, porte=None,
                     seed: int = 0) -> dict:
    import random

    noyau = _noyau()
    sortie = Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    if porte is None:
        porte = lambda: _juge().evolution_autorisee(PORTEE_PORTE)  # noqa: E731
    lignes = lire_terminaux(tasks_db)
    # Sans classe de lourdeur (taches d'avant le 23/11), une tache n'evalue aucune politique : hors scission, comptee.
    classees = [r for r in lignes if r[4] and r[1]]
    # Relecture externe 02/12 : seules les identites que l'executeur DELEGUE sont des candidats ; les autres sont
    # comptees et nommees (liste blanche : registre illisible = personne n'est admis, jamais tout le monde).
    registre_exec = _registre_executeurs()
    refusees = {}
    for r in classees:
        if registre_exec is None or r[1] not in registre_exec:
            refusees[r[1]] = refusees.get(r[1], 0) + 1
    classees = [r for r in classees if registre_exec is not None and r[1] in registre_exec]
    explo, valid = scinder(classees, part_validation)
    base, agents = politique_observee(explo), agents_par_lourdeur(explo)
    mutables = [l for l, a in agents.items() if len(a) > 1] or sorted(agents)
    rng = random.Random(seed)
    ad = AdaptateurRoutage(tasks_db, min_echantillons, lignes=[r[1:] for r in explo])
    genes = []

    def generer(parent, bras, rng_):
        geno = dict(base) if not genes else dict((parent or {}).get("genotype") or base)
        if genes and mutables:
            for _ in range(2 if bras == "elargir" else 1):
                l = rng_.choice(mutables)
                geno[l] = rng_.choice([a for a in agents[l] if a != geno.get(l)] or agents[l])
        genes.append({"candidate_id": f"c{len(genes)}", "parent_id": (parent or {}).get("candidate_id"),
                      "operateur": bras if genes else "base", "genotype": geno})
        return geno

    res = noyau.campagne(ad, generer, budget=noyau.BudgetCampagne({"evaluations": plafond_eval},
                                                                  stop_sans_progres=stop_sans_progres, sens="MAX"),
                         controleur=noyau.ControleurAB(rng), metrique="taux_succes", cible=1.0,
                         archive_path=sortie / "archive.json", etat_path=sortie / "etat.json", porte=porte, rng=rng)
    candidats = []
    for g, ev in zip(genes, ad.journal):
        m = (ev.get("metriques") or {}).get("taux_succes")
        candidats.append({**g, "statut": ev.get("statut"), "taux": m[0] if m else None, "echantillons": ev.get("bruit"),
                          "motif": ev.get("motif") or ev.get("illisible")})

    adv = AdaptateurRoutage(tasks_db, min_echantillons, lignes=[r[1:] for r in valid])

    def _valider(cid, geno):
        r = noyau.submit_candidate(adv, {"candidate_id": cid, "genotype": geno, "operator": "validation"}, porte=porte)
        return r.get("evaluation") or {"statut": r.get("status"), "porte": r.get("porte")}

    vbase = _valider("v_base", base)
    passes = [c for c in candidats if c["statut"] == "PASS" and c["taux"] is not None]
    elite = max(passes, key=lambda c: c["taux"]) if passes else None
    velite = _valider("v_elite", elite["genotype"]) if elite and elite["genotype"] != base else None
    if str(res.get("arret") or "").startswith("HALTED"):
        decision = f"HALTED : porte du noyau fermee ({res.get('arret')}) -- rien d'evalue, rien de conclu"
    elif elite is None:
        decision = "AUCUNE_ELITE : aucune evaluation PASS en exploration (UNKNOWN n'est pas un echec)"
    elif velite is None:
        decision = "STATU_QUO : la politique observee reste l'elite"
    elif vbase.get("statut") != "PASS" or velite.get("statut") != "PASS":
        decision = (f"INDECIDABLE : validation base={vbase.get('statut')} elite={velite.get('statut')} "
                    f"(echantillons < {min_echantillons} ou porte)")
    else:
        tb, te = vbase["metriques"]["taux_succes"][0], velite["metriques"]["taux_succes"][0]
        # 02/12 (relecture externe) : « PROMOUVABLE » se lisait comme un feu vert ; c'est une hypothese a tester.
        decision = (f"HYPOTHESE_A_TESTER (proposee a l'owner, NON appliquee, a valider en prospectif : estimation "
                    f"observationnelle stratifiee) : {te:.3f} vs base {tb:.3f} en validation"
                    if te > tb + marge else f"NON_PROMU : {te:.3f} ne bat pas la base {tb:.3f} + marge {marge}")
    if registre_exec is None:
        decision = "REGISTRE_ILLISIBLE : executeurs delegables illisibles, aucune identite admise -- " + decision
    rapport = {"politique_initiale": base, "agents": agents, "campagne": res, "candidats": candidats,
               "identites_refusees": {"motif": ("registre des executeurs ILLISIBLE" if registre_exec is None
                                                else "hors forge_task_executor.agents_executables"),
                                      "effectifs": dict(sorted(refusees.items(), key=lambda kv: -kv[1]))},
               "scission": {"n_exploration": len(explo), "n_validation": len(valid),
                            "sans_lourdeur": len(lignes) - len(classees),
                            "exploration_fin": explo[-1][0] if explo else None,
                            "validation_debut": valid[0][0] if valid else None},
               "validation": {"base": vbase, "elite": velite, "elite_candidat": elite}, "decision": decision,
               "parametres": {"plafond_eval": plafond_eval, "stop_sans_progres": stop_sans_progres,
                              "part_validation": part_validation, "min_echantillons": min_echantillons,
                              "marge": marge, "seed": seed}}
    (sortie / "rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return rapport


if __name__ == "__main__":
    import argparse
    import time

    ap = argparse.ArgumentParser(description="Pilote RSI routage LLM, en OBSERVATION (rien n'est applique).")
    ap.add_argument("--campagne", action="store_true", required=True)
    ap.add_argument("--plafond", type=int, default=40)
    ap.add_argument("--min-echantillons", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--sortie", default=str(ROOT / "sandbox" / "rsi_routage" / time.strftime("run_%Y%m%d_%H%M%S")))
    a = ap.parse_args()
    r = piloter_campagne(ROOT / "sandbox" / "tasks.db", a.sortie, plafond_eval=a.plafond,
                         min_echantillons=a.min_echantillons, seed=a.seed)
    print(json.dumps({k: r[k] for k in ("politique_initiale", "scission", "campagne", "decision")}, ensure_ascii=False,
                     default=str))
    for c in r["candidats"]:
        print(c["candidate_id"], c["operateur"], c["statut"], c["taux"], c["echantillons"], json.dumps(c["genotype"]))
    print("sortie", a.sortie)
