"""NR 19/12 (OpenSSF crypto_pfs, matrice CI/CD) : les serveurs TLS de Nokido n'acceptent que des suites a
confidentialite persistante (echange de cle ephemere ECDHE/DHE ; TLS 1.3 l'impose deja), TLS 1.2 minimum.

Mesure du 19/12 : le defaut d'uvicorn 0.46 (`ssl_ciphers="TLSv1"`) admettait 27 suites sans PFS sur 39 -- hub HTTPS
(tools/nokido_hub.py, si LAFORGE_HUB_TLS_CERT) et tools/forge_openai_proxy.py ; forge_tls_proxy et forge_mtls_probe
laissaient leur SSLContext serveur aux reglages par defaut. Source unique : forge_gen_tls_cert.CHIFFRES_PFS.
"""
import re
import ssl
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

from forge_gen_tls_cert import CHIFFRES_PFS, durcir_contexte_pfs  # noqa: E402


def _sans_pfs(ctx):
    return [c["name"] for c in ctx.get_ciphers()
            if c.get("protocol") != "TLSv1.3" and c.get("kea") not in ("kx-ecdhe", "kx-dhe")]


def test_chaine_pfs_aucune_suite_sans_pfs():
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.set_ciphers(CHIFFRES_PFS)
    assert ctx.get_ciphers(), "chaine vide : aucun client ne pourrait negocier"
    assert _sans_pfs(ctx) == []


def test_defaut_uvicorn_admet_des_suites_sans_pfs():
    """Temoin negatif : le reglage remplace est bien celui qui laissait passer des suites sans PFS."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.set_ciphers("TLSv1")
    assert _sans_pfs(ctx), "le defaut d'uvicorn n'admet plus de suite sans PFS : revoir ce temoin"


def test_durcir_contexte_pfs():
    ctx = durcir_contexte_pfs(ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER))
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_2
    assert _sans_pfs(ctx) == []


@pytest.mark.parametrize("chemin,attendu", [
    ("tools/nokido_hub.py", r"ssl_certfile=_tls_cert,[^)]*ssl_ciphers=CHIFFRES_PFS"),
    ("tools/forge_openai_proxy.py", r'"ssl_certfile": _cert,[^}]*"ssl_ciphers": CHIFFRES_PFS'),
    ("tools/forge_tls_proxy.py", r"load_cert_chain\(a\.cert, a\.key\)[\s\S]{0,300}durcir_contexte_pfs\(ctx\)"),
    ("tools/forge_mtls_probe.py", r"load_cert_chain\(str\(srv_cert[\s\S]{0,300}durcir_contexte_pfs\(ctx\)"),
])
def test_serveur_tls_utilise_la_chaine_pfs(chemin, attendu):
    src = (RACINE / chemin).read_text(encoding="utf-8")
    assert re.search(attendu, src), "%s : serveur TLS sans la chaine PFS commune" % chemin
