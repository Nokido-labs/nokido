"""NR 20/11 (mesure réelle après la tâche J) : H-bis lisait la RSS (working set), que le régulateur réduit sous Windows
(ws_trim) — journal « [ram] garde : RAM 0.02 Go <= seuil 0.50 Go » pendant que l'inventaire lisait 1,4 Go de mémoire
PRIVÉE pour le même exécuteur. La mémoire qui doit déclencher le recyclage est la mémoire privée."""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_task_executor as T  # noqa: E402

GO = 1024 ** 3


def _psutil_factice(rss, private):
    mi = types.SimpleNamespace(rss=rss, private=private) if private is not None else types.SimpleNamespace(rss=rss)
    return types.SimpleNamespace(Process=lambda pid: types.SimpleNamespace(memory_info=lambda: mi))


def test_memoire_privee_prime_sur_le_working_set(monkeypatch):
    monkeypatch.setitem(sys.modules, "psutil", _psutil_factice(int(0.02 * GO), int(1.4 * GO)))
    assert abs(T._ram_propre_go() - 1.4) < 0.01


def test_sans_compteur_prive_repli_sur_rss(monkeypatch):
    monkeypatch.setitem(sys.modules, "psutil", _psutil_factice(int(0.7 * GO), None))
    assert abs(T._ram_propre_go() - 0.7) < 0.01
