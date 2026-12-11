"""app/forge_graph_ppr.py — Personalized PageRank sur graphe de code."""

from __future__ import annotations


def ppr(
    graph: dict[str, list[str]],
    seed: str,
    alpha: float = 0.85,
    max_iter: int = 50,
) -> dict[str, float]:
    """Power-iteration PPR. Téléportation vers seed uniquement (pas uniforme).

    graph: {node: [out_neighbors]}
    seed:  noeud de départ (reçoit toute la masse de téléportation)
    """
    # 19/11 : l'ancien corps perdait la masse envoyee vers un voisin absent des cles (`if nb in new_scores`) puis
    # renormalisait. Il delegue au moteur a contrat ; `alpha` garde son sens historique = PROPAGATION, et une graine
    # absente rend toujours `{}` pour les consommateurs existants (le contrat, lui, dit UNKNOWN).
    if seed not in graph:
        return {}
    return ppr_multi(graph, seed, propagation_probability=alpha, max_iter=max_iter, tol=1e-6)["scores"]


def ppr_multi(
    graph: dict,
    graines,
    *,
    propagation_probability: float | None = None,
    restart_probability: float | None = None,
    max_iter: int = 100,
    tol: float = 1e-9,
) -> dict:
    """PPR canonique : multi-graines, aretes ponderees, masse conservee a chaque iteration.

    graph   : {noeud: [voisins]} ou {noeud: {voisin: poids >= 0}} ; ORIENTE (la masse suit le sens des aretes).
    graines : nom, liste de noms (poids egaux) ou {nom: poids >= 0} ; normalisees en distribution de depart.
    UN SEUL des deux parametres, dans ]0, 1[ : `propagation_probability` (part qui SUIT les aretes ; defaut 0,85) ou
    `restart_probability` (part qui REVIENT aux graines) = 1 - propagation. Les deux a la fois : ValueError.

    Invariants (tests/nr/test_graph_ppr_invariants_nr.py) : somme des scores = 1 a chaque iteration ; un noeud pendant
    rend sa masse aux graines ; un voisin absent des cles est un noeud a part entiere (pendant), compte dans
    `noeuds_implicites` ; iteration en ordre TRIE, donc resultat independant de l'ordre d'insertion.
    Rend {etat: OK | PARTIAL | UNKNOWN, motif, scores, iterations, converge, delta, masse, noeuds_implicites}.
    UNKNOWN = aucune graine dans le graphe : `scores` vide n'y veut PAS dire « aucun voisin ».
    Un score mesure une proximite dans CE graphe ; il ne prouve ni causalite ni validite.
    """
    if propagation_probability is not None and restart_probability is not None:
        raise ValueError("donner propagation_probability OU restart_probability, pas les deux")
    if restart_probability is not None:
        if not 0.0 < float(restart_probability) < 1.0:
            raise ValueError("restart_probability hors de ]0, 1[ : %r" % (restart_probability,))
        prop = 1.0 - float(restart_probability)
    else:
        prop = 0.85 if propagation_probability is None else float(propagation_probability)
        if not 0.0 < prop < 1.0:
            raise ValueError("propagation_probability hors de ]0, 1[ : %r" % (propagation_probability,))

    if isinstance(graines, str):
        demande = {graines: 1.0}
    elif isinstance(graines, dict):
        demande = {str(k): float(v) for k, v in graines.items()}
    else:
        demande = {str(g): 1.0 for g in graines}
    if any(v < 0.0 for v in demande.values()):
        raise ValueError("poids de graine negatif")

    # Aretes normalisees par source ; tout voisin cite devient un noeud (pendant s'il n'a pas de cle).
    sortants: dict = {}
    noeuds = set(graph)
    for n in graph:
        vs = graph[n]
        paires = list(vs.items()) if isinstance(vs, dict) else [(v, 1.0) for v in vs]
        cumul: dict = {}
        for v, w in paires:
            w = float(w)
            if w < 0.0:
                raise ValueError("poids d'arete negatif : %r -> %r" % (n, v))
            if w > 0.0:
                cumul[v] = cumul.get(v, 0.0) + w
        total = sum(cumul.values())
        sortants[n] = sorted((v, w / total) for v, w in cumul.items()) if total > 0.0 else []
        noeuds.update(cumul)
    implicites = len(noeuds) - len(set(graph))
    ordre = sorted(noeuds, key=str)

    presentes = {g: w for g, w in demande.items() if g in noeuds and w > 0.0}
    absentes = sorted(g for g in demande if g not in noeuds)
    vide = {"scores": {}, "iterations": 0, "converge": False, "delta": None, "masse": 0.0,
            "noeuds_implicites": implicites}
    if not presentes:
        return dict(vide, etat="UNKNOWN",
                    motif="aucune graine dans le graphe : %s" % (", ".join(absentes) or "aucune graine de poids > 0"))
    somme = sum(presentes.values())
    perso = {g: w / somme for g, w in sorted(presentes.items())}

    scores = {n: perso.get(n, 0.0) for n in ordre}
    iterations, delta = 0, float("inf")
    for _ in range(max(1, int(max_iter))):
        iterations += 1
        neufs = dict.fromkeys(ordre, 0.0)
        pendante = 0.0
        for n in ordre:
            s = scores[n]
            if s == 0.0:
                continue
            aretes = sortants.get(n)
            if not aretes:
                pendante += s
                continue
            for v, w in aretes:
                neufs[v] += prop * s * w
        retour = (1.0 - prop) + prop * pendante   # retour aux graines + masse des noeuds pendants
        for g, w in perso.items():
            neufs[g] += retour * w
        delta = sum(abs(neufs[n] - scores[n]) for n in ordre)
        scores = neufs
        if delta < tol:
            break
    etat = "PARTIAL" if absentes else "OK"
    motif = ("graines absentes du graphe, ignorees : %s" % ", ".join(absentes)) if absentes else ""
    return {"etat": etat, "motif": motif, "scores": scores, "iterations": iterations, "converge": delta < tol,
            "delta": delta, "masse": sum(scores.values()), "noeuds_implicites": implicites}


