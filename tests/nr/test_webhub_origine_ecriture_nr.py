# -*- coding: utf-8 -*-
"""Test non-regression : Defense CSRF des ecritures du web hub (origine_ecriture).

Valide :
1) Regle pure origine_ecriture :
   - meme origine admise
   - Origin http://127.0.0.1:7401 face a l'hote 127.0.0.1:7400 refuse
   - Origin 'null' refuse
   - ni Origin ni Sec-Fetch-Site admis en non strict et refuse en strict
   - Sec-Fetch-Site: same-site refuse
   - GET jamais concerne
2) Chemin reel :
   - Requete ASGI ou TestClient sur app du web hub
   - POST d'origine etrangere -> 403
   - meme origine -> pas de 403 du a l'origine
   - LAFORGE_WEBHUB_ORIGINE=observe -> pas de 403
   - variable relue a chaque requete (changer sa valeur entre deux appels change le verdict)
"""
import os
import pytest
from starlette.testclient import TestClient

from app.web_hub.auth import origine_ecriture
from app.web_hub.app import app


class TestOrigineEcriturePure:
    """Tests unitaires de la fonction pure origine_ecriture."""

    def test_get_jamais_concerne(self):
        """Toute methode de lecture (GET, HEAD, OPTIONS) est toujours admise."""
        for m in ("GET", "HEAD", "OPTIONS"):
            ok, motif = origine_ecriture(
                method=m,
                headers={"origin": "http://evil.com", "sec-fetch-site": "cross-site"},
                scheme="http",
                netloc="127.0.0.1:7400",
                strict=True,
            )
            assert ok is True
            assert motif == "lecture"

    def test_meme_origine_admise(self):
        """Meme origine admise avec Origin et Sec-Fetch-Site valides."""
        headers = {
            "origin": "http://127.0.0.1:7400",
            "host": "127.0.0.1:7400",
            "sec-fetch-site": "same-origin",
        }
        ok, motif = origine_ecriture("POST", headers, "http", "127.0.0.1:7400", strict=False)
        assert ok is True
        assert motif == "meme origine"

        # Aussi en strict
        ok_s, _ = origine_ecriture("POST", headers, "http", "127.0.0.1:7400", strict=True)
        assert ok_s is True

    def test_origin_autre_port_refuse(self):
        """Origin http://127.0.0.1:7401 face a l'hote 127.0.0.1:7400 refuse."""
        headers = {
            "origin": "http://127.0.0.1:7401",
            "host": "127.0.0.1:7400",
        }
        ok, motif = origine_ecriture("POST", headers, "http", "127.0.0.1:7400", strict=False)
        assert ok is False
        assert "different" in motif or "refuse" in motif

    def test_origin_null_refuse(self):
        """Origin 'null' refuse."""
        headers = {
            "origin": "null",
            "host": "127.0.0.1:7400",
        }
        ok, motif = origine_ecriture("POST", headers, "http", "127.0.0.1:7400", strict=False)
        assert ok is False
        assert "null" in motif

    def test_sans_en_tetes_strict_vs_non_strict(self):
        """Ni Origin ni Sec-Fetch-Site : admis en non strict, refuse en strict."""
        headers = {
            "host": "127.0.0.1:7400",
        }
        # Non strict (ex. client API curl/urllib sans Origin) -> admis
        ok_ns, motif_ns = origine_ecriture("POST", headers, "http", "127.0.0.1:7400", strict=False)
        assert ok_ns is True
        assert "non navigateur" in motif_ns

        # Strict (ex. acp_views cookie-auth) -> refuse
        ok_s, motif_s = origine_ecriture("POST", headers, "http", "127.0.0.1:7400", strict=True)
        assert ok_s is False
        assert "strict" in motif_s

    def test_sec_fetch_site_same_site_refuse(self):
        """Sec-Fetch-Site: same-site refuse."""
        headers = {
            "origin": "http://127.0.0.1:7400",
            "host": "127.0.0.1:7400",
            "sec-fetch-site": "same-site",
        }
        ok, motif = origine_ecriture("POST", headers, "http", "127.0.0.1:7400", strict=False)
        assert ok is False
        assert "same-origin" in motif


