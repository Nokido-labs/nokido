"""
tools/forge_embed_auto_trigger.py — Daemon: watches for NULL-embedding RAG chunks,
auto-embeds via forge_embed_router (:8099 BGE-M3 GGUF + cascade), heartbeat sandbox/.
Migré 2026-06-09 : ZMQ brain_worker :5557 (DISABLED OOM 2026-06-03) -> embed_batch_fast.
"""

import json
import logging
import sqlite3
import struct as _struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nokido_agent.tools.forge_tier_policy import HOT_TIER_SQL, hot_tier_clause  # noqa: F401 (HOT_TIER_SQL = repli)
from nokido_agent.app.forge_embed_router import embed_batch_fast

try:
    import zmq  # legacy _zmq_embed_batch (fallback historique, non appelé)
except ImportError:
    zmq = None

try:
    from tqdm import tqdm
except ImportError:
    tqdm = lambda x, **kw: x

LAFORGE_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = LAFORGE_ROOT / "RAG" / "embeddings.db"
HEARTBEAT_PATH = LAFORGE_ROOT / "sandbox" / "embed_auto_trigger.heartbeat"
ZMQ_ADDR = "tcp://localhost:5557"
POLL_INTERVAL = 5
BATCH_SIZE = 512

# GARDE RAM AVEC HYSTERESIS (2026-09-06). Le drain n'en avait AUCUNE : il vectorisait
# a plein regime quelle que soit la charge, et c'est ce qui a fait ecarter le pilier
# local le 2026-09-01 (machine a 98 %). Mesure du jour, embedder borne : 15,6 chunks/s
# et un RSS qui plafonne a ~2,5 Go -- le drain PEUT donc tourner, a condition de se
# taire quand la machine est chargee. Deux seuils, jamais un seul : avec un seuil
# unique, le drain repart des qu'il repasse d'un dixieme de point sous la barre et
# pompe. Les valeurs viennent de `forge_physiology` (HIGH 85 / RELEASE 75), la meme
# echelle que les episodes de stress mesures ailleurs -- ne pas en inventer d'autres.
try:  # les seuils du corps priment ; le repli est DIT, jamais silencieux
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from nokido_agent.tools.forge_physiology import HIGH as RAM_PAUSE, RELEASE as RAM_REPRISE  # type: ignore
except Exception as _e_seuils:  # noqa: BLE001
    RAM_PAUSE, RAM_REPRISE = 85.0, 75.0
    print(f"[embed_auto_trigger] seuils forge_physiology illisibles ({_e_seuils!r}) "
          f"-> repli 85/75", flush=True)


