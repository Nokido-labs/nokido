"""NR 02/12 (P0 soif, diagnostic owner) : aucun examen n'aboutissait depuis le 24/11. L'examen ne battait pas pendant
son travail : le superviseur (tier normal, relance a 600 s de pouls fige) tuait la soif en plein examen (pid 20776 lance
07:00:38, relance 07:11:32), et chaque question dont l'embedder ne repondait pas coutait ~5 min. Deux regles :
  1. l'examen bat apres CHAQUE question traitee (progression reelle, pas un thread qui bat a l'aveugle) ;
  2. des piliers muets en serie coupent l'examen (INTERROMPU, dit) au lieu de le laisser s'enliser."""
import sqlite3

from nokido_agent.tools import forge_epistemic_daemon as dm


def _conn(n_questions):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE query_log (query_text TEXT, timestamp REAL)")
    for i in range(n_questions):
        c.execute("INSERT INTO query_log VALUES (?, ?)", ("question numero %d sur nokido" % i, float(i)))
    return c


def _isoler(monkeypatch, couverture, tmp_path):
    monkeypatch.setattr(dm, "_interoceptive_split", lambda *a, **k: {"soif": [], "soin": []})
    monkeypatch.setattr(dm, "_intentional_split", lambda *a, **k: [])
    monkeypatch.setattr(dm, "effecteur_enquete", lambda *a, **k: {"evenements": []})
    monkeypatch.setattr(dm, "_decision_examen", lambda besoin: "test")
    monkeypatch.setattr(dm, "_reveiller_piliers_sous_veto", lambda motif: (True, "piliers prets"))
    monkeypatch.setattr(dm, "_marque_dernier_examen", lambda: tmp_path / "soif_dernier_examen")
    class _Appels(list):
        pass

    appels = _Appels()

    def _cov(q):
        appels.append(q)
        return couverture

    monkeypatch.setattr(dm.ev, "coverage_dense", _cov)
    battements = []
    monkeypatch.setattr(dm, "_battre_progres", lambda: battements.append(1))
    # 06/12 : run_once touchait au VIVANT apres la boucle d'examen -- _remesurer_lacunes remesurait les VRAIES
    # lacunes (questions « Nokido P0/P1 » dans coverage_dense : 5 > 3 et 7 != 5, rouges depuis le 02/12) et relancait
    # leurs pistes = VRAIES veilles (4 creees par un diagnostic le 06/12, job_bbf406d88048, des que le portail a admis
    # la soif, ca5c3f682) ; _mesurer_homologues lisait le registre reel ; la demande manuelle reelle etait supprimee,
    # la serie FEP et le journal reels ecrits. Tout est isole, et aucune veille ne doit partir.
    monkeypatch.setattr(dm, "_remesurer_lacunes", lambda *a, **k: {"remesurees": 0})
    monkeypatch.setattr(dm, "_mesurer_homologues", lambda *a, **k: {"mesures": 0})
    monkeypatch.setattr(dm, "_demande_manuelle", lambda: tmp_path / "soif_demande_manuelle")
    monkeypatch.setattr(dm, "_journal", lambda *a, **k: None)
    veilles = []
    monkeypatch.setattr(dm, "_veille_par_organe", lambda *a, **k: veilles.append(a))
    monkeypatch.setattr(dm, "_creer_veille_soif", lambda *a, **k: veilles.append(a))
    try:
        import importlib

        _fai = importlib.import_module("nokido_agent.app.forge_active_inference")
        monkeypatch.setattr(_fai, "observe_signal", lambda *a, **k: None)
    except ImportError:
        pass
    appels.veilles = veilles  # type: ignore[attr-defined]
    return appels, battements


def test_piliers_muets_en_serie_coupent_l_examen(monkeypatch, tmp_path):
    appels, battements = _isoler(monkeypatch, {"ok": False, "dependance": "8099"}, tmp_path)
    r = dm.run_once(_conn(12))
    assert len(appels) <= dm.ABSTENTIONS_COUPE_EXAMEN
    assert str(r.get("examen", "")).startswith("INTERROMPU")
    assert battements
    assert appels.veilles == []


def test_examen_bat_apres_chaque_question(monkeypatch, tmp_path):
    appels, battements = _isoler(monkeypatch, {"ok": True, "gap": False, "verdict": "couvert", "score": -0.5}, tmp_path)
    r = dm.run_once(_conn(5))
    assert len(appels) == 5
    assert len(battements) >= 5
    assert str(r.get("examen", "")).startswith("FAIT")
    assert appels.veilles == []
