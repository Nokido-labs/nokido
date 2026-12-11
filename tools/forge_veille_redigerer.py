"""Lanceur trusted_script du geste de l'organe de veille : regenerer les brouillons `ingere_non_digere`.

Pourquoi un lanceur : `app/forge_watch_agent.py` execute directement ne trouve pas le paquet `nokido_agent`
(ModuleNotFoundError, 01/12) ; un run_job bac a sable ne peut pas ecrire dans docs/veilles (PermissionError 41/41).
Toute la logique vit dans l'organe (`forge_watch_agent.redigerer_ingeres`, garde EXPLAIN) : ce fichier ne fait
que poser le chemin d'import AVANT l'import du namespace (patron 452b1bb09) et transmettre les arguments.
Usage : run action=trusted_script path=tools/forge_veille_redigerer.py script_args="[--limite N]"
"""
import argparse
import sys
from pathlib import Path

__FORGE_COLOR__ = "Digestif/Sens (ingestion/web)"

_NOKIDO = Path(__file__).resolve().parents[1]
for _p in (str(_NOKIDO.parent), str(_NOKIDO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app.forge_watch_agent import redigerer_ingeres, vague_candidats  # noqa: E402


def _veilles_a_digerer(depuis=None):
    """Identifiants des veilles encore `ingere_non_digere` ; None si le statut est ILLISIBLE (jamais un ensemble vide
    invente : vide = toutes digerees, illisible = on ne sait pas). watch_jobs = petite table, lecture bornee."""
    try:
        from nokido_agent.app import forge_watch_agent as W
        conn = W._get_conn()
        try:
            if depuis:  # 04/12 rattrapage (owner) : perimetre de l'organe, NR test_rattrapage_veilles_depuis_nr
                return {j for j, _t in W.veilles_rattrapables(conn, depuis)}
            return {r[0] for r in conn.execute("SELECT id FROM watch_jobs WHERE status='ingere_non_digere'")}
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - statut illisible : dit par l'appelant
        print("statut des veilles ILLISIBLE (%s : %s) : aucun filtre" % (type(exc).__name__, str(exc)[:120]))
        return None


# prefixes de raison INCOMPLET qui sont des verdicts sur le CONTENU du candidat (jamais une panne de juge) ;
# JUGE_INDISPONIBLE, JURY_INCOMPLET, « indisponible », « illisible » n'y sont pas : ils se retentent.
_VERDICTS_CONTENU = ("(", "jury du code : aucune affirmation", "AUCUNE_PREUVE_DE_CODE", "SANS_MATIERE")


def promouvoir_derniers(limite=None, imprimer=print, depuis=None) -> dict:
    """Promotion par l'ORGANE du dernier candidat de chaque veille encore a digerer -> bilan {statut: n}.

    Point unique, appele par le CLI (--promouvoir) et par le tick de digestion nocturne du worker
    (decision owner 03/12) : une seule logique de promotion, jamais deux."""
    # 02/12 : les candidats s'accumulaient sans point d'entree de promotion. La decision reste celle de
    # promouvoir_candidat (surface de l'organe, SHA, forme, controles, jamais d'ecrasement ; watch_jobs ne bouge
    # que par revalider_verdict_veille). NR tests/nr/test_veille_redigerer_promouvoir_nr.py.
    from nokido_agent.app import forge_watch_agent as W
    rep = W._racine_depot() / "docs" / "veilles" / "candidats"
    import re as _re
    derniers = {}
    for c in (sorted(rep.glob("*.md"), key=lambda p: p.stat().st_mtime) if rep.is_dir() else []):
        # cle = identifiant de VEILLE (wj_...), jamais le nom date du brouillon : un brouillon regenere un autre
        # jour donnait un 2e candidat, promu en DOUBLE (paye le 02/12, 7de4952bb). Le plus recent l'emporte.
        m = _re.match(r"brouillon_(wj_[0-9a-f]+)_", c.name)
        derniers[m.group(1) if m else c.name.split("__")[0]] = c
    # 03/12 : sans filtre, --limite prenait les plus ANCIENS candidats (veilles deja promues, DEJA_PROMUE) et la
    # promotion des nouveaux ne venait jamais. NR test_veille_deja_digeree_ne_consomme_pas_la_limite.
    a_digerer = _veilles_a_digerer(depuis) if depuis else _veilles_a_digerer()
    if a_digerer is not None:
        hors = [k for k in derniers if k.startswith("wj_") and k not in a_digerer]
        for k in hors:
            del derniers[k]
        imprimer("ECARTES deja digerees : %d" % len(hors))
    compte = {}
    # 05/12 soir (NR test_promotion_saute_candidats_mecaniques_nr ; rattrapage : 48 candidats, 0 fiche) : un candidat
    # __deterministe est REFUSE_MECANIQUE par construction et consommait la limite a chaque lot -- les __organe
    # n'etaient jamais atteints. Ecartes AVANT la limite, comptes a part (ils attendent l'analyse).
    mecaniques = [k for k, c in derniers.items() if c.name.endswith("__deterministe.md")]
    for k in mecaniques:
        del derniers[k]
    if mecaniques:
        compte["ATTENTE_ANALYSE"] = len(mecaniques)
    # 06/12 (NR test_refus_contenu_relance_analyse_nr ; canari : NixOS et une epave du 02/12 refusees a chaque lot) :
    # un candidat deja refuse pour son CONTENU attend une nouvelle analyse ; il ne consomme plus la limite.
    a_refaire = [k for k, c in derniers.items() if W.refus_contenu_courant(rep, c)]
    for k in a_refaire:
        del derniers[k]
    if a_refaire:
        compte["ANALYSE_A_REFAIRE"] = len(a_refaire)
    for c in list(derniers.values())[: limite or None]:
        r = W.promouvoir_candidat(c, surface=W.SURFACE_ORGANE_VEILLE)
        compte[r.get("statut")] = compte.get(r.get("statut"), 0) + 1
        # refus de CONTENU (controles « (n) ») = marque ; un refus de JURY (juge indisponible) se retente tel quel.
        # 07/12 (NR test_verdict_de_contenu_du_jury_est_marque ; agentevolver rejuge a chaque lot) : les VERDICTS de
        # jures sans « ( » sont aussi du contenu -- liste BLANCHE, toute autre raison (panne) reste retentee.
        if r.get("statut") == "INCOMPLET" and str(r.get("raison") or "").lstrip().startswith(_VERDICTS_CONTENU):
            W.marquer_refus_contenu(rep, c, r.get("raison"))
        imprimer("%-17s %s | %s" % (r.get("statut"), c.name, str(r.get("raison"))[:200]))
    imprimer("BILAN promotion : %s" % compte)
    return compte


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Regenere les brouillons des veilles ingere_non_digere (organe).")
    ap.add_argument("--limite", type=int, default=None)
    ap.add_argument("--candidats", action="store_true", help="vague 1 : brouillon -> candidat (LLM local)")
    ap.add_argument("--modele", default=None, help="modele Ollama local de la voie 1 (LAFORGE_DIGEST_MODEL)")
    ap.add_argument("--deterministe", action="store_true",
                    help="avec --candidats : voie deterministe (sans LLM, candidat_deterministe), decision owner 01/12")
    ap.add_argument("--promouvoir", action="store_true",
                    help="promotion par l'ORGANE du dernier candidat de chaque brouillon (promouvoir_candidat)")
    ap.add_argument("--depuis", default=None,
                    help="rattrapage : veilles depuis cette date (AAAA-MM-JJ), ingerees sans fiche, tout statut ingere")
    ap.add_argument("--retirer", default=None, help="fiche de docs/veilles a ARCHIVER (retirer_fiche), avec --motif")
    ap.add_argument("--motif", default="", help="motif du retrait (obligatoire avec --retirer)")
    ap.add_argument("--rouvrir", default="",
                    help="wj_ separes par des virgules : revision d'une disposition terminale (rouvrir_veille)")
    a = ap.parse_args(argv)
    if a.rouvrir:  # 06/12 (decision owner « Incertain -> grand modele ») : les incertaines ecartees rentrent en file
        from nokido_agent.app import forge_watch_agent as W
        conn = W._get_conn()
        try:
            res = [W.rouvrir_veille(conn, j.strip()) for j in a.rouvrir.split(",") if j.strip()]
        finally:
            conn.close()
        compte = {}
        for x in res:
            compte[x.get("statut")] = compte.get(x.get("statut"), 0) + 1
            if x.get("statut") != "ROUVERTE":
                print("NON", x)
        print("BILAN rouvrir :", compte)
        return 0
    if a.retirer:  # 06/12 (owner « archiver et remettre a digerer », NR test_retirer_fiche_veille_nr)
        from nokido_agent.app import forge_watch_agent as W
        r = W.retirer_fiche(a.retirer, motif=a.motif)
        print("%s %s" % (r.get("statut"), {k: v for k, v in r.items() if k != "statut"}))
        return 0 if r.get("statut") in ("RETIREE", "DEJA_RETIREE") else 1
    sel = {"depuis": a.depuis} if a.depuis else {}  # perimetre de rattrapage, transmis seulement s'il est demande
    if a.promouvoir:
        promouvoir_derniers(limite=a.limite, **sel)
        return 0
    if a.modele:  # trusted_script ne transmet pas l'environnement : le choix du modele passe par l'argument
        import os
        os.environ["LAFORGE_DIGEST_MODEL"] = a.modele
    if a.candidats:
        if a.deterministe:
            from nokido_agent.app.forge_watch_agent import candidat_deterministe
            r = vague_candidats(limite=a.limite, candidat_fn=candidat_deterministe, **sel)
        else:
            r = vague_candidats(limite=a.limite, **sel)
        for x in r["resultats"]:
            print("%-10s %s | %s" % (x["statut"], x["job_id"], str(x.get("raison") or x.get("candidat"))[:200]))
        motifs = {}
        for e in r["ecartes"]:
            motifs[e["motif"]] = motifs.get(e["motif"], 0) + 1
        print("BILAN vague_candidats : traites=%d ecartes=%s" % (len(r["resultats"]), motifs))
        return 0
    r = redigerer_ingeres(limite=a.limite, **sel)
    for x in r["regeneres"]:
        print("OK", x["job_id"], "chunks=%s" % x["n_chunks"], x["draft_path"])
    for x in r["echecs"]:
        print("ECHEC", x["job_id"], x["raison"])
    print("BILAN redigerer_ingeres : refus=%s regeneres=%d echecs=%d"
          % (r["refus"], len(r["regeneres"]), len(r["echecs"])))
    return 0 if r["refus"] is None and not r["echecs"] else 1


if __name__ == "__main__":
    sys.exit(main())
