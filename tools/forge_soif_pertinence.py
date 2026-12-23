# -*- coding: utf-8 -*-
"""Banc de pertinence de la soif — OBSERVATION SEULE, aucun rearmement.

CONTEXTE. `tools/forge_epistemic_daemon.py` garde l'exteroception desactivee (`if False`,
incident « blanquette de veau » du 27/07). `app/forge_epistemic_veille.py` porte deja les
instruments : `manifold_error()` (distance a la variete PCA, seuil historique 0,76) et
`coverage_dense()` (couverture semantique qualifiee, gap True/False/None). La relecture
externe du 02/12 dit : la PCA mesure « loin du corpus », PAS « hors domaine Nokido ». Ce
banc MESURE l'ecart avant tout rearmement.

CE QUE FAIT CE BANC. Il charge un jeu de calibration versionne (`config/soif_calibration.yaml`,
>= 40 questions etiquetees), appelle les instruments EXISTANTS sur chaque question et publie
une matrice de confusion RELEVANT / OUT_OF_DOMAIN / UNKNOWN, avec faux positifs, faux
negatifs et abstentions. Il rend aussi la matrice « PCA seule » (`off_manifold`), pour
mesurer explicitement l'hypothese « loin du corpus = hors domaine ».

CE QU'IL NE FAIT PAS, PAR CONSTRUCTION.
- Il ne touche ni au `if False` du demon, ni a `coverage_dense`.
- Il n'instancie JAMAIS `RAGEngine`.
- Il ne balaie JAMAIS `%NOKIDO_DATA%/embeddings.db`.
- Il ne RECALCULE JAMAIS la PCA : il charge `config/pca_64.npz` en lecture seule et
  l'injecte dans `_PCA_DATA`. Cache absent -> TOUTES les questions sont UNKNOWN, et le
  rapport le dit ; `coverage_dense` n'est alors pas appele (donc aucune lecture de base).
- Les embeddings des questions passent par l'embedder HTTP (:8099) via l'instrument
  existant, jamais par un calcul local.
- Si `coverage_dense` est muet (base inaccessible, reranker muet), l'axe PCA est quand
  meme mesure : un appel embedder :8099 + `manifold_error` avec la PCA injectee. Le
  VERDICT reste UNKNOWN (on ne rejuge pas une mesure absente), mais l'hypothese
  « loin du corpus = hors domaine » reste mesurable et apparait dans
  `matrice_off_manifold_seul`.

UNKNOWN n'est JAMAIS range cote sain : une mesure indisponible (embedder muet, reranker
muet, manifold absent, gap indetermine) produit une abstention comptee, pas un RELEVANT.

Usage :
    python tools/forge_soif_pertinence.py
    python tools/forge_soif_pertinence.py --jeu config/soif_calibration.yaml --sortie sandbox/workspace/soif_pertinence.json
    python -m tools.forge_retrieval_sweep pertinence
"""
from __future__ import annotations

__FORGE_COLOR__ = "cognition/banc de pertinence de la soif epistemique, observation seule"

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CONFIG = ROOT / "config"
CALIBRATION = CONFIG / "soif_calibration.yaml"
PCA_CACHE = CONFIG / "pca_64.npz"

# Seuil historique de `_coverage_dense_brut` : manifold_err > 0,76 => off_manifold.
SEUIL_OFF_MANIFOLD = 0.76

LABELS = ("RELEVANT", "OUT_OF_DOMAIN")
VERDICTS = ("RELEVANT", "OUT_OF_DOMAIN", "UNKNOWN")

_AUTO = object()  # « charge le cache toi-meme » ; None explicite = pas d'injection.


# --------------------------------------------------------------------------- jeu

def charger_jeu(chemin=None) -> list:
    """Charge le jeu de calibration YAML (liste de dicts id/texte/label/famille)."""
    chemin = Path(chemin) if chemin is not None else CALIBRATION
    import yaml

    data = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("jeu de calibration : une LISTE de questions est attendue, recu %r" % type(data).__name__)
    return data


