#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Acceptation de l'installation COMPLETE sur une machine vierge (runner GitHub windows-latest / ubuntu-latest).

__FORGE_COLOR__ = "infra/dist : acceptation de l'installation complete sur machine vierge (protheses, RAG, hub)"

POURQUOI (2026-10-07, demande owner) : « Nokido installable par un debutant » se prouve sur une machine NEUVE, pas sur
le poste de developpement. Un runner GitHub heberge est une VM vierge a chaque execution (gratuite pour un depot
public). `forge_dist_install_probe` juge le PAQUET (installe, entrypoints, imports, venv local) ; ce script juge
l'ORGANISME : protheses, modeles epingles, embedder, Knowledge Pack, recherche RAG, hub et interface.

REGLE : chaque etape rend PASS / FAIL / ILLISIBLE / NON_TESTE avec sa raison, et un echec n'arrete pas les suivantes
(elles deviennent NON_TESTE si elles en dependent). Le rapport dit tout l'ecart en un passage. Rien n'est devine :
URL et sommes viennent de distribution/packs/*.toml (un composant non epingle n'est pas telecharge).
Sortie : rapport_installation.json + resume Markdown ($GITHUB_STEP_SUMMARY s'il existe).
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import platform
import secrets
import shutil
import site
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path(os.environ.get("NOKIDO_RUNTIME", Path.home() / "nokido-runtime"))
WIN = os.name == "nt"


def plateforme(systeme: str, machine: str, win: bool) -> str:
    """windows-x64 / linux-x64 / macos-arm64 / macos-x64 : l'identifiant des composants de local-llm.toml."""
    if win:
        return "windows-x64"
    if systeme == "Darwin":
        return "macos-arm64" if machine.lower() in ("arm64", "aarch64") else "macos-x64"
    return "linux-x64"


PLATEFORME = plateforme(platform.system(), platform.machine(), WIN)
# Une seule question NATURELLE, validee (3e passe : 1er resultat docs/wiki/01-Installation.md, 0,72). La 2e question
# de la 3e passe (« vault... » -> page Vault attendue) etait choisie au juge : remplacee par la recherche de SOI-MEME
# (voir _rag_direct), qui ne depend d'aucun choix.
REQUETES = (("How do I install Nokido with pip?", "Installation"),)
# 15/12 (owner « juger la commande ») : le mot « Installation » etait servi en v0.22 par docs/MANUAL.md OBSOLETE
# (`pip install laforge-agent`) -- FAUX VERT ; v0.23.1 rendait la bonne commande et etait refusee (run 49579387097).
# Une reponse est juste si elle donne LA commande : « pip install » ET « nokido-agent », sans l'ancien nom.
# forge_readme_pip juge le README lui-meme, pas une reponse servie : pas de doublon. NR test_juge_premiere_requete_nr.
COMMANDE_INSTALLATION = ("pip install", "nokido-agent")
ANCIENS_NOMS = ("laforge-agent",)


def reponse_installation_juste(texte: str) -> bool:
    t = str(texte or "")
    return all(m in t for m in COMMANDE_INSTALLATION) and not any(m in t for m in ANCIENS_NOMS)


def motif_reponse_installation(texte: str) -> str:
    """Pourquoi `reponse_installation_juste` rend False (16/12) : la CI ne montrait que les 900 derniers caracteres
    de la sortie, ou le critere passait -- la cause etait hors de la fenetre. Nomme le marqueur absent ou l'ancien
    nom trouve AVEC son contexte ; chaine vide si la reponse est juste."""
    t = str(texte or "")
    absents = [m for m in COMMANDE_INSTALLATION if m not in t]
    if absents:
        return "marqueur(s) absent(s) : %s" % ", ".join(absents)
    for ancien in ANCIENS_NOMS:
        i = t.find(ancien)
        if i >= 0:
            return "ancien nom %r a la position %d : ...%s..." % (ancien, i, t[max(0, i - 120):i + 80].replace("\n", " "))
    return ""
R: dict[str, dict] = {}


def etape(nom, *depend):
    def deco(f):
        def run():
            manque = [d for d in depend if R.get(d, {}).get("etat") != "PASS"]
            if manque:
                R[nom] = {"etat": "NON_TESTE", "detail": "depend de %s" % ", ".join(manque)}
            else:
                t = time.time()
                try:
                    etat, detail = f()
                except Exception as e:  # noqa: BLE001 -- l'etape echoue, le rapport continue
                    etat, detail = "FAIL", "%s: %s" % (type(e).__name__, str(e)[:400])
                R[nom] = {"etat": etat, "detail": detail, "duree_s": round(time.time() - t, 1)}
            print("[%s] %s -- %s" % (nom, R[nom]["etat"], str(R[nom]["detail"])[:300]), flush=True)
        run.nom = nom
        return run
    return deco


def sh(cmd, timeout=1800, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       cwd=kw.pop("cwd", ROOT), **kw)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


_COMPOSANTS = None


def composants():
    """L'installeur PRODUIT des composants (tools/forge_composants.py, 2026-10-09) : le banc l'appelle, il mesure
    donc le produit et non sa propre copie du telechargement et de la pose."""
    global _COMPOSANTS
    if _COMPOSANTS is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("forge_composants", ROOT / "tools" / "forge_composants.py")
        _COMPOSANTS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_COMPOSANTS)
    return _COMPOSANTS


def composant(pack, cid):
    return composants().composant(cid, pack)


def telecharger(c, dest: Path) -> Path:
    """Telechargement verifie du produit ; `dest` porte le nom de l'archive publiee."""
    if dest.name != Path(c["url"]).name:
        raise ValueError("%s : nom de destination %s != archive publiee" % (c["id"], dest.name))
    return composants().telecharger(c, dest.parent)


def attendre_http(url, delai):
    fin = time.time() + delai
    while time.time() < fin:
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                return r.status
        except Exception:  # noqa: BLE001 -- pas encore pret
            time.sleep(2)
    return None


def demarrer(cmd, journal: Path, env=None):
    journal.parent.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(cmd, cwd=ROOT, stdout=open(journal, "w", encoding="utf-8"), stderr=subprocess.STDOUT,
                            env=dict(os.environ, **(env or {})))


# Processus lances par une etape et interroges par une autre. Mesure 6 (run 38208586691, tentative 1) : `rag_hub`
# refuse 26 s apres `hub` PASS, journal du hub coupe net sans traceback -- son handle avait ete jete, personne ne
# pouvait dire s'il etait mort, ni de quoi.
_PROCESSUS: dict = {}


def etat_processus(nom: str, journal: Path) -> str:
    """VIVANT, MORT rc=<code> ou jamais demarre ici, puis la fin de son journal. Code Windows en hexadecimal aussi :
    0xc0000005 = violation d'acces (crash natif), illisible en decimal."""
    p = _PROCESSUS.get(nom)
    rc = None if p is None else p.poll()
    if p is None:
        etat = "jamais demarre ici"
    elif rc is None:
        etat = "VIVANT"
    else:
        etat = "MORT rc=%s%s" % (rc, " (%#x)" % (rc & 0xFFFFFFFF) if abs(rc) > 255 else "")
    return "%s %s ; fin du journal : %s" % (nom, etat, queue(journal, 600))


def queue(journal: Path, n=1200):
    try:
        return journal.read_text(encoding="utf-8", errors="replace")[-n:]
    except OSError:
        return "journal ILLISIBLE"


@etape("environnement")
def _env():
    d = shutil.disk_usage(ROOT)
    return "PASS", {"os": platform.platform(), "python": sys.version.split()[0], "cpu": os.cpu_count(),
                    "disque_libre_go": round(d.free / 2**30, 1)}


@etape("chiffrement")
def _chiffrement():
    """Chiffrement at-rest (decision owner du 2026-10-20) : VeraCrypt (windows/macos), cryptsetup/LUKS (linux).

    Une MESURE, jamais un FAIL invente : sous Linux la presence de cryptsetup se prouve ici meme, sur un VRAI volume
    LUKS cree, monte, ecrit et relu (`mesurer_volume_luks`) ; ailleurs l'etape le DIT (NON_TESTE avec sa raison) --
    « on n'a pas regarde » n'est ni un vert ni un rouge. Le refus explicite (`nokido-composants --sans-chiffrement`)
    est une decision de poste, il ne se deduit pas d'un runner.
    """
    if not sys.platform.startswith("linux"):
        return "NON_TESTE", ("mesure du chiffrement at-rest portee par cryptsetup/LUKS sous Linux ; %s non mesure"
                             % platform.system())
    exe = shutil.which("cryptsetup")
    if not exe:
        return "NON_TESTE", ("cryptsetup absent : le chiffrement at-rest n'est pas provisionne sur ce runner (un refus "
                             "consigne reste une decision de poste, pas un resultat de recette)")
    return mesurer_volume_luks()


def provisionner_chiffrement(systeme, executer=subprocess.run, env=None) -> dict:
    """Tente de provisionner l'outil de chiffrement at-rest sur runner CI (decision owner 20/10).
    Hors CI : aucune commande n'est executee (raison: hors_ci).
    En CI : installe VeraCrypt (Windows/Darwin) ou cryptsetup (Linux).
    Rend dict {tente, rc, raison}."""
    if env is None:
        env = os.environ
    ci = (env.get("CI") or "").strip().lower() == "true"
    ga = (env.get("GITHUB_ACTIONS") or "").strip().lower() == "true"
    if not (ci or ga):
        return {"tente": "", "rc": None, "raison": "hors_ci"}

    commandes = {
        "Windows": "choco install veracrypt -y --no-progress",
        "Darwin": "brew install --cask veracrypt",
        "Linux": "sudo apt-get install -y cryptsetup",
    }
    cmd = commandes.get(systeme)
    if not cmd:
        for k, v in commandes.items():
            if k.lower() == str(systeme).lower():
                cmd = v
                break
    if not cmd:
        return {"tente": "", "rc": None, "raison": "systeme_inconnu:%s" % systeme}

    try:
        res = executer(cmd.split(), capture_output=True, text=True, timeout=900)
        rc = getattr(res, "returncode", res) if res is not None else None
        raison = ""
    except Exception as e:  # noqa: BLE001 -- commande absente, timeout, etc.
        rc = None
        raison = "ILLISIBLE:" + type(e).__name__
    return {"tente": cmd, "rc": rc, "raison": raison}


def arguments_chiffrement_recette(present, systeme, provision=None):
    """Arguments a passer a `nokido-composants` pour la recette : rien si le chiffrement est PRESENT ; sinon
    `--sans-chiffrement --motif-refus <motif>` -- un refus EXPLICITE motive « runner CI », jamais un blocage muet
    (decision owner 20/10 « Provisionner, sinon refus dit »)."""
    if present:
        return []
    if provision and provision.get("tente"):
        motif = ("runner CI %s : provisionnement tente : %s rc=%s -- refus explicite consigne pour la recette"
                 % (systeme, provision.get("tente"), provision.get("rc")))
    else:
        motif = ("runner CI %s : chiffrement at-rest non provisionne (VeraCrypt/cryptsetup absents) -- refus explicite "
                 "consigne pour la recette" % systeme)
    return ["--sans-chiffrement", "--motif-refus", motif]


# 2/11 (decision owner « runner privilegie exige ») : un conteneur Docker NON privilegie (runner partage GitLab) n'a pas
# de device-mapper -- le chiffrement at-rest n'y est pas prouvable. Le job reste ROUGE, mais le motif DIT la cause.
DM_CONTROL = Path("/dev/mapper/control")


def _motif_luks(motif: str) -> str:
    if DM_CONTROL.exists():
        return motif
    return motif + " -- conteneur non privilegie (pas de %s) : runner privilegie requis (decision owner 2/11)" % DM_CONTROL


def mesurer_volume_luks():
    """Cree, monte, ecrit et relit un VRAI volume LUKS pour PROUVER que le chiffrement at-rest fonctionne sous Linux.
    Rend (etat, detail). Cle ALEATOIRE temporaire (une cle vide serait refusee par cryptsetup : le FAIL accuserait le
    chiffrement a tort). Nettoyage INCONDITIONNEL (finally) : umount, luksClose, losetup -d, dossier supprime."""
    import tempfile
    if shutil.which("losetup") is None:
        return "NON_TESTE", "losetup absent : impossible de monter un volume LUKS pour la mesure"
    if sh(["sudo", "-n", "true"], timeout=30)[0] != 0:
        return "NON_TESTE", "sudo indisponible (non interactif) : la mesure LUKS ne peut pas etre posee"
    dossier = Path(tempfile.mkdtemp(prefix="nokido_luks_"))
    fichier, point, cle = dossier / "volume.img", dossier / "monte", dossier / "cle.bin"
    point.mkdir(parents=True, exist_ok=True)
    cle.write_bytes(secrets.token_bytes(64))
    cle.chmod(0o600)
    loop, ouvert, monte = None, False, False
    try:
        if sh(["truncate", "-s", "32M", str(fichier)], timeout=60)[0] != 0:
            return "FAIL", "truncate a refuse de creer le fichier de volume"
        rc, out = sh(["sudo", "-n", "cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2",
                      "--key-file", str(cle), str(fichier)], timeout=120)
        if rc != 0:
            return "FAIL", _motif_luks("luksFormat refuse : %s" % out.strip()[-400:])
        rc, out = sh(["sudo", "-n", "losetup", "--show", "-f", str(fichier)], timeout=60)
        if rc != 0 or not out.strip():
            return "FAIL", _motif_luks("losetup refuse : %s" % out.strip()[-400:])
        loop = out.strip().splitlines()[-1].strip()
        rc, out = sh(["sudo", "-n", "cryptsetup", "luksOpen", loop, "nokido_luks_mesure", "--key-file", str(cle)],
                     timeout=60)
        if rc != 0:
            return "FAIL", _motif_luks("luksOpen refuse : %s" % out.strip()[-400:])
        ouvert = True
        rc, out = sh(["sudo", "-n", "mkfs.ext4", "-q", "/dev/mapper/nokido_luks_mesure"], timeout=120)
        if rc != 0:
            return "FAIL", "mkfs.ext4 refuse : %s" % out.strip()[-400:]
        rc, out = sh(["sudo", "-n", "mount", "/dev/mapper/nokido_luks_mesure", str(point)], timeout=60)
        if rc != 0:
            return "FAIL", "mount refuse : %s" % out.strip()[-400:]
        monte = True
        temoin = point / "temoin.txt"
        contenu = "nokido chiffrement at-rest %s" % secrets.token_hex(8)
        rc, out = sh(["sudo", "-n", "tee", str(temoin)], timeout=60, input=contenu)
        if rc != 0:
            return "FAIL", "ecriture du temoin refusee : %s" % out.strip()[-400:]
        rc, out = sh(["sudo", "-n", "cat", str(temoin)], timeout=60)
        if rc != 0 or contenu not in out:
            return "FAIL", "relecture du temoin differente de l'ecrit : %s" % out.strip()[-400:]
        return "PASS", "volume LUKS cree, monte, ecrit et relu"
    finally:
        if monte:
            sh(["sudo", "-n", "umount", str(point)], timeout=60)
        if ouvert:
            sh(["sudo", "-n", "cryptsetup", "luksClose", "nokido_luks_mesure"], timeout=60)
        if loop:
            sh(["sudo", "-n", "losetup", "-d", loop], timeout=60)
        shutil.rmtree(dossier, ignore_errors=True)


@etape("dependances")
def _deps():
    rc, out = sh([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], timeout=2700)
    if rc:
        return "FAIL", out[-1500:]
    rc, out = sh([sys.executable, "-m", "pip", "install", "-e", ".", "--no-deps"])
    return ("PASS", "requirements.txt + paquet editable") if rc == 0 else ("FAIL", out[-1500:])


def _est_admin() -> bool:
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001 -- muet-ok : hors Windows ou API absente = pas administrateur, dit par l'appelant
        return False


def _ligne_torch() -> str:
    for ligne in (ROOT / "requirements-organisme.txt").read_text(encoding="utf-8").splitlines():
        if ligne.strip().startswith("torch=="):
            return ligne.split(";")[0].strip()
    return "torch"


@etape("dependances_organisme", "dependances")
def _deps_organisme():
    """Ce que les services importent au demarrage en plus du coeur (requirements-organisme.txt, mesure 3 du 08/10 :
    pywin32, qdrant-client, textual-serve, torch). Sous Linux, torch vient d'abord de l'index CPU de PyTorch : la roue
    PyPI Linux tire CUDA (plusieurs Go) pour un service qui n'en a pas l'usage."""
    if sys.platform.startswith("linux"):
        rc, out = sh([sys.executable, "-m", "pip", "install", _ligne_torch(), "--index-url",
                      "https://download.pytorch.org/whl/cpu"], timeout=2700)
        if rc:
            return "FAIL", "torch CPU : " + out[-1500:]
    rc, out = sh([sys.executable, "-m", "pip", "install", "-r", "requirements-organisme.txt"], timeout=2700)
    return ("PASS", "requirements-organisme.txt") if rc == 0 else ("FAIL", out[-1500:])


def _lancer_doctor():
    exe = shutil.which("nokido-doctor")
    if not exe:
        return None, "nokido-doctor introuvable dans le PATH apres installation"
    rc, out = sh([exe], timeout=300)
    bloquant = next((l.strip() for l in out.splitlines() if l.strip().startswith("BLOQUANT")), "aucun BLOQUANT")
    return rc, "%s || %s" % (bloquant, out[-2500:])


@etape("doctor_initial", "dependances")
def _doctor_initial():
    """Etat AVANT l'installation des protheses : informatif (un manque est attendu ici, pas une panne)."""
    rc, detail = _lancer_doctor()
    return ("FAIL" if rc is None else "PASS"), "rc=%s ; %s" % (rc, detail)


@etape("doctor_final", "dependances")
def _doctor_final():
    """Le critere d'acceptation : apres installation, doctor rend 0 (aucun BLOQUANT)."""
    rc, detail = _lancer_doctor()
    return ("PASS" if rc == 0 else "FAIL"), "rc=%s ; %s" % (rc, detail)


@etape("llama_cpp")
def _llama():
    """llama.cpp epingle dans runtime/llama (emplacement connu de nokido-doctor), par le produit."""
    ok, detail = composants().poser_llama(RUNTIME / "dl")
    if ok:
        R.setdefault("_", {})["llama"] = detail["binaire"]
    return ("PASS" if ok else "FAIL"), detail


@etape("qdrant")
def _qdrant():
    """Qdrant epingle dans runtime/qdrant, par le produit. Mesure 3 : « binaire absent » (C:\\tmp\\qdrant_bin en dur)."""
    ok, detail = composants().poser_qdrant(RUNTIME / "dl")
    return ("PASS" if ok else "FAIL"), detail


@etape("caddy")
def _caddy():
    """Caddy dans sandbox/, certificat et Caddyfile par les outils du produit. Mesure 3 : « binaire absent »."""
    ok, detail = composants().poser_caddy(RUNTIME / "dl")
    return ("PASS" if ok else "FAIL"), detail


@etape("dispatcher")
def _dispatcher():
    """NokidoGoDispatcher construit par le produit (Go du PATH, sinon toolchain epingle). Mesure 4 : « binaire absent »
    sur les 3 OS -- le depot ne porte que la source."""
    ok, detail = composants().construire_dispatcher(RUNTIME / "dl")
    return ("PASS" if ok else "FAIL"), detail


@etape("ollama_natif")
def _ollama_natif():
    """Ollama dans runtime/ollama, par le produit ; nokido-doctor --ecrire-vars le trouve. Mesure 3 : « binaire absent »."""
    ok, detail = composants().poser_ollama(RUNTIME / "dl")
    return ("PASS" if ok else "FAIL"), detail


@etape("modeles")
def _modeles():
    """Modeles epingles poses par le PRODUIT (nokido-composants), comme les binaires : le banc mesure la commande
    qu'un inconnu lancera, plus un code a lui (13/10)."""
    ok, detail = composants().poser_modeles(RUNTIME / "dl")
    return ("PASS" if ok else "FAIL"), detail


def embedder(texte):
    req = urllib.request.Request("http://127.0.0.1:8099/embedding", data=json.dumps({"content": texte}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read())
    v = d[0]["embedding"] if isinstance(d, list) else d["embedding"]
    return v[0] if v and isinstance(v[0], list) else v


@etape("embedder", "llama_cpp", "modeles")
def _embedder():
    exe = R["_"]["llama"]
    demarrer([exe, "-m", str(ROOT / "data/llm_models/bge-m3-Q8_0.gguf"), "--embedding", "--pooling", "cls",
              "-ngl", "0", "--host", "127.0.0.1", "--port", "8099", "-c", "2048", "-b", "2048", "--ubatch-size", "1024"],
             RUNTIME / "logs" / "embedder.log")
    if attendre_http("http://127.0.0.1:8099/health", 300) != 200:
        return "FAIL", queue(RUNTIME / "logs" / "embedder.log")
    import numpy as np
    v = np.asarray(embedder("Nokido local-first hub"), dtype=np.float32)
    n = float(np.linalg.norm(v))
    return ("PASS" if v.shape == (1024,) and abs(n - 1) < 0.05 else "FAIL"), "dim %s, norme %.4f" % (v.shape, n)


@etape("base", "dependances")
def _base():
    """Chemin DOCUMENTE (message de forge_db_bootstrap) : le schema vient du hub demarre AVANT. On dit ce qui existe
    avant l'amorcage : un schema absent apres le demarrage du hub est un trou du PRODUIT, pas du test."""
    import sqlite3
    db = ROOT / "RAG" / "embeddings.db"
    avant = "base absente"
    if db.exists():
        con = sqlite3.connect(db)
        avant = "tables avant amorcage : %s" % sorted(r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('rag_chunks','rag_fts')"))
        con.close()
    rc, out = sh([sys.executable, "tools/forge_db_bootstrap.py"], timeout=900)
    # 2e passe : un fichier cree SANS table passait pour reussi (Windows). On exige la table du RAG.
    tables = []
    if db.exists():
        con = sqlite3.connect(db)
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='rag_chunks'")]
        con.close()
    return ("PASS" if rc == 0 and tables else "FAIL"), "%s || rag_chunks %s || %s" % (
        avant, "PRESENTE" if tables else "ABSENTE", out[-600:])


@etape("pack", "base")
def _pack():
    """Knowledge Pack pose par le PRODUIT (nokido-composants connaissances ; NOKIDO_PACK_VERSION respecte)."""
    ok, detail = composants().poser_connaissances(RUNTIME / "dl")
    return ("PASS" if ok else "FAIL"), detail


@etape("rag_direct", "embedder", "pack")
def _rag_direct():
    import sqlite3
    import numpy as np
    con = sqlite3.connect(ROOT / "RAG" / "embeddings.db")
    lignes = [(i, s, t, np.frombuffer(b, dtype=np.float32)) for i, s, t, b in
              con.execute("SELECT id, source, text, embedding FROM rag_chunks WHERE embedding IS NOT NULL")
              if b and len(b) == 4096]
    con.close()
    m = np.stack([l[3] for l in lignes])
    res, ok = {}, True
    for q, attendu in REQUETES:
        sc = m @ np.asarray(embedder(q), dtype=np.float32)
        top = [lignes[i][1] for i in np.argsort(-sc)[:10]]
        res[q] = {"top": top[:5], "score_max": round(float(sc.max()), 3), "attendu_dans_top10": any(attendu in s for s in top)}
        ok = ok and res[q]["attendu_dans_top10"]
    # Recherche de SOI-MEME : le texte d'un fragment du pack, plonge par l'embedder de CETTE machine, doit retrouver
    # ce fragment en tete (cosinus > 0,95). Prouve que le bge-m3 installe reproduit l'espace de vecteurs du pack.
    cid, _, texte, _ = min((l for l in lignes if l[1].startswith("docs/wiki/")), key=lambda l: l[0])
    sc = m @ np.asarray(embedder(texte), dtype=np.float32)
    tete = lignes[int(np.argmax(sc))]
    retrouve = tete[0] == cid or tete[2] == texte   # un doublon de texte dans le pack n'est pas un echec
    res["soi_meme"] = {"fragment": cid, "en_tete": tete[0], "retrouve": retrouve, "cosinus": round(float(sc.max()), 4)}
    ok = ok and retrouve and float(sc.max()) > 0.95
    return ("PASS" if ok else "FAIL"), {"vecteurs": len(lignes), "requetes": res}


@etape("hub", "dependances")
def _hub():
    # Sans tampon : un journal ne meurt plus dans le tampon de son processus ; faulthandler : un crash natif laisse
    # sa pile Python (le journal de la tentative 1 de la mesure 6 s'arretait net, sans rien).
    _PROCESSUS["hub"] = demarrer([sys.executable, "tools/nokido_hub.py"], RUNTIME / "logs" / "hub.log",
                                 env={"PYTHONUNBUFFERED": "1", "PYTHONFAULTHANDLER": "1"})
    st = attendre_http("http://127.0.0.1:8766/health", 300)
    return ("PASS" if st == 200 else "FAIL"), "HTTP %s ; %s" % (st, queue(RUNTIME / "logs" / "hub.log", 800))


@etape("rag_hub", "hub", "pack")
def _rag_hub():
    url = "http://127.0.0.1:8766/api/rag/stream?q=%s&limit=10" % urllib.parse.quote(REQUETES[0][0])
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            corps = r.read(65536).decode("utf-8", "replace")
    except OSError as e:   # URLError en herite : le hub injoignable DIT s'il vit encore, et de quoi il est mort
        return "FAIL", "%s: %s ; %s" % (type(e).__name__, str(e)[:200],
                                       etat_processus("hub", RUNTIME / "logs" / "hub.log"))
    return ("PASS" if reponse_installation_juste(corps) else "FAIL"), corps[:800]


@etape("interface", "hub")
def _ui():
    demarrer([sys.executable, "tools/nokido_web_hub.py", "--host", "127.0.0.1", "--port", "7400"],
             RUNTIME / "logs" / "web_hub.log")
    st = attendre_http("http://127.0.0.1:7400/health", 180)
    return ("PASS" if st == 200 else "FAIL"), "HTTP %s ; %s" % (st, queue(RUNTIME / "logs" / "web_hub.log", 800))


@etape("docker")
def _docker():
    if WIN:
        # 20/10 (sonde run 39423950182) : Docker Engine dans WSL2 tourne sur windows-latest et le CLI Windows le pilote
        # par DOCKER_HOST (le workflow l'exporte). L'ancienne raison « conteneurs Linux indisponibles » n'avait jamais
        # ete mesuree : on DEMANDE au daemon son OSType. Ce n'est pas Docker Desktop.
        rc, out = sh(["docker", "info", "--format", "{{.OSType}}"], timeout=60) if shutil.which("docker") else (1, "")
        if rc != 0 or (out.split() or [""])[0] != "linux":
            return "NON_TESTE", ("runner Windows : aucun daemon Linux joignable (Docker Engine dans WSL2 + DOCKER_HOST "
                                 "attendus) -- OSType=%s" % (out.strip()[:160] or "illisible"))
    elif not shutil.which("docker"):
        # 20/10 (essai 0.20.13) : le runner GitHub macOS n'a pas Docker -- NON_TESTE DIT, comme Windows sans daemon.
        # Sur le Mac d'un UTILISATEUR (hors CI), Docker absent reste FAIL : la barre ne baisse pas pour lui.
        if os.environ.get("GITHUB_ACTIONS") and os.environ.get("RUNNER_OS") == "macOS":
            # 21/10 (.github/workflows/sonde-docker-macos.yml) : kern.hv_support=0 sur ce runner -- pas de
            # virtualisation imbriquee, donc ni Docker Desktop ni colima ne peuvent y demarrer une VM Linux.
            return "NON_TESTE", ("runner GitHub macOS : Docker absent de l'image du runner et kern.hv_support=0 "
                                 "(mesure 21/10, aucune VM Linux possible) -- ollama et les services conteneurs "
                                 "se mesurent sur un Mac equipe de Docker")
        return "FAIL", "docker absent"
    rc, out = sh(["docker", "compose", "-f", "docker-compose.yml", "config", "--services"], timeout=120)
    return ("PASS" if rc == 0 else "FAIL"), "services declares : %s" % out.split()


@etape("ollama", "docker")
def _ollama():
    sh(["docker", "run", "-d", "--name", "ollama", "-p", "11434:11434", "ollama/ollama"], timeout=600)
    if attendre_http("http://127.0.0.1:11434/api/version", 120) != 200:
        return "FAIL", "ollama ne repond pas"
    # 21/10 (sonde privee 39560980742, windows-latest) : la sous-commande exec du CLI Windows vers le daemon WSL2
    # (DOCKER_HOST tcp) rend rc=0 SANS RIEN FAIRE -- le modele n'etait jamais tire. POST /api/pull y reussit en 5 s :
    # le modele se tire par l'API HTTP du serveur meme que generate interroge, identique sur les 3 OS.
    pull = urllib.request.Request("http://127.0.0.1:11434/api/pull", data=json.dumps(
        {"model": "qwen2.5:0.5b", "stream": False}).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pull, timeout=900) as r:
            etat_pull = json.loads(r.read()).get("status", "")
    except urllib.error.HTTPError as e:
        return "FAIL", "api/pull HTTP %s : %s" % (e.code, e.read()[:400].decode("utf-8", "replace"))
    except OSError as e:
        return "FAIL", "api/pull %s : %s" % (type(e).__name__, str(e)[:200])
    if etat_pull != "success":
        return "FAIL", "api/pull statut %r (attendu 'success')" % etat_pull
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=json.dumps(
        {"model": "qwen2.5:0.5b", "prompt": "Say OK.", "stream": False}).encode())
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            rep = json.loads(r.read()).get("response", "")
    except urllib.error.HTTPError as e:
        # 21/10 : le serveur INTERROGE (meme URL) dit ce qu'il contient -- sans cela un 404 reste sans cause.
        try:
            with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=30) as r:
                tags = r.read()[:300].decode("utf-8", "replace")
        except OSError as t:
            tags = "illisible (%s)" % type(t).__name__
        return "FAIL", "api/generate HTTP %s : %s || api/pull : %s || api/tags : %s" % (
            e.code, e.read()[:400].decode("utf-8", "replace"), etat_pull, tags)
    return ("PASS" if rep.strip() else "FAIL"), "reponse : %r" % rep[:120]


@etape("reglage_gpu")
def _reglage_gpu():
    """29/10 (GO owner) : la proposition de proposer() doit etre LIVREE -- services.toml installe, fiches de modeles,
    library=Vulkan au journal d'Ollama (NOKIDO_OLLAMA_LOG) quand l'iGPU est active. Ecart = FAIL (recette rouge)."""
    c = composants()
    spec = importlib.util.spec_from_file_location("hostcap_recette", ROOT / "app" / "forge_host_capabilities.py")
    hc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hc)
    prop = hc.proposer()["proposition"]
    if not prop.get("env") and not prop.get("num_gpu_par_modele"):
        return "NON_TESTE", "aucun reglage propose : %s" % " | ".join(prop.get("motifs") or [])[:240]
    chemin = os.environ.get("NOKIDO_OLLAMA_LOG")
    journal = Path(chemin).read_text(encoding="utf-8", errors="replace") if chemin and Path(chemin).is_file() else None
    v = c.verifier_reglage_gpu(prop, ROOT / "proxy_deno" / "core" / "services.toml", None, journal)
    return v["etat"], v["detail"]


@etape("lmstudio")
def _lms():
    return "NON_TESTE", "LM Studio est une application de bureau ; aucun installeur sans interface n'est epingle"


# --- Imports tiers des services (2026-10-08) ---------------------------------------------------------------------------
# 3e mesure VM : 15 services plantaient au demarrage sur des modules jamais declares (pywin32, qdrant-client,
# textual-serve, torch), un par passe. Ici UNE passe les nomme tous : pour chaque service Python actif, on suit par AST
# les imports executes AU DEMARRAGE (niveau module, hors try) a travers les modules du depot, puis `find_spec` sur la VM,
# sans rien importer ni lancer. `forge_wheel_probe` teste une liste FIXE de paquets et `forge_deps_reconcilier` croise
# manifeste, environnement et CVE : aucun des deux ne part des points d'entree des services.
_LOCAL_SANS_FICHIER = Path("<local>")
_PREFIXES_LOCAUX = ("nokido_agent", "app", "tools")
_INTERPRETEURS = ("${PYTHON}", "${PY314}", "${PY314T}", "${PY312_RYZEN}")
# Lanceurs qui DELEGUENT a un sous-processus : l'AST du lanceur ne voit pas les imports de sa cible, analysee donc
# aussi. Mesure 5 (run 38162661913) : GithubBridgeMCP et PairMCP morts sur « No module named 'mcp' » sans que cette
# etape le dise -- forge_bridge_launch.py lance forge_github_bridge_mcp.py (ou forge_pair_mcp.py, `--passerelle pair`).
_DELEGUES = {
    "tools/forge_bridge_launch.py":
        lambda args: ["tools/forge_pair_mcp.py" if "pair" in args else "tools/forge_github_bridge_mcp.py"],
}


def _locaux_du_depot() -> dict:
    """Noms importables du DEPOT : modules .py de app/ et tools/ (sous-dossiers compris) et vrais paquets (dossier avec
    __init__.py) de la racine, de app/ et de tools/. Un dossier SANS __init__.py (docker/, docs/) ne masque jamais un
    paquet tiers de meme nom (le SDK `docker`)."""
    locaux = {}
    for base in (ROOT, ROOT / "app", ROOT / "tools"):
        try:
            for p in base.iterdir():
                if p.is_dir() and (p / "__init__.py").is_file():
                    locaux.setdefault(p.name, p / "__init__.py")
                elif p.suffix == ".py":
                    locaux.setdefault(p.stem, p)
        except OSError as e:
            # Illisible n'est pas vide : ses modules passeraient pour des tiers MANQUANTS (faux manques).
            print("[imports] dossier ILLISIBLE %s (%s) : ses modules seront comptes comme tiers"
                  % (base, type(e).__name__), flush=True)
            continue
    for d in ("app", "tools"):
        for p in (ROOT / d).rglob("*.py"):
            locaux.setdefault(p.stem, p)
    return locaux


def _cible_locale(nom: str, locaux: dict):
    parties = nom.split(".")
    if parties[0] in _PREFIXES_LOCAUX:
        return locaux.get(parties[-1], _LOCAL_SANS_FICHIER) if len(parties) > 1 else _LOCAL_SANS_FICHIER
    return locaux.get(parties[0])


def _attrape_import_error(t: ast.Try) -> bool:
    for h in t.handlers:
        if h.type is None:
            return True
        types = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
        if any(isinstance(x, ast.Name) and x.id in ("ImportError", "ModuleNotFoundError", "Exception", "BaseException")
               for x in types):
            return True
    return False


def _plateforme(test) -> tuple:
    """(si_vrai, si_faux) : le systeme ('win' / 'posix') sur lequel on est FORCEMENT quand `test` est vrai / faux.
    None quand rien ne se deduit : `sys.platform != "linux"` est vrai sous Windows ET sous macOS."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        si_vrai, si_faux = _plateforme(test.operand)
        return si_faux, si_vrai
    if (isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute) and test.func.attr == "startswith"
            and test.args and isinstance(test.args[0], ast.Constant) and isinstance(test.args[0].value, str)):
        sujet, val, egal = ast.unparse(test.func.value), test.args[0].value, True
    elif (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], (ast.Eq, ast.NotEq))
            and isinstance(test.comparators[0], ast.Constant) and isinstance(test.comparators[0].value, str)):
        sujet, val, egal = ast.unparse(test.left), test.comparators[0].value, isinstance(test.ops[0], ast.Eq)
    else:
        return None, None
    if sujet not in ("os.name", "sys.platform", "platform.system()"):
        return None, None
    if val == "nt" or val.lower().startswith("win"):
        p = ("win", "posix")
    elif sujet == "os.name" and val == "posix":
        p = ("posix", "win")
    else:
        p = ("posix", None)  # linux, darwin : vrai => pas Windows ; faux => indecidable
    return p if egal else (p[1], p[0])


def _termine(corps) -> bool:
    """Le bloc sort-il toujours de sa fonction (return, raise, sys.exit) ?"""
    d = corps[-1] if corps else None
    if isinstance(d, (ast.Return, ast.Raise)):
        return True
    if isinstance(d, ast.Expr) and isinstance(d.value, ast.Call):
        f = d.value.func
        return (f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")) in ("exit", "_exit", "quit")
    return False


def imports_tiers(fichier, locaux: dict, _vus=None, _entree=True) -> dict:
    """Modules TIERS importes par `fichier` : requis (au demarrage, hors try), optionnel (sous try/except ImportError),
    paresseux (dans une fonction), hors_plateforme (sous un garde de l'AUTRE systeme : DIT, jamais compte requis).
    Les modules du depot importes au demarrage sont SUIVIS ; la stdlib est ignoree."""
    vus = _vus if _vus is not None else set()
    r = {"requis": set(), "optionnel": set(), "paresseux": set(), "hors_plateforme": set()}
    # Run public 38863059811 (20/10) : 9 services dits bloques par win32api sur les 3 systemes, alors que l'organisme les
    # mesurait TOURNE -- le lanceur runAs fait `if os.name != "nt": return main_posix(...)` AVANT ses imports pywin32.
    ici, hors = ("win" if WIN else "posix"), "hors_plateforme"
    p = Path(fichier)
    if p in vus or not p.is_file():
        return r
    vus.add(p)
    try:
        arbre = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return r
    # Fonctions executees au demarrage : main() et celles appelees sous __main__ -- du script LANCE seulement. Un module
    # importe n'execute ni son main() ni son bloc __main__ (20/10 : forge_sandbox_exec, importe par le lanceur runAs,
    # rendait ses imports pywin32 « requis » par son propre bloc __main__).
    demarrage = {"main"} if _entree else set()
    for n in arbre.body if _entree else ():
        if isinstance(n, ast.If) and "__main__" in ast.dump(n.test):
            demarrage |= {c.func.id for c in ast.walk(n) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}

    def classer(nom: str, mode: str):
        top = nom.split(".")[0]
        if not top or top == "__future__" or top in sys.stdlib_module_names:
            return
        cible = _cible_locale(nom, locaux)
        if cible is None:
            r[mode].add(top)
        elif cible is not _LOCAL_SANS_FICHIER and mode == "requis":
            # Un module du depot importe AU DEMARRAGE s'execute : on le suit. Importe tard, il ne l'est pas (essai a
            # blanc du 08/10 : suivre tous les imports locaux tardifs rendait l'union des dependances du depot entier,
            # 81 tiers dont pwn et anthropic « requis » par 24 services).
            for k, v in imports_tiers(cible, locaux, vus, _entree=False).items():
                r[k] |= v

    def bloc(instructions, mode: str):
        # Retour anticipe sous garde de plateforme : la suite du bloc ne s'execute que sur l'AUTRE branche du test.
        for i, c in enumerate(instructions):
            visiter(c, mode)
            if mode != hors and isinstance(c, ast.If) and not c.orelse and _termine(c.body):
                sinon = _plateforme(c.test)[1]
                if sinon and sinon != ici:
                    for reste in instructions[i + 1:]:
                        visiter(reste, hors)
                    return

    def visiter(n, mode: str):
        if isinstance(n, ast.Import):
            for a in n.names:
                classer(a.name, mode)
            return
        if isinstance(n, ast.ImportFrom):
            if not n.level and n.module:
                classer(n.module, mode)
            return
        if isinstance(n, ast.If) and not _entree and "__main__" in ast.dump(n.test):
            bloc(n.body, hors if mode == hors else "paresseux")
            bloc(n.orelse, mode)
            return
        if isinstance(n, ast.If) and mode != hors:
            si_vrai, si_faux = _plateforme(n.test)
            if si_vrai or si_faux:
                bloc(n.body, hors if si_vrai and si_vrai != ici else mode)
                bloc(n.orelse, hors if si_faux and si_faux != ici else mode)
                return
        if isinstance(n, ast.Try) and mode == "requis" and _attrape_import_error(n):
            bloc(n.body, "optionnel")
            for h in n.handlers:
                bloc(h.body, "optionnel")
            bloc(n.orelse, mode)
            bloc(n.finalbody, mode)
            return
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # main() et les fonctions appelees sous __main__ s'executent au demarrage (le lanceur runAs importe pywin32
            # dans main()) : leurs imports sont requis ; ceux des autres fonctions, paresseux.
            enfant = mode if (mode == hors or (mode == "requis" and n.name in demarrage)) else "paresseux"
        elif isinstance(n, ast.Lambda):
            enfant = mode if mode == hors else "paresseux"
        else:
            enfant = mode
        for _champ, v in ast.iter_fields(n):
            if isinstance(v, list) and v and isinstance(v[0], ast.stmt):
                bloc(v, enfant)
            elif isinstance(v, list):
                for c in v:
                    if isinstance(c, ast.AST):
                        visiter(c, enfant)
            elif isinstance(v, ast.AST):
                visiter(v, enfant)

    visiter(arbre, "requis")
    return r


def _module_absent(mod: str) -> bool:
    try:
        return importlib.util.find_spec(mod) is None
    except (ImportError, ValueError):
        return True


def _rafraichir_site() -> None:
    """Relit les .pth des site-packages. Un paquet installe par pip PENDANT la recette (pywin32 : win32, win32/lib)
    n'est ajoute au chemin qu'au demarrage d'un interpreteur : sans cette relecture `find_spec` le dit absent dans CE
    processus, alors que le service, lance neuf, le trouve (run public 38863059811, 9 services sous Windows)."""
    dossiers = list(getattr(site, "getsitepackages", lambda: [])())
    try:
        dossiers.append(site.getusersitepackages())
    except Exception as e:  # noqa: BLE001 -- site utilisateur illisible : on relit le reste, et on le DIT
        print("[imports] site-packages utilisateur illisible (%s) : non relu" % type(e).__name__, flush=True)
    for d in dossiers:
        if d and os.path.isdir(d):
            site.addsitedir(d)
    importlib.invalidate_caches()


def bilan_imports(entrees: dict, locaux: dict) -> dict:
    """{service: fichier(s) d'entree} -> modules manquants sur CETTE machine, par service et par module."""
    _rafraichir_site()
    par_service, req, par, opt, hors = {}, {}, {}, {}, {}
    for svc, fichiers in entrees.items():
        cumul = {"requis": set(), "optionnel": set(), "paresseux": set(), "hors_plateforme": set()}
        for f in (fichiers if isinstance(fichiers, (list, tuple)) else [fichiers]):
            for k, v in imports_tiers(f, locaux).items():
                cumul[k] |= v
        manq = {k: sorted(m for m in v if _module_absent(m)) for k, v in cumul.items() if k != "hors_plateforme"}
        par_service[svc] = manq
        for cle, dest in (("requis", req), ("paresseux", par), ("optionnel", opt)):
            for m in manq[cle]:
                dest.setdefault(m, []).append(svc)
        for m in sorted(cumul["hors_plateforme"]):
            hors.setdefault(m, []).append(svc)
    # Bloque = un module REQUIS manque (niveau module, main() ou appele sous __main__) ; un paresseux ne manquera
    # qu'a l'usage de sa fonction : rapporte, pas bloquant.
    return {"par_service": par_service, "manquants_requis": req, "manquants_paresseux": par,
            "manquants_optionnels": opt, "hors_plateforme": hors,
            "services_bloques": sorted(s for s, m in par_service.items() if m["requis"])}


def entrees_des_services(services: list) -> tuple:
    """Fichiers d'entree des services Python actifs (+ le lanceur runAs) et modules lances en `-m`."""
    entrees, modules = {}, {}
    for s in services:
        if s.get("disabled") or str(s.get("cmd", "")) not in _INTERPRETEURS:
            continue
        args = [str(a) for a in s.get("args", [])]
        fichiers = [ROOT / "tools" / "forge_runas_launcher.py"] if s.get("runAs") else []
        if "-m" in args and args.index("-m") + 1 < len(args):
            mod = args[args.index("-m") + 1]
            cible = _cible_locale(mod, _locaux_du_depot())
            if cible is None:
                modules[s["name"]] = mod
            elif cible is not _LOCAL_SANS_FICHIER:
                fichiers.append(cible)
        else:
            script = next((a for a in args if a.endswith(".py")), None)
            if script:
                for pref in ("${ROOT}/", "${NOKIDO_DEPOT}/"):
                    script = script[len(pref):] if script.startswith(pref) else script
                if not script.startswith("${"):
                    fichiers.append(ROOT / script)
                    fichiers += [ROOT / c for c in _DELEGUES.get(script.replace("\\", "/"), lambda a: [])(args)]
        if fichiers:
            entrees[s["name"]] = fichiers
    return entrees, modules


@etape("imports", "dependances")
def _imports():
    with open(ROOT / "proxy_deno" / "core" / "services.toml", "rb") as fh:
        services = tomllib.load(fh).get("service", [])
    entrees, modules = entrees_des_services(services)
    b = bilan_imports(entrees, _locaux_du_depot())
    for svc, mod in modules.items():  # services lances en `-m` sur un module tiers (netcfg_mcp...)
        if _module_absent(mod.split(".")[0]):
            b["manquants_requis"].setdefault(mod.split(".")[0], []).append(svc)
            b["services_bloques"] = sorted(set(b["services_bloques"]) | {svc})
    RUNTIME.mkdir(parents=True, exist_ok=True)
    (RUNTIME / "imports.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    return "MESURE", {"services_python": len(entrees) + len(modules), "services_bloques": len(b["services_bloques"]),
                      "manquants_requis": b["manquants_requis"], "manquants_paresseux": b["manquants_paresseux"],
                      "manquants_optionnels": {m: len(v) for m, v in b["manquants_optionnels"].items()},
                      # ecartes car propres a l'AUTRE systeme : dits, jamais effaces
                      "hors_plateforme": {m: len(v) for m, v in b["hors_plateforme"].items()}}


# --- Organisme COMPLET (owner 2026-10-08 : « aucune concession sur les services ») -----------------------------------
# Le superviseur lance TOUS les services declares actifs, comme sur le poste de reference ; on mesure, service par
# service, ce qui tourne et POURQUOI le reste echoue, et la RAM. Etat MESURE : observer avant d'enforcer (non bloquant).
STABILISATION_S = int(os.environ.get("NOKIDO_ORGANISME_STABILISATION_S", "420"))
_RAISONS = ("launch failed", "not open yet", "quarantine", "startCmd failed", "SIGKILL", "exit", "failed", "error")


def classer_service(e: dict) -> str:
    """Etat d'un service lu dans /supervisor/status. `running` SANS pid n'est pas une preuve de vie."""
    e = e or {}
    st, pid, rs = e.get("status"), e.get("pid"), e.get("restarts") or 0
    if st == "running":
        return "TOURNE" if pid else "ECHEC"
    if st == "sleeping":
        return "ENDORMI"
    if st in ("starting", "restarting"):
        return "BOUCLE" if rs >= 3 else "DEMARRAGE"
    if st in ("quarantine", "degraded", "stopped", "blocked"):  # blocked (18/12) : ressource absente, lisible, non sain
        return "ECHEC"
    return "ILLISIBLE"


def raison_du_journal(nom: str, journal: str) -> str:
    """Derniere ligne du journal du superviseur qui dit pourquoi `nom` ne tourne pas ('' si aucune)."""
    for ligne in reversed(journal.splitlines()):
        if ("%s:" % nom) in ligne and any(k in ligne for k in _RAISONS):
            return ligne.strip()[:300]
    return ""


def bilan_organisme(statut: dict, journal: str, actifs: list, propres=frozenset()) -> dict:
    """Chaque service declare actif : son etat, et sa raison quand il ne tourne pas. Un absent du statut est DIT.
    Un service `propre_au_poste` (decision owner du 08/10 : le runner de la CI privee) que le superviseur n'a pas
    demarre est PROPRE_AU_POSTE, pas ABSENT : son absence sur une autre machine est voulue, pas un trou."""
    vus = (statut or {}).get("services") or {}
    services, compte = {}, {}
    for nom in actifs:
        etat = classer_service(vus[nom]) if nom in vus else ("PROPRE_AU_POSTE" if nom in propres else "ABSENT")
        services[nom] = {"etat": etat, "raison": "" if etat in ("TOURNE", "ENDORMI", "PROPRE_AU_POSTE")
                         else raison_du_journal(nom, journal),
                         **({k: vus[nom].get(k) for k in ("status", "pid", "restarts")} if nom in vus else {})}
        compte[etat] = compte.get(etat, 0) + 1
    return {"services": services, "compte": compte}


def _ram_utilisee_go():
    try:
        import psutil
        return round(psutil.virtual_memory().used / 2**30, 2)
    except Exception:  # noqa: BLE001 -- mesure indisponible : DITE (None), jamais 0
        return None


def _descendants_sans_psutil(pid):
    """Descendants par `pgrep -P` (Linux et macOS), en largeur. Le banc tourne sur l'interpreteur du RUNNER, ou psutil
    n'est pas installe : parcours paquet 3 OS du 13/10, « No module named 'psutil' », racine tuee seule."""
    vus, file = [], [pid]
    while file:
        r = subprocess.run(["pgrep", "-P", str(file.pop())], capture_output=True, text=True, errors="replace")
        for x in r.stdout.split():
            vus.append(int(x))
            file.append(int(x))
    return vus


def _arreter_arbre(p):
    try:
        import psutil
    except ImportError:
        if WIN:
            r = subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, text=True,
                               errors="replace")
            print("[organisme] arret de l'arbre par taskkill /T (psutil absent du banc) : rc %s" % r.returncode,
                  flush=True)
        else:
            enfants = _descendants_sans_psutil(p.pid)
            for pid in reversed(enfants):
                try:
                    os.kill(pid, 9)
                except OSError:  # muet-ok : processus deja parti entre pgrep et kill, rien a dire de plus
                    pass
            print("[organisme] arret de l'arbre par pgrep -P (psutil absent du banc) : %d enfant(s)" % len(enfants),
                  flush=True)
        p.kill()
        return
    try:
        for enfant in psutil.Process(p.pid).children(recursive=True):
            enfant.kill()
    except Exception as e:  # noqa: BLE001 -- arbre deja parti ou illisible : on tue au moins la racine, et on le DIT
        print("[organisme] arret des services enfants incomplet (%s: %s) ; racine tuee seule" % (type(e).__name__, e),
              flush=True)
    p.kill()


@etape("organisme", "dependances")
def _organisme():
    deno = shutil.which("deno") or str(Path.home() / ".deno" / "bin" / ("deno.exe" if WIN else "deno"))
    with open(ROOT / "proxy_deno" / "core" / "services.toml", "rb") as fh:
        declares = [s for s in tomllib.load(fh).get("service", []) if not s.get("disabled")]
    actifs = [s["name"] for s in declares]
    propres = {s["name"] for s in declares if s.get("propre_au_poste")}
    journal = RUNTIME / "logs" / "superviseur.log"
    # Comme l'installeur : les chemins de CETTE machine d'abord (`nokido-doctor --ecrire-vars`), sinon le superviseur
    # lance les chemins generises du dist (`%USERPROFILE%/...`) -- 1re mesure du 08/10 : 0 service sur 60.
    doc = shutil.which("nokido-doctor")
    rc_vars, sortie_vars = sh([doc, "--ecrire-vars"], timeout=120) if doc else (None, "nokido-doctor introuvable")
    ram_avant = _ram_utilisee_go()
    jeton = secrets.token_hex(16)  # ephemere, propre a cette mesure
    # Windows administrateur : le CHEMIN DE L'INSTALLEUR (decisions owner des 08 et 09/10) -- comptes runAs crees par
    # forge_sandbox_setup, superviseur en tache planifiee SYSTEM (seul SYSTEM peut CreateProcessAsUser). Mesure 3 :
    # lances sous le compte du runner, les 10 services runAs ne pouvaient pas changer de compte.
    systeme = WIN and _est_admin()
    # Linux / macOS (owner 09/10, « Go, superviseur root ») : le meme chemin que install.sh, sous sudo sans mot de passe
    # (runners heberges). Mesure 4 : sous le compte du runner, les 10 services runAs mouraient sur win32event.
    racine = (not WIN) and sh(["sudo", "-n", "true"], timeout=30)[0] == 0
    comptes = tache = amorce = None
    p = None
    if systeme:
        comptes = sh([sys.executable, "tools/forge_sandbox_setup.py"], timeout=2400)
        # Coffre d'une machine neuve (owner 09/10) : secrets generes au coffre RESERVE sous SYSTEM, persona TPM, jetons
        # d'agents. Mesure 4 : TaskExecutor « FORGE_MCP_TOKEN manquant », pairs « APPARIEMENT introuvable ».
        amorce = sh([sys.executable, "tools/install_boot_hook.py", "--amorcer"], timeout=1200)
        a_noter = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Nokido" / "appariement_a_noter.txt"
        a_noter.unlink(missing_ok=True)  # les codes ne sont jamais lus par la mesure : effaces
        tache = sh([sys.executable, "tools/install_boot_hook.py", "--installer", "--env",
                    "LAFORGE_SUPERVISOR_TOKEN=" + jeton], timeout=300)
        journal = ROOT / "logs" / "supervisor" / "laforge-master.tache.log"
    elif racine:
        comptes = sh(["sudo", "-n", sys.executable, "tools/forge_sandbox_setup.py"], timeout=1200)
        amorce = sh(["sudo", "-n", sys.executable, "tools/install_boot_hook.py", "--amorcer"], timeout=1200)
        coffre = ("/Library/Application Support/Nokido/coffre" if sys.platform == "darwin"
                  else "/var/lib/nokido/coffre")
        sh(["sudo", "-n", "rm", "-f", coffre + "/appariement_a_noter.txt"], timeout=30)  # jamais lus par la mesure
        tache = sh(["sudo", "-n", "env", "NOKIDO_DENO=" + deno, sys.executable, "tools/install_boot_hook.py",
                    "--installer", "--env", "LAFORGE_SUPERVISOR_TOKEN=" + jeton], timeout=300)
        journal = ROOT / "logs" / "supervisor" / "laforge-master.tache.log"
    else:
        p = demarrer([deno, "run", "-A", "proxy_deno/core/supervisor.ts"], journal,
                     env={"LAFORGE_SUPERVISOR_TOKEN": jeton})
    try:
        if attendre_http("http://127.0.0.1:8765/supervisor/status", 240) != 200:
            return "FAIL", "superviseur muet sur :8765 ; %s" % queue(journal)
        time.sleep(STABILISATION_S)
        with urllib.request.urlopen("http://127.0.0.1:8765/supervisor/status", timeout=30) as r:
            statut = json.loads(r.read())
        ram_apres = _ram_utilisee_go()
        b = bilan_organisme(statut, queue(journal, 4_000_000), actifs, propres)
        b["ram_go"] = {"avant": ram_avant, "apres": ram_apres,
                       "organisme": None if None in (ram_avant, ram_apres) else round(ram_apres - ram_avant, 2)}
        b["stabilisation_s"] = STABILISATION_S
        b["vars_machine"] = {"rc": rc_vars, "sortie": sortie_vars.strip()[-1500:]}
        b["superviseur"] = ("tache planifiee SYSTEM" if systeme
                            else "superviseur root (systemd / launchd)" if racine else "compte du runner")
        if systeme or racine:
            b["comptes"] = {"rc": comptes[0], "sortie": comptes[1].strip()[-2500:]}
            b["amorcage"] = {"rc": amorce[0], "sortie": amorce[1].strip()[-3000:]}
            b["tache"] = {"rc": tache[0], "sortie": tache[1].strip()[-1000:]}
        RUNTIME.mkdir(parents=True, exist_ok=True)
        (RUNTIME / "organisme.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
        ko = {n: (s["etat"], s["raison"][:160]) for n, s in b["services"].items()
              if s["etat"] not in ("TOURNE", "ENDORMI", "PROPRE_AU_POSTE")}
        # `ne_tournent_pas` d'abord : le journal coupe le detail a 300 caracteres et perdait les NOMS (23/12).
        return "MESURE", {"ne_tournent_pas": ko, "actifs_declares": len(actifs), "compte": b["compte"],
                          "ram_go": b["ram_go"],
                          "superviseur": b["superviseur"], "vars_machine": b["vars_machine"],
                          **({"comptes_rc": comptes[0], "amorcage_rc": amorce[0], "tache_rc": tache[0]}
                             if systeme or racine else {})}
    finally:
        if systeme:
            sh([sys.executable, "tools/install_boot_hook.py", "--arreter"], timeout=180)
        elif racine:
            sh(["sudo", "-n", sys.executable, "tools/install_boot_hook.py", "--arreter"], timeout=180)
        else:
            _arreter_arbre(p)


def code_de_sortie() -> int:
    """MESURE n'echoue jamais le job (observer avant d'enforcer) ; FAIL et ILLISIBLE, si."""
    return 0 if all(r.get("etat") in ("PASS", "NON_TESTE", "MESURE") for n, r in R.items() if n != "_") else 1


def resume() -> str:
    lignes = ["## Installation complete -- %s" % PLATEFORME, "", "| Etape | Etat | Detail |", "|---|---|---|"]
    for nom, r in R.items():
        if nom != "_":
            lignes.append("| %s | %s | %s |" % (nom, r["etat"], str(r["detail"]).replace("|", "/").replace("\n", " ")[:220]))
    return "\n".join(lignes) + "\n"


# ── MODE --paquet : le PAQUET publie, hors de tout clone (owner 2026-10-13) ───────────────────────────────────────
# « Il faut absolument fiabiliser completement le lancement fonctionnel total de Nokido. » Le mode par defaut installe
# depuis le CLONE (requirements + editable) : il ne prouve rien du paquet PyPI, et le README avouait « the hub starts
# and serves from the wheel : not measured yet ». Ce mode suit le parcours du README pour un inconnu -- pip install,
# doctor, hub, les trois verifications documentees, premier usage, arret, desinstallation -- dans un venv NEUF, cwd
# hors du depot, port dedie (LAFORGE_HUB_PORT) : il ne touche ni le clone ni un hub deja present sur 8766.
# Defaut = l'ORGANISME COMPLET (owner 08/10 : « aucune concession sur les services ») ; le CORE seul est un client.
PAQUET = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--paquet=")), "nokido-agent[organisme]")
VENV_P = RUNTIME / "venv-paquet"
HORS_P = RUNTIME / "hors-depot"
HOME_P = RUNTIME / "home-inconnu"
PORT_P = int(os.environ.get("NOKIDO_PARCOURS_PORT", "18766"))
_P: dict = {}


def _bin(nom: str) -> Path:
    return VENV_P / ("Scripts" if WIN else "bin") / (nom + (".exe" if WIN else ""))


def _env_p() -> dict:
    """L'environnement d'un INCONNU : aucune variable LAFORGE_/NOKIDO_ (un poste de dev en porte des dizaines, qui
    pointeraient le hub du paquet vers les donnees du vrai Nokido), un HOME vierge a lui. Seul le port est pose."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONPATH", "VIRTUAL_ENV") and not k.upper().startswith(("LAFORGE_", "NOKIDO_"))}
    env.update(PYTHONSAFEPATH="1", PYTHONUNBUFFERED="1", PYTHONFAULTHANDLER="1", LAFORGE_HUB_PORT=str(PORT_P),
               HOME=str(HOME_P), USERPROFILE=str(HOME_P))
    if WIN:
        env.update(APPDATA=str(HOME_P / "AppData" / "Roaming"), LOCALAPPDATA=str(HOME_P / "AppData" / "Local"))
    return env


def _sh_p(cmd, timeout=600):
    """Commande du parcours : cwd HORS du depot, PYTHONPATH retire -- le clone ne peut pas nourrir le paquet."""
    p = subprocess.run([str(c) for c in cmd], cwd=HORS_P, env=_env_p(), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _home_noms():
    """Ce que le parcours a cree dans SON home (vierge au depart) : la desinstallation doit savoir quoi y nettoyer."""
    try:
        return {str(p.relative_to(HOME_P)) for p in HOME_P.rglob("*")
                if p.is_dir() and len(p.relative_to(HOME_P).parts) <= 2}
    except OSError:
        return None


@etape("paquet_venv")
def _p_venv():
    import venv
    for d in (VENV_P, HORS_P, HOME_P):
        shutil.rmtree(d, ignore_errors=True)
    HORS_P.mkdir(parents=True, exist_ok=True)
    for d in (HOME_P / "AppData" / "Roaming", HOME_P / "AppData" / "Local") if WIN else (HOME_P,):
        d.mkdir(parents=True, exist_ok=True)
    _P["home_avant"] = _home_noms()
    venv.EnvBuilder(with_pip=True, clear=True).create(VENV_P)
    return ("PASS", str(VENV_P)) if _bin("python").exists() else ("FAIL", "venv cree sans interpreteur")


# 1/11 : run main de la v0.20.17 lance 2 min apres la publication -- pip ne voyait pas encore la version (« Could not
# find a version that satisfies »). Une propagation d'index n'est pas une panne : on reessaie sur CE seul motif, borne.
_NON_SERVIE = ("Could not find a version that satisfies the requirement", "No matching distribution found")
_REESSAIS_INDEX, _PAS_INDEX_S = 6, 30


@etape("paquet_install", "paquet_venv")
def _p_install():
    for essai in range(1, _REESSAIS_INDEX + 1):
        rc, out = _sh_p([_bin("python"), "-m", "pip", "install", "--no-cache-dir", PAQUET], timeout=2700)
        if not rc or not any(m in out for m in _NON_SERVIE) or essai == _REESSAIS_INDEX:
            break
        print("[paquet_install] version pas encore servie par l'index (essai %d/%d) : nouvel essai dans %d s"
              % (essai, _REESSAIS_INDEX, _PAS_INDEX_S), flush=True)
        time.sleep(_PAS_INDEX_S)
    if rc:
        return "FAIL", out[-1500:]
    # pip ne fait qu'AVERTIR quand l'extra demande n'existe pas dans la version servie, et rend 0 : l'inconnu croit
    # avoir l'organisme et n'a que le noyau (mesure du 13/10 : [organisme] -> hub mort sur « No module uvicorn »).
    absents = [l.strip() for l in out.splitlines() if "does not provide the extra" in l]
    if absents:
        return "FAIL", "extra absent de la version servie : %s" % " | ".join(absents)[:600]
    _rc, ver = _sh_p([_bin("python"), "-c", "import importlib.metadata as m; print(m.version('nokido-agent'))"])
    return "PASS", "%s -> nokido-agent %s" % (PAQUET, ver.strip()[-40:])


@etape("paquet_hors_clone", "paquet_install")
def _p_hors_clone():
    rc, out = _sh_p([_bin("python"), "-c", "import nokido_agent as n; print(getattr(n, '__file__', None) "
                     "or list(n.__path__)[0])"])
    chemin = out.strip().splitlines()[-1] if out.strip() else ""
    if rc or not chemin:
        return "FAIL", out[-600:]
    dans_venv = Path(chemin).resolve().is_relative_to(VENV_P.resolve())
    return ("PASS" if dans_venv else "FAIL"), "nokido_agent importe depuis %s" % chemin


@etape("paquet_composants", "paquet_install")
def _p_composants():
    """`nokido-composants --tout` : binaires, modeles et Knowledge Pack epingles -- la commande que le doctor nomme.
    NOKIDO_PARCOURS_COMPOSANTS=llama,modeles restreint la liste (mesure locale) ; sinon tout, comme l'inconnu.

    Chiffrement at-rest OBLIGATOIRE (decision owner 20/10) : sans VeraCrypt/cryptsetup ni refus consigne,
    `nokido-composants` refuse de poser. La presence se lit par la SONDE DU PRODUIT (chemins usuels compris : VeraCrypt
    s'installe hors du PATH sous Windows) ; absent, le parcours passe un refus EXPLICITE motive « runner CI »."""
    choix = [c for c in os.environ.get("NOKIDO_PARCOURS_COMPOSANTS", "").split(",") if c.strip()]
    args = [a for c in choix for a in ("--composant", c.strip())] or ["--tout"]
    try:
        present = bool(composants().chiffrement_present())
    except Exception as e:  # noqa: BLE001 -- sonde illisible : refus explicite, et on le DIT
        present = False
        print("[paquet_composants] sonde du chiffrement illisible (%s) : refus explicite" % type(e).__name__, flush=True)
    prov = None
    if not present:
        prov = provisionner_chiffrement(platform.system())
        try:
            present = bool(composants().chiffrement_present())
        except Exception as e:  # noqa: BLE001 -- sonde illisible : refus explicite, et on le DIT
            present = False
            print("[paquet_composants] sonde du chiffrement illisible (%s) : refus explicite" % type(e).__name__, flush=True)
    refus = arguments_chiffrement_recette(present, platform.system(), provision=prov)
    rc, out = _sh_p([_bin("nokido-composants")] + args + refus, timeout=5400)
    if present and prov and prov.get("tente"):
        dit = "chiffrement PRESENT (provisionne : %s)" % prov.get("tente")
    elif present:
        dit = "chiffrement PRESENT"
    else:
        dit = "chiffrement ABSENT : refus explicite (%s)" % refus[2]
    return ("PASS" if rc == 0 else "FAIL"), "%s ; rc %s ; %s" % (dit, rc, out[-1500:])


@etape("paquet_doctor", "paquet_install")
def _p_doctor():
    rc, out = _sh_p([_bin("nokido-doctor")], timeout=300)
    bloquant = next((l.strip() for l in out.splitlines() if l.strip().startswith("BLOQUANT")), "aucun BLOQUANT")
    return ("PASS" if rc == 0 else "FAIL"), "rc %s ; %s || %s" % (rc, bloquant, out[-1500:])


@etape("paquet_secrets", "paquet_install")
def _p_secrets():
    """Verification 2 du README : `nokido-secrets status`."""
    rc, out = _sh_p([_bin("nokido-secrets"), "status"], timeout=120)
    return ("PASS" if rc == 0 else "FAIL"), "rc %s ; %s" % (rc, out[-800:])


@etape("paquet_hub", "paquet_install")
def _p_hub():
    """Verification 1 du README : le hub DU PAQUET (entry point nokido-hub) repond sur /health."""
    journal = RUNTIME / "logs" / "hub_paquet.log"
    journal.parent.mkdir(parents=True, exist_ok=True)
    p = _PROCESSUS["hub_paquet"] = subprocess.Popen([str(_bin("nokido-hub"))], cwd=HORS_P, env=_env_p(),
                                                    stdout=open(journal, "w", encoding="utf-8"),
                                                    stderr=subprocess.STDOUT)
    fin, st = time.time() + 300, None
    while time.time() < fin and st != 200:
        if p.poll() is not None:   # mort : inutile d'attendre un /health qui ne viendra pas -- on dit de quoi
            return "FAIL", "hub MORT (rc %s) avant /health ; %s" % (p.returncode, queue(journal, 1500))
        st = attendre_http("http://127.0.0.1:%d/health" % PORT_P, 6)
    return ("PASS" if st == 200 else "FAIL"), "HTTP %s ; %s" % (st, queue(journal, 1500))


def _mcp(corps: dict, session=None):
    entetes = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if session:
        entetes["Mcp-Session-Id"] = session
    req = urllib.request.Request("http://127.0.0.1:%d/mcp" % PORT_P, data=json.dumps(corps).encode("utf-8"),
                                 headers=entetes, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.headers.get("Mcp-Session-Id"), r.read(400000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:   # le corps d'une erreur HTTP DIT pourquoi : on le garde
        return e.code, None, e.read(4000).decode("utf-8", "replace")
    except OSError as e:
        return None, None, "%s: %s" % (type(e).__name__, e)


def nb_outils(corps: str) -> int:
    """Outils annonces par une reponse tools/list, en JSON simple OU en flux SSE (lignes « data: »)."""
    for bloc in [corps] + [l[5:].strip() for l in corps.splitlines() if l.startswith("data:")]:
        try:
            d = json.loads(bloc)
        except ValueError:  # muet-ok : bloc SSE non JSON (event:, ligne vide) -- le suivant est essaye, 0 dit l'absence
            continue
        outils = (d.get("result") or {}).get("tools") if isinstance(d, dict) else None
        if isinstance(outils, list):
            return len(outils)
    return 0


@etape("paquet_mcp_doc", "paquet_hub")
def _p_mcp_doc():
    """Verification 3 du README, MOT POUR MOT (tools/list sans initialize) : c'est elle qu'un inconnu tapera."""
    st, _s, corps = _mcp({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    n = nb_outils(corps)
    return ("PASS" if st == 200 and n else "FAIL"), "HTTP %s ; %d outils ; %s" % (st, n, corps[:600])


@etape("paquet_mcp_protocole", "paquet_hub")
def _p_mcp_protocole():
    """La forme du protocole MCP : initialize, puis tools/list dans la session rendue."""
    st, sess, corps = _mcp({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "nokido-acceptance", "version": "1"}}})
    if st != 200:
        return "FAIL", "initialize HTTP %s ; %s" % (st, corps[:600])
    _mcp({"jsonrpc": "2.0", "method": "notifications/initialized"}, sess)
    st, _s, corps = _mcp({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, sess)
    n = nb_outils(corps)
    return ("PASS" if st == 200 and n else "FAIL"), "session %s ; HTTP %s ; %d outils ; %s" % (
        bool(sess), st, n, corps[:400])


@etape("paquet_rag_sans_cle", "paquet_hub")
def _p_rag_sans_cle():
    """Ce qu'un appelant ANONYME (ring 3) obtient de rag sur une installation neuve. MESURE et non porte : decision
    owner 13/10, « rien ne s'ouvre aux anonymes » -- la porte est le premier usage documente (CLI, jeton EDITOR)."""
    question, attendu = REQUETES[0]
    st, _s, corps = _mcp({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
        "name": "rag", "arguments": {"action": "search", "topic": question, "limit": 5}}})
    refuse = "GATE_DENIED" in corps or '"isError": true' in corps or '"isError":true' in corps
    verdict = "SERVI" if st == 200 and reponse_installation_juste(corps) and not refuse else "REFUSE" if refuse else "ILLISIBLE"
    return "MESURE", "%s ; HTTP %s ; %s" % (verdict, st, corps[:900])


@etape("paquet_premiere_requete_cli", "paquet_hub")
def _p_premiere_requete_cli():
    """Le premier usage DOCUMENTE (decision owner 13/10) : `nokido hub rag {...}`. Le CLI presente lui-meme le jeton
    derive EDITOR seme par nokido-composants ; aucune cle de fournisseur, aucun jeton a copier. Juge sur le contenu."""
    question, attendu = REQUETES[0]
    charge = json.dumps({"action": "search", "topic": question, "limit": 5})
    rc, out = _sh_p([_bin("nokido"), "hub", "rag", charge], timeout=180)
    refuse = "GATE_DENIED" in out
    ok = rc == 0 and reponse_installation_juste(out) and not refuse
    motif = "" if ok else ("refus GATE_DENIED" if refuse else motif_reponse_installation(out) or "rc %s" % rc)
    return ("PASS" if ok else "FAIL"), "rc %s ; motif : %s ; %s" % (rc, motif or "-", out[-900:])


@etape("paquet_premier_usage", "paquet_hub")
def _p_premier_usage():
    """« First use » du README : tools/call ask provider=auto. Sans fournisseur ni modele local, la reponse doit le
    DIRE ; MESURE tant qu'on n'a pas tranche ce qu'un inconnu sans cle doit obtenir (observer avant d'enforcer)."""
    st, _s, corps = _mcp({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ask", "arguments": {
        "provider": "auto", "message": "Explain how Nokido's RAG works in three lines."}}})
    return "MESURE", "HTTP %s ; %s" % (st, corps[:900])


@etape("paquet_arret", "paquet_hub")
def _p_arret():
    p = _PROCESSUS.pop("hub_paquet", None)
    if p is None:
        return "ILLISIBLE", "processus du hub perdu"
    if WIN:   # nokido-hub.exe est un LANCEUR : son enfant python tient le port, tuer le lanceur seul ne suffit pas
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    _arreter_arbre(p)
    time.sleep(3)
    st = attendre_http("http://127.0.0.1:%d/health" % PORT_P, 6)
    return ("PASS" if st is None else "FAIL"), "apres arret, /health rend %s" % st


@etape("paquet_desinstallation", "paquet_install")
def _p_desinstallation():
    """La procedure du README : `nokido-composants --desinstaller --purger` (liens de donnees, binaires construits,
    donnees de l'utilisateur), puis pip uninstall ; ensuite ce qui RESTE : import, entry points, fichiers du paquet,
    et ce que le hub a cree ailleurs. Le critere ne bouge pas : rien ne doit rester dans le dossier du paquet."""
    rc_d, out_d = _sh_p([_bin("nokido-composants"), "--desinstaller", "--purger"], timeout=600)
    if rc_d:
        return "FAIL", "nokido-composants --desinstaller rc %s ; %s" % (rc_d, out_d[-800:])
    rc, out = _sh_p([_bin("python"), "-m", "pip", "uninstall", "-y", "nokido-agent"], timeout=600)
    if rc:
        return "FAIL", out[-800:]
    entrees = [n for n in ("nokido-hub", "nokido-doctor", "nokido-secrets") if _bin(n).exists()]
    dossiers = [p for p in VENV_P.rglob("nokido_agent") if p.is_dir()]
    code_reste = [f for d in dossiers for f in d.rglob("*.py")]
    # Ce qui reste et n'est pas du code = ce que l'organisme a ECRIT dans le dossier de son paquet (1 386 modules
    # derivent leur racine de __file__ : installe, cette racine est site-packages). pip ne l'enleve pas, et ce reste
    # se laisse encore importer comme paquet-espace-de-noms : une desinstallation qui se croit propre ne l'est pas.
    donnees = sorted({f.relative_to(d).parts[0] for d in dossiers for f in d.rglob("*")
                      if f.is_file() and f.suffix not in (".py", ".pyc")})
    avant, apres = _P.get("home_avant"), _home_noms()
    home = sorted(apres - avant) if avant is not None and apres is not None else "ILLISIBLE"
    cwd = sorted(p.name for p in HORS_P.iterdir()) if HORS_P.exists() else []
    propre = not code_reste and not entrees and not donnees
    return ("PASS" if propre else "FAIL"), (
        "code restant %d fichier(s) ; entry points restants %s ; DONNEES laissees dans le dossier du paquet %s ; "
        "crees dans HOME %s ; crees dans le cwd %s" % (len(code_reste), entrees, donnees, home, cwd))


def ecrire_junit(r: dict, chemin: Path, suite: str = "acceptance") -> Path:
    """Etapes du rapport en JUnit XML (owner 2/11, GitLab « Unit test reports ») : PASS/MESURE = cas reussi,
    FAIL = <failure> portant le motif, NON_TESTE = <skipped> portant le motif. L'onglet Tests du pipeline montre
    l'etape en echec sans traces ni JSON a ouvrir."""
    import xml.etree.ElementTree as ET
    racine = ET.Element("testsuites")
    s = ET.SubElement(racine, "testsuite", name=suite, tests=str(len(r)),
                      failures=str(sum(1 for v in r.values() if isinstance(v, dict) and v.get("etat") == "FAIL")))
    for nom, v in r.items():
        v = v if isinstance(v, dict) else {"etat": "FAIL", "detail": str(v)}
        c = ET.SubElement(s, "testcase", classname=suite, name=str(nom), time=str(v.get("duree_s", 0) or 0))
        detail = str(v.get("detail", ""))[:4000]
        if v.get("etat") == "FAIL":
            ET.SubElement(c, "failure", message=detail[:200]).text = detail
        elif v.get("etat") == "NON_TESTE":
            ET.SubElement(c, "skipped", message=detail[:200]).text = detail
        elif detail:
            ET.SubElement(c, "system-out").text = detail
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(racine).write(chemin, encoding="utf-8", xml_declaration=True)
    return Path(chemin)


def main() -> int:
    if any(a == "--paquet" or a.startswith("--paquet=") for a in sys.argv[1:]):
        for f in (_p_venv, _p_install, _p_hors_clone, _p_composants, _p_doctor, _p_secrets, _p_hub, _p_mcp_doc,
                  _p_mcp_protocole, _p_rag_sans_cle, _p_premiere_requete_cli, _p_premier_usage, _p_arret,
                  _p_desinstallation):
            f()
        RUNTIME.mkdir(parents=True, exist_ok=True)
        (RUNTIME / "rapport_paquet.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str),
                                                    encoding="utf-8")
        ecrire_junit(R, RUNTIME / "rapport_paquet.xml", suite="parcours-paquet")
        md = resume()
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
                fh.write(md)
        print(md)
        return code_de_sortie()
    organisme = "--organisme" in sys.argv[1:]
    if organisme:
        # Organisme complet : les protheses et modeles poses, PUIS le superviseur demarre tout -- rien n'est lance a la
        # main avant lui (le hub, l'embedder et l'interface sont SES services ; les lancer avant lui volerait leurs ports).
        # La base est amorcee AVANT le superviseur (forge_db_bootstrap pose le schema seul) : mesure 3, Homeostasis et
        # Hebbian mouraient sur « no such table » (rag_chunks, biblio_link).
        sequence = (_env, _deps, _deps_organisme, _chiffrement, _llama, _modeles, _qdrant, _caddy, _ollama_natif,
                    _dispatcher, _base, _imports, _organisme)
    else:
        # ordre = chemin d'installation documente : protheses et embedder, PUIS le hub (qui pose le schema), PUIS la
        # base et le pack ; doctor a la fin juge l'installation terminee. `_chiffrement` (mesure, 20/10) se tient
        # juste AVANT le premier poseur : l'etape qui arrete rien ne sert qu'a etre vue avant qu'il soit trop tard.
        sequence = (_env, _deps, _chiffrement, _doctor_initial, _llama, _modeles, _embedder, _hub, _base, _pack,
                    _rag_direct, _rag_hub, _ui, _docker, _ollama, _reglage_gpu, _lms, _doctor_final)
    for f in sequence:
        f()
    R.pop("_", None)
    rapport = "rapport_organisme.json" if organisme else "rapport_installation.json"
    (ROOT / rapport).write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    md = resume()
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(md)
    print(md)
    return code_de_sortie()


if __name__ == "__main__":
    sys.exit(main())
