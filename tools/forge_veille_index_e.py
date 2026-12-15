"""forge_veille_index_e.py — les dumps de veille vivent sur E: avec LEUR index plein texte (owner 2026-11-17).

Owner 17/11 : « tu peux pas simplement les linker dans la base sans les rapatrier ? ca fait gonfler V inutilement ! » ;
choix : « dumps de E: restent sur E:, index plein texte sur E: ». V: ne garde qu'UNE fiche par depot (lien GitHub +
mode d'emploi de cet index) ; les fragments du dump dans V: sont DESACTIVES (active=0, superseded_by, sortis de
rag_chunks_fts), jamais supprimes.

POURQUOI UN MODULE NEUF : aucun mecanisme ne cherche dans une base hors de V: (introspect 17/11 ; forge_cold_tier_cleanup
est une suppression ponctuelle). REUTILISE : le decoupage en flux des dumps (forge_gitingest_sdk_ingest.
_blocs_fichiers_flux, prouve sur des dumps de 950 Mo) et le refus nominatif (forge_veille_intake_filter.depot_refuse).

Usage (run_job) :
    --construire            indexe les dumps (v3 filtre > src_v1 > v1) dans H:/nokido_veille_index.db
    --cherche "requete"     interroge l'index (ILLISIBLE si E: absent, jamais « 0 resultat »)
    --fiches                une fiche par depot dans V:, puis desactivation des fragments du dump dans %NOKIDO_DATA%
"""
from __future__ import annotations

__FORGE_COLOR__ = "memoire/index-externe"

import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Amorce de la RACINE avant tout import nokido_agent.* (motif 567cad4b7) : lance par son chemin, l'outil doit atteindre
# le garde admis_a_l_ingestion (NR test_voies_ingestion_gardees_nr::test_un_outil_lance_par_son_chemin_atteint_le_garde).
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# 25/11 (owner « mets sur H: ») : index reconstruit sur H: (job_cf2feece724f : 356 depots, 570 289 fichiers ; temoin
# 0,21 s sur H: contre 7,86 s sur E:, d'ou le « veille E: ILLISIBLE » au delai de 2 s du hub). E: reste gele.
INDEX = Path(os.environ.get("NOKIDO_VEILLE_INDEX") or "H:/nokido_veille_index.db")
# Priorite : le dump le plus FILTRE (v3 : substance + resumes) gagne ; v1 ne sert que pour un depot absent de v3.
# Archive v1 (dumps d'avant le filtre v3), lue en DERNIER : copie H: de E:/nokido_veille_dumps.
ARCHIVE_V1 = Path("H:/nokido_veille_dumps_v1")


def _dossiers_par_defaut() -> list:
    """Dossiers a indexer, du plus RECENT au plus ancien (construire garde le premier vu) : ceux que DECLARE
    l'interrupteur du registre (proprietaire des dumps, sandbox/veille_dumps.dir), dernier declare en tete, puis
    l'archive v1. Registre illisible : repli sur la liste H: connue, DIT."""
    try:
        try:
            from forge_veille_registre import dossiers_dumps
        except ImportError:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from forge_veille_registre import dossiers_dumps
        decl = [Path(d) for d in dossiers_dumps() if Path(d).name != "docs"]
    except Exception as exc:  # noqa: BLE001 - registre illisible : repli dit, jamais une liste vide
        print("[index-e] registre des dumps ILLISIBLE (%s) : repli sur la liste H: connue" % type(exc).__name__,
              flush=True)
        decl = [Path("H:/nokido_veille_dumps_v3_src_v1"), Path("H:/nokido_veille_dumps_v3"),
                Path("H:/nokido_veille_dumps")]
    return list(dict.fromkeys(list(reversed(decl)) + [ARCHIVE_V1]))


DOSSIERS = _dossiers_par_defaut()
_RE_REPO = re.compile(r"repo:\s*(https?://\S+)")


def _outils():
    try:
        from nokido_agent.tools.forge_gitingest_sdk_ingest import _blocs_fichiers_flux
        from nokido_agent.tools.forge_veille_intake_filter import depot_refuse
    except ImportError:  # lancement direct : tools/ est le dossier du script
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from forge_gitingest_sdk_ingest import _blocs_fichiers_flux
        from forge_veille_intake_filter import depot_refuse
    return _blocs_fichiers_flux, depot_refuse


