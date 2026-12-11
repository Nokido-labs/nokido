"""NR : l'audit chiffre du videur ne doit pas bloquer la boucle asyncio du hub."""
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))

from app import forge_videur as fv  # noqa: E402


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _cle_hmac_de_test(monkeypatch):
    """10/12 (rejeu ca2ec3fcf, compte LaForgeSbxOffline) : le journal etait isole (_LOG) mais pas la CLE -- le test lisait
    la vraie sandbox/.videur_hmac.key, refusee au bac (CleVideurIllisible, ligne d'audit perdue). Cle de test fixe :
    la chaine HMAC et l'ordre de l'audit restent ce qui est eprouve."""
    monkeypatch.setattr(fv, "_hmac_key", lambda: b"cle-hmac-de-test-videur-0123456789")


def test_capture_dans_boucle_ne_bloque_pas_et_audit_ordonne(tmp_path, monkeypatch):
    monkeypatch.setattr(fv, "_LOG", tmp_path / "videur.log")
    vus = []

    def _enc_lent(txt):
        time.sleep(0.5)
        vus.append(txt)
        return b"X:" + txt.encode()

    monkeypatch.setattr(fv, "_encrypt", _enc_lent)

    async def scenario():
        retards = []

        async def sonde():
            for _ in range(10):
                t = time.perf_counter()
                await asyncio.sleep(0.02)
                retards.append(time.perf_counter() - t - 0.02)

        s = asyncio.create_task(sonde())
        for i in range(5):
            fv.capture({"agent": "A", "ring": 1, "via": "t", "token_h": "h"}, f"tool{i}")
        await s
        return max(retards)

    retard = asyncio.run(scenario())
    assert retard < 0.2, f"boucle retardee de {retard:.3f}s"
    fv.flush_audit(30)
    assert len(vus) == 5
    for i, txt in enumerate(vus):
        assert f'"tool{i}"' in txt
    lignes = [l for l in (tmp_path / "videur.log").read_bytes().splitlines() if l.strip()]
    assert len(lignes) == 5


def test_concurrence_coroutines_audit_complet_et_ordonne(tmp_path, monkeypatch):
    monkeypatch.setattr(fv, "_LOG", tmp_path / "videur2.log")
    monkeypatch.setattr(fv, "_encrypt", lambda t: b"X:" + t.encode())

    async def un(i):
        await asyncio.sleep(0)
        fv.capture({"agent": "A", "ring": 1, "via": "t", "token_h": "h"}, f"c{i}")

    async def scenario():
        await asyncio.gather(*(un(i) for i in range(30)))

    asyncio.run(scenario())
    fv.flush_audit(30)
    lignes = [l for l in (tmp_path / "videur2.log").read_bytes().splitlines() if l.strip()]
    assert len(lignes) == 30
    # chaine HMAC continue : chaque maillon depend du precedent
    prev = ""
    for l in lignes:
        blob, chain = l.rsplit(b"|", 1)
        attendu = fv.hmac.new(fv._hmac_key(), prev.encode() + blob, fv.hashlib.sha256).hexdigest()
        assert chain.decode() == attendu
        prev = chain.decode()
