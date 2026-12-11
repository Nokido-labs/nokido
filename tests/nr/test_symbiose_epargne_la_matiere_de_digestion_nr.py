"""NR 04/12 : la matière d'une digestion de veille part TELLE QUELLE vers le cloud, comme le code à modifier (4/11).

Mesure job_4bd61c65c281 (digestion intégrale doc n8n, lots de 9 000 car.) : 7 lots sur 7 « pas de JSON », le modèle
répondant « Analyse de la suggestion… » — `_symbiose_pre` remplaçait le prompt ENTIER (consignes, format JSON,
documents) par un résumé du scout local. La règle vise les JOURNAUX massifs ; une matière à LIRE INTÉGRALEMENT
compressée n'est plus lue. Le journal massif reste compressé (test_symbiose_epargne_le_code_nr)."""
import asyncio
import sys
import types

from nokido_agent.app import forge_agent_proxy as P
from nokido_agent.app import forge_veille_digest as D


class _Pont:
    appels: list = []

    def compress_context(self, texte):
        _Pont.appels.append(len(texte))
        return "COMPRESSED: résumé"


def test_le_prompt_de_digestion_part_tel_quel(monkeypatch):
    _Pont.appels = []
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_symbiotic_bridge",
                        types.SimpleNamespace(SymbioticBridge=_Pont))
    monkeypatch.setattr(P, "_SYMBIOSE_SEUIL", 100)
    prompt = D._PROMPT.format(organs="Digestif/Sens", roadmap="R", docs="- page — " + "matière de doc. " * 600)
    sortie = asyncio.run(P.Provider._symbiose_pre(types.SimpleNamespace(name="groq"), prompt))
    assert sortie == prompt and not _Pont.appels