def _ouvrir_index(index: Path) -> sqlite3.Connection:
    c = sqlite3.connect(str(index), timeout=60)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS veille_fts USING fts5(depot UNINDEXED, chemin UNINDEXED, texte, "
              "tokenize='unicode61 remove_diacritics 2')")
    c.execute("CREATE TABLE IF NOT EXISTS depots (nom TEXT PRIMARY KEY, url TEXT, dump TEXT, taille INTEGER, "
              "mtime REAL, fichiers INTEGER, indexe_le REAL)")
    return c


def construire(index: Path = INDEX, dossiers: list | None = None) -> dict:
    """Indexe chaque depot UNE fois, depuis son dump le plus filtre. Idempotent : un dump inchange est saute."""
    blocs, refuse = _outils()
    choisis: dict[str, Path] = {}
    refuses: list[str] = []
    for d in (dossiers or DOSSIERS):
        for f in sorted(Path(d).glob("gitingest_veille_*.txt")):
            nom = f.name[len("gitingest_veille_"):-len(".txt")]
            if refuse(nom):
                if nom not in refuses:
                    refuses.append(nom)
                continue
            choisis.setdefault(nom, f)
    c = _ouvrir_index(index)
    faits = sautes = fichiers_total = 0
    try:
        for nom, f in sorted(choisis.items()):
            st = f.stat()
            deja = c.execute("SELECT taille, mtime FROM depots WHERE nom = ?", (nom,)).fetchone()
            if deja and deja[0] == st.st_size and abs(deja[1] - st.st_mtime) < 1:
                sautes += 1
                continue
            url, n = None, 0
            c.execute("BEGIN")
            # 25/11 nuit (NR test_dump_modifie_se_reindexe_sans_transaction_imbriquee) : le DELETE vivait AVANT le
            # BEGIN ; sqlite3 ouvrait une transaction implicite et `BEGIN` levait (index arrete au 4e depot,
            # job_4b8e141a418c). Dans la transaction, la reindexation d'un depot est en plus atomique.
            if deja:  # dump modifie : reindexer ce depot (index hors de V:)
                c.execute("DELETE FROM veille_fts WHERE depot = ?", (nom,))
            for chemin, texte in blocs(f):
                if url is None:
                    m = _RE_REPO.search(texte[:400])
                    if m:
                        url = m.group(1).rstrip("/")
                        continue
                c.execute("INSERT INTO veille_fts (depot, chemin, texte) VALUES (?, ?, ?)", (nom, chemin, texte))
                n += 1
            c.execute("INSERT OR REPLACE INTO depots (nom, url, dump, taille, mtime, fichiers, indexe_le) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)", (nom, url, str(f), st.st_size, st.st_mtime, n, time.time()))
            c.execute("COMMIT")
            faits += 1
            fichiers_total += n
            print("[index-e] %-50s %6d fichiers" % (nom[:50], n), flush=True)
    finally:
        c.close()
    return {"depots": faits, "sautes": sautes, "fichiers": fichiers_total, "refuses": refuses, "index": str(index)}


