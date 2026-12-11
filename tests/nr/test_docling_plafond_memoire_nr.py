"""NR : docling (conversion PDF du crawl de veille) est BORNE en memoire.

Mesure 07/12 ~23 h : pid 17288 = sandbox/venvs/docling python tools/forge_docling_convert.py
arxiv.org_pdf_1307.5059v1.pdf, enfant du worker de veille, 12,8 Go et croissant ; RAM hote 88 %, l'admission
refusait tout job. `MarkerConverter._convert_docling` ne bornait que la DUREE (subprocess.run timeout=900).
Le garde coupe l'ARBRE au-dela de NOKIDO_DOCLING_RSS_CAP_MB et le PDF est ecarte avec son motif.
Piege 04/12 (interblocage) : stdout=PIPE doit etre LU pendant l'attente -- une sortie volumineuse ne doit pas figer.
"""
# pylint: disable=wrong-import-position  # sys.path avant l'import du module teste (motif du depot)
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_rag_store as rs  # noqa: E402


def test_arbre_au_dela_du_plafond_coupe_vite():
    """Un enfant qui alloue 400 Mo sous un plafond de 150 Mo est coupe bien avant le delai."""
    code = "x = bytearray(400 * 1024 * 1024); import time; time.sleep(60)"
    t0 = time.time()
    rc, out, err, motif = rs.MarkerConverter._run_docling_borne([sys.executable, "-c", code], 60, 150)
    assert "plafond" in motif, (rc, motif, err[-200:])
    assert time.time() - t0 < 30, "le garde doit couper bien avant le delai"


def test_sortie_volumineuse_sans_interblocage():
    """8 Mo sur stdout passent : les pipes sont lus pendant l'attente (piege du 04/12)."""
    code = "import sys; sys.stdout.write('x' * (8 * 1024 * 1024)); print(); print('{\"ok\": true}')"
    rc, out, err, motif = rs.MarkerConverter._run_docling_borne([sys.executable, "-c", code], 60, 2000)
    assert motif == "" and rc == 0, (rc, motif, err[-200:])
    assert out.strip().endswith('{"ok": true}') and len(out) > 8 * 1024 * 1024


def test_delai_depasse_rend_un_motif():
    """La borne de duree reste, et elle se dit."""
    _rc, _out, _err, motif = rs.MarkerConverter._run_docling_borne(
        [sys.executable, "-c", "import time; time.sleep(30)"], 2, 2000)
    assert "delai" in motif


# ORPHELIN (07/12 23:15:55, laforge-master.log) : « Sleeping NokidoWatchAgent » = TerminateProcess du worker SEUL ;
# le docling (lance par le lanceur du venv, donc petit-enfant) lui a survecu. Le superviseur ne peut pas couper
# l'arbre de tout service (les run_job detaches du hub doivent survivre) : c'est l'ENFANT qui doit mourir avec son
# parent -> Job Object KILL_ON_JOB_CLOSE, cree suspendu pour que le petit-enfant du lanceur y naisse aussi.
_ENFANT_LANCEUR = (
    "import pathlib, subprocess, sys, time\n"
    "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
    "pathlib.Path(sys.argv[1]).write_text(str(g.pid))\n"
    "time.sleep(120)\n"
)


def _attendre_pid(fichier, delai=30):
    fin = time.time() + delai
    while time.time() < fin:
        if fichier.exists() and fichier.read_text().strip():
            return int(fichier.read_text())
        time.sleep(0.2)
    raise AssertionError("le petit-enfant n'a pas ecrit son pid")


def _mort_ou_tue(pid, delai=8):
    """True si `pid` meurt seul dans `delai` ; sinon le tue (hygiene : un rouge ne laisse pas d'orphelin)."""
    import psutil
    try:
        p = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return True
    _morts, vivants = psutil.wait_procs([p], timeout=delai)
    for v in vivants:
        v.kill()
    return not vivants


def test_delai_depasse_emporte_le_petit_enfant(tmp_path):
    """Au delai, l'arbre entier part : proc.kill ne tuait que le lanceur, le vrai docling survivait."""
    if os.name != "nt":
        return
    f = tmp_path / "pid.txt"
    _rc, _out, _err, motif = rs.MarkerConverter._run_docling_borne(
        [sys.executable, "-c", _ENFANT_LANCEUR, str(f)], 4, 2000)
    assert "delai" in motif
    assert _mort_ou_tue(_attendre_pid(f, 5)), "petit-enfant ORPHELIN apres le delai"


def test_mort_du_worker_emporte_docling(tmp_path):
    """Le worker tue d'un coup (sommeil du superviseur) : son docling meurt avec lui."""
    if os.name != "nt":
        return
    import subprocess
    import psutil
    f = tmp_path / "pid.txt"
    worker = (
        "import sys; sys.path.insert(0, sys.argv[1]); import forge_rag_store as rs\n"
        "rs.MarkerConverter._run_docling_borne([sys.executable, '-c', sys.argv[2], sys.argv[3]], 120, 2000)\n"
    )
    w = subprocess.Popen([sys.executable, "-c", worker, str(ROOT / "app"), _ENFANT_LANCEUR, str(f)])
    try:
        petit = _attendre_pid(f, 60)
        enfants = [c.pid for c in psutil.Process(w.pid).children()]
        w.kill()  # TerminateProcess du worker seul, comme le delestage
        w.wait(10)
        assert _mort_ou_tue(petit), "docling ORPHELIN apres la mort du worker"
        assert all(_mort_ou_tue(c) for c in enfants), "lanceur ORPHELIN apres la mort du worker"
    finally:
        if w.poll() is None:
            w.kill()