def valider_jeu(questions) -> dict:
    """Valide le jeu sans le corriger. Rend un resume ; leve ValueError sinon."""
    if not isinstance(questions, list):
        raise ValueError("jeu : liste attendue")
    if len(questions) < 40:
        raise ValueError("jeu : au moins 40 questions sont exigees, recu %d" % len(questions))
    ids = set()
    familles = {}
    for i, q in enumerate(questions):
        if not isinstance(q, dict):
            raise ValueError("question %d : dict attendu" % i)
        for champ in ("id", "texte", "label"):
            if not q.get(champ):
                raise ValueError("question %d : champ %r manquant" % (i, champ))
        if q["id"] in ids:
            raise ValueError("question %d : id duplique %r" % (i, q["id"]))
        ids.add(q["id"])
        if q["label"] not in LABELS:
            raise ValueError("question %r : label %r hors de %s" % (q["id"], q["label"], LABELS))
        familles[q.get("famille", "non_classee")] = familles.get(q.get("famille", "non_classee"), 0) + 1
    return {"n": len(questions), "familles": familles}


# --------------------------------------------------------------------------- PCA

def charger_pca_cache(chemin=None):
    """Charge `config/pca_64.npz` en LECTURE SEULE. Ne calcule jamais rien.

    Rend un dict {components, mean, date, sample_size} ou None si absent/illisible.
    Aucune connexion a la base : c'est la condition du contrat « jamais recalculer ».
    """
    chemin = Path(chemin) if chemin is not None else PCA_CACHE
    if not chemin.is_file():
        return None
    try:
        import numpy as np

        # Jamais de pickle : un .npz altere executerait du code au chargement (OSPS-QA-05.02, 19/12). Tableau objet
        # -> ValueError -> None (UNKNOWN), comme tout cache illisible.
        data = np.load(chemin, allow_pickle=False)
        if "components" not in data or "mean" not in data:
            return None
        return {
            "components": data["components"],
            "mean": data["mean"],
            "date": str(data.get("date", "")),
            "sample_size": int(data.get("sample_size", 0)),
        }
    except Exception:  # noqa: BLE001 - cache illisible = UNKNOWN, jamais un recalcul
        return None


def injecter_pca(pca) -> None:
    """Pose le cache dans `forge_epistemic_veille._PCA_DATA` : `_load_or_compute_pca`
    le rend tel quel et ne touche donc jamais la base."""
    from nokido_agent.app import forge_epistemic_veille as V

    V._PCA_DATA = pca


# --------------------------------------------------------------------- classement

def classer(mesure) -> str:
    """Traduit une mesure de `coverage_dense` en verdict de pertinence.

    - gap False (couvert)          -> RELEVANT
    - gap True  (gap certain)      -> OUT_OF_DOMAIN
    - gap None / ok False / panne  -> UNKNOWN (jamais cote sain)
    """
    if not isinstance(mesure, dict) or mesure.get("ok") is not True:
        return "UNKNOWN"
    gap = mesure.get("gap")
    if gap is False:
        return "RELEVANT"
    if gap is True:
        return "OUT_OF_DOMAIN"
    return "UNKNOWN"


def predire_off_manifold(mesure) -> str:
    """Hypothese testee : « loin de la variete = hors domaine ».

    off_manifold True -> OUT_OF_DOMAIN ; False -> RELEVANT ; None -> UNKNOWN.
    """
    if not isinstance(mesure, dict):
        return "UNKNOWN"
    off = mesure.get("off_manifold")
    if off is True:
        return "OUT_OF_DOMAIN"
    if off is False:
        return "RELEVANT"
    return "UNKNOWN"


def _mesure_defaut(query: str) -> dict:
    from nokido_agent.app import forge_epistemic_veille as V

    return V.coverage_dense(query)


def _embedder_vecteur(query: str):
    """Vecteur de la question par l'embedder HTTP (:8099) SEULEMENT, sans base."""
    try:
        from nokido_agent.app.forge_embed_router import _llama8099_call
    except ImportError:  # repli checkout : le pont nokido_agent n'existe pas
        from forge_embed_router import _llama8099_call
    vecs = _llama8099_call([query], timeout=20)
    return vecs[0] if vecs else None