def chercher(question: str, limit: int = 10, index: Path = INDEX, delai_s: float | None = None):
    """Resultats de l'index E: ; dict {etat: ILLISIBLE} si l'index est absent (E: non monte) -- jamais une liste vide.

    `delai_s` (17/11, branchement hub) : ORDER BY rank note TOUT ce qui matche (mots frequents sur 560 k fichiers =
    secondes) ; passe le delai, la requete est INTERROMPUE et rend ILLISIBLE (« delai »), jamais « 0 resultat »."""
    if not Path(index).exists():
        return {"etat": "ILLISIBLE", "raison": "index absent : %s (E: non monte ?)" % index}
    mots = [w for w in re.split(r"\W+", question or "") if len(w) > 3][:15]
    requete = " OR ".join('"%s"' % w for w in mots) or (question or "").strip()
    c = sqlite3.connect("file:%s?mode=ro" % Path(index).as_posix(), uri=True, timeout=30)
    if delai_s:
        fin = time.monotonic() + delai_s
        c.set_progress_handler(lambda: 1 if time.monotonic() > fin else 0, 20000)
    try:
        # 25/11 : la doc versionnee (docs/v1.14.7, v1.15.0, v1.15.1...) et traduite rend N fois le MEME extrait, qui
        # occupait tous les resultats (mesure : « crewai flow router listen », 3/3 identiques). On lit plus large
        # (x4, borne) et on rend chaque extrait une seule fois, par ordre de rang ; `doublons` dit combien sont fondus.
        lignes = c.execute(
            "SELECT f.depot, f.chemin, snippet(veille_fts, 2, '[', ']', ' ... ', 16), d.url FROM veille_fts f "
            "LEFT JOIN depots d ON d.nom = f.depot WHERE veille_fts MATCH ? ORDER BY rank LIMIT ?",
            (requete, min(int(limit) * 4, 200))).fetchall()
    except sqlite3.OperationalError as e:
        return {"etat": "ILLISIBLE", "raison": "delai %ss depasse" % delai_s if "interrupt" in str(e) else str(e)}
    finally:
        c.close()
    return fondre_doublons([{"depot": d, "chemin": ch, "extrait": ex, "url": u} for d, ch, ex, u in lignes], limit)


def fondre_doublons(resultats: list, limit: int) -> list:
    """Un extrait identique (meme depot, meme texte normalise) n'est rendu qu'UNE fois, au rang du premier ;
    les chemins fondus restent comptes dans `doublons`."""
    vus: dict = {}
    sortie: list = []
    for r in resultats:
        cle = (r.get("depot"), re.sub(r"\s+", " ", str(r.get("extrait") or "")).strip().lower())
        if cle in vus:
            vus[cle]["doublons"] = vus[cle].get("doublons", 0) + 1
            continue
        if len(sortie) >= int(limit):
            continue
        vus[cle] = r
        sortie.append(r)
    return sortie


def _chunk_id(source: str, texte: str) -> str:
    return hashlib.sha256((source + "|" + texte).encode("utf-8")).hexdigest()[:16]


def fiches_et_desactivation(index: Path = INDEX, conn=None) -> dict:
    """Une fiche par depot indexe dans V: (domaine `veille` = plein texte seul), puis desactivation des fragments du
    dump dans V: par plage EXACTE `gitingest_veille_<nom>.txt` (index idx_rag_source). Rien n'est supprime."""
    e = sqlite3.connect("file:%s?mode=ro" % Path(index).as_posix(), uri=True, timeout=30)
    depots = e.execute("SELECT nom, url, fichiers FROM depots ORDER BY nom").fetchall()
    e.close()

    def _op(c):
        fiches = desactives = 0
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        for nom, url, n in depots:
            source = "veille_e:%s" % nom
            texte = ("lien: %s\n# %s (veille, dump sur E:)\n%d fichiers indexes en plein texte SUR E: "
                     "(H:/nokido_veille_index.db).\nChercher : LAFORGE_PYTHON tools/forge_veille_index_e.py --cherche "
                     "\"<requete>\"\n[contenu complet NON rapatrie dans le RAG]" % (url or "(url inconnue)", nom, n or 0))
            # Garde de toute voie de tiers (owner 5/11) : `nom` et `url` viennent de l'en-tete du dump. Fiche refusee =
            # depot SAUTE en entier (pas de desactivation de ses fragments sans fiche qui les remplace).
            from nokido_agent.app.forge_prompt_guard import admis_a_l_ingestion
            if not admis_a_l_ingestion(source, texte):
                continue
            cid = _chunk_id(source, texte)
            if not c.execute("SELECT 1 FROM rag_chunks WHERE id = ?", (cid,)).fetchone():  # existence-verifiee
                c.execute("INSERT INTO rag_chunks (id, source, text, domain, created_at) VALUES (?, ?, ?, 'veille', ?)",
                          (cid, source, texte, now))
                # rag_fts : indexé par les triggers (docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md)
                fiches += 1
            plage = "gitingest_veille_%s.txt" % nom
            anciens = [r for r in c.execute(
                "SELECT rowid, id, text, source, domain, active FROM rag_chunks WHERE source >= ? AND source < ?",
                (plage, plage + "\uffff")).fetchall()
                if r[5] == 1 and (r[3] == plage or r[3].startswith(plage + "#"))]
            from nokido_agent.app.forge_rag_truth import entree_fts_presente
            for rowid, aid, t, s, d, _a in anciens:
                if entree_fts_presente(c, rowid):  # jamais de 'delete' FTS sur une ligne non indexee (corruption)
                    c.execute("INSERT INTO rag_chunks_fts(rag_chunks_fts, rowid, text, source, domain) "
                              "VALUES ('delete', ?, ?, ?, ?)", (rowid, t, s, d))
                c.execute("UPDATE rag_chunks SET active = 0, superseded_by = ? WHERE id = ?", (source, aid))
            desactives += len(anciens)
        return {"fiches": fiches, "desactives": desactives, "depots": len(depots)}

    if conn is not None:
        return _op(conn)
    sys.path[:0] = [str(ROOT / "app"), str(ROOT)]
    from forge_db_path import write_retry
    return write_retry(_op)