def _secondes_avant_reset_quota() -> float:
    """Secondes avant le prochain rechargement du quota Cloudflare (00:00 UTC).

    Mesure 2026-09-06 : le quota gratuit vaut **27 100 chunks** quand on appelle EN LOT
    de 50 (812 caracteres par chunk en moyenne, 72 chunks/s) -- contre 3 631 mesures le
    2026-08-03 en appels unitaires. Ce n'est donc pas le quota qui avait change, c'est
    la FORME de l'appel. Une fois epuise, marteler l'API ne sert a rien : on dort
    jusqu'au rechargement plutot que de bruler des requetes en pure perte.
    """
    import datetime as _dt

    maintenant = _dt.datetime.now(_dt.timezone.utc)
    demain = (maintenant + _dt.timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
    return max(60.0, (demain - maintenant).total_seconds())


def _quota_epuise(stats: dict) -> bool:
    """La passe a-t-elle echoue faute de quota (et non pour une autre raison) ?

    On ne devine pas : la cascade journalise la cause exacte, et seule une passe qui
    n'ecrit RIEN en ayant des erreurs est candidate. Une passe partielle continue.
    """
    if stats.get("embedded"):
        return False
    return bool(stats.get("errors")) and _DERNIER_MOTIF_QUOTA[0]


_DERNIER_MOTIF_QUOTA = [False]


class _EcouteQuota(logging.Handler):
    """Ecoute les avertissements du routeur pour reconnaitre un quota epuise."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            m = record.getMessage().lower()
        except Exception:  # noqa: BLE001
            return
        if "neuron" in m or "quota" in m or " 429" in m:
            _DERNIER_MOTIF_QUOTA[0] = True


def _ram_pct() -> float:
    """RAM machine, ou -1.0 si ILLISIBLE (jamais 0 : un capteur muet ne doit pas se
    lire comme « machine au repos », ce serait un feu vert fabrique)."""
    try:
        import psutil

        return float(psutil.virtual_memory().percent)
    except Exception as e:  # noqa: BLE001
        print(f"[embed_auto_trigger] RAM illisible ({e!r})", flush=True)
        return -1.0
SUB_BATCH = 64  # texts per brain_worker submit — 64 optimal DIRECTML unified memory


def _zmq_embed_batch(texts: list) -> list:
    """Submit texts in sub-batches — socket ZMQ REQ FRAIS par sub-batch.

    Un socket REQ reutilise se wedge irreversiblement sur timeout (lockstep
    strict : send doit etre suivi de recv). Le drain ne restaure pas l'etat ;
    pire, le cascade finit par wedger aussi le REP de brain_worker. Socket
    frais + close() par sub-batch = robuste (pattern valide en test direct)."""
    import msgpack

    all_vecs = []
    for i in range(0, len(texts), SUB_BATCH):
        chunk = texts[i : i + SUB_BATCH]
        ctx = zmq.Context()
        sock = ctx.socket(zmq.REQ)
        sock.setsockopt(zmq.LINGER, 0)
        sock.connect(ZMQ_ADDR)
        try:
            sock.send(
                msgpack.packb({"cmd": "submit", "type": "embed", "texts": chunk}, use_bin_type=True)
            )
            if not sock.poll(20_000):
                raise TimeoutError(f"submit timeout on sub-batch {i // SUB_BATCH}")
            rep = msgpack.unpackb(sock.recv(), raw=False)
            if not rep.get("ok"):
                raise RuntimeError(rep.get("error", "submit failed"))
            task_id = rep["task_id"]
            for _ in range(240):  # max 2min per sub-batch
                sock.send(msgpack.packb({"cmd": "check", "task_id": task_id}, use_bin_type=True))
                if not sock.poll(60_000):
                    # REP single-thread de brain_worker est starve par le
                    # TaskWorker ML (GIL) sous charge soutenue : un embed
                    # 64-textes ~16.5s. Tolerance large au lieu d'abandonner.
                    raise TimeoutError("check timeout (60s)")
                res = msgpack.unpackb(sock.recv(), raw=False)
                status = res.get("status", "pending")
                if status == "completed":
                    data = res.get("data")
                    if isinstance(data, dict):
                        all_vecs.extend(data.get("vecs", []))
                    elif isinstance(data, list):
                        all_vecs.extend(data)
                    break
                elif status == "error":
                    raise RuntimeError(res.get("error", "embed error"))
                time.sleep(0.5)
            else:
                raise TimeoutError(f"sub-batch {i // SUB_BATCH} never completed")
        finally:
            sock.close()
            ctx.term()
    return all_vecs


def _save_heartbeat(stats: dict):
    # CHEMIN CANONIQUE UNIQUE (`forge_heartbeat.beat_daemon`) : il pose `ts` et `pid`.
    # L'ancienne version ecrivait sans aucun garde — une erreur disque y remontait
    # jusqu'a l'appelant, alors qu'un pouls ne doit jamais tuer son porteur.
    from nokido_agent.app.forge_heartbeat import beat_daemon

    beat_daemon("embed_auto_trigger", **stats)


CAMPAGNE_BATTEMENT = LAFORGE_ROOT / "sandbox" / "modal_campagne.heartbeat"
CAMPAGNE_FRAICHE_S = 180


def campagne_cloud_active() -> bool:
    """Une campagne d'embeddings CLOUD bat-elle en ce moment ?

    Mesure 2026-09-01 : la campagne Modal et ce drain vectorisent la MEME file.
    Lances ensemble, ils se disputent l'unique writer SQLite -- la campagne est
    morte a 11 776/200 868 sur `database is locked`, et le GPU distant DEJA PAYE
    pour ce lot a ete perdu. Pire, ce drain reclame `embed.wanted` des qu'il ne
    trouve pas :8099, si bien que le keeper rallumait 12 Go d'embedder local
    pendant que Modal faisait deja le travail, 26 fois plus vite.

    La regulation appartient au CORPS, pas au client : personne ne doit avoir a
    eteindre un service a la main pour faire de la place. Ce drain s'efface donc
    de lui-meme tant qu'une campagne cloud bat, et surtout NE RECLAME PAS
    l'embedder local pendant ce temps.

    Un battement PERIME (> CAMPAGNE_FRAICHE_S) ne retient rien : une campagne
    morte ne doit pas geler le drain pour toujours. Illisible = absent, mais on
    le DIT plutot que de le confondre avec « pas de campagne ».
    """
    try:
        d = json.loads(CAMPAGNE_BATTEMENT.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except Exception as exc:  # noqa: BLE001
        print("[campagne] battement ILLISIBLE (%s) -- drain poursuit"
              % type(exc).__name__, flush=True)
        return False
    if d.get("fini"):
        return False
    # 19/11 : le battement porte un ts EPOCH ou ISO (mode drain local de la campagne, 17/11). Un float() nu
    # levait ValueError a la passe 1 -> « arret volontaire », que le keeper lisait « dette resorbee » :
    # 705 502 chunks figes, :8099 allume pour rien. Meme semantique que forge_embed_router._campagne_cloud_bat :
    # illisible = la campagne ne couvre rien, et on le DIT.
    brut = d.get("ts") or 0
    try:
        ts = float(brut)
    except (TypeError, ValueError):
        try:
            from datetime import datetime as _dt

            ts = _dt.fromisoformat(str(brut).replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError):
            print("[campagne] ts de battement ILLISIBLE (%r) -- drain poursuit" % (brut,), flush=True)
            return False
    return (time.time() - ts) < CAMPAGNE_FRAICHE_S


# SONDAGE ECONOME (mesure 2026-11-24, job_593e21d648a6) : un sondage VIDE relisait 459 Mo (117 509 pages
# de 4 Ko) en 0,3 s, toutes les 5 s -> 92 Mo/s en continu, ~7,9 To/jour relus depuis le cache. Le plan est
# pourtant indexe (idx_emb_null_origin, origin=?) : l'index partiel ne couvre PAS le filtre `domain` du tier
# chaud, donc chaque fragment FROID sans vecteur (docsets *_docs, veille, ext_repo : exclus pour toujours)
# est relu dans la TABLE a chaque passe. Tant qu'aucune ligne n'a ete inseree (MAX(rowid) inchange, O(log n))
# depuis le dernier sondage vide, ce sondage rendrait encore 0 : on le saute. Filet SONDAGE_FORCE_S : une
# remise a NULL par UPDATE ne change pas le rowid. Rowid illisible -> on sonde (UNKNOWN n'est pas NO).
SONDAGE_FORCE_S = 600.0
_ETAT_SONDAGE = {"rowid_vide": None, "t_vide": 0.0}


def _max_rowid():
    """MAX(rowid) de rag_chunks (descente de l'arbre, quelques pages), ou None si illisible."""
    try:
        if not Path(DB_PATH).exists():
            return None
        conn = sqlite3.connect("file:%s?mode=ro" % Path(DB_PATH).as_posix(), uri=True, timeout=30)
        try:
            return conn.execute("SELECT MAX(rowid) FROM rag_chunks").fetchone()[0]
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 - muet-ok : None = on sonde comme avant
        return None


def sondage_utile(max_rowid, maintenant, etat=_ETAT_SONDAGE) -> bool:
    """Vrai si le SELECT couteux de run_pass peut rendre une ligne nouvelle."""
    if max_rowid is None or etat["rowid_vide"] is None or max_rowid != etat["rowid_vide"]:
        return True
    return (maintenant - etat["t_vide"]) >= SONDAGE_FORCE_S


def noter_sondage(stats, max_rowid, maintenant, etat=_ETAT_SONDAGE) -> None:
    """Memorise un sondage VIDE (rowid lu AVANT la passe) ; une passe productive efface la memoire."""
    if stats.get("embedded") or stats.get("errors") or stats.get("quarantined") or max_rowid is None:
        etat["rowid_vide"] = None
    else:
        etat["rowid_vide"], etat["t_vide"] = max_rowid, maintenant


def run_pass() -> dict:
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    try:
        # SELECTION INDEXABLE (mesure 2026-07-25 : 1,07 s -> 0,00 s sur 707 940 lignes).
        # Deux freins levés :
        #   1. le CASE inline recalculait l'origine PAR LIGNE et rejetait ainsi 138 000
        #      chunks FROIDS un par un, a CHAQUE passe -> `hot_tier_clause` lit la
        #      colonne GENERATED `origin`, strictement equivalente et indexee ;
        #   2. `ORDER BY rowid` forcait le parcours de la table et annulait l'index
        #      partiel `idx_emb_null_origin`. Il n'assurait PAS la progression : celle-ci
        #      vient de ce qu'un chunk embedde QUITTE le set `embedding IS NULL`, et
        #      qu'un chunk non-embeddable est mis en quarantaine (plus bas) donc en sort
        #      aussi. Sans lui, l'anti-stall reste entier.
        # C'est ce cout de selection, et non l'embedding (0,16 s/chunk), qui dominait :
        # ~3,5 min par passe de 512 contre 82 s de calcul reel.
        rows = conn.execute(
            f"SELECT id, text FROM rag_chunks WHERE embedding IS NULL "
            f"AND {hot_tier_clause(conn)} LIMIT ?",
            (BATCH_SIZE,),
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return {"embedded": 0, "errors": 0}

    ids = [r[0] for r in rows]
    texts = [r[1] or "" for r in rows]

    t0 = time.time()
    try:
        vecs = embed_batch_fast(texts, ids=ids)  # ids : registre des tronques (voie longue, 18/10)
    except Exception as e:
        print(f"[ERROR] batch embed failed: {e}", flush=True)
        return {"embedded": 0, "errors": len(rows)}

    if not vecs or len(vecs) != len(rows):
        print(f"[WARN] got {len(vecs)} vecs for {len(rows)} chunks")
        return {"embedded": 0, "errors": len(rows)}

    # AUTOCOMMIT OBLIGATOIRE ICI — mesure 2026-07-26.
    # `sqlite3.connect()` nu ouvre une transaction IMPLICITE au premier UPDATE et la
    # garde jusqu'au commit final. Or la boucle ci-dessous rappelle `embed_batch_fast`
    # (GPU, ~0,16 s/chunk, davantage sur un retry solo) POUR CHAQUE chunk en echec :
    # le verrou d'ecriture etait donc tenu pendant tous ces calculs. Consequence
    # mesuree ce jour : une veille voisine s'est vu refuser son ingestion apres 6
    # tentatives de write_retry — « un voisin tient une transaction trop longue » —
    # et 223 325 chars de matiere ont ete detruits. Ce n'etait PAS la veille qui etait
    # fautive (forge_watch_agent._get_conn utilise open_writer depuis le 25/07) : c'est
    # ce demon, qui draine en continu et tient le verrou en calculant.
    # Avec `open_writer` (isolation_level=None + WAL + busy_timeout), chaque UPDATE
    # valide seul et le verrou est RELACHE pendant les appels d'embedding.
    try:
        from nokido_agent.app.forge_db_path import open_writer

        conn2 = open_writer(timeout=30.0)
    except Exception:  # noqa: BLE001
        conn2 = sqlite3.connect(str(DB_PATH), timeout=30, isolation_level=None)
        conn2.execute("PRAGMA journal_mode=WAL")
        conn2.execute("PRAGMA busy_timeout=15000")
    embedded = errors = quarantined = 0
    _ph = None  # embedding placeholder (quarantaine), calcule a la demande
    try:
        for chunk_id, vec, ctext in tqdm(zip(ids, vecs, texts), total=len(ids), desc="saving", unit="chunk"):
            if not vec:
                # Microglie anti-stall : un batch peut echouer pour CE chunk a cause d'un
                # chunk poison qui contamine tout le batch. Retry SOLO tronque ; si toujours
                # vide -> quarantaine (sort du set NULL) pour que ORDER BY rowid AVANCE au
                # lieu de re-selectionner le meme poison a chaque passe (stall infini).
                rv = embed_batch_fast([(ctext or "")[:2000]])
                vec = rv[0] if rv and rv[0] else None
                if not vec:
                    if _ph is None:
                        _p = embed_batch_fast(["[chunk non-embeddable mis en quarantaine]"])
                        _ph = _p[0] if _p and _p[0] else None
                    if _ph:
                        conn2.execute(
                            "UPDATE rag_chunks SET embedding=?, domain='quarantine_unembeddable' WHERE id=?",
                            (_struct.pack("1024f", *_ph), chunk_id),
                        )
                        quarantined += 1
                    else:
                        errors += 1
                    continue
            cur = conn2.execute(
                "UPDATE rag_chunks SET embedding=? WHERE id=?",
                (_struct.pack("1024f", *vec), chunk_id),
            )
            if cur.rowcount == 1:
                embedded += 1
            else:
                # FAUX-VERT MESURE 2026-08-20 : 307 lignes portaient `id IS NULL`
                # (ingest vendor_cli du 31/07 sans id explicite, cf regle d'or #3).
                # `WHERE id = NULL` ne matche RIEN et ne leve RIEN -> `embedded`
                # comptait 307, le disque 0, et la passe suivante re-selectionnait
                # les memes lignes : boucle infinie ~1 passe/21 s, iGPU + SQLite
                # de 16,6 Go sollicites en permanence. Le rowcount est la SEULE
                # preuve d'application ; le compteur seul est un faux-vert.
                errors += 1
                print(f"[no-op] UPDATE 0 ligne pour id={chunk_id!r}", flush=True)
        conn2.commit()
    finally:
        conn2.close()

    elapsed = time.time() - t0
    return {
        "embedded": embedded,
        "errors": errors,
        "quarantined": quarantined,
        "avg_latency_s": round(elapsed / max(embedded, 1), 3),
    }


# ── VOIE KAGGLE (owner 08/12 : « vectorisation Kaggle sur besoin, import auto si porte verte ») ───────────────────
POLITIQUE_VECTORISATION = LAFORGE_ROOT / "sandbox" / "vectorisation_deportee.json"
DOSSIER_CAMPAGNES = LAFORGE_ROOT / "sandbox" / "workspace" / "kaggle" / "campagnes"
KAGGLE_LOT_DEFAUT = 20_000  # env KAGGLE_BATCH
KAGGLE_LOT_REDUIT = 2_000  # quota GPU illisible
QUOTA_MIN_S = 600.0
LOT_MIN = 24  # sous GATE_N // 2 comparaisons, la porte s'abstient toujours
# Delai avant la campagne suivante, par issue : un echec ou une quarantaine ne se rejoue pas en boucle.
PAUSES_S = {"COMPLETE": 600, "VIDE": 600, "FAILED": 3600, "REFUS": 3600, "QUOTA_EPUISE": 6 * 3600,
            "QUARANTAINE": 24 * 3600}
ORIGINES_PRIVEES = ("conversation", "laforge-memory", "laforge-code")
SQL_LOT = ("SELECT id, text, source, domain FROM rag_chunks INDEXED BY idx_embedding_null "
           "WHERE embedding IS NULL AND id > ? ORDER BY id LIMIT ?")


def lire_politique() -> tuple:
    """(etat, detail) : KAGGLE | AUCUNE | AUTRE | ILLISIBLE. Seul KAGGLE autorise un envoi vers le cloud."""
    try:
        d = json.loads(Path(POLITIQUE_VECTORISATION).read_text(encoding="utf-8"))
        vers = str(d["vers"])
    except FileNotFoundError:
        return "AUCUNE", "fichier de politique absent"
    except (OSError, ValueError, KeyError, TypeError) as e:
        return "ILLISIBLE", type(e).__name__
    return ("KAGGLE" if vers == "kaggle" else "AUTRE"), vers


def besoin_vectorisation() -> bool:
    """TSH_VECTORIZATION relachee ; si elle est ILLISIBLE, au moins un fragment du tier CHAUD en attente.
    Les fragments froids restent NULL pour toujours : les compter ouvrirait le besoin en permanence."""
    try:
        from nokido_agent.app.forge_endocrine import read

        return read("TSH_VECTORIZATION") > 0
    except Exception as e:  # noqa: BLE001
        print(f"[campagne] TSH illisible ({type(e).__name__}) -- sonde du backlog", flush=True)
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % Path(DB_PATH).as_posix(), uri=True, timeout=30)
        try:
            return bool(conn.execute("SELECT id FROM rag_chunks WHERE embedding IS NULL AND %s LIMIT 1"
                                     % hot_tier_clause(conn)).fetchone())
        finally:
            conn.close()
    except sqlite3.Error as e:
        print(f"[campagne] backlog ILLISIBLE ({e}) -- aucune campagne", flush=True)
        return False


def plan_refuse(details: list) -> bool:
    """Un balayage de rag_chunks qui ne passe pas par idx_embedding_null est refuse."""
    return any(d.startswith("SCAN rag_chunks") and "idx_embedding_null" not in d for d in details)


def _selectionner(conn, curseur: str, n: int, trace: list = None) -> list:
    plan = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + SQL_LOT, (curseur, n))]
    if trace is not None:
        trace[:] = plan
    if plan_refuse(plan):
        raise sqlite3.OperationalError("plan refuse (idx_embedding_null non utilise) : %s" % plan)
    return conn.execute(SQL_LOT, (curseur, n)).fetchall()


