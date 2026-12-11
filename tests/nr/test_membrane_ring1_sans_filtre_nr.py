"""NR 20/11 -- tout le ring 1 est ouvert aux sujets prives, sans exception (choix owner en choix multiple, remplace le 18/11).

Mesure du jour : la membrane decidait par listes de NOMS, jamais par ring ; 24 identites ring 1 du registre etaient filtrees
(tous les OPENCODE_*, CLINE*, VIBE*, 7 clients OAuth dont Mammouth) -- une consigne SNN a OPENCODE_GLM refusee [SUJET PRIVE].
Contrats :
  1. le ring DECLARE au registre (nom ou alias) fait foi : ring <= 1 -> sans filtre, prefixe expose ou non ;
  2. un client OAuth ring 1 au registre est sans filtre, quel que soit son nom inscrit ;
  3. ring >= 2 au registre, identite absente ou registre illisible : les regles par nom restent (fail-closed).
Sujets FICTIFS : ce fichier part dans le depot public.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_sovereign_membrane as M  # noqa: E402

pytestmark = pytest.mark.timeout(60)
SUJETS = {"chemins": ["docs/projetfictif/*"], "mots": ["projet\\s*fictif"], "caviarder": [], "retirer": [], "erreurs": []}


@pytest.fixture(autouse=True)
def registre(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "_lire_sujets", lambda: SUJETS)
    monkeypatch.setattr(M, "_cle_sujets", lambda: object())
    p = tmp_path / "agent_identities.json"
    p.write_text(json.dumps({"agents": {
        "OPENCODE_GLM": {"ring": 1, "aliases": ["agt_opencode_glm_fictif"]},
        "OPENCODE_RING3": {"ring": 3},
        "OAUTH_NKC_MAMMOUTH_FICTIF": {"ring": 1, "kind": "oauth_client"},
    }}), encoding="utf-8")
    monkeypatch.setattr(M, "_REGISTRE_IDENTITES", p)
    M._CACHE_RINGS.update(cle=None, valeur={})
    return p


def test_ring1_au_registre_est_sans_filtre_meme_prefixe_expose():
    assert M.agent_expose("OPENCODE_GLM") is False
    assert M.agent_expose("agt_opencode_glm") is False
    assert M.agent_expose("AGT_OPENCODE_GLM_FICTIF") is False
    assert M.refus_sujet_prive("analyse le projet fictif", "OPENCODE_GLM") is None
    assert M.filtrer_sortie_agent("voici le projet fictif", "OPENCODE_GLM", {}) == "voici le projet fictif"


def test_client_oauth_ring1_sans_filtre():
    assert M.agent_expose("OAUTH_nkc_mammouth_fictif") is False


def test_ring3_absent_ou_illisible_reste_filtre(registre):
    assert M.agent_expose("OPENCODE_RING3") is True
    assert M.agent_expose("MAMMOUTH_ABSENT") is True
    registre.unlink()
    M._CACHE_RINGS.update(cle=None, valeur={})
    assert M.agent_expose("OPENCODE_GLM") is True


def test_ring_passe_par_le_hub_ouvre_aussi():
    assert M.agent_expose("OPENCODE_INCONNU", ring=1) is False
    assert M.agent_expose("OPENCODE_INCONNU", ring=3) is True
