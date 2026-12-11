"""NR lot 3-B2 : decision pure du drain a l'arret de run_loop."""
import tools.forge_task_executor as te


def test_pas_d_arret_continuer():
    assert te._etape_de_drain(False, 3, None, 100.0, 600) == "CONTINUER"


def test_arret_en_vol_delai_non_ecoule_attendre():
    assert te._etape_de_drain(True, 1, 100.0, 200.0, 600) == "ATTENDRE"


def test_arret_plus_rien_en_vol_sortir():
    assert te._etape_de_drain(True, 0, 100.0, 120.0, 600) == "SORTIR"


def test_arret_delai_ecoule_en_vol_attendre_echeance_depassee():
    # Decision 19/11 (owner) : a l'echeance, une delegation encore en vol n'est JAMAIS abandonnee.
    assert te._etape_de_drain(True, 2, 100.0, 700.0, 600) == "ATTENDRE_ECHEANCE_DEPASSEE"


def test_arret_delai_ecoule_jamais_sortir_tant_qu_en_vol():
    for en_vol in (1, 2, 7):
        for maintenant in (700.0, 10_000.0):
            assert te._etape_de_drain(True, en_vol, 100.0, maintenant, 600) != "SORTIR"


def test_arret_delai_ecoule_plus_rien_en_vol_sortir():
    assert te._etape_de_drain(True, 0, 100.0, 700.0, 600) == "SORTIR"


def test_delai_lu_dans_environnement(monkeypatch):
    monkeypatch.setenv("LAFORGE_EXEC_DRAIN_MAX_S", "42")
    assert te._drain_max_s() == 42.0
    monkeypatch.setenv("LAFORGE_EXEC_DRAIN_MAX_S", "pas_un_nombre")
    assert te._drain_max_s() == 600.0
    monkeypatch.delenv("LAFORGE_EXEC_DRAIN_MAX_S")
    assert te._drain_max_s() == 600.0