# ---------------------------------------------------------------------------------------------------------------------
# 06/12 (decision owner « fiches + vecteurs sur H: » ; NR test_fiches_veille_index_h_nr). Mesure job_72e66a7bb97b : les
# fiches promues, indexees par POST_COMMIT dans V: en domain mcp_result, tombaient en tier tool-output =
# REFUSED_BY_POLICY (forge_tier_guard) -> aucune fiche de veille trouvable en dense. Elles vivent ici, sur H:, a cote des
# dumps : lexical (fiches_fts, actives seules) + dense (vecteur par morceau). Une reindexation REMPLACE la version
# precedente (active=0, remplace_par=<sha12 nouveau>, jamais supprimee) : deux versions d'une fiche ne sont plus servies
# ensemble. Embedder indisponible = vecteur NULL (PENDING), dit ; vectoriser_fiches draine.
import math  # noqa: E402
import struct  # noqa: E402

MODELE_EMBED = "llama8099"


def _ouvrir_fiches(index: Path) -> sqlite3.Connection:
    c = sqlite3.connect(str(index), timeout=60)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS fiches_morceaux (id TEXT PRIMARY KEY, fiche TEXT NOT NULL, part INTEGER, "
              "sha12 TEXT, commit_sha TEXT, texte TEXT, vecteur BLOB, modele TEXT, indexe_le REAL, "
              "active INTEGER DEFAULT 1, remplace_par TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_fiches_actives ON fiches_morceaux(fiche, active)")
    c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS fiches_fts USING fts5(id UNINDEXED, fiche UNINDEXED, texte, "
              "tokenize='unicode61 remove_diacritics 2')")
    return c


def _embed_defaut(textes, timeout: float = 60.0) -> list:
    """Embedder local :8099 (meme appel que forge_veille_serving_audit) ; leve si aucun vecteur -- l'appelant dit PENDING."""
    for p in (str(ROOT / "app"), str(ROOT / "tools")):
        if p not in sys.path:
            sys.path.insert(0, p)
    from forge_embed_router import _llama8099_call  # noqa: PLC0415
    vecs = _llama8099_call(list(textes), timeout=timeout)
    if not vecs or len(vecs) != len(textes):
        raise RuntimeError("embedder :8099 : %d vecteur(s) pour %d texte(s)" % (len(vecs or []), len(textes)))
    return vecs


def _cle_fiche(nom: str) -> str:
    """Meme cle que reutilisation_fiches (forge_watch_agent) : le journal d'usage reconnait la fiche a son id."""
    return re.sub(r"[^\w-]", "_", "docs/veilles/" + nom)


def _morceaux(texte: str) -> list:
    """Tranches de 2000 car., pas de 1800 (le decoupage de POST_COMMIT), SANS plafond : une fiche est servie entiere."""
    return [texte[i:i + 2000] for i in range(0, len(texte), 1800)] or [texte]


def _blob(v) -> bytes:
    return struct.pack("<%df" % len(v), *[float(x) for x in v])


