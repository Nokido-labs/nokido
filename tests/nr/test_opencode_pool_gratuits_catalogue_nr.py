"""NR 15/11 : le pool gratuit OpenCode = catalogue Zen ; sujet prive = liste blanche seule (« classer la tache »)."""
import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _chemin in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_chemin) not in sys.path:
        sys.path.insert(0, str(_chemin))

import forge_task_executor as T  # noqa: E402

LIMITE = "Free usage limit reached. Connect a provider or switch models."
INSTANCES = {
    "OPENCODE_DEFAUT2": {"modele": "opencode/glm-5.3-flash-free", "repli_modele": "opencode/longcat-2.5-free"},
    "OPENCODE_DEFAUT3": {"modele": "opencode/nemotron-3.5-super-vl-free", "repli_modele": "opencode/longcat-2.5-free"},
}
CATALOGUE = ["glm-5.3-flash-free", "longcat-2.5-free", "nemotron-3.5-super-vl-free", "big-pickle",
             "deepseek-v4.1-flash-free", "beam-free"]


@pytest.fixture
def registre(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_FICHIER_INDISPO", tmp_path / "indispo.json")
    monkeypatch.setattr(T, "_SURFACES_INDISPONIBLES", {})
    monkeypatch.setattr(T, "_instances_opencode", lambda: INSTANCES)
    monkeypatch.setattr(T, "_ZEN_CACHE", tmp_path / "zen.json", raising=False)
    (tmp_path / "zen.json").write_text(json.dumps({"ts": time.time(), "ids": CATALOGUE}), encoding="utf-8")
    monkeypatch.delenv("LAFORGE_OPENCODE_REPLI_LOCAL_AUTORISE", raising=False)
    return tmp_path


def _marquer(m):
    T._noter_indisponibilite("OPENCODE_DEFAUT2", LIMITE, LIMITE, modele=m)


@pytest.mark.timeout(30)
def test_les_trois_des_instances_marques_un_4e_du_catalogue_sert(registre):
    trois = ("opencode/glm-5.3-flash-free", "opencode/longcat-2.5-free", "opencode/nemotron-3.5-super-vl-free")
    for m in trois:
        _marquer(m)
    cfg = INSTANCES["OPENCODE_DEFAUT2"]
    suivant = T._gratuit_suivant(cfg["modele"], cfg)
    assert suivant is not None and suivant.startswith("opencode/") and suivant not in trois


@pytest.mark.timeout(30)
def test_catalogue_illisible_repli_sur_liste_statique(registre):
    (registre / "zen.json").write_text("pas du json", encoding="utf-8")
    pool = T._gratuits_opencode()
    assert "opencode/big-pickle" in pool and "opencode/iceman-free" in pool


@pytest.mark.timeout(30)
def test_pas_disponible_dans_le_pays_marque_le_modele_longue_echeance(registre):
    texte = "Model opencode/beam-free is not available in your country"
    assert T._noter_indisponibilite("OPENCODE_DEFAUT2", texte, texte, modele="opencode/beam-free") is True
    assert T._modele_opencode_epuise("opencode/beam-free")


@pytest.mark.timeout(30)
def test_sujet_prive_jamais_big_pickle_ni_nemotron_deepseek_d_abord(registre):
    cfg = INSTANCES["OPENCODE_DEFAUT3"]
    assert T._gratuit_suivant(cfg["modele"], cfg, True) == "opencode/deepseek-v4.1-flash-free"
    _marquer("opencode/deepseek-v4.1-flash-free")
    assert T._gratuit_suivant(cfg["modele"], cfg, True) == "opencode/glm-5.3-flash-free"


@pytest.mark.timeout(30)
def test_liste_blanche_epuisee_refus_sujet_prive(registre):
    cfg = INSTANCES["OPENCODE_DEFAUT3"]
    _marquer("opencode/deepseek-v4.1-flash-free")
    _marquer("opencode/glm-5.3-flash-free")
    assert T._gratuit_suivant(cfg["modele"], cfg, True) is None  # refus [SUJET PRIVE] cote appelant
    assert T._gratuit_suivant(cfg["modele"], cfg) is not None  # tache ordinaire : le pool sert encore
    # liste blanche epuisee : refus de la tache, la surface reste ouverte aux taches publiques
    assert T._surface_si_gratuits_epuises("OPENCODE_DEFAUT3", cfg, LIMITE, True) is False
    assert "OPENCODE_DEFAUT3" not in T._SURFACES_INDISPONIBLES
    f = registre / "indispo.json"
    assert not f.exists() or '"OPENCODE_DEFAUT3"' not in f.read_text(encoding="utf-8")


@pytest.mark.timeout(30)
def test_consigne_sujet_prive_lit_sujets_prives(registre, monkeypatch):
    import app.forge_git_egress as E
    monkeypatch.setattr(E, "sujets_exposition", lambda *a, **k: {"mots": ["projetsecret"], "chemins": []})
    assert T._consigne_sujet_prive("ameliore le ProjetSecret") is True
    assert T._consigne_sujet_prive("ameliore un test banal") is False
