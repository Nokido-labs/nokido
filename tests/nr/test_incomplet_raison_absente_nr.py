"""NR 07/12 (motifs du jour : 2 INCOMPLETS a raison « None », 15:47 et 18:09) : l'escalade rendait un resultat sans
`raison` -> _marquer_incomplet ecrivait str(None). Un incomplet sans cause est ILLISIBLE, jamais « None » : la marque
dit que l'appelant n'a pas donne de raison."""
import json

from nokido_agent.app import forge_watch_agent as W


def test_raison_none_n_est_jamais_ecrite_none(tmp_path):
    br = tmp_path / "wj_x_brouillon.md"
    br.write_text("x", encoding="utf-8")
    W._marquer_incomplet(tmp_path, br, None)
    d = json.loads((tmp_path / W._REP_INCOMPLETS / "wj_x_brouillon.json").read_text(encoding="utf-8"))
    assert d["raison"] not in ("None", ""), d
    assert "RAISON_ABSENTE" in d["raison"], d


def test_raison_vide_aussi(tmp_path):
    br = tmp_path / "wj_y_brouillon.md"
    br.write_text("x", encoding="utf-8")
    W._marquer_incomplet(tmp_path, br, "")
    d = json.loads((tmp_path / W._REP_INCOMPLETS / "wj_y_brouillon.json").read_text(encoding="utf-8"))
    assert "RAISON_ABSENTE" in d["raison"], d
