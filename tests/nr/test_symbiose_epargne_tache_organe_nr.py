# -*- coding: utf-8 -*-
"""NR 06/12 (re-redaction v22, k129bsprb : « Contexte compresse (2558 -> 875 chars) » puis 3/3 juges de couverture
« Aucune consigne de travail n'est presente dans le message ») : la compression vise les JOURNAUX massifs ; un prompt
de TACHE d'organe (ask(consigne_systeme=...)) amputé de sa consigne n'est plus une tache. Chaque nouveau prompt de
juge etait compresse jusqu'a ce qu'on lui ajoute un marqueur (_SYMBIOSE_MATIERE, 4/12 puis 5/12) : le drapeau
tache_organe, pose par ask, l'epargne par CONSTRUCTION."""
import asyncio

from nokido_agent.app import forge_agent_proxy as fap
from nokido_agent.app import forge_symbiotic_bridge as sb

MSG = "Pour chaque question, dis si les affirmations y repondent. " + "x" * 3000


class _P:
    name = "gemini_cli"


def test_tache_organe_jamais_compressee(monkeypatch):
    resume = "CONTEXTE COMPRESSE : resume"  # marque exigee du compresseur (sinon original rendu)
    monkeypatch.setattr(sb.SymbioticBridge, "compress_context", lambda self, m: resume)
    p = _P()
    assert asyncio.run(fap.Provider._symbiose_pre(p, MSG)) == resume  # temoin : un journal reste compresse
    p.tache_organe = True
    assert asyncio.run(fap.Provider._symbiose_pre(p, MSG)) == MSG


def test_ask_pose_le_drapeau_avec_une_consigne():
    import inspect
    src = inspect.getsource(fap.ask)
    assert "tache_organe = True" in src and "consigne_systeme" in src
