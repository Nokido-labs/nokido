"""Cycle de vie d'une delegation par GOAP SYMBOLIQUE (owner 08/12) : aucun appel LLM.

Etat du monde a trois valeurs (True / False / INCONNU) lu par des observateurs injectes ; planification par l'A* de
`forge_goap_hub_bridge` (intuition coupee) ; execution par des effecteurs injectes. INCONNU ne satisfait aucune
precondition : un fait non lu ne declenche jamais de geste. Le tick vit dans `forge_task_executor` (pas de boucle ici).

Branchement reel (bas du module) : les livraisons reussies sont consignees une par fichier ; elles ne sont plus
jamais re-deleguees. L'integration automatique dans alpha n'agit que si LAFORGE_GOAP_CYCLE_VIE=APPLIQUE (defaut :
OBSERVE, plan journalise sans geste).
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path

try:
    from nokido_agent.tools import forge_goap_hub_bridge as gb
except ImportError:  # pragma: no cover
    from tools import forge_goap_hub_bridge as gb

__FORGE_COLOR__ = "cognition/planification : cycle de vie symbolique des delegations"

log = logging.getLogger(__name__)
INCONNU = gb.UNKNOWN
_TERMINAUX = ("completed", "failed")


def silence_max_s() -> float:
    try:
        return float(os.environ.get("LAFORGE_GOAP_SILENCE_S", "") or 300)
    except ValueError:
        return 300.0


# --- etat du monde ---------------------------------------------------------------------------------------------------
def _lire(fonction, *args):
    """Un observateur muet ou en panne rend None : INCONNU, jamais « non »."""
    try:
        return fonction(*args)
    except Exception as e:  # noqa: BLE001
        log.warning("[goap-cycle] observateur %s illisible (%s)", getattr(fonction, "__name__", "?"), type(e).__name__)
        return None


def _tri(valeur):
    return valeur if isinstance(valeur, bool) else INCONNU


def _ou(*v):
    if any(x is True for x in v):
        return True
    return False if all(x is False for x in v) else INCONNU


def creneau_libre(en_vol, capacite: int, task_id: str | None = None):
    """Compte depuis l'ETAT (liste des delegations reellement en vol), jamais depuis un compteur."""
    if en_vol is None:
        return INCONNU
    return len([t for t in en_vol if t != task_id]) < capacite


def _progres_recent(progres, maintenant: float, seuil: float):
    """Un observateur qui avance suffit ; le silence n'est prouve que si TOUS ont ete lus."""
    if not progres:
        return INCONNU
    if any(isinstance(t, (int, float)) and maintenant - t <= seuil for t in progres.values()):
        return True
    return False if all(isinstance(t, (int, float)) for t in progres.values()) else INCONNU


def etat_monde(d: dict, obs, maintenant: float, capacite: int = 2, seuil: float | None = None) -> dict:
    session = _lire(obs.session, d) or {}
    en_vol = _lire(obs.en_vol)
    e = {
        "livre": _tri(_lire(obs.livre, d)),
        "contrat_verifie": _tri(_lire(obs.contrat_verifie, d)),
        "integre": _tri(_lire(obs.integre, d)),
        "session_vivante": _tri(session.get("vivante")),
        "progres_recent": _progres_recent(_lire(obs.progres, d), maintenant,
                                          silence_max_s() if seuil is None else seuil),
        "refus_fournisseur": _tri(_lire(obs.refus_fournisseur, d)),
        "surface_disponible": _tri(_lire(obs.surface_disponible, d.get("agent"))),
        "creneau_libre": creneau_libre(en_vol, capacite, d.get("id")),
    }
    rc, vivante, livre = session.get("rc"), e["session_vivante"], e["livre"]
    # MORTE : signal de mort LU (refus fournisseur, ou sortie rc != 0) sans livraison.
    if livre is True:
        e["morte"] = e["figee"] = False
    else:
        sortie_ko = vivante is False and isinstance(rc, int) and rc != 0
        if livre is False and (e["refus_fournisseur"] is True or sortie_ko):
            e["morte"] = True
        elif vivante is True and e["refus_fournisseur"] is False:
            e["morte"] = False
        else:
            e["morte"] = INCONNU
        # FIGEE : repli quand aucun signal de mort n'est lu.
        if e["morte"] is True or e["progres_recent"] is True:
            e["figee"] = False
        elif livre is False and vivante is not INCONNU and e["progres_recent"] is False:
            e["figee"] = True
        else:
            e["figee"] = INCONNU
    e["morte_ou_figee"] = _ou(e["morte"], e["figee"])
    e["cloturable"] = e["integre"]
    e["arret_justifie"] = _ou(e["integre"], e["morte"], e["figee"])
    e["rien_a_arreter"] = vivante is not True  # session non prouvee vivante : il n'y a rien qu'on puisse tuer
    e["creneau_rendu"] = False
    return e


