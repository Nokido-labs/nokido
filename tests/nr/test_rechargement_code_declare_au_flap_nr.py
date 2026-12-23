"""NR -- la sortie volontaire « code changé sur disque » se déclare au journal des flaps.

Payé le 2026-12-16 : 39 démarrages de NokidoTaskExecutorAntigravity dans la journée,
alerte flap. Autopsie (job_89368e41db19) : les arrêts propres étaient TOUS voulus --
4 recyclages RAM (déjà excusés par `_noter_recyclage`) et 3 sorties « code changé sur
disque : sortie à vide pour rechargement » qui, elles, ne s'excusaient pas : chaque
commit touchant l'exécuteur fabriquait une instabilité fictive.
"""
from __future__ import annotations

from pathlib import Path

from tools import forge_task_executor as te


def test_sortie_voulue_declaree_au_journal(monkeypatch, tmp_path):
    vus = []

    class _FJ:
        FENETRE_SOMMEIL_S = 900

        @staticmethod
        def noter_sommeil(service, ts=None):
            vus.append((service, ts))

    import sys
    import types
    mod = types.ModuleType("nokido_agent.app.forge_flap_journal")
    mod.FENETRE_SOMMEIL_S = 900
    mod.noter_sommeil = _FJ.noter_sommeil
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_flap_journal", mod)
    monkeypatch.setattr(te, "_service_de_l_executeur", lambda f: "NokidoTaskExecutorAntigravity")
    te._declarer_sortie_voulue(tmp_path / "task_executor_antigravity.dernier_recyclage", 1000.0)
    assert vus and vus[0][0] == "NokidoTaskExecutorAntigravity"


def test_service_introuvable_ne_leve_pas(monkeypatch, tmp_path):
    monkeypatch.setattr(te, "_service_de_l_executeur", lambda f: None)
    te._declarer_sortie_voulue(tmp_path / "x.dernier_recyclage", 1.0)


def test_branche_rechargement_declare_avant_de_sortir():
    src = Path(te.__file__).read_text(encoding="utf-8").splitlines()
    i = next(k for k, l in enumerate(src) if "sortie à vide pour rechargement" in l)
    fenetre = "\n".join(src[i:i + 6])
    assert "_declarer_sortie_voulue(" in fenetre, fenetre
    assert fenetre.index("_declarer_sortie_voulue(") < fenetre.index("break")


def test_recyclage_passe_toujours_par_la_meme_excuse(monkeypatch, tmp_path):
    import sys
    import types

    vus = []
    mod = types.ModuleType("nokido_agent.app.forge_flap_journal")
    mod.FENETRE_SOMMEIL_S = 900
    mod.noter_sommeil = lambda service, ts=None: vus.append((service, ts))
    monkeypatch.delenv("LAFORGE_RECYCLAGE_GRACE_S", raising=False)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_flap_journal", mod)
    monkeypatch.setattr(te, "_service_de_l_executeur", lambda _f: "NokidoTaskExecutorAntigravity")

    fichier = tmp_path / "task_executor_antigravity.dernier_recyclage"
    te._noter_recyclage(fichier, 1234.0)
    assert fichier.read_text(encoding="utf-8") == "1234.0"
    assert vus == [("NokidoTaskExecutorAntigravity", 1234.0 - (900.0 - 180.0))]