def _vecteur(b: bytes) -> list:
    return list(struct.unpack("<%df" % (len(b) // 4), b))


def indexer_fiche(nom: str, texte: str, commit: str = "", index: Path = INDEX, embed_fn=None) -> dict:
    """Indexe (ou re-indexe) une fiche promue sur H:. INDEXEE / DEJA_INDEXEE (meme empreinte active)."""
    nom = Path(nom).name
    texte = str(texte).replace("\r\n", "\n")
    sha = hashlib.sha256(texte.encode("utf-8")).hexdigest()[:12]
    c = _ouvrir_fiches(index)
    try:
        if c.execute("SELECT 1 FROM fiches_morceaux WHERE fiche = ? AND sha12 = ? AND active = 1 LIMIT 1",
                     (nom, sha)).fetchone():
            return {"etat": "DEJA_INDEXEE", "fiche": nom, "sha12": sha}
        parts = _morceaux(texte)
        vecs, cause = None, ""
        try:
            vecs = (embed_fn or _embed_defaut)(parts)
            if not vecs or len(vecs) != len(parts):
                vecs, cause = None, "embedder : %d vecteur(s) pour %d morceau(x)" % (len(vecs or []), len(parts))
        except Exception as exc:  # noqa: BLE001 - embedder indisponible : PENDING, DIT
            cause = "embedder indisponible (%s: %s)" % (type(exc).__name__, str(exc)[:120])
        anciens = [r[0] for r in c.execute("SELECT id FROM fiches_morceaux WHERE fiche = ? AND active = 1", (nom,))]
        now = time.time()
        with c:
            for aid in anciens:  # le FTS n'indexe que les actifs ; la ligne ancienne reste, marquee
                c.execute("DELETE FROM fiches_fts WHERE id = ?", (aid,))
                c.execute("UPDATE fiches_morceaux SET active = 0, remplace_par = ? WHERE id = ?", (sha, aid))
            for i, p in enumerate(parts):
                cid = "fiche_h_%s_p%d_%s" % (_cle_fiche(nom), i, sha)
                v = vecs[i] if vecs else None
                c.execute("INSERT OR REPLACE INTO fiches_morceaux (id, fiche, part, sha12, commit_sha, texte, vecteur, "
                          "modele, indexe_le, active, remplace_par) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, NULL)",
                          (cid, nom, i, sha, commit, p, _blob(v) if v else None, MODELE_EMBED if v else None, now))
                c.execute("INSERT INTO fiches_fts (id, fiche, texte) VALUES (?, ?, ?)", (cid, nom, p))
        return {"etat": "INDEXEE", "fiche": nom, "sha12": sha, "morceaux": len(parts),
                "vecteurs": len(parts) if vecs else 0, "vecteurs_cause": cause, "remplaces": len(anciens)}
    finally:
        c.close()


def etat_vectoriel_fiches(index: Path = INDEX) -> dict:
    """{AVAILABLE, PENDING} sur les morceaux ACTIFS ; index absent = {etat: ILLISIBLE}, jamais des zeros."""
    if not Path(index).exists():
        return {"etat": "ILLISIBLE", "raison": "index absent : %s" % index}
    c = _ouvrir_fiches(index)
    try:
        a, p = c.execute("SELECT SUM(vecteur IS NOT NULL), SUM(vecteur IS NULL) FROM fiches_morceaux "
                         "WHERE active = 1").fetchone()
    finally:
        c.close()
    return {"AVAILABLE": int(a or 0), "PENDING": int(p or 0)}


def vectoriser_fiches(index: Path = INDEX, embed_fn=None, limit: int = 200) -> dict:
    """Draine les morceaux ACTIFS sans vecteur. Embedder indisponible : 0 vectorise et la cause, jamais « fait »."""
    c = _ouvrir_fiches(index)
    try:
        lignes = c.execute("SELECT id, texte FROM fiches_morceaux WHERE active = 1 AND vecteur IS NULL LIMIT ?",
                           (int(limit),)).fetchall()
        if not lignes:
            return {"vectorises": 0, "restants": 0}
        try:
            vecs = (embed_fn or _embed_defaut)([t for _i, t in lignes])
        except Exception as exc:  # noqa: BLE001 - PENDING reste PENDING, DIT
            return {"vectorises": 0, "restants": len(lignes), "cause": "%s: %s" % (type(exc).__name__, str(exc)[:120])}
        with c:
            for (cid, _t), v in zip(lignes, vecs):
                c.execute("UPDATE fiches_morceaux SET vecteur = ?, modele = ? WHERE id = ?",
                          (_blob(v), MODELE_EMBED, cid))
        return {"vectorises": len(vecs), "restants": len(lignes) - len(vecs)}
    finally:
        c.close()


def chercher_fiches(question: str, limit: int = 5, index: Path = INDEX, delai_s: float | None = None,
                    embed_fn=None) -> dict:
    """Fiches de veille ACTIVES sur H: : lexical (fiches_fts) + dense (cosinus) si `embed_fn` est donne.
    {etat: MESUREE, dense: MESURE | NON_DEMANDE | ILLISIBLE <cause>, resultats: [...]} ; index absent = ILLISIBLE."""
    if not Path(index).exists():
        return {"etat": "ILLISIBLE", "raison": "index absent : %s" % index}
    mots = [w for w in re.split(r"\W+", question or "") if len(w) > 3][:15]
    requete = " OR ".join('"%s"' % w for w in mots) or '"%s"' % (question or "").strip().replace('"', "")
    c = sqlite3.connect("file:%s?mode=ro" % Path(index).as_posix(), uri=True, timeout=30)
    if delai_s:
        fin = time.monotonic() + delai_s
        c.set_progress_handler(lambda: 1 if time.monotonic() > fin else 0, 20000)
    rang: dict = {}
    infos: dict = {}
    dense = "NON_DEMANDE"
    try:
        try:
            lex = c.execute("SELECT f.id, m.fiche, m.part, m.texte FROM fiches_fts f JOIN fiches_morceaux m "
                            "ON m.id = f.id WHERE fiches_fts MATCH ? AND m.active = 1 ORDER BY rank LIMIT ?",
                            (requete, int(limit) * 2)).fetchall()
        except sqlite3.OperationalError as e:
            return {"etat": "ILLISIBLE", "raison": "delai %ss depasse" % delai_s if "interrupt" in str(e) else str(e)}
        for r, (cid, fi, pa, tx) in enumerate(lex):
            rang.setdefault(cid, {})["lexical"] = r
            infos[cid] = (fi, pa, tx)
        if embed_fn is not None:
            try:
                q = embed_fn([question])[0]
                nq = math.sqrt(sum(x * x for x in q)) or 1.0
                notes = []
                for cid, fi, pa, tx, b in c.execute("SELECT id, fiche, part, texte, vecteur FROM fiches_morceaux "
                                                    "WHERE active = 1 AND vecteur IS NOT NULL"):
                    v = _vecteur(b)
                    nv = math.sqrt(sum(x * x for x in v)) or 1.0
                    notes.append((sum(a * b2 for a, b2 in zip(q, v)) / (nq * nv), cid, fi, pa, tx))
                notes.sort(reverse=True)
                for r, (_s, cid, fi, pa, tx) in enumerate(notes[:int(limit) * 2]):
                    rang.setdefault(cid, {})["dense"] = r
                    infos[cid] = (fi, pa, tx)
                dense = "MESURE"
            except Exception as exc:  # noqa: BLE001 - dense ILLISIBLE, le lexical sert quand meme
                dense = "ILLISIBLE %s: %s" % (type(exc).__name__, str(exc)[:80])
    finally:
        c.close()
    # fusion par rangs reciproques (RRF, k=60) : un morceau trouve par les deux canaux passe devant
    res = sorted(({"id": cid, "fiche": infos[cid][0], "part": infos[cid][1], "extrait": infos[cid][2][:400],
                   "canaux": sorted(rg), "score": sum(1.0 / (60 + x) for x in rg.values())}
                  for cid, rg in rang.items()), key=lambda d: -d["score"])
    return {"etat": "MESUREE", "dense": dense, "resultats": res[:int(limit)]}


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--construire", action="store_true")
    ap.add_argument("--cherche", default=None)
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--fiches", action="store_true")
    a = ap.parse_args(argv)
    if a.construire:
        print(json.dumps(construire(), ensure_ascii=False, indent=2), flush=True)
    if a.cherche:
        print(json.dumps(chercher(a.cherche, a.limit), ensure_ascii=False, indent=2), flush=True)
    if a.fiches:
        print(json.dumps(fiches_et_desactivation(), ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
