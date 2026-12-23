"""NR audit Cloudflare 18/12, F-062e3f76fc (controle Mammouth check-002, confirme sur alpha) : la sortie de l'enfant du
bac PowerShell etait lue ENTIERE en memoire du hub (communicate) avant troncature. _communiquer_borne draine les tubes
jusqu'au bout mais n'en garde que _SORTIE_MAX_CARACTERES par flux."""
import subprocess
import sys

try:
    from nokido_agent.app import forge_ps_sandbox as PS
except ImportError:  # pragma: no cover
    import forge_ps_sandbox as PS


def _enfant(code):
    return subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace")


def test_sortie_geante_bornee_et_enfant_termine(monkeypatch):
    monkeypatch.setattr(PS, "_SORTIE_MAX_CARACTERES", 1000)
    p = _enfant("import sys; sys.stdout.write('A' * 3_000_000); sys.stderr.write('E' * 500_000)")
    out, err = PS._communiquer_borne(p, timeout=60)
    assert len(out) == 1000 and len(err) == 1000
    assert p.returncode == 0, "l'enfant doit finir : les tubes sont draines au-dela du plafond"


def test_petite_sortie_rendue_entiere():
    p = _enfant("print('bonjour'); import sys; print('ko', file=sys.stderr)")
    out, err = PS._communiquer_borne(p, timeout=60)
    assert out.strip() == "bonjour" and err.strip() == "ko"


def test_delai_depasse_remonte():
    p = _enfant("import time; time.sleep(30)")
    try:
        PS._communiquer_borne(p, timeout=1)
        raise AssertionError("TimeoutExpired attendu")
    except subprocess.TimeoutExpired:
        pass
    finally:
        p.kill()
        p.wait()
