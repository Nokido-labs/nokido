"""NR 30/11 : le gabarit SearXNG (moteurs academiques, timeouts) doit ATTEINDRE l'instance vivante.

`ensure_engines_api` etait idempotent par marqueur : un settings.yml portant deja le bloc du 18/10 n'etait jamais mis
a jour, et `outgoing:` n'etait ecrit que pour un fichier neuf. Le livrable AGY du 30/11 (4297da9ae) n'aurait donc eu
AUCUN effet sur l'instance en service. Le bloc est desormais VERSIONNE : une version anterieure est REMPLACEE, le reste
du fichier (secret_key, general, server) intact ; une config engines: etrangere reste refusee.
"""

from __future__ import annotations

import tools.forge_searxng_keeper as k

ANCIEN = (
    "general:\n"
    '  contact_url: "https://example.invalid"\n'
    "server:\n"
    '  secret_key: "garde-moi"\n'
    "search:\n"
    "  formats:\n"
    "    - json\n"
    "engines:\n"
    "  " + k._MARQUEUR_API + " -- bloc du 18/10\n"
    "  - name: github\n"
    "    categories: [general, it]\n"
)


def test_bloc_ancien_remplace_par_la_version_courante(tmp_path, monkeypatch):
    f = tmp_path / "settings.yml"
    f.write_text(ANCIEN, encoding="utf-8")
    monkeypatch.setattr(k, "SETTINGS_FILE", f)
    r = k.ensure_engines_api()
    txt = f.read_text(encoding="utf-8")
    assert r["ok"] is True and r.get("migre") is True
    assert k._VERSION_BLOC_API in txt
    assert "name: openalex" in txt
    assert sum(1 for l in txt.splitlines() if l.startswith("engines:")) == 1
    assert sum(1 for l in txt.splitlines() if l.startswith("outgoing:")) == 1
    assert 'secret_key: "garde-moi"' in txt and "contact_url" in txt


def test_migration_idempotente(tmp_path, monkeypatch):
    f = tmp_path / "settings.yml"
    f.write_text(ANCIEN, encoding="utf-8")
    monkeypatch.setattr(k, "SETTINGS_FILE", f)
    k.ensure_engines_api()
    avant = f.read_text(encoding="utf-8")
    r = k.ensure_engines_api()
    assert r["ok"] is True and not r.get("migre")
    assert f.read_text(encoding="utf-8") == avant


def test_engines_etranger_sans_marqueur_reste_refuse(tmp_path, monkeypatch):
    f = tmp_path / "settings.yml"
    etranger = "engines:\n  - name: perso\n"
    f.write_text(etranger, encoding="utf-8")
    monkeypatch.setattr(k, "SETTINGS_FILE", f)
    assert k.ensure_engines_api()["ok"] is False
    assert f.read_text(encoding="utf-8") == etranger
