"""NR score sante 02/12 (owner « 100/100 ») : 45 des 46 « journaux actifs sans date » n'etaient pas des journaux
d'organes -- instantanes logs/docker_crash/<AAAAMMJJ_HHMMSS>/ (dates par leur DOSSIER), transcripts de CLI tiers
(sandbox/profils_headless) et copies d'executeurs (sandbox/sauvegardes_executeurs) -- et coutaient -10 au bilan.
Un journal d'organe sans date reste compte (logs/nokido_latest.log, vrai defaut)."""
from pathlib import Path

try:
    from nokido_agent.app import forge_health_diagnostic as H
except ImportError:  # pragma: no cover
    from app import forge_health_diagnostic as H

SANS_DATE = "\n".join("12:00:%02d.000 [INFO] ligne %d" % (i, i) for i in range(10)) + "\n"
DATE = "\n".join("2026-12-02 12:00:%02d [INFO] ligne %d" % (i, i) for i in range(10)) + "\n"


def _ecrire(root: Path, rel: str, texte: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texte, encoding="utf-8")


def _arbre(tmp_path: Path) -> dict:
    _ecrire(tmp_path, "logs/docker_crash/20261202_185019/electron-2026-x.log", SANS_DATE)
    _ecrire(tmp_path, "logs/docker_crash/20261130_141442/Docker Desktop.exe.stderr.log", SANS_DATE)
    _ecrire(tmp_path, "sandbox/profils_headless/agy_1/.gemini/antigravity-cli/cli.log", SANS_DATE)
    _ecrire(tmp_path, "sandbox/sauvegardes_executeurs/CLAUDE/job_x/sandbox/workspace/sweep.jsonl", SANS_DATE)
    _ecrire(tmp_path, "logs/organe_muet.log", SANS_DATE)
    _ecrire(tmp_path, "logs/organe_date.log", DATE)
    return H.audit_journal_timestamps(tmp_path)


def test_seul_le_journal_d_organe_sans_date_est_compte(tmp_path):
    r = _arbre(tmp_path)
    assert [u["path"] for u in r["undated"]] == ["logs/organe_muet.log"]
    assert r["undated_count"] == 1


def test_le_journal_du_hub_porte_la_date():
    src = (Path(H.__file__).resolve().parent / "Nokido.py").read_text(encoding="utf-8")
    i = src.index("%(asctime)s.%(msecs)03d [%(levelname)s] %(name)s - %(message)s")
    assert 'datefmt="%Y-%m-%d %H:%M:%S"' in src[i:i + 300]


def test_le_filtre_dit_ce_qu_il_ecarte(tmp_path):
    r = _arbre(tmp_path)
    assert r["dates_par_dossier"] == 2
    assert r["sorties_de_run_ecartees"] >= 2
