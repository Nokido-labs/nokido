"""
tools/forge_goap_hub_bridge.py — GOAP planner wired to Nokido hub MCP API.
Gap#0 of the software-creator roadmap: Goal Oriented Action Planning -> hub tool calls.
"""

import io as _io
import os
import sys as _sys

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)
from nokido_agent.app.forge_hub_client import HubClient

import json as _json
import urllib.request as _urllib
from dataclasses import dataclass, field, replace as _dc_replace

# Chemin DERIVE du fichier (phase 0 renommage) : le test temporaire du GOAP vit dans
# tools/ du depot. Il part dans un payload destine a un shell externe, donc il ne peut
# pas etre derive sur place : il est interpole ici, une seule fois.
_GOAP_TEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tmp_goap_test.py").replace("\\", "/")

try:
    from tqdm import tqdm
except ImportError:
    tqdm = lambda x, **kw: x

HUB_URL = "http://127.0.0.1:8766/mcp"
# Jeton propre (FORGE_TOKEN_GOAP) ou a bail via forge_hub_client ; repli maitre dit, sans nom.
_HUB_CLIENT = HubClient(agent="GOAP")
LAFORGE_PYTHON = os.getenv("LAFORGE_PYTHON_BIN", "%USERPROFILE%/miniforge3/python.exe")


@dataclass
class Goal:
    name: str
    priority: int
    preconditions: dict[str, bool]
    effects: dict[str, bool]


@dataclass
class Action:
    name: str
    cost: int
    preconditions: dict[str, bool]
    effects: dict[str, bool]
    hub_tool: str
    hub_args: dict = field(default_factory=dict)
    # Sous-GOAP : si present, appliquer l'action = planifier RECURSIVEMENT ce sous-but
    # depuis l'etat courant (sous-plan inline AVANT l'action), garde de cycle + profondeur bornee.
    sous_but: "Goal | None" = None
    # 27/11 : capteur -> faits MESURES apres execution (REQUESTED n'est pas ACHIEVED) ; absent = UNKNOWN si delegation (`task`), recu du hub lu sinon.
    capteur: "object | None" = field(default=None, compare=False, repr=False)


# --- Planificateur symbolique solide (consigne goap_symbolique_solide, lot A) ---------
# Tri-etat : un fait vaut True, False ou UNKNOWN. Liste blanche : seule une valeur
# booleenne PROUVEE egale a l'attendu satisfait une precondition ou un but.
UNKNOWN = "UNKNOWN"
__FORGE_COLOR__ = "cognition/planification : planificateur GOAP A* a refus nommes, pont vers les outils du hub"  # organe declare le 2026-11-26 (lot A)

REFUS_INATTEIGNABLE = "INATTEIGNABLE"
REFUS_BORNE_ATTEINTE = "BORNE_ATTEINTE"
REFUS_DEJA_SATISFAIT = "DEJA_SATISFAIT"
REFUS_CYCLE_SOUS_BUT = "CYCLE_SOUS_BUT"
REFUS_PROFONDEUR_ATTEINTE = "PROFONDEUR_HIERARCHIQUE_ATTEINTE"
BORNE_EXPANSIONS = 5000  # borne nommee du nombre d'expansions A* par (sous-)planification
PROFONDEUR_HIERARCHIQUE_MAX = 3  # niveaux de sous-buts imbriques autorises


class PlanResult(list):
    """Plan = liste d'Action (compatible avec l'ancien `list[Action]`) + refus NOMME.

    `refus` vaut None si le plan atteint le but, sinon un code REFUS_* ; `details`
    porte la preuve (faits manquants, borne chiffree, sous-plans, sous-refus)."""

    def __init__(self, actions=(), *, refus: str | None = None, cout: int = 0,
                 details: dict | None = None):
        super().__init__(actions)
        self.refus = refus
        self.cout = cout
        self.details = details or {}

    @property
    def ok(self) -> bool:
        return self.refus is None

    def as_dict(self) -> dict:
        return {"plan": [a.name for a in self], "cout": self.cout,
                "refus": self.refus, **self.details}


def _fait_prouve(etat: dict, cle: str, attendu) -> bool:
    """Tri-etat, liste blanche : UNKNOWN/None/absent/non booleen ne satisfait JAMAIS."""
    val = etat.get(cle)
    return isinstance(attendu, bool) and isinstance(val, bool) and val == attendu


def _satisfait(etat: dict, faits: dict) -> bool:
    return all(_fait_prouve(etat, k, v) for k, v in faits.items())


def _cle_etat(etat: dict):
    return frozenset(etat.items())


def _faits_inatteignables(etat: dict, goal: "Goal", actions: list) -> tuple[list, list]:
    """Atteignabilite RELAXEE (sans suppression) : sur-approximation, donc un fait
    absent du point fixe est PROUVE inatteignable. Rend (manquants, jamais_produits)."""
    atteint = {(k, v) for k, v in etat.items() if isinstance(v, bool)}
    change = True
    while change:
        change = False
        for a in actions:
            if all(isinstance(v, bool) and (k, v) in atteint for k, v in a.preconditions.items()):
                for k, v in a.effects.items():
                    if isinstance(v, bool) and (k, v) not in atteint:
                        atteint.add((k, v))
                        change = True
    produits = {(k, v) for a in actions for k, v in a.effects.items() if isinstance(v, bool)}
    manquants = sorted(k for k, v in goal.effects.items()
                       if not isinstance(v, bool) or (k, v) not in atteint)
    jamais = sorted(k for k, v in goal.effects.items()
                    if not _fait_prouve(etat, k, v)
                    and (not isinstance(v, bool) or (k, v) not in produits))
    return manquants, jamais