def test_convert_docling_ecarte_au_plafond(tmp_path, monkeypatch):
    """Chemin reel de _convert_docling : le motif du plafond devient l'ecart du PDF, sans exception."""
    snap = tmp_path / "models--docling-project--docling-layout-heron" / "snapshots" / "abc"
    snap.mkdir(parents=True)
    (snap / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))
    monkeypatch.setenv("NOKIDO_DOCLING_PYTHON", sys.executable)
    monkeypatch.setenv("NOKIDO_DOCLING", "1")
    vus = {}

    def faux(cmd, delai, cap_mb):
        vus["cap"] = cap_mb
        return -9, "", "", "docling au-dela du plafond memoire (%d Mo) : arbre coupe" % cap_mb

    monkeypatch.setattr(rs.MarkerConverter, "_run_docling_borne", staticmethod(faux))
    monkeypatch.setenv("NOKIDO_DOCLING_RSS_CAP_MB", "1234")
    texte, meta, ecarte = rs.MarkerConverter._convert_docling(tmp_path / "x.pdf")
    assert texte == "" and "plafond" in ecarte
    assert vus["cap"] == 1234


# CACHE NEGATIF (07/12) : arxiv.org_pdf_1307.5059v1.pdf converti DEUX fois (crawl_pdf_3hm3zixk puis
# crawl_pdf_vwe5yxbr : 12,8 puis 22 Go). Un PDF ecarte au plafond ou au delai ne relance plus docling tant que la
# borne n'a pas ete relevee ; cle = CONTENU (sha256), pas le chemin temporaire. Le repli pdfplumber reste.
def _montage_cache(tmp_path, monkeypatch, sortie=None):
    snap = tmp_path / "models--docling-project--docling-layout-heron" / "snapshots" / "abc"
    snap.mkdir(parents=True)
    (snap / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))
    monkeypatch.setenv("NOKIDO_DOCLING_PYTHON", sys.executable)
    monkeypatch.setenv("NOKIDO_DOCLING", "1")
    monkeypatch.setenv("NOKIDO_DOCLING_RSS_CAP_MB", "1234")
    monkeypatch.setenv("NOKIDO_DOCLING_ECARTS", str(tmp_path / "ecarts.json"))
    monkeypatch.delenv("NOKIDO_DOCLING_ECART_TTL_J", raising=False)
    appels = []

    def faux(cmd, delai, cap_mb):
        appels.append(cap_mb)
        return sortie or (-9, "", "", "docling au-dela du plafond memoire (%d Mo) : arbre coupe" % cap_mb)

    monkeypatch.setattr(rs.MarkerConverter, "_run_docling_borne", staticmethod(faux))
    pdfs = []
    for nom in ("crawl_a", "crawl_b"):
        (tmp_path / nom).mkdir()
        pdfs.append(tmp_path / nom / "arxiv.org_pdf_1307.5059v1.pdf")
        pdfs[-1].write_bytes(b"%PDF-1.4 meme contenu")
    return pdfs, appels


def test_pdf_ecarte_au_plafond_pas_retente(tmp_path, monkeypatch):
    """Meme contenu, autre dossier temporaire : docling n'est PAS relance, et l'ecart le dit."""
    (a, b), appels = _montage_cache(tmp_path, monkeypatch)
    assert "plafond" in rs.MarkerConverter._convert_docling(a)[2]
    _t, _m, ecarte = rs.MarkerConverter._convert_docling(b)
    assert len(appels) == 1, appels
    assert "deja ecarte" in ecarte and "plafond" in ecarte, ecarte


def test_plafond_releve_retente(tmp_path, monkeypatch):
    """La borne relevee rend sa chance au PDF : le cache ne fige pas une decision prise sous une autre borne."""
    (a, b), appels = _montage_cache(tmp_path, monkeypatch)
    rs.MarkerConverter._convert_docling(a)
    monkeypatch.setenv("NOKIDO_DOCLING_RSS_CAP_MB", "5000")
    rs.MarkerConverter._convert_docling(b)
    assert appels == [1234, 5000]


def test_ttl_expire_retente(tmp_path, monkeypatch):
    """Un ecart perime ne bloque plus."""
    (a, b), appels = _montage_cache(tmp_path, monkeypatch)
    rs.MarkerConverter._convert_docling(a)
    monkeypatch.setenv("NOKIDO_DOCLING_ECART_TTL_J", "0")
    rs.MarkerConverter._convert_docling(b)
    assert len(appels) == 2


def test_autre_motif_non_memorise(tmp_path, monkeypatch):
    """Seuls plafond et delai entrent au cache : une sortie illisible se retente."""
    (a, b), appels = _montage_cache(tmp_path, monkeypatch, sortie=(1, "", "boom", ""))
    rs.MarkerConverter._convert_docling(a)
    rs.MarkerConverter._convert_docling(b)
    assert len(appels) == 2


def test_plafond_par_defaut_sous_la_mesure():
    """Le defaut coupe avant les 12,8 Go mesures le 07/12."""
    os.environ.pop("NOKIDO_DOCLING_RSS_CAP_MB", None)
    assert 0 < rs.MarkerConverter._docling_cap_mb() < 12_800