class TestOrigineEcritureAppCheminReel:
    """Tests sur l'application web_hub reelle avec TestClient / AuthMiddleware."""

    @pytest.fixture(autouse=True)
    def clean_env(self):
        old_val = os.environ.get("LAFORGE_WEBHUB_ORIGINE")
        yield
        if old_val is None:
            os.environ.pop("LAFORGE_WEBHUB_ORIGINE", None)
        else:
            os.environ["LAFORGE_WEBHUB_ORIGINE"] = old_val

    def test_chemin_reel_post_origine_etrangere_403(self):
        """POST d'origine etrangere -> 403 avec JSON d'erreur specifique."""
        os.environ["LAFORGE_WEBHUB_ORIGINE"] = "enforce"
        client = TestClient(app)

        # Sur une route publique comme /api/events/publish ou /auth/login
        resp = client.post(
            "/auth/login",
            headers={
                "origin": "http://127.0.0.1:7401",
                "host": "testserver",
            },
            data={"username": "test", "password": "bad"},
        )
        assert resp.status_code == 403
        data = resp.json()
        assert data == {"erreur": "origine refusee (CSRF) : meme origine exigee"}

    def test_chemin_reel_post_meme_origine_pas_de_403_origine(self):
        """Meme origine -> pas de 403 du a l'origine."""
        os.environ["LAFORGE_WEBHUB_ORIGINE"] = "enforce"
        client = TestClient(app)

        resp = client.post(
            "/auth/login",
            headers={
                "origin": "http://testserver",
                "host": "testserver",
                "sec-fetch-site": "same-origin",
            },
            data={"username": "test", "password": "bad"},
        )
        # Ne doit pas etre 403 CSRF
        assert resp.status_code != 403

    def test_chemin_reel_mode_observe_pas_de_403(self):
        """LAFORGE_WEBHUB_ORIGINE=observe -> pas de 403 malgre origine etrangere."""
        os.environ["LAFORGE_WEBHUB_ORIGINE"] = "observe"
        client = TestClient(app)

        resp = client.post(
            "/auth/login",
            headers={
                "origin": "http://127.0.0.1:7401",
                "host": "testserver",
            },
            data={"username": "test", "password": "bad"},
        )
        assert resp.status_code != 403

    def test_relecture_variable_chaque_requete(self):
        """La variable est relue a chaque requete : changer entre deux appels change le verdict."""
        client = TestClient(app)

        headers_evil = {
            "origin": "http://127.0.0.1:7401",
            "host": "testserver",
        }

        # 1er appel : enforce -> 403
        os.environ["LAFORGE_WEBHUB_ORIGINE"] = "enforce"
        r1 = client.post("/auth/login", headers=headers_evil, data={"username": "test", "password": "bad"})
        assert r1.status_code == 403

        # 2e appel : observe -> pas 403
        os.environ["LAFORGE_WEBHUB_ORIGINE"] = "observe"
        r2 = client.post("/auth/login", headers=headers_evil, data={"username": "test", "password": "bad"})
        assert r2.status_code != 403

        # 3e appel : off -> pas 403
        os.environ["LAFORGE_WEBHUB_ORIGINE"] = "off"
        r3 = client.post("/auth/login", headers=headers_evil, data={"username": "test", "password": "bad"})
        assert r3.status_code != 403

        # 4e appel : re-enforce -> re-403
        os.environ["LAFORGE_WEBHUB_ORIGINE"] = "enforce"
        r4 = client.post("/auth/login", headers=headers_evil, data={"username": "test", "password": "bad"})
        assert r4.status_code == 403
