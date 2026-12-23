"""NR 17/12 : un point d'entree officiel ne cite que des options que son outil declare.

Paye le 17/12 : la garde pipeline-incontournable recommandait
`tools/forge_merge_gate.py --reconcilier ...`, option absente (argparse rc=2,
job_f411c47d45bf) ; l'agent qui suivait le pointeur officiel echouait.
Famille : chaque segment `tools/<outil>.py ...` de chaque point_entree.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
REGISTRE = RACINE / "config" / "pipelines_officiels.json"
SEGMENT = re.compile(r"(tools/[\w./-]+\.py)([^;()]*)")
OPTION = re.compile(r"(?<![\w-])(--[a-z][a-z0-9-]*)")


def _options_citees(point_entree: str):
    for outil, reste in SEGMENT.findall(point_entree or ""):
        for opt in OPTION.findall(reste):
            yield outil, opt


def _option_declaree(outil: Path, opt: str) -> bool:
    src = outil.read_text(encoding="utf-8", errors="replace")
    return ('"%s"' % opt) in src or ("'%s'" % opt) in src


def test_options_citees_existent_dans_l_outil():
    reg = json.loads(REGISTRE.read_text(encoding="utf-8"))
    fautes = []
    for p in reg.get("pipelines", []):
        for outil, opt in _options_citees(p.get("point_entree", "")):
            chemin = RACINE / outil
            if not chemin.exists():
                fautes.append("%s : outil absent %s" % (p.get("id"), outil))
            elif not _option_declaree(chemin, opt):
                fautes.append("%s : %s ne declare pas %s" % (p.get("id"), outil, opt))
    assert not fautes, fautes


def test_option_inventee_detectee(tmp_path):
    outil = tmp_path / "outil.py"
    outil.write_text('p.add_argument("--commit")\n', encoding="utf-8")
    assert _option_declaree(outil, "--commit")
    assert not _option_declaree(outil, "--reconcilier")
    assert list(_options_citees("tools/x.py --reconcilier <sha> ; voie hub")) == [("tools/x.py", "--reconcilier")]