def _log_action(action: "Action", result: dict) -> None:
    """Log SYSTÉMATIQUE de TOUTE action GOAP (existante ou nouvelle) via l'event-bus —
    la méthode établie (cf. ORACLE_INVOKED). Best-effort : ne lève jamais. Toute action
    qui passe par execute_plan est tracée → aucun ajout silencieux possible."""
    try:
        _sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
        from nokido_agent.app.forge_swarm_bus import publish

        publish(
            kind="GOAP_ACTION",
            data={
                "action": action.name,
                "hub_tool": action.hub_tool,
                "ok": bool(result.get("ok")),
                "err": (result.get("error") or "")[:160],
            },
            topic="goap",
        )
    except Exception as e:  # noqa: BLE001
        import logging as _lg

        _lg.getLogger(__name__).warning(
            "[goap] action NON publiee sur le bus (%s: %s) | consequence: cette "
            "decision du planificateur n'apparaitra dans aucune trace, et son absence "
            "se lira comme une absence de decision", type(e).__name__, str(e)[:90])


def _conf_journalisable(conf):
    """Rend la confiance sous une forme sérialisable SANS écraser le troisième état.

    `conf` vaut None quand la marge n'est pas mesurable. `float(None)` lèverait, et le
    `except` best-effort des journaux avalerait la trace — on perdrait justement la
    décision incertaine, celle qui méritait le plus d'être lue.
    """
    return None if conf is None else round(float(conf), 3)


def _log_intuition(goal, scored, conf, allowed) -> None:
    """Log de la décision d'intuition GOAP (event-bus = méthode établie). Best-effort."""
    try:
        _sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
        from nokido_agent.app.forge_swarm_bus import publish

        publish(
            kind="GOAP_INTUITION",
            data={
                "goal": getattr(goal, "name", "?"),
                "confidence": _conf_journalisable(conf),
                "top": [(a.name, round(float(s), 3)) for a, s, _ in scored[:5]],
                "pruned_to": sorted(allowed) if allowed else None,
            },
            topic="goap",
        )
    except Exception as e:  # noqa: BLE001
        import logging as _lg

        _lg.getLogger(__name__).warning(
            "[goap] intuition NON publiee (%s: %s) | consequence: le classement des "
            "actions candidates est perdu, et un elagage ne pourra pas etre relu",
            type(e).__name__, str(e)[:90])


def _log_doubt_reflex(goal, conf) -> None:
    """Log du réflexe doute→oracle déclenché (event-bus). Best-effort."""
    try:
        _sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
        from nokido_agent.app.forge_swarm_bus import publish

        publish(kind="GOAP_DOUBT_REFLEX",
                data={"goal": getattr(goal, "name", "?"), "confidence": _conf_journalisable(conf),
                      "action": "oracle inséré avant action risquée"},
                topic="goap")
    except Exception as e:  # noqa: BLE001
        import logging as _lg

        # Le reflexe de doute insere un oracle AVANT une action risquee. Sa trace
        # perdue, on ne saura pas que le systeme a hesite — ni pourquoi il a insere
        # une verification.
        _lg.getLogger(__name__).warning(
            "[goap] reflexe de DOUTE non publie (%s: %s) | consequence: l'hesitation "
            "avant une action risquee ne laissera aucune trace",
            type(e).__name__, str(e)[:90])