def classer(scores: dict, k: int, sauf=()) -> list:
    """Les `k` meilleurs noms, score decroissant ; a egalite le NOM depart, jamais l'ordre du dictionnaire."""
    exclus = set(sauf)
    return [n for n, _s in sorted(((n, s) for n, s in scores.items() if n not in exclus and s > 0.0),
                                  key=lambda kv: (-kv[1], str(kv[0])))[: max(0, int(k))]]


def top_k(scores: dict[str, float], k: int = 10) -> list[tuple[str, float]]:
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)[:k]


def voisinage_module(seed: str, k: int = 20) -> dict:
    """Les modules lies a `seed` dans le graphe d'IMPORTS (amont + aval), ou le MOTIF de leur absence.

    19/11 : l'outil MCP `graph_ppr` promettait « Module de depart » et ne rendait que le germe (0 voisin sur 12 appels
    mesures) : son handler cherchait le nom dans `rag_graph_edges.src`, qui porte des ids de fragments. Le graphe d'imports
    par AST et ce PageRank etaient deja relies dans `forge_introspect._voisinage` ; on REUTILISE cette brique, on n'ecrit pas
    un sixieme PageRank. Banc tools/bancs/banc_voisinage_modules.py, moitie tenue a part : 0 % -> 52,3 % de rappel@5.
    Jamais de liste vide muette : `top_nodes == []` est toujours accompagne d'un `motif` (UNKNOWN != NO).
    """
    germe = str(seed or "").strip().replace("\\", "/").rsplit("/", 1)[-1]
    if germe.endswith(".py"):
        germe = germe[:-3]
    vide = {"seed": germe, "source": "graphe_imports", "top_nodes": []}
    if not germe:
        return dict(vide, motif="germe vide : donner un nom de module (ex. forge_rag_engine)")
    non_consulte: list = []
    try:
        from nokido_agent.app.forge_introspect import _voisinage  # noqa: PLC0415 - import tardif : pas de cycle
    except ImportError as exc:
        return dict(vide, motif="forge_introspect illisible (%s)" % type(exc).__name__)
    v = _voisinage([germe], non_consulte, k=k) or {}
    graphe = v.get("graphe") or {}
    if not v.get("seeds"):
        raisons = "; ".join(str(n.get("raison")) for n in non_consulte
                            if isinstance(n, dict) and "angle mort" not in str(n.get("organe")))
        return dict(vide, graphe=graphe, motif=raisons or "germe absent du graphe d'imports")
    import os  # noqa: PLC0415

    # 19/11 : UNE marche dans les deux sens (`proches`) atteint les modules freres. ETEINTE PAR DEFAUT apres contre-
    # mesure (job_10c6a4fa8418, moitie tenue a part) : elle trouve plus de bons voisins dans les 200 premiers
    # (71,9 -> 84,4 %) et un peu plus dans les 5 (53,1 -> 56,2 %), mais elle classe MOINS BIEN les premiers rangs
    # (MRR 0,374 -> 0,350), et nettement moins bien sur la verite forte (co-modifie >= 3 fois : MRR 0,450 -> 0,304,
    # touche@5 egale ; >= 4 fois : 61,9 -> 52,4 %). Le premier commit (5c7b09cfd) l'avait allumee sur une mesure
    # faite avec des aretes de poids 2 quand un lien existe dans les deux sens, variante qui n'est PAS celle cablee.
    # A rallumer par LAFORGE_PPR_MARCHE_UNIQUE=1, lu a chaque appel, quand un classement la justifiera.
    unique = os.environ.get("LAFORGE_PPR_MARCHE_UNIQUE", "0").strip().lower() in ("1", "true", "oui", "on")
    if unique and v.get("proches"):
        rendu = {"seed": germe, "source": "graphe_imports", "graphe": graphe, "marche": "unique",
                 "top_nodes": [{"node": e["module"], "score": e["score"], "sens": e["sens"]} for e in v["proches"][:k]]}
    else:
        cumul: dict = {}
        for sens in ("amont", "aval"):
            for e in v.get(sens) or []:
                c = cumul.setdefault(e["module"], {"score": 0.0, "sens": []})
                c["score"] += float(e["score"])
                c["sens"].append(sens)
        top = sorted(cumul.items(), key=lambda kv: (-kv[1]["score"], kv[0]))[:k]
        rendu = {"seed": germe, "source": "graphe_imports", "graphe": graphe, "marche": "deux_sens_sommes",
                 "top_nodes": [{"node": n, "score": round(c["score"], 4), "sens": "+".join(c["sens"])} for n, c in top]}
    if not rendu["top_nodes"]:
        rendu["motif"] = "module isole : aucun import forge_* entrant ni sortant dans le graphe"
    return rendu


if __name__ == "__main__":
    g = {
        "forge_goap.py": ["forge_trajectory.py", "forge_llm_router.py"],
        "forge_trajectory.py": ["forge_rag_engine.py"],
        "forge_llm_router.py": ["forge_rag_engine.py", "forge_ollama.py"],
        "forge_rag_engine.py": [],
        "forge_ollama.py": [],
    }
    scores = ppr(g, seed="forge_goap.py")
    for node, score in top_k(scores, k=5):
        print(f"  {score:.4f}  {node}")
