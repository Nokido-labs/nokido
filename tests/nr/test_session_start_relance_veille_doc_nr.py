# -*- coding: utf-8 -*-
"""NR 16/11 -- une NOUVELLE version du CLI vue au demarrage relance la veille des docs (--ingest-si-neuf).

Mesure : 2.1.319 -> 2.1.325 vue par le hook [audit-prompts], qui ne faisait qu'AFFICHER « re-ingerer la page » ;
rien ne lancait forge_cli_version_watch --ingest-si-neuf (aucun planificateur trouve). Un rappel n'est pas un geste.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import claude_session_start as css  # noqa: E402


def _espion():
    appels = []

    def popen(args, **kw):
        appels.append(list(map(str, args)))
        return object()
    return appels, popen


def test_nouvelle_version_lance_la_veille_une_fois():
    appels, popen = _espion()
    msg = css.relancer_veille_doc_si_nouvelle_version("2.1.319", "2.1.325", popen=popen)
    assert len(appels) == 1
    assert appels[0][-2].endswith("forge_cli_version_watch.py") and appels[0][-1] == "--ingest-si-neuf"
    assert msg and "2.1.325" in msg


def test_section_audit_relance_seulement_par_le_point_d_entree(tmp_path):
    import json
    etat_f = tmp_path / "etat.json"
    etat_f.write_text(json.dumps({"vu": {"version": "2.1.319"}, "audite": {"version": "2.1.319"}}), encoding="utf-8")
    tr = tmp_path / "t.jsonl"
    tr.write_text(json.dumps({"version": "2.1.325"}) + "\n", encoding="utf-8")
    entree = json.dumps({"model": "claude-opus-5-5", "transcript_path": str(tr)})
    vus = []
    texte = css.section_audit(entree, etat_f, relancer_veille=lambda a, v: vus.append((a, v)) or "[veille-doc] ok")
    assert vus == [("2.1.319", "2.1.325")] and "[veille-doc]" in texte
    etat_f.write_text(json.dumps({"vu": {"version": "2.1.319"}, "audite": {"version": "2.1.319"}}), encoding="utf-8")
    css.section_audit(entree, etat_f)  # sans lanceur : rien (aucune exception, aucun processus)


def test_meme_version_ou_illisible_ne_lance_rien():
    appels, popen = _espion()
    assert css.relancer_veille_doc_si_nouvelle_version("2.1.325", "2.1.325", popen=popen) is None
    assert css.relancer_veille_doc_si_nouvelle_version("2.1.325", None, popen=popen) is None
    assert css.relancer_veille_doc_si_nouvelle_version(None, "2.1.325", popen=popen) is None
    assert appels == []
