"""NR 22/11 (job_186667a61648) -- le contexte cite au contenu prive se sert selon le RING de l'executant.

Owner 22/11 : « ca doit dependre du ring de l'executant, les sujets prives ne sont pas fermes a tous ».
Mesure : `servir_documents_cites` refusait tout document au contenu prive, pour TOUT executant -> pas de marque
[CONTEXTE SERVI par Nokido] -> `garde_livraison_contexte` -> CONTEXTE_NON_SERVI, livraison refusee APRES le travail.
Contrats :
  1. ring <= 1 au registre (membrane) -> document servi, marque presente, garde OK ;
  2. ring >= 2 -> non servi, la tache echoue AVANT le lancement : `CONTEXTE_PRIVE_REFUSE : <doc> (ring <n> de <agent>)` ;
  3. identite inconnue ou absente -> non servi (fail-closed) ;
  4. `sujets_prives.txt` (et secrets) -> jamais servi, meme ring 0.
Sujets FICTIFS : ce fichier part dans le depot public (jamais la vraie liste).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as T  # noqa: E402
from nokido_agent.app import forge_sovereign_membrane as M  # noqa: E402

pytestmark = pytest.mark.timeout(60)

DOC = "docs/rapports/veille_fictive_nr.md"
MOT_FICTIF = "projetfictifnr"


@pytest.fixture(autouse=True)
def monde(monkeypatch, tmp_path):
    f = tmp_path / DOC
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("# Veille\nGain mesure sur le %s, detail utile.\n" % MOT_FICTIF, encoding="utf-8")
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "config" / "sujets_prives.txt").write_text("liste factice\n", encoding="utf-8")
    monkeypatch.setattr(T, "ROOT", tmp_path)
    monkeypatch.setattr(T, "_declencheur_sujet_prive",
                        lambda texte: "mot #1 de sujets_prives" if MOT_FICTIF in str(texte or "").lower() else None)
    reg = tmp_path / "agent_identities.json"
    reg.write_text(json.dumps({"agents": {
        "EXEC_RING0_FICTIF": {"ring": 0},
        "EXEC_RING1_FICTIF": {"ring": 1, "aliases": ["agt_exec_ring1_fictif"]},
        "EXEC_RING2_FICTIF": {"ring": 2},
    }}), encoding="utf-8")
    monkeypatch.setattr(M, "_REGISTRE_IDENTITES", reg)
    M._CACHE_RINGS.update(cle=None, valeur={})
    yield tmp_path
    M._CACHE_RINGS.update(cle=None, valeur={})


def _servir(tmp_path, agent, cite=DOC):
    return T.servir_documents_cites("taille: S. Lire %s puis agir." % cite, workdir=tmp_path,
                                    racines_autorisees=[tmp_path], ledger_db=tmp_path / "ledger.db", agent=agent)


def test_ring1_document_prive_servi_et_garde_ok(monde):
    desc = "taille: S. Lire %s puis agir." % DOC
    servie, manif = _servir(monde, "EXEC_RING1_FICTIF")
    assert "[CONTEXTE SERVI par Nokido]" in servie
    assert "detail utile" in servie
    assert not manif.get("prive_refuse")
    assert T.garde_livraison_contexte(desc, servie, "rendu", None) == (True, "")


def test_ring1_par_alias_agt(monde):
    servie, _ = _servir(monde, "agt_exec_ring1_fictif")
    assert "[CONTEXTE SERVI par Nokido]" in servie


def test_ring2_non_servi_motif_exact(monde):
    servie, manif = _servir(monde, "EXEC_RING2_FICTIF")
    assert "[CONTEXTE SERVI par Nokido]" not in servie
    assert MOT_FICTIF not in servie.split("puis agir.", 1)[1]
    assert manif["prive_refuse"] == "CONTEXTE_PRIVE_REFUSE : %s (ring 2 de EXEC_RING2_FICTIF)" % DOC


def test_identite_inconnue_ou_absente_fail_closed(monde):
    for agent in ("EXEC_INCONNU_FICTIF", None, ""):
        servie, manif = _servir(monde, agent)
        assert "[CONTEXTE SERVI par Nokido]" not in servie, agent
        assert manif.get("prive_refuse", "").startswith("CONTEXTE_PRIVE_REFUSE : %s (ring " % DOC), agent


def test_registre_illisible_fail_closed(monde):
    (monde / "agent_identities.json").unlink()
    M._CACHE_RINGS.update(cle=None, valeur={})
    servie, manif = _servir(monde, "EXEC_RING1_FICTIF")
    assert "[CONTEXTE SERVI par Nokido]" not in servie
    assert manif.get("prive_refuse")


def test_sujets_prives_txt_jamais_servi_meme_ring0(monde):
    servie, manif = _servir(monde, "EXEC_RING0_FICTIF", cite="config/sujets_prives.txt")
    assert "[CONTEXTE SERVI par Nokido]" not in servie
    assert "liste factice" not in servie
    assert any("jamais servi" in r for r in manif.get("refuses", []))


def test_echec_avant_lancement_ring2(monde, monkeypatch):
    """La voie de delegation clot la tache AVANT de lancer l'agent, avec le motif exact."""
    clos = []
    monkeypatch.setattr(T, "_clore_delegation", lambda tid, tok, ok, detail, *a, **k: clos.append((tid, ok, detail)))
    _, manif = _servir(monde, "EXEC_RING2_FICTIF")
    assert T._contexte_prive_refuse_avant_lancement("job_nr", "tok", manif, "EXEC_RING2_FICTIF") is True
    assert clos == [("job_nr", False, "CONTEXTE_PRIVE_REFUSE : %s (ring 2 de EXEC_RING2_FICTIF)" % DOC)]


def test_ring1_voie_de_delegation_continue(monde, monkeypatch):
    clos = []
    monkeypatch.setattr(T, "_clore_delegation", lambda *a, **k: clos.append(a))
    servie, manif = _servir(monde, "EXEC_RING1_FICTIF")
    assert T._contexte_prive_refuse_avant_lancement("job_nr", "tok", manif, "EXEC_RING1_FICTIF") is False
    assert "[CONTEXTE SERVI par Nokido]" in servie
    assert clos == []


@pytest.mark.parametrize("voie", ["_delegate_to_agy", "_delegate_to_codex", "_delegate_to_vibe", "_delegate_to_claude",
                                  "_delegate_to_opencode", "_delegate_to_mammouth"])
def test_chaque_voie_passe_son_executant_et_echoue_avant_lancement(voie):
    import inspect
    src = "".join(inspect.getsource(getattr(T, n)) for n in (voie, voie + "_corps")
                  if hasattr(T, n))   # 20/12 : voie enveloppee (948841519), corps dans _corps
    i_serv = src.find("servir_documents_cites(")
    assert i_serv != -1
    assert "agent=" in src[i_serv:src.find(")", src.find("context_ledger.db", i_serv)) + 1], voie
    assert "_contexte_prive_refuse_avant_lancement(" in src, voie