def _manifold_defaut(query: str):
    """manifold_error mesure INDEPENDAMMENT de coverage_dense (embedder :8099 + PCA cache)."""
    vec = _embedder_vecteur(query)
    if vec is None:
        return None
    from nokido_agent.app import forge_epistemic_veille as V

    return V.manifold_error(vec)


# ----------------------------------------------------------------------- rapport

def _matrice(lignes, cle_verdict) -> dict:
    m = {lab: {v: 0 for v in VERDICTS} for lab in LABELS}
    for l in lignes:
        lab = l.get("label")
        v = l.get(cle_verdict)
        if lab in m and v in m[lab]:
            m[lab][v] += 1
    return m


def _ligne_question(q, mesure, verdict, verdict_off, motif=None) -> dict:
    mesure = mesure if isinstance(mesure, dict) else {}
    return {
        "id": q.get("id"),
        "famille": q.get("famille", "non_classee"),
        "label": q.get("label"),
        "texte": q.get("texte"),
        "verdict": verdict,
        "verdict_off_manifold": verdict_off,
        "gap": mesure.get("gap"),
        "score": mesure.get("score"),
        "manifold_err": mesure.get("manifold_err"),
        "off_manifold": mesure.get("off_manifold"),
        "manifold_source": mesure.get("manifold_source"),
        "verdict_instrument": mesure.get("verdict"),
        "n_candidates": mesure.get("n_candidates"),
        "ok": mesure.get("ok"),
        "erreur": mesure.get("error") or mesure.get("lexical_err") or motif,
    }


def _rapport(questions, lignes, pca_info, mesure_appelee, note="") -> dict:
    fp = [l for l in lignes if l["label"] == "OUT_OF_DOMAIN" and l["verdict"] == "RELEVANT"]
    fn = [l for l in lignes if l["label"] == "RELEVANT" and l["verdict"] == "OUT_OF_DOMAIN"]
    fp_off = [l for l in lignes if l["label"] == "OUT_OF_DOMAIN" and l["verdict_off_manifold"] == "RELEVANT"]
    fn_off = [l for l in lignes if l["label"] == "RELEVANT" and l["verdict_off_manifold"] == "OUT_OF_DOMAIN"]
    abst = [l for l in lignes if l["verdict"] == "UNKNOWN"]
    n = len(lignes)
    corrects = sum(1 for l in lignes if l["label"] == l["verdict"])
    corrects_off = sum(1 for l in lignes if l["label"] == l["verdict_off_manifold"])
    par_famille = {}
    for l in lignes:
        f = par_famille.setdefault(l["famille"], {"n": 0, "verdicts": {v: 0 for v in VERDICTS}})
        f["n"] += 1
        f["verdicts"][l["verdict"]] += 1
    return {
        "banc": "soif_pertinence",
        "version": 1,
        "observation_seule": True,
        "seuil_off_manifold": SEUIL_OFF_MANIFOLD,
        "pca": pca_info,
        "mesure_appelee": mesure_appelee,
        "n_questions": n,
        "labels": list(LABELS),
        "verdicts": list(VERDICTS),
        "matrice_confusion": _matrice(lignes, "verdict"),
        "matrice_off_manifold_seul": _matrice(lignes, "verdict_off_manifold"),
        "exactitude": round(corrects / n, 4) if n else None,
        "exactitude_off_manifold": round(corrects_off / n, 4) if n else None,
        "taux_abstention": round(len(abst) / n, 4) if n else None,
        "n_manifold_independant": sum(
            1 for l in lignes if l.get("manifold_source") == "independant_8099"
        ),
        "faux_positifs": fp,
        "faux_negatifs": fn,
        "faux_positifs_off_manifold": fp_off,
        "faux_negatifs_off_manifold": fn_off,
        "abstentions": abst,
        "par_famille": par_famille,
        "questions": lignes,
        "note": note,
    }


