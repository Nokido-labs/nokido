"""NR 15/11 : la limite gratuite de Zen est PAR MODELE (« switch models ») ; elle ne bannit plus toute la surface."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _chemin in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_chemin) not in sys.path:
        sys.path.insert(0, str(_chemin))

import forge_task_executor as T  # noqa: E402

LIMITE = ("Free usage limit reached. Connect a provider or subscribe to OpenCode Go to keep going, or switch models.")
INSTANCES = {
    "OPENCODE_DEFAUT2": {"modele": "opencode/glm-5.3-flash-free", "repli_modele": "opencode/longcat-2.5-free"},
    "OPENCODE_DEFAUT3": {"modele": "opencode/nemotron-3.5-super-vl-free", "repli_modele": "opencode/longcat-2.5-free"},
}


@pytest.fixture
def registre(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_FICHIER_INDISPO", tmp_path / "indispo.json")
    monkeypatch.setattr(T, "_SURFACES_INDISPONIBLES", {})
    monkeypatch.setattr(T, "_instances_opencode", lambda: INSTANCES)
    monkeypatch.setattr(T, "_ZEN_CACHE", tmp_path / "zen.json", raising=False)
    monkeypatch.setattr(T, "_ZEN_GRATUITS_STATIQUE", (), raising=False)
    # 15/11 : le pool inclut desormais les gratuits tiers (Google) ; ce NR fige « plus AUCUN gratuit -> surface »
    monkeypatch.setattr(T, "_GRATUITS_TIERS", (), raising=False)
    monkeypatch.delenv("LAFORGE_OPENCODE_REPLI_LOCAL_AUTORISE", raising=False)
    return tmp_path


def test_limite_sur_le_principal_marque_le_modele_pas_la_surface(registre):
    assert T._noter_indisponibilite("OPENCODE_DEFAUT2", LIMITE, LIMITE, modele="opencode/glm-5.3-flash-free") is True
    reg = T._lire_indispo()
    assert "OPENCODE:OPENCODE/GLM-5.3-FLASH-FREE" in reg
    assert "OPENCODE_DEFAUT2" not in reg
    assert T.surface_est_indisponible("OPENCODE_DEFAUT2") is None
    # le modele suivant est choisi parmi les gratuits connus
    cfg = INSTANCES["OPENCODE_DEFAUT2"]
    assert T._gratuit_suivant(cfg["modele"], cfg) == "opencode/longcat-2.5-free"


def test_modele_deduit_du_principal_de_l_instance(registre):
    T._noter_indisponibilite("OPENCODE_DEFAUT3", LIMITE, LIMITE)
    assert "OPENCODE:OPENCODE/NEMOTRON-3.5-SUPER-VL-FREE" in T._lire_indispo()
    assert T.surface_est_indisponible("OPENCODE_DEFAUT3") is None


def test_tous_epuises_marque_la_surface(registre):
    cfg = INSTANCES["OPENCODE_DEFAUT2"]
    assert T._surface_si_gratuits_epuises("OPENCODE_DEFAUT2", cfg, LIMITE) is False
    for m in ("opencode/glm-5.3-flash-free", "opencode/longcat-2.5-free", "opencode/nemotron-3.5-super-vl-free"):
        T._noter_indisponibilite("OPENCODE_DEFAUT2", LIMITE, LIMITE, modele=m)
    assert T._gratuit_suivant(cfg["modele"], cfg) is None
    assert T._surface_si_gratuits_epuises("OPENCODE_DEFAUT2", cfg, LIMITE) is True
    assert T.surface_est_indisponible("OPENCODE_DEFAUT2")


def test_repli_local_autorise_evite_de_marquer_la_surface(registre, monkeypatch):
    monkeypatch.setenv("LAFORGE_OPENCODE_REPLI_LOCAL_AUTORISE", "1")
    cfg = INSTANCES["OPENCODE_DEFAUT2"]
    for m in T._gratuits_opencode():
        T._noter_indisponibilite("OPENCODE_DEFAUT2", LIMITE, LIMITE, modele=m)
    assert T._surface_si_gratuits_epuises("OPENCODE_DEFAUT2", cfg, LIMITE) is False
    assert T.surface_est_indisponible("OPENCODE_DEFAUT2") is None
