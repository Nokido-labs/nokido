"""NR 28/11 (choix owner) : la politique pair-local de la passerelle :7777 s'aligne sur les executants (bac, worktree
par identite et provenance), pas sur des noms de processus.

Mesure 28/11 : opencode.exe pid 20860 (executeur OPENCODE_NEMOTRON) classe « INDETERMINE : aucune liste d'autorises :
politique non encore decidee » (logs/supervisor/NokidoOpenAIProxy.log 00:13-00:14). Absence de preuve = INDETERMINE,
jamais NON ; identite prouvee lancee par l'executeur d'une AUTRE identite = REFUSE (mesure, blocage desarme).
"""
import inspect

import nokido_agent.app.forge_pair_local as PL

_IDENT = {"pid": 20860, "process": "opencode.exe", "chemin": None, "raison": ""}


def _monter(monkeypatch, executeur, cwd):
    monkeypatch.setattr(PL, "identifier", lambda port: dict(_IDENT))
    monkeypatch.setattr(PL, "provenance", lambda pid: {"executeur": executeur, "cwd": cwd, "raison": ""})


def test_executeur_de_la_meme_identite_dans_son_worktree_autorise(monkeypatch):
    _monter(monkeypatch, "OPENCODE_NEMOTRON", r"C:\x\nokido_worktrees\opencode_nemotron")
    v = PL.verdict(57255, {}, identite="OPENCODE_NEMOTRON")
    assert v["etat"] == PL.AUTORISE and "provenance" in v["motif"]


def test_identite_lancee_par_un_autre_executeur_refuse(monkeypatch):
    _monter(monkeypatch, "OPENCODE_GLM", r"C:\x\nokido_worktrees\opencode_glm")
    assert PL.verdict(57255, {}, identite="OPENCODE_NEMOTRON")["etat"] == PL.REFUSE


def test_hors_worktree_n_est_pas_autorise(monkeypatch):
    _monter(monkeypatch, "OPENCODE_NEMOTRON", r"%NOKIDO_ROOT%")
    assert PL.verdict(57255, {}, identite="OPENCODE_NEMOTRON")["etat"] == PL.INDETERMINE


def test_sans_executeur_parent_indetermine_jamais_refuse(monkeypatch):
    _monter(monkeypatch, None, None)
    v = PL.verdict(57255, {}, identite="OPENCODE_NEMOTRON")
    assert v["etat"] == PL.INDETERMINE and "provenance" in v["motif"]


def test_sans_identite_prouvee_comportement_inchange(monkeypatch):
    _monter(monkeypatch, "OPENCODE_NEMOTRON", r"C:\x\nokido_worktrees\opencode_nemotron")
    assert PL.verdict(57255, {})["etat"] == PL.INDETERMINE


def test_la_passerelle_transmet_l_identite_prouvee():
    import nokido_agent.tools.forge_openai_proxy as PX
    src = inspect.getsource(PX)
    assert "identite=_nom if _prouve else None" in src
