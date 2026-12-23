# -*- coding: utf-8 -*-
"""NR -- Copilot recoit sa consigne par FICHIER, jamais par stdin (17/12, job_f45d2d6e : `copilot -p` ne lit pas
l'entree standard ; user.message = 93 caracteres, consigne jamais recue, improvisation sur le contexte)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as fte  # noqa: E402


def test_job_copilot_ecrit_la_consigne_et_ne_l_envoie_pas_sur_stdin(tmp_path, monkeypatch):
    monkeypatch.setattr(fte, "DOSSIER_CONSIGNES_COPILOT", tmp_path / "consignes")
    wt = tmp_path / "wt"
    job = fte._job_copilot("job_x/../y", "FAIRE LE TRAVAIL 42", wt)
    assert job["send"] == ""
    args = job["args"]
    i = args.index("--add-dir")
    dossier = Path(args[i + 1])
    fichier = dossier / "consigne.md"
    assert fichier.read_text(encoding="utf-8").startswith("FAIRE LE TRAVAIL 42")
    # le dossier ouvert est celui de la tache, sous le dossier des consignes, hors du worktree
    assert dossier.parent == tmp_path / "consignes" and wt not in dossier.parents
    assert "/" not in dossier.name and "\\" not in dossier.name
    p = args[args.index("-p") + 1]
    assert str(fichier) in p and "entree standard" not in p


def test_args_copilot_jamais_de_drapeau_tout_autoriser(tmp_path):
    args = fte._args_copilot(tmp_path, tmp_path / "c" / "consigne.md")
    assert not set(args) & set(fte._INTERDITS_COPILOT)
    assert args.count("--add-dir") == 1


def test_dossier_par_defaut_hors_de_tout_depot(monkeypatch):
    """3e essai (job_58afcce8) : sous Nokido/sandbox, --add-dir faisait charger les hooks du DEPOT a Copilot, qui
    sortaient en erreur dans son bac a sable -> `view` refuse. Le dossier par defaut n'est dans AUCUN depot git
    (le `~/.claude` du profil n'est pas un reglage de depot : il n'est pas teste)."""
    monkeypatch.delenv("LAFORGE_CONSIGNES_COPILOT", raising=False)
    d = fte._dossier_consignes_copilot_defaut()
    racine_depot = Path(fte.ROOT).resolve()
    assert racine_depot not in d.resolve().parents and d.resolve() != racine_depot
    for p in [d, *d.parents]:
        assert not (p / ".git").exists(), "%s est un depot git" % p


def test_dossier_surcharge_par_l_environnement(monkeypatch, tmp_path):
    monkeypatch.setenv("LAFORGE_CONSIGNES_COPILOT", str(tmp_path / "x"))
    assert fte._dossier_consignes_copilot_defaut() == tmp_path / "x"


def test_sans_consigne_pas_d_add_dir(tmp_path):
    assert "--add-dir" not in fte._args_copilot(tmp_path)