def _rapport_sans_pca(questions, pca_info) -> dict:
    lignes = [
        _ligne_question(q, {}, "UNKNOWN", "UNKNOWN", motif="pca_cache_absent")
        for q in questions
    ]
    return _rapport(
        questions,
        lignes,
        pca_info,
        mesure_appelee=False,
        note=(
            "PCA en cache ABSENTE (%s) : aucune mesure lancee, TOUTES les questions sont "
            "UNKNOWN. La PCA n'est jamais recalculee par ce banc." % pca_info.get("cache")
        ),
    )


def evaluer(questions, mesurer=None, mesurer_manifold=None, pca=_AUTO) -> dict:
    """Evalue le jeu et rend le rapport JSON-able.

    `mesurer`          : callable(texte) -> dict de `coverage_dense` (injectable pour les NR).
    `mesurer_manifold` : callable(texte) -> float|None, mesure PCA independante (injectable).
                         Par defaut, n'est utilise QUE si `coverage_dense` n'a pas rendu de
                         manifold : la base peut etre muette sans perdre l'axe PCA.
    `pca`              : _AUTO charge `config/pca_64.npz` ; un dict l'injecte ; None n'injecte rien.
    """
    questions = list(questions)
    pca_info = {
        "cache": str(PCA_CACHE),
        "present": False,
        "date": "",
        "sample_size": 0,
    }
    if pca is _AUTO:
        pca = charger_pca_cache()
    if pca is None:
        return _rapport_sans_pca(questions, pca_info)

    pca_info["present"] = True
    if isinstance(pca, dict):
        pca_info["date"] = str(pca.get("date", "") or "")
        pca_info["sample_size"] = int(pca.get("sample_size", 0) or 0)

    if mesurer is None:
        injecter_pca(pca)
        mesurer = _mesure_defaut
        if mesurer_manifold is None:
            mesurer_manifold = _manifold_defaut

    lignes = []
    for q in questions:
        try:
            mesure = mesurer(q["texte"])
        except Exception as e:  # noqa: BLE001 - une panne est une abstention, pas un sain
            mesure = {
                "ok": False,
                "error": "%s: %s" % (type(e).__name__, e),
                "gap": None,
                "manifold_err": None,
                "off_manifold": None,
            }
        # L'axe PCA ne depend pas de la base : si l'instrument ne l'a pas rendu, on le
        # mesure a part (embedder :8099 + PCA injectee). Le VERDICT, lui, reste UNKNOWN.
        if mesure.get("manifold_err") is None and mesurer_manifold is not None:
            try:
                me = mesurer_manifold(q["texte"])
            except Exception:  # noqa: BLE001 - embedder muet : l'axe reste UNKNOWN
                me = None
            if me is not None:
                mesure = dict(mesure)
                mesure["manifold_err"] = float(me)
                mesure["off_manifold"] = float(me) > SEUIL_OFF_MANIFOLD
                mesure["manifold_source"] = "independant_8099"
        elif mesure.get("manifold_err") is not None and "manifold_source" not in mesure:
            mesure = dict(mesure)
            mesure["manifold_source"] = "coverage_dense"
        verdict = classer(mesure)
        verdict_off = predire_off_manifold(mesure)
        lignes.append(_ligne_question(q, mesure, verdict, verdict_off))

    return _rapport(
        questions,
        lignes,
        pca_info,
        mesure_appelee=True,
        note=(
            "Observation seule : instruments existants (manifold_error + coverage_dense), "
            "aucun rearmement, aucune ecriture. Verdict = traduction du gap de coverage_dense "
            "(False -> RELEVANT, True -> OUT_OF_DOMAIN, None -> UNKNOWN) ; "
            "matrice_off_manifold_seul mesure l'hypothese « loin du corpus = hors domaine ». "
            "Si coverage_dense est muet, l'axe PCA est mesure a part par :8099 "
            "(n_manifold_independant) sans changer le verdict. UNKNOWN = mesure indisponible, "
            "jamais sain."
        ),
    )


