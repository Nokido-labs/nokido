"""NR 20/11 -- la carte d'attention d'une tache deleguee ne porte QUE les fichiers cites par sa consigne.

Mesure du jour : `_avec_carte_attention` prefixait chaque consigne des 5 fichiers chauds de l'arbre partage, ceux d'un
AUTRE agent ; le service des documents cites les recopiait ensuite en entier (Codex : ~15 Ko sans rapport, 55 863 jetons)
et un chemin prive de cette carte rendait « privee » une tache ordinaire (actionneurs RAM, inventaire NPU : gratuits
refuses [SUJET PRIVE] chemin #16 « dans le contexte servi », reaffectes a MISTRAL). Owner : « delegations fiables et
legeres ». Contrats :
  1. seuls les fichiers de la carte DEJA cites par la consigne restent ;
  2. aucun fichier cite -> consigne inchangee, sans en-tete ;
  3. une collision sur un fichier cite reste signalee en tete.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

pytestmark = pytest.mark.timeout(120)

_CARTE = ("[CARTE D'ATTENTION 30 min : fichiers chauds de l'arbre partage]\n"
          "- app/forge_cite.py | ECRIT tres recemment par X : RISQUE DE COLLISION, relire juste avant governed_edit\n"
          "- docs/autre_agent.md | etag=aaaa | relire par si_etag=\"aaaa\"\n"
          "- sandbox/registre_sans_rapport.json | etag=bbbb | relire par si_etag=\"bbbb\"\n"
          "(etag de l'arbre partage : si ton worktree differe, la relecture complete reste correcte)\n\n")


@pytest.fixture(scope="module")
def executeur():
    spec = importlib.util.spec_from_file_location("carte_attention_executeur_nr", RACINE / "tools" / "forge_task_executor.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["carte_attention_executeur_nr"] = m
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def carte(monkeypatch):
    from nokido_agent.app import forge_network_logger as L
    monkeypatch.setattr(L, "consigne_attention", lambda *a, **k: _CARTE)
    monkeypatch.delenv("LAFORGE_CARTE_DELEGATION", raising=False)


def test_seuls_les_fichiers_cites_restent(executeur, carte):
    desc = "corrige app/forge_cite.py et son NR"
    out = executeur._avec_carte_attention(desc)
    assert out.endswith(desc)
    assert "app/forge_cite.py" in out.split(desc)[0] and "RISQUE DE COLLISION" in out
    assert "docs/autre_agent.md" not in out and "registre_sans_rapport" not in out


def test_aucun_fichier_cite_consigne_inchangee(executeur, carte):
    desc = "mesure liberer_ram sous pression"
    assert executeur._avec_carte_attention(desc) == desc
