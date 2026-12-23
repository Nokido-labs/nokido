"""NR owner 18/12 23 h 50 (« corrige ce pb d'horloge une fois pour toutes ») : le hook UserPromptSubmit injecte
l'heure LOCALE a chaque tour de l'owner, sans dedoublonnage ; jamais sur un poll_event (sortie de code)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import claude_inbox_tick as T  # noqa: E402


def test_format_jour_date_heure_locale():
    ts = time.mktime((2026, 12, 18, 23, 50, 0, 0, 0, -1))
    assert T._horloge(ts).startswith("[horloge] ven. 18/12/2026 23:50 locale")


def _main_muet(monkeypatch, capsys, source=None):
    monkeypatch.setattr(T, "_intention", lambda: "", raising=False)
    for nom in ("_sense", "_memoire"):
        monkeypatch.setattr(T, nom, lambda *a, **k: "", raising=False)
    monkeypatch.setattr(T, "_alerte_maj_cli", lambda *a, **k: "", raising=False)
    monkeypatch.setattr(T, "_alerte_taille_contexte", lambda *a, **k: "", raising=False)
    monkeypatch.setattr(T, "_db", lambda: (_ for _ in ()).throw(RuntimeError("pas de base")), raising=False)
    monkeypatch.setattr(T, "_postal", lambda: [], raising=False)
    monkeypatch.setattr(T, "_skills_du_tour", lambda: [], raising=False)
    monkeypatch.setattr(T, "_sans_repetition", lambda texte, sid: "", raising=False)
    monkeypatch.setitem(T.__dict__, "_SOURCE", source)
    T.main()
    return capsys.readouterr().out


def test_chaque_tour_porte_l_horloge_meme_si_tout_le_reste_se_tait(monkeypatch, capsys):
    assert _main_muet(monkeypatch, capsys).lstrip().startswith("[horloge] ")


def test_poll_event_n_injecte_rien(monkeypatch, capsys):
    assert "[horloge]" not in _main_muet(monkeypatch, capsys, source="poll_event")
