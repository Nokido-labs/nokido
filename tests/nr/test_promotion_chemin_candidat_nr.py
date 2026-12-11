"""NR 05/12 (1re promotion reelle d'un candidat delegue) : `--promouvoir docs/veilles/candidats/x.md` a rendu
NON_CONFORME « en-tete candidat absent » alors que le fichier en a un -- le chemin relatif etait lu depuis le
repertoire courant du processus, pas la racine du depot, et un fichier INTROUVABLE etait decrit comme un en-tete
absent (une source muette prise pour un contenu fautif). Relatif = sous la racine ; absent = INTROUVABLE, dit."""
from nokido_agent.app import forge_watch_agent as W


def test_chemin_relatif_resolu_sous_la_racine(tmp_path, monkeypatch):
    rep = tmp_path / "docs" / "veilles" / "candidats"
    rep.mkdir(parents=True)
    (rep / "c.md").write_text("---\nbrouillon: x\n---\n", encoding="utf-8")
    ailleurs = tmp_path / "ailleurs"
    ailleurs.mkdir()
    monkeypatch.chdir(ailleurs)
    r = W.promouvoir_candidat("docs/veilles/candidats/c.md", surface=W.SURFACE_ORGANE_VEILLE, racine=tmp_path,
                              docs_dir=tmp_path / "docs")
    assert r["statut"] != "INTROUVABLE" and "en-tete candidat absent" not in r["raison"], r


def test_candidat_introuvable_dit_tel(tmp_path):
    r = W.promouvoir_candidat("docs/veilles/candidats/absent.md", surface=W.SURFACE_ORGANE_VEILLE, racine=tmp_path,
                              docs_dir=tmp_path / "docs")
    assert r["statut"] == "INTROUVABLE", r