# --- actions et plan -------------------------------------------------------------------------------------------------
def _action(nom, pre, effets):
    return gb.Action(nom, 1, pre, effets, "local")


ACTIONS = (
    _action("integrer", {"livre": True, "contrat_verifie": True, "integre": False},
            {"integre": True, "cloturable": True, "arret_justifie": True}),
    _action("arreter_session", {"session_vivante": True, "arret_justifie": True},
            {"session_vivante": False, "rien_a_arreter": True}),
    _action("clore", {"cloturable": True, "rien_a_arreter": True}, {"creneau_rendu": True}),
    _action("reaffecter", {"morte_ou_figee": True, "rien_a_arreter": True, "livre": False}, {"creneau_rendu": True}),
)
DELEGUER = _action("deleguer", {"livre": False, "surface_disponible": True, "creneau_libre": True}, {"delegue": True})


def _planifier(etat: dict, but: dict, actions) -> list:
    planificateur = gb.GOAPPlanner()
    for a in actions:
        planificateur.add_action(a)
    r = planificateur.plan(etat, gb.Goal("cycle_vie", 1, {}, but), intuition=False, doubt_reflex=False)
    return [a.name for a in r] if r.ok else []


def _ligne(journal, d, etat, action, preuve) -> None:
    resume = ",".join("%s=%s" % (k, {True: "V", False: "F"}.get(v, "?")) for k, v in sorted(etat.items()))
    journal("[goap-cycle] delegation=%s action=%s etat=%s preuve=%s" % (d.get("id"), action, resume, preuve))


def tick(d: dict, obs, eff, *, maintenant: float | None = None, journal=None, appliquer: bool = True,
         capacite: int = 2, seuil: float | None = None) -> dict:
    """Un pas pour UNE delegation : observer, planifier, executer ; on s'arrete au premier geste non abouti."""
    journal = journal or log.info
    etat = etat_monde(d, obs, time.time() if maintenant is None else maintenant, capacite, seuil)
    plan = _planifier(etat, {"creneau_rendu": True}, ACTIONS) or ["attendre"]
    _ligne(journal, d, etat, "plan:" + ">".join(plan), "observateurs")
    r = {"etat": etat, "plan": plan, "faits": []}
    if not appliquer:
        return r
    if etat["refus_fournisseur"] is True:  # coupe-circuit des le PREMIER refus
        eff.suspendre(d.get("agent"), "refus fournisseur (%s)" % d.get("id"))
        _ligne(journal, d, etat, "suspendre", "refus fournisseur")
    for nom in plan:
        if nom == "attendre":
            break
        if nom == "integrer":
            gate = eff.integrer(d) or {}
            decision = str(gate.get("decision") or "illisible")
            _ligne(journal, d, etat, nom, decision)
            if decision.startswith("REJET"):
                rouges = list(gate.get("rouges") or [])
                eff.renvoyer(d, rouges)
                _ligne(journal, d, etat, "renvoyer_au_delegue", "; ".join(rouges) or decision)
                r["faits"] += ["integrer", "renvoyer_au_delegue"]
                break
            if not decision.startswith(("INTEGRE", "DEJA DANS ALPHA")):
                break
        else:
            if nom == "arreter_session":
                rendu = eff.arreter(d)
            elif nom == "clore":
                rendu = eff.clore(d, "integre")
            else:
                rendu = eff.reaffecter(d, "MORTE" if etat["morte"] is True else "FIGEE")
            _ligne(journal, d, etat, nom, "refuse" if rendu is False else "fait")
            if rendu is False:
                break
        r["faits"].append(nom)
    return r


def decider_delegation(d: dict, obs, *, capacite: int = 2) -> dict:
    """`deleguer` est-il permis ? Livre, surface a sec, pas de creneau ou fait INCONNU : non."""
    etat = {
        "livre": _tri(_lire(obs.livre, d)),
        "surface_disponible": _tri(_lire(obs.surface_disponible, d.get("agent"))),
        "creneau_libre": creneau_libre(_lire(obs.en_vol), capacite, d.get("id")),
    }
    return {"deleguer": _planifier(etat, {"delegue": True}, (DELEGUER,)) == ["deleguer"], "etat": etat}