def _encore_vides(base, ids: list) -> int:
    conn = sqlite3.connect("file:%s?mode=ro" % Path(base).as_posix(), uri=True, timeout=60)
    try:
        n = 0
        for i in range(0, len(ids), 500):
            bloc = ids[i : i + 500]
            n += len(conn.execute("SELECT id FROM rag_chunks WHERE embedding IS NULL AND id IN (%s)"
                                  % ",".join("?" * len(bloc)), bloc).fetchall())
        return n
    finally:
        conn.close()


def _filtrer_membrane(rows: list, pre_flight) -> tuple:
    """(lot, exclus, hors_tier). Provenance PUBLIQUE (listes existantes), tier CHAUD (forge_tier_policy : le
    froid ne se vectorise nulle part) ET pare-feu d'accord. Tout doute (exception, refus) exclut."""
    from nokido_agent.app.forge_sovereign_membrane import DOMAINES_PUBLICS
    from nokido_agent.tools.forge_kaggle_embed_export import PUBLIC_DOMAINS
    from nokido_agent.tools.forge_tier_policy import derive_origin, is_hot_tier

    publics = set(DOMAINES_PUBLICS) | set(PUBLIC_DOMAINS)
    lot, exclus, hors_tier = [], 0, 0
    for cid, texte, source, domaine in rows:
        try:
            public = domaine in publics and derive_origin(source, domaine) not in ORIGINES_PRIVEES
            if public and not is_hot_tier(source, domaine):
                hors_tier += 1
                continue
            admis = bool(texte) and public and pre_flight(texte).ok
        except Exception as e:  # noqa: BLE001
            print(f"[campagne] membrane en panne sur {cid!r} ({type(e).__name__}) -- exclu", flush=True)
            admis = False
        if admis:
            lot.append({"id": cid, "text": texte})
        else:
            exclus += 1
    return lot, exclus, hors_tier


