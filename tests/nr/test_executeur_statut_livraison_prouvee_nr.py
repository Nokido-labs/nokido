"""NR (20/11) : une livraison prouvee ne finit pas « failed » muet.

Cas 1 (job_2adf4bca) : 2 commits livres, preuve RED ROUGE, JSON final OK_DONE -> statut `completed` ; si l'executeur
l'a compte 0 commit (effet observe) le commit qu'il a lui-meme fait suffit. Jamais `failed` sans motif ecrit.
Cas 2 (job_a9685e2f) : crash de COLLECTE au commit RED dont l'erreur nomme un fichier CREE par le commit de code =
rouge recevable (RED_COLLECTE) ; tout autre crash reste INDETERMINE.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402

_NOTE = ("commit executeur de 2 fichier(s) en 2 commits (RED 1 tests, 1 code) : fix(x): y ; "
         "preuve RED : tests ROUGES sur le commit RED seul (1 failed, 1 passed)")
_FIN = '{"intent":"OK_DONE","pointer_ref":"cd5f4cc9f","commit_message":"fix(x): y"}'


class _Conn:
    def execute(self, *_a, **_k):
        class _C:
            def fetchone(self):
                return None
        return _C()

    def close(self):
        pass


def _cloture(monkeypatch, effet_tete, ok=True):
    vus = []
    monkeypatch.setattr(T, "_db", lambda: _Conn())
    monkeypatch.setattr(T, "_mark_done", lambda _c, _t, result, ok_, **k: vus.append((ok_, result)))
    monkeypatch.setattr(T, "_noter_cause_echec", lambda *a, **k: None)
    monkeypatch.setattr(T, "_hub_call", lambda *a, **k: None)
    detail = "%s\n[executeur] %s | agent a fini.\n%s" % (effet_tete, _NOTE, _FIN)
    T._clore_delegation("tache_nr_livraison", "jeton", ok, detail, intent="OK_DONE")
    return vus[-1]


def test_livraison_prouvee_effet_lu_done(monkeypatch):
    ok, _res = _cloture(monkeypatch, "commits produits : 2 (a..b) ; fichiers non commites : 0")
    assert ok is True


def test_livraison_prouvee_effet_compte_zero_reste_done(monkeypatch):
    # le worktree a ete rebase sur alpha : le compte observe dit 0, mais l'executeur a commite lui-meme 2 commits
    ok, _res = _cloture(monkeypatch, "commits produits : 0 (a..b) ; fichiers non commites : 0")
    assert ok is True


def test_jamais_failed_sans_motif(monkeypatch):
    ok, res = _cloture(monkeypatch, "commits produits : 0 (a..b) ; fichiers non commites : 0", ok=False)
    if not ok:
        assert "[MOTIF" in res


def test_red_collecte_fichier_cree_par_le_commit_de_code():
    sortie = ("ERROR collecting tests/nr/test_n.py\nE   FileNotFoundError: [Errno 2] No such file or directory: "
              "'tools/neuf.py'\n!!! Interrupted: 1 error during collection !!!")
    assert T._fichier_cree_nomme_en_collecte(sortie, ["tools/neuf.py"]) == "tools/neuf.py"


def test_red_collecte_autre_fichier_reste_indetermine():
    sortie = ("E   FileNotFoundError: [Errno 2] No such file or directory: 'autre.txt'\n"
              "!!! Interrupted: 1 error during collection !!!")
    assert T._fichier_cree_nomme_en_collecte(sortie, ["tools/neuf.py"]) == ""
    # hors collecte : rien
    assert T._fichier_cree_nomme_en_collecte("FileNotFoundError: 'tools/neuf.py'", ["tools/neuf.py"]) == ""


def _git(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True)


def test_rejeu_reel_collecte_cassee_rouge(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_n.py").write_text("DATA = open('donnee_neuve.txt').read()\n\ndef test_a():\n    assert DATA\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "red")
    sha = subprocess.run(["git", "-C", str(tmp_path), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    etat, extrait = T._rejouer_tests_sur_commit(str(tmp_path), sha, ["tests/test_n.py"], fournis=["donnee_neuve.txt"])
    assert etat == "ROUGE" and "RED_COLLECTE" in extrait
    etat2, _ = T._rejouer_tests_sur_commit(str(tmp_path), sha, ["tests/test_n.py"], fournis=["autre.txt"])
    assert etat2 == "INDETERMINE"