# --- branchement reel sur l'executeur (`te` = module forge_task_executor) --------------------------------------------
def suspendre_surface(te, agent: str, motif: str, maintenant: float | None = None) -> None:
    """Coupe-circuit OPEN des le premier refus : lu par `_executeur_suspendu`, donc aussi par l'essai RSI."""
    nom = (agent or "").upper()
    if not nom:
        return
    t = time.time() if maintenant is None else float(maintenant)
    etat = te._lire_coupe_circuit()
    e = etat.get(nom) if isinstance(etat.get(nom), dict) else {}
    fin = t + te._cooldown_coupe_circuit_s()
    e.update({"etat": "OPEN", "open_until": fin, "repos_jusqu_a": fin, "repos_depuis": t, "trial_active": False,
              "echecs_consecutifs": int(e.get("echecs_consecutifs") or 0) + 1,
              "motif": "OPEN au premier refus fournisseur : %s" % str(motif).strip()[:160]})
    etat[nom] = e
    te._ecrire_coupe_circuit(etat)
    log.warning("[goap-cycle] delegation=? action=suspendre surface=%s preuve=%s", nom, e["motif"])


_RE_429 = re.compile(r"\b429\b|too many requests|rate.?limit", re.I)


def noter_refus(te, agent: str, sortie: str) -> None:
    """Refus fournisseur (429, quota, auth) lu au DEBUT d'une sortie de session : un silence n'en est pas un."""
    tete = str(sortie or "").lstrip()[:400]
    if _RE_429.search(tete) or te._est_quota_epuise(tete) or te._est_echec_auth(tete):
        suspendre_surface(te, agent, tete)


def relance_permise(te, ok: bool, desc: str) -> bool:
    """Livraison reussie dont le contrat est des NR verts : la revue A_CORRIGER s'ecrit, elle ne re-delegue pas."""
    contrat = te._contrat_livrable(desc) or {}
    permise = not (ok and contrat.get("type") == "tests_verts")
    if not permise:
        log.info("[goap-cycle] action=pas_de_relance preuve=livraison au contrat tests_verts")
    return permise


def _fiche(te, task_id) -> Path:
    return Path(te.TASKS_DB).parent / "goap_cycle_vie" / (re.sub(r"[^A-Za-z0-9_.-]", "_", str(task_id)) + ".json")


