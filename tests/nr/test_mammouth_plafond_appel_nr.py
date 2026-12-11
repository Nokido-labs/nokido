"""NR 28/11 (job_5aac00ab : `[modele: mammouth/gpt-5.5]` refuse « COUT_MAMMOUTH 0,27 $ > plafond 0,05 $ ») : une
demande EXPLICITE de l'executeur recoit le plafond FORT du modele nomme (0,50 $, choix owner 28/11) ; le plafond par
defaut reste 0,05 $. Chemin reel : forge_task_executor.choisir_couple_mammouth."""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_free_tier_census as C  # noqa: E402
import forge_task_executor as T  # noqa: E402

# 8000 jetons de sortie (MAMMOUTH_MAX_TOKENS_TACHE) a 33,75 $/Mtok = 0,27 $ ; entree gratuite.
CAT = {"modeles": {"gpt-5.5": {"prix_entree_usd_mtok": 0.0, "prix_sortie_usd_mtok": 0.27 / 8000 * 1e6}}}


def _sans_etat(monkeypatch):
    monkeypatch.setattr(C, "lire_etat_depense", lambda: {"depense_usd": "0.11"})
    monkeypatch.setattr(C, "quarantaine_active", lambda etat: (False, ""))
    monkeypatch.setattr(T, "MAMMOUTH_MAX_TOKENS_TACHE", 8000)


def test_plafonds():
    assert C.MAMMOUTH_PLAFOND_APPEL_USD == 0.05
    assert C.plafond_appel_mammouth("gpt-5.5") == 0.50


def test_demande_explicite_passe_le_garde_de_cout(monkeypatch):
    _sans_etat(monkeypatch)
    couple, motif = T.choisir_couple_mammouth({"id": "t"}, "consigne:X.md@abc\n[modele: mammouth/gpt-5.5]",
                                              registre={}, catalogue=CAT)
    assert not str(motif or "").startswith("COUT_MAMMOUTH"), motif


def test_au_plafond_bas_la_meme_tache_serait_refusee(monkeypatch):
    _sans_etat(monkeypatch)
    ok, raison, cout = C.verifier_appel_mammouth("gpt-5.5", 30, 8000, CAT, plafond=C.MAMMOUTH_PLAFOND_APPEL_USD)
    assert ok is False and "plafond" in raison and abs(cout - 0.27) < 1e-6
