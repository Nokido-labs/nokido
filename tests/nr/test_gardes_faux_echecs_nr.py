"""NR deux sens : un nom de branche existante n'est pas un fichier absent ; un vrai fichier absent reste refuse."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_task_executor as fte  # noqa: E402


def _git(d, *a):
    subprocess.run(["git", "-C", str(d), "-c", "user.email=t@t", "-c", "user.name=t", *a],
                   check=True, capture_output=True)


def _depot(tmp_path):
    _git(tmp_path, "init", "-q")
    (tmp_path / "a.txt").write_text("x")
    _git(tmp_path, "add", "a.txt")
    _git(tmp_path, "commit", "-q", "-m", "i")
    return str(tmp_path)


def test_branche_existante_passe(tmp_path):
    wd = _depot(tmp_path)
    _git(tmp_path, "branch", "tache/codex/4c574bb013ff")
    assert fte._ref_declare_absent("tache/codex/4c574bb013ff", wd) is None


def test_branche_inexistante_reste_absente(tmp_path):
    wd = _depot(tmp_path)
    assert "absent" in (fte._ref_declare_absent("tache/codex/ffffffffffff", wd) or "")


_REF_A9685E2F = ("tools/bancs/banc_snn_monitor_prod_replay.py; tests/nr/test_banc_snn_monitor_prod_replay_nr.py — "
                 "NR: 1 passé. Backend mesuré: snntorch, réfractaire 1800 s. Le chargeur a fourni 0 échantillon dans "
                 "cet environnement, donc le tableau Q1/Q2 reste indisponible.")


def _ecrire(wd, rel):
    p = Path(wd) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("x")


def test_prose_avec_q1_q2_ne_fait_pas_absent(tmp_path):
    """job_a9685e2f : `Q1/Q2` dans la prose du pointer_ref n'est pas un fichier (faux positif mesure)."""
    wd = _depot(tmp_path)
    _ecrire(wd, "tools/bancs/banc_snn_monitor_prod_replay.py")
    _ecrire(wd, "tests/nr/test_banc_snn_monitor_prod_replay_nr.py")
    rep = '{"intent":"OK_DONE","pointer_ref":"%s"}' % _REF_A9685E2F
    assert fte._artefact_declare_absent(rep, wd) is None


def test_prose_avec_vrai_fichier_absent_reste_refuse(tmp_path, monkeypatch):
    """Meme prose, mais un fichier livre manque : reste ABSENT.
    Hermetique (integrateur 21/11) : `_chemin_existe` cherche aussi dans ROOT et la racine des worktrees de tache ; le
    fichier « absent » du cas reel EXISTE dans le depot depuis le 20/11 -> vert ou rouge selon le checkout. On isole."""
    monkeypatch.setattr(fte, "ROOT", tmp_path / "racine_vide")
    monkeypatch.setattr(fte, "_racine_worktrees_taches", lambda: tmp_path / "taches_vides")
    wd = _depot(tmp_path)
    _ecrire(wd, "tools/bancs/banc_snn_monitor_prod_replay.py")
    rep = '{"intent":"OK_DONE","pointer_ref":"%s"}' % _REF_A9685E2F
    assert "absent" in (fte._artefact_declare_absent(rep, wd) or "")


_REF_CCC7601D = ("worktree opencode_defaut2_ccc7601d81db ; preuves job_d25bae859458 (rouge), "
                 "job_7b74fe701fe2 (12 passed), job_4f6d0b331b92 (57 passed, 1 rouge env hub.log), "
                 "job_0a3523fa40b2 (git status : 2 chemins)")


def test_prose_avec_nom_nu_ne_fait_pas_absent(tmp_path, monkeypatch):
    """job_ccc7601d : `hub.log` cite dans la PROSE du pointer_ref est la CAUSE d'un PermissionError, pas un livrable.
    Un nom NU (ni `/` ni `\\`) extrait d'un morceau de prose n'est pas juge (origine incertaine) : sans ca, le juge
    rend « fichier declare absent : hub.log » et la delegation reelle part en `failed`. Hermetique comme son voisin."""
    monkeypatch.setattr(fte, "ROOT", tmp_path / "racine_vide")
    monkeypatch.setattr(fte, "_racine_worktrees_taches", lambda: tmp_path / "taches_vides")
    wd = _depot(tmp_path)
    rep = '{"intent":"OK_DONE","pointer_ref":"%s"}' % _REF_CCC7601D
    assert fte._artefact_declare_absent(rep, wd) is None
    # frontiere (vrai positif) : un jeton de prose AVEC repertoire reste juge
    assert "absent" in (fte._artefact_declare_absent(
        '{"intent":"OK_DONE","pointer_ref":"livraison faite ; tools/absent_zz_nr.py livre"}', wd) or "")
    # frontiere : un pointer_ref NON prose (nom nu seul) reste juge
    assert "absent" in (fte._artefact_declare_absent('{"intent":"OK_DONE","pointer_ref":"hub.log"}', wd) or "")


def _tete(wd):
    return subprocess.run(["git", "-C", wd, "rev-parse", "HEAD"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=True).stdout.strip()


def _depot_avec_test(tmp_path, avant_txt, apres_txt):
    wd = _depot(tmp_path)
    _ecrire(wd, "tests/test_x.py")
    (Path(wd) / "tests/test_x.py").write_text(avant_txt)
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    h0 = _tete(wd)
    (Path(wd) / "tests/test_x.py").write_text(apres_txt)
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "livraison")
    return wd, (h0, 0)


_T2 = "def test_a():\n    assert f_ancien() == 1\n    assert g_ancien() == 2\n"


def test_tests_touches_adaptation_sans_baisse_acceptee(tmp_path):
    """job_d8cbe626 : renommage dans un test existant, meme nombre d'asserts : pas de refus."""
    wd, avant = _depot_avec_test(tmp_path, _T2, _T2.replace("_ancien", "_nouveau"))
    assert fte._contenu_livre(wd, avant) is None


def test_tests_touches_baisse_dasserts_refusee(tmp_path):
    wd, avant = _depot_avec_test(tmp_path, _T2, "def test_a():\n    assert f_ancien() == 1\n")
    assert "[TESTS TOUCHES]" in (fte._contenu_livre(wd, avant) or "")


def test_tests_touches_suppression_refusee(tmp_path):
    wd = _depot(tmp_path)
    _ecrire(wd, "tests/test_x.py")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    h0 = _tete(wd)
    _git(tmp_path, "rm", "-q", "tests/test_x.py")
    _git(tmp_path, "commit", "-q", "-m", "livraison")
    assert "[TESTS TOUCHES]" in (fte._contenu_livre(wd, (h0, 0)) or "")


def test_fichier_absent_reste_refuse(tmp_path):
    wd = _depot(tmp_path)
    _git(tmp_path, "branch", "docs/rapports/x")
    assert "absent" in (fte._ref_declare_absent("docs/rapports/nexiste_pas_zz.md", wd) or "")