def _lire_fiche(chemin: Path) -> dict | None:
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _ecrire_fiche(chemin: Path, fiche: dict) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".%d.tmp" % os.getpid())
    tmp.write_text(json.dumps(fiche, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, chemin)


def _ligne_tache(te, task_id):
    conn = te._db()
    try:
        return conn.execute("SELECT agent, description, status FROM tasks WHERE id=?", (str(task_id),)).fetchone()
    finally:
        conn.close()


def noter_cloture(te, task_id, ok: bool, statut: str, detail: str, workdir=None) -> None:
    """Appele par `_clore_delegation`. Succes : fiche de livraison. Refus fournisseur : surface suspendue."""
    row = _ligne_tache(te, task_id)
    if not row:
        return
    if not ok:
        noter_refus(te, row["agent"], detail)
        return
    if statut != "SUCCESS":
        return
    sha, fichiers = None, []
    if workdir:
        r = te._wt_git(workdir, "rev-parse", "HEAD")
        sha = r.stdout.strip() if r.returncode == 0 else None
        # seuls les commits de CETTE tache : les entrees fusionnees des dependances ne sont pas sa livraison
        r = te._wt_git(workdir, "log", "alpha..HEAD", "--grep", "Tache %s," % task_id, "--name-only", "--format=")
        if r.returncode == 0:
            fichiers = sorted({f.strip() for f in r.stdout.splitlines() if f.strip()})
    contrat = te._contrat_livrable(row["description"]) or {}
    tests = list(contrat.get("chemins") or []) if contrat.get("type") == "tests_verts" else []
    _ecrire_fiche(_fiche(te, task_id), {"id": str(task_id), "agent": row["agent"], "sha": sha, "fichiers": fichiers,
                                        "tests": tests, "integre": False, "close": False})


def deja_livree(te, task_id) -> bool:
    return _fiche(te, task_id).is_file()


def creneaux_occupes(te) -> int:
    """Compteur corrige par l'ETAT : une delegation deja close en base ne tient plus de creneau. A appeler sous
    `_lock_delegations`. Statut illisible : le creneau reste compte."""
    clos = 0
    for tid in list(te._taches_en_vol_ids):
        try:
            row = _ligne_tache(te, tid)
        except Exception as e:  # noqa: BLE001
            log.warning("[goap-cycle] statut de %s illisible (%s) : creneau compte", tid, type(e).__name__)
            continue
        clos += bool(row and row["status"] in _TERMINAUX)
    return te._delegations_en_vol - clos


class _Reel:
    """Observateurs et effecteurs d'une livraison consignee (session terminee)."""

    def __init__(self, te, fiche: dict):
        self.te, self.f = te, fiche

    def livre(self, d):
        return True if self.f.get("sha") and self.f.get("fichiers") else None

    def contrat_verifie(self, d):
        return True if self.f.get("tests") else None  # sans NR au contrat : decision humaine

    def integre(self, d):
        return bool(self.f.get("integre"))

    def session(self, d):
        return {"vivante": False, "rc": 0}

    def progres(self, d):
        return None

    def refus_fournisseur(self, d):
        return False

    def surface_disponible(self, agent):
        return not self.te._executeur_suspendu(agent)

    def en_vol(self):
        return list(self.te._taches_en_vol_ids)

    def _noter(self, **maj):
        self.f.update(maj)
        _ecrire_fiche(_fiche(self.te, self.f["id"]), self.f)

    def integrer(self, d):
        try:
            from nokido_agent.tools import forge_merge_gate as mg
        except ImportError:  # pragma: no cover
            from tools import forge_merge_gate as mg
        r = mg.reconcilier(self.f["sha"], self.f["fichiers"], apply=True, agent=self.f["agent"],
                           sujet="cycle de vie %s" % self.f["id"], tests=self.f["tests"], root=self.te.ROOT,
                           allow_critical=False, job_id=self.f["id"])
        decision = str(r.get("decision") or "")
        if decision.startswith(("INTEGRE", "DEJA DANS ALPHA")):
            self._noter(integre=True)
        elif not decision.startswith("REJET"):
            self._noter(close=True, motif=decision)  # refus du gate : dit une fois, laisse a l'humain
        return r

    def renvoyer(self, d, rouges):
        conn = self.te._db()
        try:
            conn.execute("UPDATE tasks SET status='failed' WHERE id=? AND status='completed'", (self.f["id"],))
            conn.commit()
        finally:
            conn.close()
        motif = "REJET du merge gate, rouges : %s" % ("; ".join(rouges) or "non lus")
        r = self.te.requeuter_tache(self.f["id"], motif)
        if r.get("ok"):
            _fiche(self.te, self.f["id"]).unlink(missing_ok=True)
        else:
            self._noter(close=True, motif=r.get("refus"))

    def clore(self, d, motif):
        self._noter(close=True, motif=motif)

    def arreter(self, d):
        return False  # aucun registre des processus par session : on ne tue rien

    def reaffecter(self, d, motif):
        """DELEG-REAFF-004 : meme voie que `task assign remplace=` (lien des deux cotes + journal chaine)."""
        try:
            from nokido_agent.app.forge_mcp_registry import reaffecter_tache
        except ImportError:  # pragma: no cover
            from app.forge_mcp_registry import reaffecter_tache
        conn = self.te._db()
        try:
            r = reaffecter_tache(conn, self.te.ROOT, self.f["id"], motif, "goap_cycle_vie")
        finally:
            conn.close()
        if r.get("ok"):
            self._noter(close=True, motif="reaffectee vers %s" % r["task_new"])
            return True
        log.warning("[goap-cycle] reaffectation refusee : %s", r.get("error"))
        return False

    def suspendre(self, agent, motif):
        suspendre_surface(self.te, agent, motif)


def tick_executeur(te) -> int:
    """Le pas du tick de l'executeur sur les livraisons non closes. Rend le nombre de fiches traitees."""
    appliquer = os.environ.get("LAFORGE_GOAP_CYCLE_VIE", "OBSERVE").strip().upper() == "APPLIQUE"
    traitees = 0
    for chemin in sorted(_fiche(te, "x").parent.glob("*.json")):
        fiche = _lire_fiche(chemin)
        if not fiche or fiche.get("close") or (not appliquer and fiche.get("observee")):
            continue
        reel = _Reel(te, fiche)
        tick({"id": fiche["id"], "agent": fiche.get("agent")}, reel, reel, appliquer=appliquer,
             capacite=te.LAFORGE_TASK_PARALLEL)
        if not appliquer:  # observe : une ligne par livraison, pas une par tour
            reel._noter(observee=True)
        traitees += 1
    return traitees