# --------------------------------------------------------------------------- CLI

# --- Trois axes (decision owner 02/12, avis externes) ------------------------------------------------------------
# Defaut corrige : `classer` traduit la COUVERTURE en pertinence (gap True -> OUT_OF_DOMAIN) ; ne pas savoir n'est pas
# etre hors sujet. Trois verdicts INDEPENDANTS, ajoutes a la ligne (les champs existants restent) :
#   perimetre  (pertinence) : provenance interne, sinon marge contrastive contre des ancres (config, CPU/:8099) ;
#   couverture (savoir)     : traduction du gap de coverage_dense ;
#   nouveaute               : traduction d'off_manifold (signal secondaire, jamais arbitre du perimetre).
ANCRES_PERIMETRE = Path(__file__).resolve().parents[1] / "config" / "soif_ancres_perimetre.json"
SEUIL_PERIMETRE_BAS, SEUIL_PERIMETRE_HAUT = -0.05, 0.05
PROVENANCES_INTERNES = ("tache", "organe", "objectif_interne", "adr")
PERIMETRES = ("IN_SCOPE", "OUT_OF_SCOPE", "UNKNOWN")
_LABEL_PERIMETRE = {"RELEVANT": "IN_SCOPE", "OUT_OF_DOMAIN": "OUT_OF_SCOPE"}


def _cosinus(a, b):
    """Meme formule que tools/forge_knowledge_overlap.py:180 ; locale pour garder le banc sans dependance."""
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else None


def _vecteurs_ancres(ancres, embed):
    """{"nokido": [vec], "hors": [vec]} ; un cote sans aucun vecteur -> None (abstention, jamais un verdict)."""
    out = {}
    for cote, cle in (("nokido", "ancres_nokido"), ("hors", "ancres_hors_domaine")):
        vecs = []
        for texte in ancres.get(cle) or []:
            try:
                v = embed(texte)
            except Exception:  # noqa: BLE001 - ancre muette : ecartee, le cote peut rester vide
                v = None
            if v is not None:
                vecs.append(list(v))
        if not vecs:
            return None
        out[cote] = vecs
    return out


def marge_perimetre(texte, vecs, embed):
    """max cos(q, ancres_nokido) - max cos(q, ancres_hors_domaine) ; None si l'embedder ou les ancres sont muets."""
    if not vecs:
        return None
    try:
        v = embed(texte)
    except Exception:  # noqa: BLE001 - embedder muet : abstention
        v = None
    if v is None:
        return None
    cn = [c for c in (_cosinus(v, a) for a in vecs["nokido"]) if c is not None]
    ch = [c for c in (_cosinus(v, a) for a in vecs["hors"]) if c is not None]
    return round(max(cn) - max(ch), 6) if cn and ch else None


def axe_perimetre(q, marge, seuil_bas=SEUIL_PERIMETRE_BAS, seuil_haut=SEUIL_PERIMETRE_HAUT) -> str:
    if (q or {}).get("provenance") in PROVENANCES_INTERNES:
        return "IN_SCOPE"  # aucun embedding ne contredit une provenance interne
    if marge is None:
        return "UNKNOWN"  # embedder muet : jamais OUT_OF_SCOPE
    if marge >= seuil_haut:
        return "IN_SCOPE"
    if marge <= seuil_bas:
        return "OUT_OF_SCOPE"
    return "UNKNOWN"


def axe_couverture(ligne) -> str:
    return {False: "COVERED", True: "KNOWLEDGE_GAP"}.get(ligne.get("gap"), "UNKNOWN")


def axe_nouveaute(ligne) -> str:
    return {False: "KNOWN", True: "NOVEL"}.get(ligne.get("off_manifold"), "UNKNOWN")


def _matrice_perimetre(lignes) -> dict:
    m = {lab: {p: 0 for p in PERIMETRES} for lab in LABELS}
    for l in lignes:
        if l.get("label") in m and l.get("perimetre") in PERIMETRES:
            m[l["label"]][l["perimetre"]] += 1
    return m


