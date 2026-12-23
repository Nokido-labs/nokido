"""NR 21/12 -- les cliquets de l'etage 0 ecrivent leurs fichiers temporaires DANS la preuve du run.

Pre-push owner du 21/12 (28da5fb5d -> mesure/slsa-20dec) : « cliquets NON MESURES (rc=3) », etage0 FAIL sur
`PermissionError [WinError 5] ...\\Temp\\pytest-of-user\\pytest-current`. Aucun test rouge : pytest, lance sans
`--basetemp`, prend le dossier temporaire PARTAGE du profil, dont le lien `pytest-current` peut appartenir a un
autre compte. Le meme sha rendait PASS sous le bac et FAIL en session owner -- un verdict qui depend du compte
qui le mesure n'en est pas un. Contrat : la commande pytest des cliquets porte `--basetemp` sous `proof_dir`.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import ci_local as cl  # noqa: E402

NODEID = "tests/nr/x_factice_nr.py::test_a"


def _etage0(tmp_path):
    wt = tmp_path / "wt"
    reg = wt / cl.REGISTRE_CLIQUETS
    reg.parent.mkdir(parents=True, exist_ok=True)
    reg.write_text(json.dumps({"nodeids": [NODEID]}), encoding="utf-8")
    preuve = tmp_path / "preuve"
    preuve.mkdir()
    vus = []

    def executer(argv, **kw):
        vus.append([str(a) for a in argv])
        return subprocess.CompletedProcess(argv, 0, "PASSED %s\n" % NODEID, "")
    cl.etage0(wt, "0" * 40, {}, preuve, executer=executer)
    return preuve, [a for a in vus if NODEID in a]


def test_les_cliquets_ont_leur_basetemp_dans_la_preuve(tmp_path):
    preuve, cmds = _etage0(tmp_path)
    assert cmds, "la commande des cliquets n'a pas ete jouee"
    bt = [a for a in cmds[0] if a.startswith("--basetemp=")]
    assert bt, "pytest des cliquets sans --basetemp : Temp partage du profil (pytest-current) -> %s" % cmds[0]
    assert Path(bt[0].split("=", 1)[1]).resolve().is_relative_to(preuve.resolve()), bt


def _basetemp(cmds):
    return [a for a in cmds[0] if a.startswith("--basetemp=")]


def test_deux_runs_ne_partagent_jamais_leur_basetemp(tmp_path):
    """Negatif : deux preuves distinctes ne pointent jamais vers le MEME dossier temporaire (le Temp partage du
    profil, qu'un autre compte peut posseder, est precisement ce dossier commun)."""
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    _pa, ca = _etage0(tmp_path / "a")
    _pb, cb = _etage0(tmp_path / "b")
    assert _basetemp(ca) and _basetemp(cb), (ca, cb)
    assert _basetemp(ca) != _basetemp(cb), "basetemp commun a deux runs : %s" % _basetemp(ca)