# Source du notebook : celle du pilote 02/12, le lot lu depuis le dataset prive au lieu d'etre inclus en base64.
NOTEBOOK_BGE_M3 = '''import glob, gzip, json, time
import numpy as np
import torch
from sentence_transformers import SentenceTransformer

f = sorted(glob.glob("/kaggle/input/**/lot.jsonl*", recursive=True))[0]
rows = [json.loads(l) for l in (gzip.open if f.endswith(".gz") else open)(f, "rt", encoding="utf-8") if l.strip()]
gpus = [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]
m = SentenceTransformer("BAAI/bge-m3", device="cuda:0" if gpus else "cpu")
if gpus:
    m.half()
t0 = time.time()
vecs = m.encode([r["text"] for r in rows], batch_size=32, normalize_embeddings=True, convert_to_numpy=True)
np.savez("/kaggle/working/vecs_00.npz", ids=np.array([r["id"] for r in rows]), vecs=vecs.astype(np.float16))
json.dump({"fragments": len(rows), "secondes_encodage": round(time.time() - t0, 2), "gpus": gpus},
          open("/kaggle/working/bilan.json", "w"))
'''


def _calcul_kaggle(lot: Path, sortie: Path, attente_max_s: float = 2 * 3600) -> None:
    """Dataset PRIVE du lot + notebook bge-m3 prive (SDK, comme kaggle_push.py). Leve sur tout echec."""
    import os

    from kaggle import KaggleApi

    api = KaggleApi()
    api.authenticate()
    qui = os.environ.get("KAGGLE_USERNAME") or api.get_config_value("username")
    if not qui:
        raise RuntimeError("identifiant Kaggle inconnu (KAGGLE_USERNAME)")
    slug = "nokido-lot-" + lot.parent.parent.name.replace("_", "-")
    jeu, noyau = f"{qui}/{slug}", f"{qui}/nokido-campagne-bge-m3"
    (lot.parent / "dataset-metadata.json").write_text(
        json.dumps({"title": slug, "id": jeu, "licenses": [{"name": "other"}]}), encoding="utf-8")
    api.dataset_create_new(folder=str(lot.parent), public=False, convert_to_csv=False)
    fin = time.time() + attente_max_s
    while "ready" not in str(api.dataset_status(jeu)).lower():
        if time.time() > fin:
            raise TimeoutError("dataset jamais pret")
        time.sleep(15)
    code = lot.parent.parent / "noyau"
    code.mkdir(exist_ok=True)
    (code / "bge_m3.py").write_text(NOTEBOOK_BGE_M3, encoding="utf-8")
    (code / "kernel-metadata.json").write_text(json.dumps({
        "id": noyau, "title": "nokido-campagne-bge-m3", "code_file": "bge_m3.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "dataset_sources": [jeu], "competition_sources": [], "kernel_sources": []}), encoding="utf-8")
    api.kernels_push(folder=str(code))
    while True:
        time.sleep(60)  # d'abord attendre : juste apres le push, le statut peut etre celui de la version d'avant
        etat = api.kernels_status(noyau)
        etat = str(getattr(etat, "status", etat)).lower()
        if "complete" in etat:
            break
        if "error" in etat or "cancel" in etat:
            raise RuntimeError("session Kaggle : " + etat)
        if time.time() > fin:
            raise TimeoutError("session Kaggle sans fin (%s)" % etat)
    sortie.mkdir(parents=True, exist_ok=True)
    api.kernels_output(noyau, path=str(sortie))


def _quota_gpu_s():
    """Secondes GPU restantes cette semaine, ou None si ILLISIBLE."""
    try:
        from nokido_agent.app.forge_kaggle_bridge import _mcp_appel_enveloppe

        res, err = _mcp_appel_enveloppe("get_accelerator_quota", {})
        if err:
            raise RuntimeError(err)
        q = res.get("gpu_quota") or res["gpuQuota"]

        def _s(a, b):
            return float(str(q.get(a, q.get(b))).rstrip("s"))

        return (_s("total_time_allowed", "totalTimeAllowed") - _s("time_used", "timeUsed")
                - _s("time_reserved", "timeReserved"))
    except Exception as e:  # noqa: BLE001
        print(f"[campagne] quota GPU illisible ({type(e).__name__}: {str(e)[:120]})", flush=True)
        return None


def _importer_porte(dossier: Path, lot: Path = None) -> tuple:
    """(rc, sortie) de l'import gate : 0 ecrit, 3 porte rouge, 2 abstention. Avec `lot` : porte en MESURE SEULE."""
    import subprocess

    mesure = ["--mesure-seule", "--lot", str(lot)] if lot else []
    p = subprocess.run([sys.executable, str(LAFORGE_ROOT / "tools" / "forge_kaggle_embed_import.py"),
                        "--in-dir", str(dossier), *mesure], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=3600)
    return p.returncode, p.stdout + p.stderr[-2000:]


def _ordre_tray(texte: str, raison: str) -> None:
    """Commande deposee au tray : persistee sur disque, donc visible meme depuis un autre processus que le hub."""
    import asyncio

    from nokido_agent.app.forge_ordres_bureau import demander_ordre

    r = asyncio.run(demander_ordre("embed_auto_trigger", "commande-deposer", raison=raison, texte=texte))
    if r.get("commande") is None:
        raise RuntimeError(str(r.get("raison") or r))


def _ids_des_vecteurs(dossier: Path) -> list:
    import numpy as np

    ids = []
    for f in sorted(Path(dossier).glob("vecs_*.npz")):
        with np.load(f, allow_pickle=False) as z:
            ids.extend(str(i) for i in z["ids"])
    return ids


def _pare_feu():
    from nokido_agent.app.forge_semantic_firewall import SemanticFirewall

    mur = SemanticFirewall()
    return lambda texte: mur.pre_flight(texte, ring=3, provider="kaggle")


def _lire_etat() -> dict:
    try:
        return json.loads((Path(DOSSIER_CAMPAGNES) / "etat.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _battre_campagne(fini: bool, **champs) -> None:
    CAMPAGNE_BATTEMENT.parent.mkdir(parents=True, exist_ok=True)
    CAMPAGNE_BATTEMENT.write_text(json.dumps({"ts": time.time(), "fini": fini, "voie": "kaggle", **champs}),
                                  encoding="utf-8")


def campagne_kaggle(base=None, calcul=None, importer=None, quota=None, ordre=None, pre_flight=None,
                    ids_sortie=None, mesure_seule: bool = False, curseur_depart: str = None) -> dict:
    """UNE campagne : selection, membrane, push, calcul, porte, import. Rend le bilan, aussi ecrit sur disque.

    `mesure_seule` : lot <= KAGGLE_LOT_REDUIT, porte jouee sur les textes du lot, AUCUN import, aucun ordre tray,
    etat.json intact (ni curseur ni pause)."""
    import gzip
    import os
    import threading

    if campagne_cloud_active():
        return {"statut": "OCCUPE", "motif": "une campagne bat deja"}
    base = Path(base or DB_PATH)
    stamp = time.strftime("%Y%m%d_%H%M%S") + "_%03d" % (time.time_ns() // 1_000_000 % 1000)
    dossier = Path(DOSSIER_CAMPAGNES) / stamp
    dossier.mkdir(parents=True, exist_ok=True)
    _battre_campagne(False, campagne=stamp)
    stop = threading.Event()

    def _pouls():
        while not stop.wait(CAMPAGNE_FRAICHE_S / 3):
            _battre_campagne(False, campagne=stamp)

    pouls = threading.Thread(target=_pouls, daemon=True)
    pouls.start()
    bilan = {"statut": "FAILED", "dossier": str(dossier), "exclus_membrane": 0, "ecrits": 0, "ignores": 0}
    curseur_suivant = None

    def _journal(etape, **champs):
        with open(dossier / "journal.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.time(), "etape": etape, **champs}, ensure_ascii=False) + "\n")
        print(f"[campagne {stamp}] {etape} {champs}", flush=True)

    try:
        reste = (quota or _quota_gpu_s)()
        n = int(os.environ.get("KAGGLE_BATCH") or KAGGLE_LOT_DEFAUT)
        if reste is None or mesure_seule:
            n = min(n, KAGGLE_LOT_REDUIT)
        bilan["quota"] = "ILLISIBLE" if reste is None else reste
        if reste is not None and reste < QUOTA_MIN_S:
            bilan.update(statut="QUOTA_EPUISE", motif="quota GPU restant %.0f s" % reste)
            return bilan

        curseur = str(_lire_etat().get("curseur") or "") if curseur_depart is None else curseur_depart
        plan = []
        try:
            conn = sqlite3.connect("file:%s?mode=ro" % base.as_posix(), uri=True, timeout=60)
            try:
                rows = _selectionner(conn, curseur, n, plan)
                if not rows and curseur:  # fin d'index : on reprend au debut
                    rows = _selectionner(conn, "", n, plan)
            finally:
                conn.close()
        except sqlite3.OperationalError as e:
            bilan.update(statut="REFUS", motif="selection sur idx_embedding_null impossible : %s" % e)
            _journal("selection", refus=bilan["motif"])
            return bilan
        curseur_suivant = str(rows[-1][0]) if rows else ""
        bilan.update(plan=plan, curseur_suivant=curseur_suivant)
        _journal("selection", lus=len(rows), taille_max=n, quota=bilan["quota"], plan=plan)

        lot, bilan["exclus_membrane"], bilan["hors_tier"] = _filtrer_membrane(rows, pre_flight or _pare_feu())
        _journal("membrane", admis=len(lot), exclus_membrane=bilan["exclus_membrane"], hors_tier=bilan["hors_tier"])
        if len(lot) < LOT_MIN:
            bilan.update(statut="VIDE", motif="%d fragment(s) public(s), minimum %d : rien envoye, le reste "
                         "est laisse au local" % (len(lot), LOT_MIN))
            return bilan

        ids = [r["id"] for r in lot]
        (dossier / "lot").mkdir(exist_ok=True)
        chemin_lot = dossier / "lot" / "lot.jsonl.gz"
        with gzip.open(chemin_lot, "wt", encoding="utf-8") as fh:
            fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in lot)
        bilan["avant_non_vectorises"] = _encore_vides(base, ids)
        sortie = dossier / "out"
        _journal("push", fragments=len(lot))
        debut = time.time()
        (calcul or _calcul_kaggle)(chemin_lot, sortie)
        bilan.update(fragments=len(lot), duree_calcul_s=round(time.time() - debut, 1))
        if not list(sortie.glob("vecs_*.npz")):
            raise RuntimeError("aucun vecs_*.npz rapatrie")
        etrangers = set((ids_sortie or _ids_des_vecteurs)(sortie)) - set(ids)
        if etrangers:
            raise RuntimeError("%d vecteur(s) hors du lot (sortie d'une autre session ?)" % len(etrangers))
        _journal("calcul", sortie=str(sortie))

        if mesure_seule:
            import re

            rc, texte = (importer or _importer_porte)(sortie, chemin_lot)
            if rc not in (0, 2, 3):
                raise RuntimeError("porte rc=%s : %s" % (rc, texte[-500:]))
            gate = re.search(r"GATE: n=(\d+) cos mean=(-?[\d.]+) min=(-?[\d.]+)", texte)
            if gate:
                bilan.update(n=int(gate[1]), cos_mean=float(gate[2]), cos_min=float(gate[3]))
            bilan.update(statut="MESURE", porte={0: "VERTE", 2: "ILLISIBLE", 3: "ROUGE"}[rc],
                         motif=texte[-500:], apres_non_vectorises=_encore_vides(base, ids))
            _journal("porte", verdict=bilan["porte"], mesure_seule=True)
            return bilan

        rc, texte = (importer or _importer_porte)(sortie)
        if rc in (2, 3):
            bilan.update(statut="QUARANTAINE", porte="ROUGE" if rc == 3 else "ABSTENTION", motif=texte[-500:])
            quarantaine = dossier / "quarantaine"
            sortie.rename(quarantaine)
            _journal("porte", verdict=bilan["porte"], quarantaine=str(quarantaine))
            (ordre or _ordre_tray)(
                'python "%s" --in-dir "%s"' % (LAFORGE_ROOT / "tools" / "forge_kaggle_embed_import.py", quarantaine),
                "Campagne Kaggle %s en quarantaine (porte %s) : rien ecrit. La commande rejoue la porte."
                % (stamp, bilan["porte"]))
            return bilan
        if rc != 0:
            raise RuntimeError("import rc=%s : %s" % (rc, texte[-500:]))
        _journal("porte", verdict="VERTE")
        for ligne in texte.splitlines():
            if ligne.startswith("RESULT:"):
                r = json.loads(ligne[7:])
                bilan.update(ecrits=r.get("written", 0), ignores=r.get("skipped_already_embedded", 0))
        bilan.update(statut="COMPLETE", porte="VERTE", apres_non_vectorises=_encore_vides(base, ids))
        _journal("import", ecrits=bilan["ecrits"], ignores=bilan["ignores"],
                 avant=bilan["avant_non_vectorises"], apres=bilan["apres_non_vectorises"])
        return bilan
    except Exception as e:  # noqa: BLE001 - campagne close avec son motif, jamais un battement orphelin
        if bilan["statut"] != "QUARANTAINE":
            bilan["statut"] = "FAILED"
        bilan["motif"] = "%s: %s" % (type(e).__name__, str(e)[:400])
        print(f"[campagne {stamp}] ECHEC {bilan['motif']}", flush=True)
        return bilan
    finally:
        stop.set()
        pouls.join(timeout=5)
        try:
            etat = _lire_etat()
        except ValueError:
            etat = {}
        if curseur_suivant is not None and bilan["statut"] in ("COMPLETE", "VIDE", "QUARANTAINE"):
            etat["curseur"] = curseur_suivant
        etat["pas_avant"] = time.time() + PAUSES_S.get(bilan["statut"], 3600)
        if not mesure_seule:
            (Path(DOSSIER_CAMPAGNES) / "etat.json").write_text(json.dumps(etat), encoding="utf-8")
        (dossier / "bilan_campagne.json").write_text(json.dumps(bilan, ensure_ascii=False), encoding="utf-8")
        _battre_campagne(True, campagne=stamp, statut=bilan["statut"])


def _chauds_en_attente(limite: int):
    """Nombre (borne a `limite`) de fragments du tier CHAUD sans vecteur ; None si illisible ou plan sans index.

    Owner 08/12 : les campagnes de 06:37 et 07:47 relisaient 20 000 fragments FROIDS (sdk_gitingest cold-legacy,
    docs de tiers) pour n'en admettre aucun ; la vraie dette chaude mesuree etait de 19 (job_407ba832358e). La
    jauge se prend par la selection INDEXEE de run_pass (idx_emb_null_origin), jamais par un balayage.
    """
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % Path(DB_PATH).as_posix(), uri=True, timeout=30)
        try:
            sql = "SELECT id FROM rag_chunks WHERE embedding IS NULL AND %s LIMIT ?" % hot_tier_clause(conn)
            plan = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + sql, (limite,))]
            if any(p.startswith("SCAN rag_chunks") and "INDEX" not in p for p in plan):
                print(f"[campagne] jauge du tier chaud refusee (plan sans index : {plan})", flush=True)
                return None
            return len(conn.execute(sql, (limite,)).fetchall())
        finally:
            conn.close()
    except sqlite3.Error as e:
        print(f"[campagne] jauge du tier chaud ILLISIBLE ({e})", flush=True)
        return None


def _drain_local_borne(attendus=None) -> dict:
    """Voie locale BORNEE sous la politique KAGGLE (decision owner 08/12, choix multiple) : les fragments chauds
    qui ne partent pas (non exportables, ou trop peu pour un lot Kaggle) sont vectorises ici, UN lot (BATCH_SIZE),
    jamais pendant une CI. La RAM est deja gardee par la boucle principale avant ce tour."""
    try:
        from nokido_agent.app.forge_lane_admission import ci_en_cours

        ci = ci_en_cours()
    except Exception as e:  # noqa: BLE001 - detection illisible : on le dit, on ne presume pas « pas de CI »
        return {"embedded": 0, "errors": 0, "abstention": "detection de CI illisible (%s)" % type(e).__name__}
    if ci:
        return {"embedded": 0, "errors": 0, "abstention": "CI en cours (%s) : voie locale differee" % str(ci)[:120]}
    stats = run_pass()
    stats.update(voie="locale_bornee", attendus=attendus)
    return stats


def tour_deporte(besoin=None, campagne=None, chauds=None, local=None):
    """Arbitrage d'un tour. None = aucune decision de deport (drain local inchange) ; sinon des stats, et le
    drain local NON borne ne tourne PAS. Sous KAGGLE : tier chaud vide -> abstention dite ; moins d'un lot ou
    campagne VIDE -> voie locale bornee (owner 08/12) ; sinon campagne Kaggle."""
    etat, detail = lire_politique()
    if etat != "KAGGLE":
        print(f"[campagne] politique {etat} ({detail}) -- aucune campagne", flush=True)
        if etat == "AUCUNE":
            return None
        return {"embedded": 0, "errors": 0, "abstention": f"politique {etat} ({detail})"}
    stats = {"embedded": 0, "errors": 0}
    if campagne_cloud_active():
        return {**stats, "abstention": "campagne deja active"}
    try:
        attendre = float(_lire_etat().get("pas_avant") or 0) - time.time()
    except (OSError, ValueError) as e:
        return {**stats, "abstention": f"etat de campagne illisible ({type(e).__name__})"}
    if attendre > 0:
        return {**stats, "abstention": "pause entre campagnes (%.0f s)" % attendre}
    if not (besoin or besoin_vectorisation)():
        return {**stats, "abstention": "aucun besoin"}
    n = (chauds or _chauds_en_attente)(LOT_MIN)
    if n is None:
        return {**stats, "abstention": "file du tier chaud ILLISIBLE -- aucune campagne"}
    if n == 0:
        return {**stats, "abstention": "tier chaud vide (le froid ne se vectorise pas : politique de tier 17/11)"}
    if n < LOT_MIN:
        return (local or _drain_local_borne)(n)
    bilan = (campagne or campagne_kaggle)()
    res = {"embedded": bilan.get("ecrits", 0), "errors": int(bilan.get("statut") == "FAILED"), "campagne": bilan}
    if bilan.get("statut") == "VIDE":
        # Rien d'exportable : sans la voie locale, ces fragments n'etaient vectorises NULLE PART (« laisse au
        # local » etait faux sous cette politique, mesure 08/12).
        loc = (local or _drain_local_borne)(n)
        res.update(embedded=loc.get("embedded", 0), errors=loc.get("errors", 0), local=loc)
    return res


def main():
    import argparse

    ap = argparse.ArgumentParser(description="Embed auto-trigger (daemon ou one-shot drain)")
    ap.add_argument("--campagne-kaggle", action="store_true",
                    help="Un seul tour de la voie Kaggle (politique + besoin), sans battement du drain local")
    ap.add_argument(
        "--once", action="store_true", help="Drain hot-tier puis exit (vs daemon infini par défaut)"
    )
    ap.add_argument("--max-passes", type=int, default=0, help="Cap nombre de passes (0 = illimité)")
    args = ap.parse_args()

    if args.campagne_kaggle:
        # Pas de _save_heartbeat ici : sous la politique, le keeper arrete tout ce qui bat comme drain local.
        stats = tour_deporte()
        print(json.dumps(stats if stats is not None else {"abstention": "aucune politique"}, ensure_ascii=False))
        return

    # BRANCHER L'ECOUTEUR, pas seulement le declarer. Un garde pose sur un signal que
    # personne n'emet est une dette de cablage, jamais une securite (regle du corps,
    # payee deux fois le 2026-07-30) : sans ce raccordement, `_DERNIER_MOTIF_QUOTA`
    # resterait faux a vie et le drain marteler ait l'API a quota epuise.
    _ecoute = _EcouteQuota()
    logging.getLogger().addHandler(_ecoute)
    for _nom in ("forge_embed_router", "app.forge_embed_router"):
        logging.getLogger(_nom).addHandler(_ecoute)
    try:  # le logger du routeur peut porter un autre nom selon l'import
        from nokido_agent.app import forge_embed_router as _fer

        _fer.logger.addHandler(_ecoute)
    except Exception as _e:  # noqa: BLE001
        print(f"[embed_auto_trigger] ecouteur de quota non branche au routeur ({_e!r}) "
              f"-- le sommeil de quota ne se declenchera pas", flush=True)

    mode = "one-shot drain" if args.once else "daemon infini"
    print(
        f"[embed_auto_trigger] started ({mode}) — embed via forge_embed_router :8099, "
        f"poll {POLL_INTERVAL}s",
        flush=True,
    )
    total_embedded = total_errors = passes = 0
    # RESILIENCE AU VERROU (mesure 2026-08-20) : `run_pass()` n'etait protege que
    # contre KeyboardInterrupt. Une `sqlite3.OperationalError: database is locked`
    # — transitoire, due a l'unique writer SQLite sous charge concurrente —
    # remontait et TUAIT le daemon. Constate ce jour : drain mort 33 min, 241 862
    # chunks en attente, heartbeat fige a la derniere passe REUSSIE (donc rien ne
    # signalait la mort : le dernier battement disait « 512 embeddings, 0 erreur »).
    # Un daemon permanent doit survivre a une contention passagere : on retente
    # avec un recul croissant, borne, et on le DIT dans le heartbeat.
    _echecs = 0
    _en_pause = False
    try:
        while True:
            try:
                _ram = _ram_pct()
                # RAM illisible -> on ne draine PAS (une non-mesure n'est pas un feu vert),
                # mais on ne s'arrete pas non plus : on re-mesurera au prochain tour.
                if _ram < 0 or (_ram >= RAM_PAUSE) or (_en_pause and _ram > RAM_REPRISE):
                    _en_pause = _ram >= RAM_PAUSE or _ram < 0 or _en_pause
                    _motif = ("RAM illisible" if _ram < 0
                              else f"RAM {_ram:.1f} % >= {RAM_PAUSE:.0f} %" if _ram >= RAM_PAUSE
                              else f"RAM {_ram:.1f} % pas encore retombee sous {RAM_REPRISE:.0f} %")
                    _save_heartbeat({
                        "session_embedded": total_embedded, "session_errors": total_errors,
                        "last_pass": {"embedded": 0, "errors": 0, "abstention": _motif},
                        "passes": passes, "mode": mode, "ram_pct": _ram,
                    })
                    time.sleep(POLL_INTERVAL * 6)
                    continue
                if _en_pause:
                    print(f"[embed_auto_trigger] reprise : RAM {_ram:.1f} % <= "
                          f"{RAM_REPRISE:.0f} %", flush=True)
                    _en_pause = False
                if campagne_cloud_active():
                    # Le corps arbitre : une campagne cloud couvre deja cette file.
                    _save_heartbeat({
                        "session_embedded": total_embedded,
                        "session_errors": total_errors,
                        "last_pass": {"embedded": 0, "errors": 0,
                                      "abstention": "campagne cloud active"},
                        "passes": passes, "mode": mode,
                    })
                    time.sleep(POLL_INTERVAL * 4)
                    continue
                # Vectorisation deportee : la voie Kaggle remplace le drain local (jamais run_pass ici).
                _deporte = tour_deporte()
                if _deporte is not None:
                    # PAS de battement du drain : le keeper arrete sous cette politique tout ce qui en pose un.
                    passes += 1
                    print(f"[embed_auto_trigger] voie deportee : {_deporte}", flush=True)
                    if args.once or (args.max_passes and passes >= args.max_passes):
                        return
                    time.sleep(POLL_INTERVAL * 12)
                    continue
                _DERNIER_MOTIF_QUOTA[0] = False
                _mr = _max_rowid()  # lu AVANT la passe : une insertion pendant la passe relancera
                if sondage_utile(_mr, time.time()):
                    stats = run_pass()
                    noter_sondage(stats, _mr, time.time())
                else:
                    stats = {"embedded": 0, "errors": 0, "sondage": "saute:rowid_inchange"}
                _echecs = 0
                if _quota_epuise(stats):
                    _attente = _secondes_avant_reset_quota()
                    _save_heartbeat({
                        "session_embedded": total_embedded, "session_errors": total_errors,
                        "last_pass": {"embedded": 0, "errors": stats.get("errors", 0),
                                      "abstention": "quota cloud epuise -- reprise au "
                                                    "rechargement (00:00 UTC)"},
                        "passes": passes, "mode": mode,
                        "reprise_dans_s": round(_attente),
                    })
                    print(f"[embed_auto_trigger] quota cloud epuise -- sommeil "
                          f"{_attente / 3600:.1f} h jusqu'au rechargement", flush=True)
                    time.sleep(_attente)
                    continue
            except sqlite3.OperationalError as _e:
                # SEULE la contention est reprise. Voir le handler suivant.
                _echecs += 1
                _recul = min(60.0, 2.0 * _echecs)
                print("[pass %d] ECHEC (%s: %s) — reprise dans %.0fs (echec %d)"
                      % (passes + 1, type(_e).__name__, str(_e)[:90], _recul, _echecs),
                      flush=True)
                _save_heartbeat({
                    "session_embedded": total_embedded, "session_errors": total_errors,
                    "last_pass": {"embedded": 0, "errors": 0,
                                  "bloque": "%s: %s" % (type(_e).__name__, str(_e)[:80])},
                    "passes": passes, "mode": mode, "echecs_consecutifs": _echecs,
                })
                time.sleep(_recul)
                continue
            except Exception as _e:  # noqa: BLE001
                # TOUT LE RESTE EST UN DEFAUT, PAS UNE CONTENTION (2026-08-20).
                # Reprendre sur `Exception` transformait un NameError, un KeyError
                # ou une migration ratee en « on reessaie dans 2 s » : le daemon
                # restait vivant et cognitivement casse, avec un heartbeat qui
                # continuait de battre -- plus trompeur qu'un daemon mort. C'est
                # la meme faute que l'`except` large autour d'une mesure, qui
                # change un bug en verdict rassurant.
                # On ECRIT le motif, puis on meurt : la supervision relance, et si
                # le defaut persiste elle le verra persister au lieu de le lisser.
                _save_heartbeat({
                    "session_embedded": total_embedded, "session_errors": total_errors,
                    "last_pass": {"embedded": 0, "errors": 0,
                                  "FATAL": "%s: %s" % (type(_e).__name__, str(_e)[:120])},
                    "passes": passes, "mode": mode, "echecs_consecutifs": _echecs,
                })
                print("[pass %d] DEFAUT NON REPRIS (%s: %s) -- arret volontaire"
                      % (passes + 1, type(_e).__name__, str(_e)[:120]), flush=True)
                raise
            passes += 1
            total_embedded += stats["embedded"]
            total_errors += stats["errors"]
            _save_heartbeat(
                {
                    "session_embedded": total_embedded,
                    "session_errors": total_errors,
                    "last_pass": stats,
                    "passes": passes,
                    "mode": mode,
                }
            )
            if stats["embedded"] or stats["errors"]:
                print(
                    f"[pass {passes}] embedded={stats['embedded']} errors={stats['errors']} "
                    f"avg={stats.get('avg_latency_s', 0):.2f}s",
                    flush=True,
                )
            # Stop conditions
            if args.once and stats["embedded"] == 0 and stats["errors"] == 0:
                print(
                    f"[embed_auto_trigger] drained — total embedded: {total_embedded} "
                    f"errors: {total_errors} passes: {passes}",
                    flush=True,
                )
                return
            if args.max_passes and passes >= args.max_passes:
                print(
                    f"[embed_auto_trigger] max-passes reached — total embedded: {total_embedded}",
                    flush=True,
                )
                return
            # NE DORMIR QUE SI LA FILE EST VIDE (mesure 2026-08-20). Le sommeil
            # etait INCONDITIONNEL : 5 s apres CHAQUE passe, meme avec 241 000
            # chunks en attente. Sur une passe de ~35 s c'est ~12 % de debit
            # jete. Le poll a un sens quand il n'y a rien a faire — pas quand il
            # reste du travail. Mesure : embedder :8099 a 23 % CPU, donc le
            # goulot n'est pas lui mais la serialisation du drain.
            if stats["embedded"] or stats["errors"]:
                continue
            time.sleep(POLL_INTERVAL)
    except KeyboardInterrupt:
        print(f"\n[embed_auto_trigger] stopped — total embedded: {total_embedded}")


if __name__ == "__main__":
    main()
