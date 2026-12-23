"""NR item roadmap P1_suivi_delegations_tout_cli_20261022 (16/12, derogation owner forge_mcp_registry) :
`task status` distingue une reaffectation ILLISIBLE (tasks.db sans colonnes R11, base illisible) de « aucune ».
UNKNOWN != NO : avant, les deux rendaient {} -- une base illisible se lisait « jamais reaffectee »."""
import sqlite3

from nokido_agent.app.forge_mcp_registry import ToolRegistry


class _Faux:
    def __init__(self, fabrique):
        self._fabrique = fabrique

    def _task_db(self):
        return self._fabrique()


def _base(colonnes_r11=True, lien=False):
    def fabrique():
        c = sqlite3.connect(":memory:")
        cols = "id TEXT, job_id TEXT"
        if colonnes_r11:
            cols += (", remplace TEXT, remplacee_par TEXT, motif_reaffectation TEXT, reaff_auteur TEXT,"
                     " reaff_ts TEXT, sha12_consigne_ancienne TEXT, sha12_consigne_nouvelle TEXT")
        c.execute("CREATE TABLE tasks (%s)" % cols)
        if colonnes_r11:
            c.execute("INSERT INTO tasks (id, job_id, remplace) VALUES ('t1', 'j1', ?)", ("t0" if lien else None,))
        else:
            c.execute("INSERT INTO tasks (id, job_id) VALUES ('t1', 'j1')")
        return c
    return fabrique


def _lire(fabrique):
    return ToolRegistry._lien_reaffectation(_Faux(fabrique), "t1", "j1")


def test_colonnes_r11_absentes_inconnu():
    out = _lire(_base(colonnes_r11=False))
    assert out.get("reaff") == "INCONNU", out


def test_base_illisible_inconnu():
    def casse():
        raise sqlite3.OperationalError("database is locked")
    out = _lire(casse)
    assert out.get("reaff") == "INCONNU", out


def test_aucun_lien_reste_vide():
    assert _lire(_base(colonnes_r11=True, lien=False)) == {}


def test_lien_present_rendu():
    out = _lire(_base(colonnes_r11=True, lien=True))
    assert out.get("remplace") == "t0" and "reaff" not in out, out