def trois_axes(rapport, questions, embed=None, ancres=None, seuil_bas=SEUIL_PERIMETRE_BAS,
               seuil_haut=SEUIL_PERIMETRE_HAUT) -> dict:
    """Ajoute perimetre / marge_perimetre / couverture / nouveaute a chaque ligne du rapport (meme ordre que
    `questions`), plus la matrice du perimetre et son taux d'abstention. Ancres vectorisees une fois par appel."""
    embed = embed or _embedder_vecteur
    if ancres is None:
        ancres = json.loads(ANCRES_PERIMETRE.read_text(encoding="utf-8"))
    vecs = _vecteurs_ancres(ancres, embed)
    lignes = rapport.get("questions") or []
    for q, l in zip(questions, lignes):
        marge = marge_perimetre(q.get("texte", ""), vecs, embed)
        l.update(marge_perimetre=marge, provenance=q.get("provenance"),
                 perimetre=axe_perimetre(q, marge, seuil_bas, seuil_haut),
                 couverture=axe_couverture(l), nouveaute=axe_nouveaute(l))
    n = len(lignes)
    rapport.update(
        seuils_perimetre={"bas": seuil_bas, "haut": seuil_haut}, ancres_vectorisees=vecs is not None,
        matrice_perimetre=_matrice_perimetre(lignes),
        taux_abstention_perimetre=(round(sum(1 for l in lignes if l.get("perimetre") == "UNKNOWN") / n, 4)
                                   if n else None))
    return rapport


def calibrer(lignes, grille) -> list:
    """Pour chaque (seuil_bas, seuil_haut) : decisions justes / fausses / abstentions du perimetre contre le label,
    en REJOUANT la marge deja mesuree (aucun nouvel embedding). Observation seule."""
    out = []
    for sb, sh in grille:
        justes = fausses = abst = 0
        for l in lignes:
            p = axe_perimetre({"provenance": l.get("provenance")}, l.get("marge_perimetre"), sb, sh)
            if p == "UNKNOWN":
                abst += 1
            elif _LABEL_PERIMETRE.get(l.get("label")) == p:
                justes += 1
            else:
                fausses += 1
        out.append({"seuil_bas": sb, "seuil_haut": sh, "justes": justes, "fausses": fausses, "abstentions": abst})
    return out


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    ap = argparse.ArgumentParser(description="Banc de pertinence de la soif (observation seule)")
    ap.add_argument("--jeu", default=str(CALIBRATION), help="jeu de calibration YAML")
    ap.add_argument("--sortie", default=None, help="ecrit le rapport JSON a ce chemin")
    ap.add_argument("--json", action="store_true", help="rapport JSON sur stdout (defaut)")
    ap.add_argument("--seuil-haut", type=float, default=SEUIL_PERIMETRE_HAUT)
    ap.add_argument("--seuil-bas", type=float, default=SEUIL_PERIMETRE_BAS)
    ap.add_argument("--calibrer", action="store_true", help="grille de seuils du perimetre (observation seule)")
    args = ap.parse_args(argv)

    jeu = charger_jeu(args.jeu)
    valider_jeu(jeu)
    rapport = evaluer(jeu)
    trois_axes(rapport, jeu, seuil_bas=args.seuil_bas, seuil_haut=args.seuil_haut)
    if args.calibrer:
        pas = [round(0.01 * i, 2) for i in range(0, 11)]
        rapport["calibration_perimetre"] = calibrer(rapport.get("questions") or [], [(-s, s) for s in pas])
    texte = json.dumps(rapport, ensure_ascii=False, indent=1)
    if args.sortie:
        Path(args.sortie).write_text(texte, encoding="utf-8")
    print(texte)
    # 3 = aucun verdict mesure (PCA absente ou toutes abstentions) : on ne conclut pas.
    mesure = any(q["verdict"] != "UNKNOWN" for q in rapport["questions"])
    return 0 if mesure else 3


if __name__ == "__main__":
    sys.exit(main())