class GOAPPlanner:
    def __init__(self):
        self.goals: list[Goal] = []
        self.actions: list[Action] = []

    def add_goal(self, goal: Goal):
        self.goals.append(goal)

    def add_action(self, action: Action):
        self.actions.append(action)

    def plan(self, world_state: dict[str, bool], goal: Goal, *, intuition: bool = True,
             providers=None, top_k: int = 4, conf_threshold: float = 0.25,
             doubt_reflex: bool = True,
             risky_effects=frozenset({"file_written", "module_generated", "python_run"}),
             max_expansions: int = BORNE_EXPANSIONS) -> PlanResult:
        """A* OPTIMAL en cout (cf. `_astar`) ; l'INTUITION (Systeme 1) n'ordonne plus
        l'expansion (l'optimalite ne depend pas de l'ordre) mais peut ELAGUER : intuition
        NETTE (confidence>=seuil) -> top_k ; PLATE -> tout. Garde-fou correctness :
        si la voie etroite echoue, on RE-ELARGIT (Systeme 2). Rend un PlanResult (liste
        d'Action + `refus` nomme : INATTEIGNABLE, BORNE_ATTEINTE, DEJA_SATISFAIT)."""
        ordered = sorted(self.actions, key=lambda a: a.cost)  # fallback déterministe
        allowed = None
        # UNKNOWN par défaut, jamais 1.0 : tant que l'intuition n'a rien MESURÉ, la
        # confiance n'existe pas. Un défaut à 1.0 faisait élaguer dur et désarmait le
        # réflexe doute→oracle sur les chemins où l'intuition ne tourne pas ou lève.
        conf = None
        if intuition and self.actions:
            try:
                _sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
                from nokido_agent.app.forge_goap_intuition import intuition_rank, make_default_providers

                state_text = f"{goal.name} " + " ".join(goal.effects.keys())
                scored, conf = intuition_rank(
                    state_text, self.actions, providers=providers or make_default_providers()
                )
                ordered = [a for a, _, _ in scored]
                # conf is None = marge non mesurable : on n'élague PAS sur ce qu'on
                # n'a pas mesuré (liste blanche : n'élague que ce qui est PROUVÉ net).
                if conf is not None and conf >= conf_threshold:
                    allowed = {a.name for a in ordered[:top_k]}
                _log_intuition(goal, scored, conf, allowed)
            except Exception:  # noqa: BLE001 — l'intuition ne casse JAMAIS le planner
                ordered = sorted(self.actions, key=lambda a: a.cost)
                allowed = None
                conf = None  # l'intuition a ÉCHOUÉ : sa confiance est inconnue, pas maximale

        # RÉFLEXE doute→oracle : incertain (conf < seuil = signal PLAT/rumination) → toute action
        # à effet RISQUÉ exige d'abord hypothesis_tested (le planner insère l'oracle AVANT).
        # "Dans le doute, teste avant d'agir." conf basse ⇒ allowed=None ⇒ oracle non élagué.
        if doubt_reflex and (conf is None or conf < conf_threshold) and any(
            a.hub_tool == "oracle_python_repl" for a in self.actions
        ):
            guarded, triggered = [], False
            for a in ordered:
                if any(e in risky_effects for e in a.effects):
                    guarded.append(_dc_replace(
                        a, preconditions={**a.preconditions, "hypothesis_tested": True}))
                    triggered = True
                else:
                    guarded.append(a)
            if triggered:
                ordered = guarded
                _log_doubt_reflex(goal, conf)

        result = self._astar(world_state, goal, ordered, allowed,
                             max_expansions=max_expansions)  # Systeme 1 (elague)
        if result.refus not in (None, REFUS_DEJA_SATISFAIT) and allowed is not None:
            # l'intuition etroite a echoue -> Systeme 2 (toutes les actions)
            result = self._astar(world_state, goal, ordered, None, max_expansions=max_expansions)
        return result

    def _bfs(self, world_state: dict, goal: Goal, ordered: list[Action],
             allowed: set | None) -> PlanResult:
        """Compatibilite : l'ancien BFS (cout ignore, profondeur 6, `[]` muet) est
        remplace par l'A* optimal ; le nom reste pour les appelants existants."""
        return self._astar(world_state, goal, ordered, allowed)

    def _astar(self, world_state: dict, goal: Goal, ordered: list[Action],
               allowed: set | None, *, pile: tuple | None = None, profondeur: int = 0,
               max_expansions: int = BORNE_EXPANSIONS, _memo: dict | None = None) -> PlanResult:
        """A* (heapq) OPTIMAL en cout. Heuristique admissible ET consistante :
        cout_min x ceil(faits_du_but_non_prouves / max_effets_par_action) (une action
        peut produire plusieurs faits du but : diviser par ce maximum garde h <= h*).
        Egalites departagees par la suite des NOMS d'actions : meme entree = meme plan.
        Refus nommes : DEJA_SATISFAIT, INATTEIGNABLE (faits manquants prouves par
        atteignabilite relaxee, ou espace epuise), BORNE_ATTEINTE (borne chiffree)."""
        import heapq

        pile = (goal.name,) if pile is None else pile
        memo = {} if _memo is None else _memo
        actions = sorted((a for a in ordered if allowed is None or a.name in allowed),
                         key=lambda a: a.name)
        start = dict(world_state)
        base = {"but": goal.name}
        if _satisfait(start, goal.effects):
            return PlanResult([], refus=REFUS_DEJA_SATISFAIT, details=base)
        manquants, jamais = _faits_inatteignables(start, goal, actions)
        if manquants:
            return PlanResult([], refus=REFUS_INATTEIGNABLE, details={
                **base, "faits_manquants": manquants, "jamais_produits": jamais,
                "motif": "aucune sequence d'actions ne produit ces faits"})

        cout_min = min((max(0, a.cost) for a in actions), default=0)
        effets_max = max((len(a.effects) for a in actions), default=1) or 1

        def h(etat: dict) -> int:
            reste = sum(1 for k, v in goal.effects.items() if not _fait_prouve(etat, k, v))
            return cout_min * (-(-reste // effets_max))

        sous_refus: dict = {}
        compteur = 0
        tas = [(h(start), 0, (), compteur, start, (), ())]
        meilleur_g = {_cle_etat(start): 0}
        fermes: set = set()
        expansions = 0
        while tas:
            _f, g, noms, _c, etat, chemin, sous = heapq.heappop(tas)
            cle = _cle_etat(etat)
            if cle in fermes:
                continue
            if _satisfait(etat, goal.effects):
                return PlanResult(list(chemin), cout=g, details={
                    **base, "expansions": expansions,
                    "sous_plans": [{"action": n, "sous_but": sb, "plan": list(p)}
                                   for n, sb, p in sous],
                    "sous_refus": list(sous_refus.values())})
            fermes.add(cle)
            if expansions >= max_expansions:
                return PlanResult([], refus=REFUS_BORNE_ATTEINTE, details={
                    **base, "borne": "BORNE_EXPANSIONS", "borne_expansions": max_expansions,
                    "expansions": expansions})
            expansions += 1
            for a in actions:
                if not _satisfait(etat, a.preconditions):
                    continue
                etapes, cout_a, ajout = (a,), max(0, a.cost), ()
                nouveau = dict(etat)
                if a.sous_but is not None:
                    sr = self._resoudre_sous_but(etat, a, ordered, pile, profondeur,
                                                 max_expansions, memo)
                    if sr.refus not in (None, REFUS_DEJA_SATISFAIT):
                        sous_refus.setdefault((a.name, sr.refus), {
                            "action": a.name, "sous_but": a.sous_but.name,
                            "refus": sr.refus, "details": sr.details})
                        continue
                    for b in sr:
                        nouveau.update(b.effects)
                    etapes = tuple(sr) + (a,)
                    cout_a += sr.cout
                    ajout = tuple((d["action"], d["sous_but"], tuple(d["plan"]))
                                  for d in sr.details.get("sous_plans", []))
                    ajout += ((a.name, a.sous_but.name, tuple(b.name for b in sr)),)
                nouveau.update(a.effects)
                nc = _cle_etat(nouveau)
                if nc in fermes:
                    continue
                ng = g + cout_a
                if nc in meilleur_g and ng > meilleur_g[nc]:
                    continue
                meilleur_g[nc] = min(ng, meilleur_g.get(nc, ng))
                compteur += 1
                heapq.heappush(tas, (ng + h(nouveau), ng, noms + tuple(b.name for b in etapes),
                                     compteur, nouveau, chemin + etapes, sous + ajout))

        return PlanResult([], refus=REFUS_INATTEIGNABLE, details={
            **base, "faits_manquants": sorted(k for k, v in goal.effects.items()
                                              if not _fait_prouve(start, k, v)),
            "jamais_produits": [], "motif": "espace d'etats epuise",
            "expansions": expansions, "sous_refus": list(sous_refus.values())})

    def _resoudre_sous_but(self, etat: dict, action: Action, ordered: list[Action],
                           pile: tuple, profondeur: int, max_expansions: int,
                           memo: dict) -> PlanResult:
        """Sous-GOAP : planifie RECURSIVEMENT `action.sous_but` depuis `etat`.
        Garde de cycle (un sous-but deja sur la pile ne se reinvoque pas) et
        profondeur hierarchique bornee nommee (PROFONDEUR_HIERARCHIQUE_MAX)."""
        sb = action.sous_but
        if sb.name in pile:
            return PlanResult([], refus=REFUS_CYCLE_SOUS_BUT,
                              details={"sous_but": sb.name, "pile": list(pile)})
        if profondeur + 1 > PROFONDEUR_HIERARCHIQUE_MAX:
            return PlanResult([], refus=REFUS_PROFONDEUR_ATTEINTE, details={
                "sous_but": sb.name, "borne": "PROFONDEUR_HIERARCHIQUE_MAX",
                "profondeur_max": PROFONDEUR_HIERARCHIQUE_MAX})
        cle = (sb.name, pile, _cle_etat(etat))
        if cle not in memo:
            memo[cle] = self._astar(etat, sb, ordered, None, pile=pile + (sb.name,),
                                    profondeur=profondeur + 1,
                                    max_expansions=max_expansions, _memo=memo)
        return memo[cle]

    def _hub_call(self, action: Action) -> dict:
        payload = _json.dumps(
            {
                "method": "tools/call",
                "params": {
                    "name": action.hub_tool,
                    "arguments": action.hub_args,
                },
            }
        ).encode()
        req = _urllib.Request(
            HUB_URL,
            data=payload,
            headers=_HUB_CLIENT.entetes_repli_env(),
        )
        try:
            with _urllib.urlopen(req, timeout=60) as resp:
                data = _json.loads(resp.read())
            content = data.get("result", {}).get("content", [])
            text = content[0].get("text", "") if content else ""
            return {"ok": True, "text": text, "raw": data}
        except Exception as e:
            return {"ok": False, "error": str(e), "action": action.name}

    def execute_plan(self, plan: list[Action]) -> list[dict]:
        results = []
        # KEYSTONE self-play : embedder résolu 1× (online aligné si LAFORGE_GOAP_VALUE_NET=online)
        try:
            _sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
            from nokido_agent.app.forge_goap_intuition import record_trajectory_step, resolve_embed_fn

            _ef = resolve_embed_fn()
        except Exception:  # noqa: BLE001
            record_trajectory_step, _ef = None, None
        done: list[str] = []
        for action in tqdm(plan, desc="executing plan", unit="action"):
            print(f"  -> {action.name} ({action.hub_tool})")
            if action.sous_but is not None and not action.hub_tool:
                # action composite pure : son sous-plan est deja inline avant elle
                result = {"ok": True, "text": f"sous_but {action.sous_but.name} atteint"}
            else:
                result = self._hub_call(action)
            _log_action(action, result)  # LOG systématique (event-bus) — couvre tout nouvel ajout
            if record_trajectory_step is not None:  # PERSISTE la transition → execution_traces.db
                st = " -> ".join(done) or "start"
                act = {"name": action.name, "hub_tool": action.hub_tool,
                       "args": str(action.hub_args)[:200], "cost": action.cost}
                try:
                    record_trajectory_step(f"goap: {st}", act, f"goap: {st} -> {action.name}",
                                           bool(result.get("ok")), embed_fn=_ef)
                except Exception:  # noqa: BLE001
                    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_goap_hub_bridge.py', 291, exc_info=True)
            done.append(action.name)
            results.append({"action": action.name, "result": result})
        return results

    # ---- 27/11 couplage conseiller + delegation, owner « Trois points » (NR test_goap_conseiller_trois_points_nr) ----
    # Le conseiller CONSEILLE, A* DECIDE : aucun texte de LLM ne devient action ni fait hors du catalogue.
    conseiller_fn = None  # callable(phase, capsule) -> str ; None = conseiller de Nokido (_appeler_conseiller)
    conseil_max = 3       # plafond d'avis par planificateur (rationner les surfaces fortes)
    PENALITE_ECHEC = 10   # cout ajoute a une action par echec mesure (le plan suivant l'evite s'il peut)

    def _conseil(self, phase: str, capsule: str) -> tuple[str, str]:
        """(avis, etat) ; etat DESACTIVE | PLAFOND | SANS_AVIS | AVIS. Ne leve jamais."""
        if os.environ.get("LAFORGE_CONSEILLER", "1").strip() == "0":
            return "", "DESACTIVE"
        n = getattr(self, "_n_conseils", 0)
        if n >= self.conseil_max:
            return "", "PLAFOND"
        self._n_conseils = n + 1
        try:
            avis = str((self.conseiller_fn or _conseiller_nokido)(phase, capsule) or "").strip()
        except Exception:  # noqa: BLE001 - le conseil n'est jamais bloquant
            avis = ""
        return avis, ("AVIS" if avis else "SANS_AVIS")

    def _capsule(self, etat: dict, goal: Goal, plan=None, details=None) -> str:
        cat = "; ".join("%s(cout %d, pre %s, eff %s)" % (a.name, a.cost, a.preconditions, a.effects)
                        for a in self.actions)
        parts = ["But %s : %s" % (goal.name, goal.effects), "Etat : %s" % dict(etat), "Catalogue : " + cat]
        if plan is not None:
            parts.append("Plan A* : %s" % [a.name for a in plan])
        if details:
            parts.append("Refus : %s" % str(details)[:800])
        return "\n".join(parts)[:6000]

    def _plan_avec(self, actions: list, world_state: dict, goal: Goal, **kw) -> PlanResult:
        garde = self.actions
        self.actions = list(actions)
        try:
            return self.plan(world_state, goal, **kw)
        finally:
            self.actions = garde

    def plan_relu(self, world_state: dict, goal: Goal, **kw) -> PlanResult:
        """A* puis conseiller : (a) relecture d'un plan, une OBJECTION sur une action du plan fait replanifier sans
        elle ; (b) sur refus, un SOUS-BUT de faits connus donne un plan PARTIEL_CONSEIL."""
        r = self.plan(world_state, goal, **kw)
        if r.ok:
            avis, et = self._conseil("plan", "Relis ce plan GOAP. Reponds en JSON {\"verdict\": \"OK\" ou "
                                     "\"OBJECTION\", \"action\": <nom d'une action du plan>, \"motif\": ...}.\n"
                                     + self._capsule(world_state, goal, plan=r))
            d = _json_avis(avis)
            verdict = str(d.get("verdict", "")).upper()
            info = {"verdict": "OK" if verdict == "OK" else et}
            cible = d.get("action")
            if verdict == "OBJECTION" and cible in {a.name for a in r}:
                info.update(verdict="OBJECTION", objection=cible, motif=str(d.get("motif", ""))[:300], remplace=False)
                r2 = self._plan_avec([a for a in self.actions if a.name != cible], world_state, goal, **kw)
                if r2.ok:
                    r2.details["conseil_plan"] = {**info, "remplace": True}
                    return r2
            r.details["conseil_plan"] = info
            return r
        if r.refus == REFUS_DEJA_SATISFAIT:
            return r
        avis, et = self._conseil("refus", "A* refuse ce but. Propose un SOUS-BUT intermediaire fait UNIQUEMENT de "
                                 "faits produits par le catalogue, en JSON {\"sous_but\": {\"fait\": true}}.\n"
                                 + self._capsule(world_state, goal, details=r.as_dict()))
        sb = _json_avis(avis).get("sous_but")
        sb = sb if isinstance(sb, dict) else {}
        connus = {k for a in self.actions for k in a.effects}
        retenus = {k: bool(v) for k, v in sb.items() if k in connus}
        info = {"verdict": et, "ecartes": sorted(k for k in sb if k not in connus), "avis": avis[:300]}
        if retenus:
            r2 = self.plan(world_state, Goal(goal.name + ":conseil", goal.priority, {}, retenus), **kw)
            if r2.ok:
                return PlanResult(list(r2), refus=REFUS_PARTIEL_CONSEIL, cout=r2.cout,
                                  details={**r.details, "refus_initial": r.refus, "sous_but": retenus,
                                           "conseil_refus": info})
        r.details["conseil_refus"] = info
        return r

    def _mesurer(self, a: Action, res: dict | None = None) -> dict:
        """Faits MESURES par le capteur ; cles reservees : __en_cours__ (demande, pas encore atteint), __echec__
        (action non aboutie), __illisible__ (rien de lisible : effet non prouve, journalise). Sans capteur propre,
        une action synchrone est mesuree sur le recu du hub `res` ; une delegation (`task`) ne l'est pas."""
        if a.capteur is None:
            if a.hub_tool == "task":
                return {"__illisible__": None}  # le recu d'un `task assign` dit demande, jamais fait
            return _lire_recu(a, res)
        try:
            return dict(a.capteur() or {})
        except Exception as e:  # noqa: BLE001 - capteur illisible : effet NON prouve
            __import__("logging").getLogger(__name__).warning(
                "capteur de %s illisible : effet non prouve", a.name, exc_info=True)
            return {"__illisible__": "capteur illisible: %s" % type(e).__name__}

    def poursuivre(self, world_state: dict, goal: Goal, *, max_replans: int = 3, en_attente: dict | None = None,
                   **kw) -> dict:
        """(c) Boucle GOAP : planifier (plan_relu), executer pas a pas, MESURER (capteur), et replanifier depuis l'etat
        courant quand une action echoue ou que son effet n'est pas atteint. Un echec penalise l'action. Borne dite."""
        etat, journal, replans, echecs = dict(world_state), [], 0, {}
        base = list(self.actions)

        def bilan(atteint, motif, attente=None):
            return {"atteint": atteint, "motif": motif, "etat": etat, "journal": journal, "replans": replans,
                    "en_attente": attente}
        if en_attente:  # REPRISE : mesurer l'action en attente AVANT tout plan, jamais la redeleguer
            a = next((x for x in base if x.name == en_attente.get("action")), None)
            if a is not None and a.capteur is not None:
                mes = self._mesurer(a)
                if mes.get("__en_cours__"):
                    return bilan(False, "EN_ATTENTE", en_attente)
                etat.update({k: v for k, v in mes.items() if not str(k).startswith("__")})
                ok = not mes.get("__echec__") and _satisfait(etat, a.effects)
                journal.append({"action": a.name, "ok": ok, "atteint": ok, "reprise": True,
                                "erreur": None if ok else (mes.get("__illisible__") or "delegation non aboutie")})
                if not ok:
                    echecs[a.name] = echecs.get(a.name, 0) + 1
        while True:
            if _satisfait(etat, goal.effects):
                return bilan(True, None)
            actions = [_dc_replace(a, cost=a.cost + self.PENALITE_ECHEC * echecs[a.name]) if a.name in echecs else a
                       for a in base]
            garde = self.actions
            self.actions = actions
            try:
                r = self.plan_relu(etat, goal, **kw)
            finally:
                self.actions = garde
            if r.refus == REFUS_DEJA_SATISFAIT:
                return bilan(True, None)
            if not r.ok and r.refus != REFUS_PARTIEL_CONSEIL:
                return bilan(False, r.refus)
            for a in r:
                res = ({"ok": True} if a.sous_but is not None and not a.hub_tool else self._hub_call(a)) or {}
                _log_action(a, res)
                ok = bool(res.get("ok"))
                atteint, mes = False, {}
                if ok and a.capteur is None and a.sous_but is not None and not a.hub_tool:
                    atteint = _satisfait(etat, a.effects)  # composite pure : seuls ses pas mesures comptent
                elif ok:
                    mes = self._mesurer(a, res)
                    if mes.get("__en_cours__"):  # REQUESTED, pas ACHIEVED : on rend la main, sans penalite
                        journal.append({"action": a.name, "ok": ok, "atteint": False, "en_cours": True, "erreur": None})
                        return bilan(False, "EN_ATTENTE", {"action": a.name, "task_id": _task_id(res)})
                    if mes.get("__illisible__"):
                        res = {**res, "error": mes["__illisible__"]}
                    etat.update({k: v for k, v in mes.items() if not str(k).startswith("__")})
                    atteint = not mes.get("__echec__") and _satisfait(etat, a.effects)
                journal.append({"action": a.name, "ok": ok, "atteint": atteint, "erreur": res.get("error")})
                if "__illisible__" in mes:
                    journal[-1]["mesure"] = UNKNOWN  # non mesure : effet jamais suppose
                if not atteint:
                    echecs[a.name] = echecs.get(a.name, 0) + 1
                    break
            if _satisfait(etat, goal.effects):
                return bilan(True, None)
            replans += 1
            if replans > max_replans:
                return bilan(False, "BORNE_REPLANS")


# ─── Scorecard routing ────────────────────────────────────────────────────────
# Pont entre forge_mcp_registry.handle_task_result (qui ecrit
# tasks.scorecard_json via forge_scorecard.store_for_task) et le planner GOAP
# qui doit decider la suite : close / refine / ban_and_retry / judge.

# Chemin DERIVE du fichier (phase 0 du renommage vers Nokido) : le dossier du
# depot doit pouvoir etre renomme sans casser ce pont. tools/ -> parent.parent.
_TASKS_DB = str(__import__("pathlib").Path(__file__).resolve().parent.parent / "sandbox" / "tasks.db")


REFUS_PARTIEL_CONSEIL = "PARTIEL_CONSEIL"


def _task_id(res: dict) -> str:
    """task_id d'une reponse `task assign` du hub (texte JSON) ; illisible = '' (dit par l'appelant)."""
    d = _json_avis(str((res or {}).get("text") or ""))
    return str(d.get("task_id") or "")


def _lire_recu(a: Action, res: dict | None) -> dict:
    """Capteur d'une action SYNCHRONE : lit le recu de `_hub_call`, dont `ok` dit seulement « reponse HTTP lue ».
    Erreur portee par le recu = __echec__ ; recu muet = __illisible__ ; sinon les effets sont tenus pour mesures."""
    res = res or {}
    if res.get("ok") is not True:
        return {"__illisible__": "recu sans ok booleen"}
    if res.get("error"):
        return {"__echec__": True}
    if "raw" in res:
        raw = res["raw"] if isinstance(res["raw"], dict) else {}
        if raw.get("error"):
            return {"__echec__": True}
        if not isinstance(raw.get("result"), dict):
            return {"__illisible__": "recu sans resultat"}
        if raw["result"].get("isError"):
            return {"__echec__": True}
    if _json_avis(res.get("text") or "").get("ok") is False:
        return {"__echec__": True}
    return dict(a.effects)


def _json_avis(avis: str) -> dict:
    """Premier objet JSON d'un avis ; illisible = {} (jamais une exception)."""
    s = str(avis or "")
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        return {}
    try:
        d = _json.loads(s[i:j + 1])
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def _conseiller_nokido(phase: str, capsule: str) -> str:
    """Point d'appel unique du conseiller de Nokido (borne en duree, chaine `conseil` du routeur)."""
    try:
        from nokido_agent.tools import forge_task_executor as _fte
    except ImportError:
        from tools import forge_task_executor as _fte
    r = _fte._appeler_conseiller(capsule.split("\n", 1)[0][:500], "goap_" + phase, capsule) or {}
    return str(r.get("avis") or "")


def action_deleguee(name: str, cost: int, preconditions: dict, effects: dict, *, agent: str, consigne: str,
                    contrat: dict | None = None, capteur=None, priority: int | None = None) -> Action:
    """Action GOAP executee par DELEGATION (`task assign`) ; ses effets ne valent que mesures par `capteur`."""
    args = {"action": "assign", "agent": agent, "description": consigne}
    if contrat:
        args["contrat"] = contrat
    if priority is not None:
        args["priority"] = priority
    return Action(name, cost, preconditions, effects, "task", args, capteur=capteur)


def read_task_scorecard(task_id: str, db_path: str | None = None):
    """Charge la Scorecard d'une tache. Retourne None si absente ou DB KO.
    db_path=None -> resolu a runtime depuis _TASKS_DB (monkey-patchable)."""
    import sqlite3

    if db_path is None:
        db_path = _TASKS_DB
    conn = None
    row = None
    try:
        conn = sqlite3.connect(db_path, timeout=5)
        row = conn.execute("SELECT scorecard_json FROM tasks WHERE id=?", (task_id,)).fetchone()
    except sqlite3.OperationalError:
        return None  # DB inexistante ou colonne scorecard_json absente
    finally:
        if conn is not None:
            conn.close()
    if not row or not row[0]:
        return None
    try:
        raw = _json.loads(row[0])
        import os as _o
        import sys as _s

        _s.path.insert(0, _o.path.join(_o.path.dirname(__file__), "..", "app"))
        from nokido_agent.app.forge_scorecard import ExecutionState, QualityGrade, Scorecard, ScoreMetrics

        return Scorecard(
            state=ExecutionState(raw.get("state", "COMPLETED")),
            grade=QualityGrade(raw.get("grade", "UNRATED")),
            confidence_score=float(raw.get("confidence_score", 0.0)),
            metrics=ScoreMetrics(**(raw.get("metrics") or {})),
            payload=raw.get("payload"),
            critique=str(raw.get("critique", "")),
        )
    except Exception:
        return None


def route_next_action(task_id: str, db_path: str | None = None) -> str:
    """Retourne l'action GOAP suivante d'apres la Scorecard.
    close | refine | ban_and_retry | judge (UNRATED -> trigger juge LLM)."""
    sc = read_task_scorecard(task_id, db_path=db_path)
    if sc is None:
        return "judge"
    import os as _o
    import sys as _s

    _s.path.insert(0, _o.path.join(_o.path.dirname(__file__), "..", "app"))
    from nokido_agent.app.forge_scorecard import next_action_for

    return next_action_for(sc)


def _default_actions() -> list[Action]:
    return [
        Action(
            "run_shell",
            cost=1,
            preconditions={"hub_up": True},
            effects={"shell_run": True},
            hub_tool="run",
            hub_args={"action": "shell", "code": "echo ok"},
        ),
        Action(
            "run_python",
            cost=1,
            preconditions={"hub_up": True},
            effects={"python_run": True},
            hub_tool="run",
            hub_args={"action": "python", "code": "print('ok')"},
        ),
        Action(
            # Oracle d'exécution déterministe : tester une hypothèse (lib/regex/format)
            # AU LIEU d'halluciner. Effet 'hypothesis_tested' = gate avant génération risquée.
            "oracle",
            cost=1,
            preconditions={"hub_up": True},
            effects={"hypothesis_tested": True},
            hub_tool="oracle_python_repl",
            hub_args={"code": "print('oracle ready')"},
        ),
        Action(
            "ask_llm",
            cost=2,
            preconditions={"hub_up": True},
            effects={"llm_response": True, "module_generated": True},
            hub_tool="ask",
            hub_args={"provider": "groq", "message": "Generate a Python module stub"},
        ),
        Action(
            "ingest_url",
            cost=2,
            preconditions={"hub_up": True},
            effects={"documentation_ingested": True},
            hub_tool="crawl",
            hub_args={"url": "https://docs.python.org/3/"},
        ),
        Action(
            "search_rag",
            cost=1,
            preconditions={"hub_up": True},
            effects={"search_results": True},
            hub_tool="rag",
            hub_args={"query": "module generation"},
        ),
        Action(
            "write_file",
            cost=1,
            preconditions={"hub_up": True},
            effects={"file_written": True},
            hub_tool="write",
            hub_args={"path": "tools/tmp_goap_out.py", "content": "# placeholder"},
        ),
        Action(
            "run_tests",
            cost=2,
            preconditions={"hub_up": True, "file_written": True},
            effects={"tests_pass": True},
            hub_tool="run",
            hub_args={
                "action": "python",
                "code": f"import subprocess,sys\nr=subprocess.run([sys.executable,'-m','pytest',r'{_GOAP_TEST}','-x','-q','-p','no:cacheprovider'],capture_output=True,text=True,timeout=30)\nprint(r.stdout)\nif r.returncode: print('STDERR:',r.stderr[-200:])",
            },
        ),
    ]


def _default_goals() -> list[Goal]:
    return [
        Goal(
            "generate_module",
            priority=1,
            preconditions={"hub_up": True},
            effects={"module_generated": True},
        ),
        Goal(
            "fix_failing_test",
            priority=2,
            preconditions={"hub_up": True},
            effects={"tests_pass": True},
        ),
        Goal(
            "ingest_documentation",
            priority=3,
            preconditions={"hub_up": True},
            effects={"documentation_ingested": True},
        ),
        Goal(
            "generate_and_test",
            priority=1,
            preconditions={"hub_up": True},
            effects={"file_written": True, "tests_pass": True},
        ),
    ]


def run_e2e_test() -> bool:
    """E2E: GOAP plans write_file + run_tests, verifies pytest passes."""

    # 1. Generate the test file content via hub write
    module_code = (
        "def add(a, b):\n"
        "    return a + b\n\n"
        "def test_add():\n"
        "    assert add(1, 2) == 3\n"
        "    assert add(-1, 1) == 0\n"
        "    assert add(0, 0) == 0\n"
    )

    planner = GOAPPlanner()
    # Override write_file and run_tests with E2E-specific args
    for a in _default_actions():
        if a.name == "write_file":
            a.hub_args = {"path": "tools/tmp_goap_test.py", "content": module_code}
        if a.name == "run_tests":
            a.hub_args = {
                "action": "python",
                "code": (
                    "import subprocess,sys\n"
                    "r=subprocess.run([r'%USERPROFILE%/miniforge3/python.exe','-m','pytest',"
                    f"r'{_GOAP_TEST}',"
                    "'-x','-q','-p','no:cacheprovider'],capture_output=True,text=True,timeout=30)\n"
                    "print(r.stdout)\n"
                    "if r.returncode: print('STDERR:',r.stderr[-200:])"
                ),
            }
        planner.add_action(a)

    goal = next(g for g in _default_goals() if g.name == "generate_and_test")
    world = {"hub_up": True}

    print("=== GOAP E2E: generate_and_test ===")
    plan = planner.plan(world, goal)
    if not plan:
        print("FAIL: no plan found")
        return False

    print(f"Plan ({len(plan)} actions): {' -> '.join(a.name for a in plan)}")
    results = planner.execute_plan(plan)

    ok = True
    for r in results:
        status = "✓" if r["result"].get("ok") else "✗"
        text = r["result"].get("text", r["result"].get("error", ""))[:120]
        print(f"  {status} [{r['action']}] {text}")
        if not r["result"].get("ok"):
            ok = False

    # Check pytest output in run_tests result
    for r in results:
        if r["action"] == "run_tests":
            txt = r["result"].get("text", "")
            if "passed" in txt and "error" not in txt.lower():
                print("  -> pytest PASSED")
            elif "failed" in txt or "error" in txt.lower():
                print(f"  -> pytest FAILED: {txt[:200]}")
                ok = False
            break

    print(f"\nE2E result: {'PASS' if ok else 'FAIL'}")
    return ok


if __name__ == "__main__":
    import sys as _sys

    if hasattr(_sys.stdout, "buffer"):
        _sys.stdout = _io.TextIOWrapper(_sys.stdout.buffer, encoding="utf-8", errors="replace")

    if "--e2e" in _sys.argv:
        success = run_e2e_test()
        _sys.exit(0 if success else 1)

    planner = GOAPPlanner()
    for a in _default_actions():
        planner.add_action(a)
    for g in _default_goals():
        planner.add_goal(g)

    world = {"hub_up": True}
    target = next(g for g in planner.goals if g.name == "generate_module")

    print(f"Planning for goal: {target.name}")
    plan = planner.plan(world, target)

    if not plan:
        print("No plan found for current world state.")
    else:
        print(f"Plan ({len(plan)} actions, cost={sum(a.cost for a in plan)}):")
        for i, a in enumerate(plan, 1):
            print(f"  {i}. {a.name} -> {a.hub_tool}")
        results = planner.execute_plan(plan)
        for r in results:
            txt = r["result"].get("text", r["result"].get("error", ""))[:80]
            print(f"  [{r['action']}] {txt}")
