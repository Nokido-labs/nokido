"""NR : une source RAG citee n'est pas un chemin de fichier a trouver dans le commit (_rapport_invente)."""
import os
import subprocess

from tools import forge_task_executor as fte


def _git(wd, *a):
    subprocess.run(["git", "-C", str(wd), "-c", "user.email=t@t", "-c", "user.name=t", *a],
                   check=True, capture_output=True)


def _depot(tmp_path, rapport: str):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "forge_npu.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "app" / "autre.py").write_text("x = 1\n", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    av = subprocess.run(["git", "-C", str(tmp_path), "rev-parse", "HEAD"], capture_output=True, text=True,
                        check=True).stdout.strip()
    os.makedirs(tmp_path / "docs" / "rapports")
    (tmp_path / "docs" / "rapports" / "r.md").write_text(rapport, encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "rapport")
    return fte._rapport_invente(str(tmp_path), (av,))


def test_citations_rag_non_inventees(tmp_path):
    rap = ("- github:Brainchip-Inc/akida_examples/examples/edge/plot_1_edge_learning_kws.py\n"
           "- web:doc.brainchipinc.com/examples/plot_0.py\n"
           "- docker_mcp:x/y/z.py\n- memory:a/b.py\n- https://example.com/q/w.py\n"
           "- Inc/akida_examples/e.py [chunk:abc123]\n")
    assert _depot(tmp_path, rap) is None


def test_module_existant_hors_commit_non_invente(tmp_path):
    assert _depot(tmp_path, "Voir app/forge_npu.py et app/autre.py.\n") is None


def test_chemin_local_inexistant_invente(tmp_path):
    motif = _depot(tmp_path, "Voir app/fantome.py et infra/nulle.py.\n")
    assert motif and "[RAPPORT_INVENTE]" in motif
