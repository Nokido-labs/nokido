"""NR 01/12 : les brouillons Pipeline B recopiaient le DECOR des pages crawlees.

Mesure (brouillon TRIZ, job_4613ca6465b6) : PATTERNS = menus, connexion, liens d'images scindeks.ceon.rs ; le modele
local recopiait la table et epuisait son budget (1 section sur 7). Cause : _step_digest prenait les 12 PREMIERS
fragments par rowid (le haut de page) et les tronquait brut. Regle : extraits NETTOYES (liens -> texte, images et URL
retirees) et CLASSES par densite de prose + termes du theme. Base FACTICE au schema reel, 0 acces a V:."""
import sqlite3

from nokido_agent.app import forge_watch_agent as wa

THEME = "TRIZ ARIZ Altshuller ideal final result contradiction"
BRUIT = ("[ ](https://scindeks.ceon.rs/Default.aspx) / / / Korisničko ime: * Lozinka: * Zapamti me. "
         "[Registracija.](https://scindeks.ceon.rs/User/Register.aspx) ![](https://scindeks.ceon.rs/images/menu/srb2.png)")
PROSE = ("The contradiction matrix of TRIZ maps an improving parameter against a worsening parameter and proposes "
         "inventive principles; ARIZ refines the problem toward the ideal final result.")


def _base(n_bruit=14):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, role_hint TEXT)")
    c.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, status TEXT, step TEXT, n_ingested INT, n_stored INT)")
    c.execute("INSERT INTO watch_jobs VALUES ('wj_test', 'running', 'digest', 15, 15)")
    rh = "veille:" + THEME[:30]
    for i in range(n_bruit):  # le haut de page vient EN PREMIER (rowid)
        c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?)", ("b%d" % i, BRUIT, "https://doi.org/x", "watch_veille", rh))
    c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?)", ("p0", PROSE, "https://doi.org/x", "watch_veille", rh))
    return c


def test_extrait_propre_retire_liens_images_url():
    e = wa._extrait_propre("voir [la matrice](https://a.b/c) ![](https://a.b/i.png) et https://x.y/z fin")
    assert "https://" not in e and "](" not in e
    assert "la matrice" in e and "fin" in e


def test_la_prose_passe_avant_le_decor(tmp_path):
    r = wa._step_digest(_base(), "wj_test", THEME, docs_dir=tmp_path)
    txt = open(r["draft_path"], encoding="utf-8").read()
    patterns = txt.split("## 2.")[0]
    assert "contradiction matrix of TRIZ" in patterns
    assert "scindeks.ceon.rs/images" not in patterns
    assert "](https://" not in patterns


def test_fragment_sans_prose_ecarte_des_extraits(tmp_path):
    r = wa._step_digest(_base(), "wj_test", THEME, docs_dir=tmp_path)
    patterns = open(r["draft_path"], encoding="utf-8").read().split("## 2.")[0]
    assert "Lozinka" not in patterns
