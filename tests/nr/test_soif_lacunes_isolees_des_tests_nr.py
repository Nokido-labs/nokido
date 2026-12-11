# -*- coding: utf-8 -*-
"""06/12 (mesure job_e300820ef6a7) : la lacune REELLE f31b54584d5a425c portait 4 x « wj_nr » dans son historique --
les NR de run_once traversaient lancer_pistes, qui ecrivait le VRAI registre des lacunes (et armait son refractaire de
24 h sur un faux lancement). Meme motif que « k864 / wj_x » du 30/11, dont le correctif (02/12) n'isolait que le
journal. Sous pytest, aucune ecriture du registre REEL ; un registre redirige (tmp_path) s'ecrit normalement."""
from nokido_agent.app import forge_epistemic_veille as ev


def test_registre_reel_jamais_ecrit_sous_pytest(monkeypatch):
    ecrits = []
    monkeypatch.setattr(ev.os, "replace", lambda a, b: ecrits.append(str(b)))
    ev._ecrire_lacunes({"pollution": {"etat": "OUVERTE"}})
    assert ecrits == [], "un NR a ecrit le registre REEL des lacunes"


def test_registre_redirige_s_ecrit(tmp_path, monkeypatch):
    cible = tmp_path / "lacunes.json"
    monkeypatch.setattr(ev, "LACUNES", cible)
    ev._ecrire_lacunes({"k": {"etat": "OUVERTE"}})
    assert '"OUVERTE"' in cible.read_text(encoding="utf-8")
