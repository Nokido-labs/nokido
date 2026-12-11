# -*- coding: utf-8 -*-
"""NR 06/12 (owner « archiver et remettre a digerer », fiche NixOS wj_bfd16b12ae promue creuse et fausse) : l'organe
n'avait AUCUN geste pour retirer une fiche promue (docs/veilles est hors zone agent). `retirer_fiche` l'ARCHIVE (jamais
supprimee) avec son motif sous docs/veilles/archives_retirees/, puis revalide le verdict de la veille : sans fiche, il
ne peut plus etre `completed`. Refuse ce qui n'est pas une fiche a la racine de docs/veilles."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402


def _docs(tmp_path):
    d = tmp_path / "docs" / "veilles"
    d.mkdir(parents=True)
    f = d / "fiche_x_2026-12-05.md"
    f.write_text("## PATTERNS\n- x\n\n## NR\nwj_bfd16b12ae\n", encoding="utf-8")
    return d, f


def test_retirer_archive_avec_motif_et_revalide(tmp_path, monkeypatch):
    d, f = _docs(tmp_path)
    vus = []
    monkeypatch.setattr(W, "revalider_verdict_veille",
                        lambda jid, **k: vus.append(jid) or {"ok": False, "status": "ingere_non_digere"})
    r = W.retirer_fiche(f.name, motif="NOKIDO_EXISTING faux", docs_dir=d)
    arch = d / "archives_retirees" / f.name
    assert r["statut"] == "RETIREE" and not f.exists() and arch.exists(), r
    assert "NOKIDO_EXISTING faux" in (d / "archives_retirees" / (f.stem + ".motif.txt")).read_text(encoding="utf-8")
    assert vus == ["wj_bfd16b12ae"] and r["verdict"]["status"] == "ingere_non_digere"


def test_retirer_marque_le_candidat_d_analyse_pour_qu_il_ne_revienne_pas(tmp_path, monkeypatch):
    """06/12 ~01 h (fiche Letta retiree) : son candidat __organe restait promouvable -- le lot suivant republiait la
    MEME fiche. Le retrait marque les candidats d'analyse de la veille (refus de contenu) ; un 2e --retirer sur une
    fiche deja archivee pose seulement les marques (DEJA_RETIREE)."""
    d, f = _docs(tmp_path)
    ca = d / "candidats"
    ca.mkdir()
    org = ca / "brouillon_wj_bfd16b12ae_t_2026-12-04__organe.md"
    org.write_text("x", encoding="utf-8")
    det = ca / "brouillon_wj_bfd16b12ae_t_2026-12-04__deterministe.md"
    det.write_text("x", encoding="utf-8")
    monkeypatch.setattr(W, "revalider_verdict_veille", lambda jid, **k: {"status": "ingere_non_digere"})
    r = W.retirer_fiche(f.name, motif="faux", docs_dir=d)
    assert W.refus_contenu_courant(ca, org) and not W.refus_contenu_courant(ca, det), r
    assert r["candidats_marques"] == [org.name], r
    (ca / ".refus_contenu" / (org.stem + ".json")).unlink()
    r2 = W.retirer_fiche(f.name, motif="faux", docs_dir=d)
    assert r2["statut"] == "DEJA_RETIREE" and W.refus_contenu_courant(ca, org), r2


def test_refuse_hors_fiche_ou_sans_motif(tmp_path):
    d, f = _docs(tmp_path)
    assert W.retirer_fiche("../x.md", motif="m", docs_dir=d)["statut"] == "REFUSE"
    assert W.retirer_fiche("brouillons/fiche_y.md", motif="m", docs_dir=d)["statut"] == "REFUSE"
    assert W.retirer_fiche(f.name, motif="", docs_dir=d)["statut"] == "REFUSE"
    assert f.exists()


def test_cli_retirer(tmp_path, monkeypatch, capsys):
    _spec = importlib.util.spec_from_file_location("fvr_retirer", ROOT / "tools" / "forge_veille_redigerer.py")
    L = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(L)
    vus = []
    monkeypatch.setattr(W, "retirer_fiche", lambda nom, *, motif, **k: vus.append((nom, motif)) or {"statut": "RETIREE"})
    assert L.main(["--retirer", "fiche_x.md", "--motif", "faux"]) == 0
    assert vus == [("fiche_x.md", "faux")] and "RETIREE" in capsys.readouterr().out
