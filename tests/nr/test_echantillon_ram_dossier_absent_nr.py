"""NR 21/11 : la campagne RAM (job_6bdc7562d126) est morte a 02 h 43 au PREMIER echantillon,
FileNotFoundError sur C:/tmp/laforge_jobs/out/audit_ram/echantillons_20261121.jsonl : `ecrire_echantillon` ne creait
pas le dossier de sortie. Elle a ete annoncee « en vol » pendant 9 h. Contrat : un dossier de sortie absent est cree ;
la sortie reste bornee au plafond.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "tools", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_process_inventory as fpi  # noqa: E402


def test_dossier_de_sortie_absent_est_cree(tmp_path):
    sortie = tmp_path / "out" / "audit_ram" / "echantillons.jsonl"
    fpi.ecrire_echantillon(sortie, {"ts": 1, "ram_go": 2.5})
    assert sortie.exists()
    assert json.loads(sortie.read_text(encoding="utf-8").splitlines()[0])["ram_go"] == 2.5


def test_sortie_reste_bornee(tmp_path):
    sortie = tmp_path / "x" / "e.jsonl"
    for i in range(5):
        fpi.ecrire_echantillon(sortie, {"i": i}, plafond=3)
    assert [json.loads(l)["i"] for l in sortie.read_text(encoding="utf-8").splitlines()] == [2, 3, 4]
