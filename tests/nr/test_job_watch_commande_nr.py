# -*- coding: utf-8 -*-
"""NR 17/12 : le veilleur suit une COMMANDE deposee au tray (cmd-<hex>), pas seulement un ordre.

Vecu 17/12 : cmd-db6b3eb2fb3b (SEC-COF-019) deposee, aucun Monitor possible -- `--ordre` ne lisait que
logs/ordres_bureau.jsonl (cle `evenement`), les commandes vivent dans le journal des commandes (cle `evt`,
forge_ordres_bureau._evenements_commandes). Owner 13/12 : « toute decision deposee au tray = Monitor aussitot »."""
import importlib
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE, RACINE / "tools"):
    sys.path.insert(0, str(p))


@pytest.fixture(name="cli")
def _cli():
    """Module du veilleur."""
    return importlib.import_module("forge_job_watch_cli")


def _horloge():
    t = [0.0]

    def h():
        t[0] += 1.0
        return t[0]
    return h


def test_commande_faite_rend_la_main_avec_l_extrait(cli):
    """Le premier evenement de fin (faite) est imprime avec son extrait, puis rc 0."""
    tours = iter([[{"evt": "depose", "id": "cmd-abc123"}],
                  [{"evt": "depose", "id": "cmd-abc123"},
                   {"evt": "faite", "id": "cmd-abc123", "texte": "DENY present : data/machine_vault.dat"}]])
    lignes = []
    rc = cli.surveiller_commande("cmd-abc123", max_s=50, intervalle=0, lire=lambda: next(tours),
                                 ecrire=lignes.append, horloge=_horloge(), dormir=lambda s: None)
    assert rc == 0
    assert any("faite" in l and "DENY present" in l for l in lignes)


def test_commande_annulee_rend_la_main(cli):
    """Annulee est aussi une fin : rc 0, dit annulee."""
    lignes = []
    rc = cli.surveiller_commande("cmd-abc123", max_s=50, intervalle=0,
                                 lire=lambda: [{"evt": "annulee", "id": "cmd-abc123"}],
                                 ecrire=lignes.append, horloge=_horloge(), dormir=lambda s: None)
    assert rc == 0 and any("annulee" in l for l in lignes)


def test_autre_commande_ignoree_puis_delai(cli):
    """Les evenements d'une AUTRE commande ne terminent rien ; delai depasse = rc 3, dit en attente."""
    lignes = []
    rc = cli.surveiller_commande("cmd-abc123", max_s=3, intervalle=0,
                                 lire=lambda: [{"evt": "faite", "id": "cmd-zzz999"}],
                                 ecrire=lignes.append, horloge=_horloge(), dormir=lambda s: None)
    assert rc == 3 and any("en attente" in l for l in lignes)


def test_journal_illisible_dit_illisible(cli):
    """Illisible n'est pas « pas de decision » (UNKNOWN != NO)."""
    def refus():
        raise PermissionError("acces refuse")
    lignes = []
    rc = cli.surveiller_commande("cmd-abc123", max_s=2, intervalle=0, lire=refus, ecrire=lignes.append,
                                 horloge=_horloge(), dormir=lambda s: None)
    assert rc == 3 and any("ILLISIBLE" in l for l in lignes)


def _garde_monitor(commande: str) -> int:
    """Rejoue tools/bash_guard.py comme le hook PreToolUse : rc 0 = forme admise."""
    import json
    import subprocess

    entree = json.dumps({"tool_name": "Monitor", "tool_input": {"command": commande}})
    r = subprocess.run([sys.executable, str(RACINE / "tools" / "bash_guard.py")], input=entree, text=True,
                       errors="replace", capture_output=True, timeout=60, check=False)
    return r.returncode


def test_garde_monitor_admet_la_commande_tray_et_refuse_un_chemin():
    """La forme Monitor sanctionnee admet `--ordre cmd-<hex>` ; un identifiant hors forme reste refuse."""
    base = '"C:/Users/x/miniforge3/python.exe" "C:/r/Nokido/tools/forge_job_watch_cli.py" --ordre '
    assert _garde_monitor(base + "cmd-db6b3eb2fb3b --max-s 1700") == 0
    assert _garde_monitor(base + "ordre-abc123") == 0
    assert _garde_monitor(base + "cmd-../x") != 0


def test_option_ordre_accepte_cmd_et_aiguille(cli, monkeypatch):
    """`--ordre cmd-<hex>` aiguille vers surveiller_commande ; un id hors forme reste refuse."""
    vus = []
    monkeypatch.setattr(cli, "surveiller_commande", lambda cid, **k: vus.append(cid) or 0)
    assert cli.main(["--ordre", "cmd-db6b3eb2fb3b"]) == 0 and vus == ["cmd-db6b3eb2fb3b"]
    assert cli.main(["--ordre", "cmd-../x"]) == 2
