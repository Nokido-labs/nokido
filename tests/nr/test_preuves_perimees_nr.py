"""NR 04/12 (P0 point 5, lot A « invalidation ») : une fiche promue cite des preuves E<n> dont le tag porte l'empreinte
sha8 du texte ET le chunk_id. Si le fragment a change, est retire (active=0) ou a disparu, la preuve est PERIMEE /
RETIREE / ABSENTE et la veille ne reste pas « completed ». Lecture par CLE PRIMAIRE seulement (jamais de balayage).
Tag ancien (sans chunk_id) = ILLISIBLE, signale, n'invalide pas (absence de preuve d'identite = INCERTAIN, pas NON)."""
import sqlite3

from nokido_agent.app import forge_watch_agent as W

TXT = "The scheduler preempts low-priority tasks to make room for high-priority ones."


def _base(pk=True):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT%s, text TEXT, active INTEGER DEFAULT 1)" % (" PRIMARY KEY" if pk else ""))
    c.execute("INSERT INTO rag_chunks (id, text) VALUES ('c1', ?)", (TXT,))
    return c


def _matiere():
    return W._section_matiere([("c1", "https://doi.org/x", TXT)])


def test_preuve_intacte():
    assert W.etat_des_preuves(_matiere(), _base())["E1"]["etat"] == "INTACTE"


def test_texte_change_perimee():
    c = _base()
    c.execute("UPDATE rag_chunks SET text='autre chose' WHERE id='c1'")
    assert W.etat_des_preuves(_matiere(), c)["E1"]["etat"] == "PERIMEE"


def test_fragment_retire():
    c = _base()
    c.execute("UPDATE rag_chunks SET active=0 WHERE id='c1'")
    assert W.etat_des_preuves(_matiere(), c)["E1"]["etat"] == "RETIREE"


def test_fragment_disparu_absente():
    c = _base()
    c.execute("UPDATE rag_chunks SET id='c_autre' WHERE id='c1'")  # le chunk_id cite n'existe plus
    assert W.etat_des_preuves(_matiere(), c)["E1"]["etat"] == "ABSENTE"


def test_tag_ancien_sans_chunk_id_illisible():
    ancien = "## 0. MATIERE\n\n[E1 %s https://doi.org/x] %s\n" % ("0" * 8, TXT)
    assert W.etat_des_preuves(ancien, _base())["E1"]["etat"] == "ILLISIBLE"


def test_plan_sans_index_ne_lit_rien():
    """Table sans cle primaire = SCAN : refuse, ILLISIBLE, jamais un balayage de la base RAG."""
    assert W.etat_des_preuves(_matiere(), _base(pk=False))["E1"]["etat"] == "ILLISIBLE"


def test_seules_les_preuves_citees_sont_lues():
    assert W.etat_des_preuves(_matiere(), _base(), ids={"E9"}) == {}


def test_revalider_branche_l_invalidation():
    import inspect
    src = inspect.getsource(W.revalider_verdict_veille)
    assert "etat_des_preuves(" in src and '"preuves_perimees"' in src
