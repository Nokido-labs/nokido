"""OpenSSF crypto_floss (owner 19/12 « la solution la plus securisee », mise au coffre) : hors Windows, le scellement
`forge_machine_vault._protect/_unprotect` chiffre en AES-256-GCM sous une cle d'enveloppe conservee au TROUSSEAU du
systeme (libsecret via `keyring`, libre). Sans trousseau : refus (fail-closed), jamais de fichier ni de variable.
Windows : DPAPI inchange (cle liee au compte/machine, non extractible)."""
# pylint: disable=wrong-import-position,import-error,protected-access,redefined-outer-name
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_machine_vault as V  # noqa: E402

pytestmark = pytest.mark.timeout(30)


@pytest.fixture
def trousseau(monkeypatch):
    stock: dict = {}
    faux = types.ModuleType("keyring")
    faux.get_password = lambda svc, k: stock.get((svc, k))
    faux.set_password = lambda svc, k, v: stock.__setitem__((svc, k), v)
    monkeypatch.setitem(sys.modules, "keyring", faux)
    monkeypatch.setattr(sys, "platform", "linux")
    return stock


def test_aller_retour_avec_et_sans_entropie_cle_unique(trousseau):
    a = V._protect(b"original-1", portee_machine=False, entropie=V.ENTROPIE_DPAPI)
    b = V._protect(b"original-2")
    assert a.startswith(b"NKV1") and b.startswith(b"NKV1") and b"original" not in a + b
    assert V._unprotect(a) == b"original-1" and V._unprotect(b) == b"original-2"
    assert len(trousseau) == 1  # une seule cle d'enveloppe, reutilisee


def test_sans_trousseau_refus_fail_closed(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "keyring", None)  # import keyring -> ImportError
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(OSError):
        V._protect(b"secret")
    assert not any(tmp_path.iterdir())


def test_blob_altere_refuse(trousseau):
    a = bytearray(V._protect(b"x" * 40))
    a[-1] ^= 1
    with pytest.raises(Exception):
        V._unprotect(bytes(a))


def test_cle_absente_a_la_lecture_refus(trousseau):
    a = V._protect(b"y")
    trousseau.clear()
    with pytest.raises(OSError):
        V._unprotect(a)
