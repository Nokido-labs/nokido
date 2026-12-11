"""NR : rechargement du code a vide (decision pure, sans reseau ni base)."""
from tools import forge_task_executor as ex


def test_change_et_a_vide_sort():
    assert ex._doit_recharger("a" * 64, "b" * 64, 0, False, True) is True


def test_delegation_en_vol_ne_sort_pas():
    assert ex._doit_recharger("a", "b", 1, False, True) is False


def test_tache_reclamee_ne_sort_pas():
    assert ex._doit_recharger("a", "b", 0, True, True) is False


def test_inchange_ne_sort_pas():
    assert ex._doit_recharger("a", "a", 0, False, True) is False


def test_illisible_ne_sort_pas():
    assert ex._doit_recharger("a", None, 0, False, True) is False
    assert ex._doit_recharger(None, "b", 0, False, True) is False


def test_interrupteur_zero(monkeypatch):
    monkeypatch.setenv("LAFORGE_EXEC_RECHARGE_A_VIDE", "0")
    assert ex._recharge_actif() is False
    assert ex._doit_recharger("a", "b", 0, False, ex._recharge_actif()) is False
    monkeypatch.delenv("LAFORGE_EXEC_RECHARGE_A_VIDE")
    assert ex._recharge_actif() is True


def test_empreinte(tmp_path):
    f = tmp_path / "x.py"
    f.write_text("a")
    e1 = ex._empreinte_code([f])
    f.write_text("b")
    assert e1 and ex._empreinte_code([f]) != e1
    assert ex._empreinte_code([tmp_path / "absent.py"]) is None


# --- gardes ajoutees ---

def test_non_committe_ne_sort_pas():
    assert ex._doit_recharger("a", "b", 0, False, True, False, True) is False


def test_git_illisible_ne_sort_pas():
    assert ex._doit_recharger("a", "b", 0, False, True, None, True) is False


def test_ne_compile_pas_ne_sort_pas():
    assert ex._doit_recharger("a", "b", 0, False, True, True, False) is False


def test_committe_et_compile_sort():
    assert ex._doit_recharger("a", "b", 0, False, True, True, True) is True


def test_code_compile(tmp_path):
    ok = tmp_path / "ok.py"
    ok.write_text("x = 1\n")
    ko = tmp_path / "ko.py"
    ko.write_text("def (:\n")
    assert ex._code_compile(ok) is True
    assert ex._code_compile(ko) is False
    assert ex._code_compile(tmp_path / "absent.py") is False


def test_code_committe_hors_depot_ou_git_illisible(tmp_path, monkeypatch):
    f = tmp_path / "x.py"
    f.write_text("a")
    assert ex._code_committe(f) is None  # hors du depot
    import subprocess

    def boom(*a, **k):
        raise OSError("git absent")
    monkeypatch.setattr(subprocess, "run", boom)
    assert ex._code_committe(ex.Path(ex.__file__)) is None


def test_code_committe_compare_les_deux_hashes(monkeypatch):
    import subprocess

    class R:
        def __init__(self, out):
            self.returncode, self.stdout = 0, out

    def fake(h_loc, h_head):
        def run(cmd, **k):
            assert k.get("shell", False) is False and k.get("timeout") == 10
            return R(h_loc if cmd[1] == "hash-object" else h_head)
        return run
    monkeypatch.setattr(subprocess, "run", fake("abc\n", "abc\n"))
    assert ex._code_committe(ex.Path(ex.__file__)) is True
    monkeypatch.setattr(subprocess, "run", fake("abc\n", "def\n"))
    assert ex._code_committe(ex.Path(ex.__file__)) is False


def test_delai_etalement_deterministe_et_borne():
    noms = [f"agent_{i}" for i in range(300)] + ["", None]
    ds = [ex._delai_etalement(n) for n in noms]
    assert all(0 <= d <= 90 for d in ds)
    assert ds == [ex._delai_etalement(n) for n in noms]
    assert len(set(ds)) > 20  # reellement etale


def test_tache_arrivee_pendant_le_delai_ne_sort_pas():
    assert ex._doit_recharger("a", "b", 0, True, True, True, True) is False
    assert ex._doit_recharger("a", "b", 2, False, True, True, True) is False
