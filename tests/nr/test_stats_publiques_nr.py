# -*- coding: utf-8 -*-
"""NR -- statistique publique en bas du README de la vitrine (decision owner 2026-10-13).

Ce que ces tests tiennent :
- l'archive est PAR JOUR et le releve le plus recent fait foi (GitHub ne garde que 14 jours) ;
- un trafic NON mesure (pas de jeton) s'affiche « n/d », jamais 0 -- un zero de remplacement
  ferait croire a une vitrine sans visiteur ;
- la taille de l'organisme est RELUE dans le tampon STATS du post-commit, jamais recalculee ;
- le point d'entree `main` ecrit archive.json et stats.svg ;
- le workflow ne tourne que sur le depot public, ne pousse que sur `stats`, et part dans le dist.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location("forge_stats_publiques_nr", ROOT / "tools" / "forge_stats_publiques.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


TAMPON = "<!-- STATS:0690e3a84:2026-09-23 modules=582 rag_chunks=4899487 embeddings=1581437 -->"


def _faux_get(url, jeton=None):
    if url.endswith("/traffic/views"):
        return {"views": [{"timestamp": "2026-10-06T00:00:00Z", "count": 3, "uniques": 2}]}
    if url.endswith("/traffic/clones"):
        return {"clones": [{"timestamp": "2026-10-06T00:00:00Z", "count": 40, "uniques": 9}]}
    if "/actions/workflows/" in url:
        return {"workflow_runs": [{"created_at": "2026-10-06T10:00:00Z"}, {"created_at": "2026-10-06T12:00:00Z"}]}
    if "pypistats.org" in url and "/python_major" in url:
        return {"data": [{"category": "3", "date": "2026-10-06", "downloads": 40},
                         {"category": "null", "date": "2026-10-06", "downloads": 900}]}
    if "pypistats.org" in url:
        return {"data": {"last_month": 120}}
    if url.endswith("/releases?per_page=100"):
        return [{"assets": [{"download_count": 7}, {"download_count": 3}]}]
    return {"stargazers_count": 5}


def test_collecte_relit_le_tampon_et_compte_les_runs_ci(monkeypatch):
    m = _module()
    monkeypatch.setattr(m, "_get_json", _faux_get)
    r = m.collecter("Nokido-labs/nokido", "jeton", "jeton_actions", "fin\n" + TAMPON)
    assert r["vues"] == {"2026-10-06": [3, 2]} and r["clones"] == {"2026-10-06": [40, 9]}
    assert r["runs_ci"] == {"2026-10-06": 2}, "nos propres CI clonent le depot : a distinguer des lecteurs"
    assert r["organisme"]["modules"] == "582", "la taille de l'organisme vient du tampon du post-commit"
    assert r["pypi_30j"]["nokido-agent"] == 120 and not r["manques"]


def test_archive_par_jour_le_releve_recent_fait_foi():
    m = _module()
    a = m.fusionner({}, {"vues": {"2026-10-05": [1, 1], "2026-10-06": [2, 1]}, "manques": {}})
    a = m.fusionner(a, {"vues": {"2026-10-06": [5, 3], "2026-10-07": [4, 2]}, "manques": {}})
    assert a["jours"]["2026-10-05"]["vues"] == [1, 1], "un jour sorti de la fenetre de 14 j est GARDE"
    assert a["jours"]["2026-10-06"]["vues"] == [5, 3]
    assert len(a["jours"]) == 3


def test_trafic_non_mesure_s_affiche_nd_jamais_zero(monkeypatch):
    m = _module()
    monkeypatch.setattr(m, "_get_json", _faux_get)
    r = m.collecter("Nokido-labs/nokido", None, "jeton_actions", TAMPON)
    assert "trafic" in r["manques"]
    s = m.resume(m.fusionner({}, r))
    assert s["vues"] is None and s["clones"] is None
    svg = m.rendre_svg(s)
    assert "n/d vues" in svg and "0 vues" not in svg


def test_le_point_d_entree_ecrit_l_archive_et_la_carte(tmp_path, monkeypatch):
    m = _module()
    monkeypatch.setattr(m, "_get_json", _faux_get)
    monkeypatch.setenv("STATS_TOKEN", "jeton")
    readme = tmp_path / "README.md"
    readme.write_text(TAMPON, encoding="utf-8")
    assert m.main(["--sortie", str(tmp_path / "stats"), "--readme", str(readme)]) == 0
    archive = json.loads((tmp_path / "stats" / "archive.json").read_text(encoding="utf-8"))
    assert archive["jours"]["2026-10-06"]["clones"] == [40, 9]
    svg = (tmp_path / "stats" / "stats.svg").read_text(encoding="utf-8")
    assert "3 vues" in svg and "582 modules" in svg


def test_la_collecte_globale_garde_la_serie_hors_miroirs_et_les_releases(monkeypatch):
    m = _module()
    monkeypatch.setattr(m, "_get_json", _faux_get)
    r = m.collecter("Nokido-labs/nokido", "jeton", "jeton_actions", TAMPON)
    assert r["pypi_jours"]["nokido-agent"] == {"2026-10-06": 40}, "installateurs pip/uv SEULEMENT"
    assert r["pypi_robots"]["nokido-agent"] == {"2026-10-06": 900}, "sans Python declare = robots, comptes a part"
    assert r["releases"]["total"] == 10
    g = m.global_pypi(m.fusionner({}, r))
    assert g["sans_version_python"] == 2700 and g["total"] == 120, \
        "3 paquets x (40 installateurs, 900 sans version Python declaree)"
    assert "robots" not in g, "STAT-003 : la categorie null n'est pas prouvee robot"


def _run(rid, jour, event="push", wf_jobs=None):
    return {"id": rid, "created_at": jour + "T10:00:00Z", "status": "completed", "event": event}, wf_jobs


def test_nos_ci_sont_comptees_run_par_run_une_seule_fois():
    m = _module()
    install = [{"name": "Installation complete ubuntu-latest", "conclusion": "success", "steps": [{}]},
               {"name": "Organisme complet macos-latest", "conclusion": "failure", "steps": [{}]},
               {"name": "Parcours paquet ubuntu-latest", "id": 11, "conclusion": "success", "steps": [{}]},
               {"name": "Parcours paquet windows-latest", "id": 12, "conclusion": "success", "steps": [{}]}]
    release = [{"name": "publish", "steps": [{"name": "PyPI sert-il EXACTEMENT les octets", "conclusion": "success"}]}]
    runs = {"installation-complete.yml": [{"id": 1, "created_at": "2026-10-10T09:00:00Z", "event": "workflow_dispatch"},
                                          {"id": 2, "created_at": "2026-10-11T09:00:00Z", "event": "push"},
                                          {"id": 3, "created_at": "2026-10-12T09:00:00Z", "event": "push"}],
            "release.yml": [{"id": 9, "created_at": "2026-10-14T09:00:00Z", "event": "push"}]}

    def get(url, jeton=None):
        for wf, lst in runs.items():
            if "/workflows/%s/" % wf in url:
                return {"workflow_runs": lst}, None
        rid = url.split("/runs/")[1].split("/")[0]
        return {"jobs": release if rid == "9" else install}, None

    def journal(api, job_id, jeton):
        if job_id == 12:
            raise OSError("journal expire")
        return "  SPEC_PAQUET: nokido-agent[organisme]==0.20.11\n"

    out, manques = m.tirages_ci("api", "j", {"3"}, get=get, journal=journal)
    assert set(out) == {"1", "2", "9"} and not manques, "le run 3, deja compte, n'est pas relu"
    assert out["1"]["comptes"] == {"pack": 1, "netcfg-agent": 3, "netcfg-agent-mcp": 3, "nokido-agent": 1}
    assert out["1"]["inconnus"] == 1, "spec illisible : DITE, ni telechargement ni zero"
    assert "nokido-agent" not in out["2"]["comptes"], "un push construit la wheel du clone : pas de PyPI"
    assert out["9"]["comptes"] == {"nokido-agent": 1}


def test_le_cumul_global_deduit_nos_ci_dans_la_periode_et_dit_l_incoherence():
    m = _module()
    archive = {"jours": {"2026-10-04": {"pypi": {"nokido-agent": 100}}, "2026-10-05": {"pypi": {"nokido-agent": 50,
                                                                                              "netcfg-agent": 2}}},
               "ci_runs": {"a": {"jour": "2026-10-01", "comptes": {"nokido-agent": 5}},       # avant la serie : ignore
                           "b": {"jour": "2026-10-05", "comptes": {"nokido-agent": 10, "netcfg-agent": 4, "pack": 2},
                                 "inconnus": 1}}}
    g = m.global_pypi(archive)
    assert g["depuis"] == "2026-10-04" and g["total"] == 152 and g["ci"] == 14
    assert g["par_paquet"]["nokido-agent"] == {"total": 150, "ci": 10, "reel": 140}
    assert g["incoherences"] == ["netcfg-agent"], "deduction > total : dite, jamais ecretee en silence"
    assert g["pack_ci"] == 2 and g["inconnus"] == 1


def test_la_carte_est_globale_et_dit_ce_qu_elle_ne_deduit_pas(monkeypatch):
    m = _module()
    jours = {"2026-09-%02d" % d: {"vues": [1, 1]} for d in range(1, 21)}
    s = m.resume({"jours": jours, "dernier": {"manques": {}}})
    assert s["vues"] == 20, "toute l'archive, plus une fenetre de 14 jours"
    monkeypatch.setattr(m, "_get_json", _faux_get)
    svg = m.rendre_svg(m.resume(m.fusionner({}, m.collecter("Nokido-labs/nokido", "j", "j", TAMPON))))
    assert "PyPI depuis le 2026-10-06" in svg and "installations réelles" in svg and "nos CI déduites" in svg
    assert "sans version Python déclarée" in svg and "robot" not in svg.lower(), "STAT-003"
    assert "dont runs CI" not in svg and "non déduits des clones" in svg, "STAT-004"
    assert "journées-visiteurs" in svg, "STAT-002"
    assert "installations locales non déduites" in svg and "Trafic depuis le 2026-10-06" in svg


def test_le_workflow_reste_sur_le_depot_public_et_la_branche_stats():
    wf = (ROOT / ".github" / "workflows" / "stats-publiques.yml").read_text(encoding="utf-8")
    assert "if: github.repository == 'Nokido-labs/nokido'" in wf
    assert "git push --quiet origin HEAD:stats" in wf and "HEAD:main" not in wf
    src = (ROOT / "tools" / "forge_dist_publish.py").read_text(encoding="utf-8")
    assert '".github/workflows/stats-publiques.yml"' in src, "le workflow doit partir dans le dist"


def test_stat_001_vues_en_erreur_seule_rend_none_et_clones_mesures(monkeypatch):
    m = _module()

    def faux_essayer(url, jeton=None):
        if "/traffic/views" in url:
            return None, "HTTP 500"
        if "/traffic/clones" in url:
            return {"count": 12, "uniques": 4, "clones": [{"timestamp": "2026-12-18T00:00:00Z", "count": 12, "uniques": 4}]}, None
        return _faux_get(url, jeton), None

    monkeypatch.setattr(m, "_essayer", faux_essayer)
    r = m.collecter("Nokido-labs/nokido", "j", "j", "")
    assert "vues" in r["manques"] and "clones" not in r["manques"]
    s = m.resume(m.fusionner({}, r))
    assert s["vues"] is None and s["journees_visiteurs"] is None and s["visiteurs_uniques_14j"] is None
    assert s["etats"]["vues"] == "NON_MESUREE"
    assert s["clones"] == 12 and s["etats"]["clones"] == "MESUREE"
    svg = m.rendre_svg(s)
    assert "n/d vues" in svg and "0 vues" not in svg


def test_stat_002_visiteurs_uniques_14j_distinct_de_journees_visiteurs(monkeypatch):
    m = _module()

    def faux_essayer(url, jeton=None):
        if "/traffic/views" in url:
            return {
                "count": 3,
                "uniques": 1,
                "views": [
                    {"timestamp": "2026-12-16T00:00:00Z", "count": 1, "uniques": 1},
                    {"timestamp": "2026-12-17T00:00:00Z", "count": 1, "uniques": 1},
                    {"timestamp": "2026-12-18T00:00:00Z", "count": 1, "uniques": 1},
                ],
            }, None
        return _faux_get(url, jeton), None

    monkeypatch.setattr(m, "_essayer", faux_essayer)
    r = m.collecter("Nokido-labs/nokido", "j", "j", "")
    s = m.resume(m.fusionner({}, r))
    assert s["visiteurs_uniques_14j"] == 1
    assert s["journees_visiteurs"] == 3
    svg = m.rendre_svg(s)
    assert "1 visiteurs uniques 14 j (3 journées-visiteurs)" in svg


def test_stat_003_pypi_sans_python_lit_pypi_robots_et_bannit_mot_robot():
    m = _module()
    archive = {
        "jours": {
            "2026-12-18": {"pypi": {"nokido": 10}, "pypi_robots": {"nokido": 42}},
        },
        "dernier": {"manques": {}},
    }
    s = m.resume(archive)
    assert s["pypi_global"]["sans_version_python"] == 42
    svg = m.rendre_svg(s)
    assert "42 sans version Python déclarée" in svg
    assert "robot" not in svg.lower()


def test_stat_004_runs_ci_separes_non_deduits_des_clones(monkeypatch):
    m = _module()
    monkeypatch.setattr(m, "_get_json", _faux_get)
    s = m.resume(m.fusionner({}, m.collecter("Nokido-labs/nokido", "j", "j", "")))
    svg = m.rendre_svg(s)
    assert "dont runs CI" not in svg
    assert "non déduits des clones" in svg


def test_stat_006_tableau_de_bord_svg_statique_viewbox_panneaux(monkeypatch):
    import xml.etree.ElementTree as ET

    m = _module()

    def faux_get_detail(url, jeton=None):
        if url.endswith("/releases?per_page=100"):
            return [
                {"tag_name": "v0.20.12", "assets": [{"download_count": 15}]},
                {"tag_name": "v0.20.11", "assets": [{"download_count": 8}, {"download_count": 2}]},
            ]
        return _faux_get(url, jeton)

    monkeypatch.setattr(m, "_get_json", faux_get_detail)
    r = m.collecter("Nokido-labs/nokido", "j", "j", TAMPON)
    assert r["releases"]["total"] == 25
    assert r["releases"]["par_version"] == {"v0.20.12": 15, "v0.20.11": 10}
    svg = m.rendre_svg(m.resume(m.fusionner({}, r)))

    root = ET.fromstring(svg)
    vb = [float(x) for x in root.attrib["viewBox"].split()]
    assert vb[2] >= 1440

    interdits = {"script", "foreignObject", "animate", "animateTransform", "animateMotion", "set"}
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        assert tag not in interdits
        for attr in elem.attrib:
            assert not attr.lower().startswith("on")
    assert "javascript:" not in svg.lower()

    for attendu in (
        "nokido-agent", "netcfg-agent", "netcfg-agent-mcp", "non attribués",
        "v0.20.12", "v0.20.11",
        "Trafic GitHub — Vues", "Trafic GitHub — Clones",
        "GitLab", "Codeberg", "SourceForge", "Hugging Face",
        "Provenance", "Période", "relevé du",
    ):
        assert attendu in svg

    archive_multi = {
        "jours": {
            "2026-10-05": {"vues": [2, 1], "clones": [10, 3], "runs_ci": 1,
                           "pypi": {"nokido-agent": 20, "netcfg-agent": 5, "netcfg-agent-mcp": 2},
                           "pypi_robots": {"nokido-agent": 100}},
            "2026-10-06": {"vues": [3, 2], "clones": [40, 9], "runs_ci": 2,
                           "pypi": {"nokido-agent": 40, "netcfg-agent": 12, "netcfg-agent-mcp": 4},
                           "pypi_robots": {"nokido-agent": 900}},
        },
        "dernier": r,
    }
    svg_multi = m.rendre_svg(m.resume(archive_multi))
    root_multi = ET.fromstring(svg_multi)
    polylines = [e for e in root_multi.iter() if e.tag.endswith("polyline")]
    assert len(polylines) >= 6
    assert any(e.attrib.get("stroke") == "#8c959f" for e in polylines)


def test_stat_006_valeurs_absentes_nd_et_archives_existantes_lisibles():
    import xml.etree.ElementTree as ET

    m = _module()
    archive = {
        "jours": {
            "2026-12-17": {"pypi": {"nokido-agent": 12}, "pypi_robots": {"nokido-agent": 30}},
        },
        "dernier": {
            "releases": {"total": 10, "n": 1},
            "manques": {"trafic": "pas de jeton"},
        },
    }
    s = m.resume(archive)
    assert s["releases_total"] == 10
    assert s["releases_par_version"] is None
    svg = m.rendre_svg(s)
    ET.fromstring(svg)
    assert "n/d vues" in svg
    assert "0 vues" not in svg
    assert "par version : n/d" in svg
    assert "n/d (non mesuré)" in svg


def test_stat_006_readme_largeur_1200_apres_demarrage_rapide():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    pos_qs = readme.index("## 🚀 Quick start")
    pos_img = readme.index("https://raw.githubusercontent.com/Nokido-labs/nokido/stats/stats.svg")
    assert pos_img > pos_qs
    ligne_img = next(line for line in readme.splitlines() if "stats/stats.svg" in line)
    assert 'width="1200"' in ligne_img
    assert 'width="640"' not in ligne_img


_CODEBERG_DEPOT_ATTENDU = "https://codeberg.org/Naarob/nokido-public".split("codeberg.org/", 1)[1]


def test_stat_007_codeberg_collecte_forgejo_sans_jeton_series_par_tag_et_type(monkeypatch):
    import xml.etree.ElementTree as ET

    m = _module()
    appels_cb = []

    def faux_get_cb(url, jeton=None):
        if "codeberg.org" in url:
            appels_cb.append((url, jeton))
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}":
            return {"stars_count": 11, "forks_count": 3, "watchers_count": 7}
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}/releases":
            return [
                {
                    "tag_name": "v0.20.12",
                    "assets": [
                        {"name": "nokido-0.20.12.tar.gz", "download_count": 14},
                        {"name": "nokido-pack-int8.tar.gz", "download_count": 6},
                    ],
                },
            ]
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}/tags":
            return [
                {"name": "v0.20.12", "archive_download_count": {"zip": 10, "tar_gz": 5}},
                {"name": "v0.20.11", "archive_download_count": {"zip": 4, "tar_gz": 2}},
            ]
        return _faux_get(url, jeton)

    monkeypatch.setattr(m, "_get_json", faux_get_cb)
    r = m.collecter("Nokido-labs/nokido", "secret_stats", "secret_actions", TAMPON)

    assert len(appels_cb) == 3
    assert all(j is None for _, j in appels_cb), "API Forgejo publique : aucun jeton transmis"

    cb = r["codeberg"]
    assert cb["depot"] == _CODEBERG_DEPOT_ATTENDU
    assert cb["etoiles"] == 11 and cb["forks"] == 3 and cb["watchers"] == 7
    assert cb["archives_par_tag"] == {
        "v0.20.12": {"zip": 10, "tar_gz": 5},
        "v0.20.11": {"zip": 4, "tar_gz": 2},
    }
    assert cb["archives_par_type"] == {"zip": 14, "tar_gz": 7}
    assert cb["assets"] == {"nokido-0.20.12.tar.gz": 14, "nokido-pack-int8.tar.gz": 6}
    assert cb["assets_total"] == 20
    assert all(v == "MESUREE" for v in cb["etats"].values())
    assert "visiteurs" not in cb and "clones" not in cb

    s = m.resume(m.fusionner({}, r))
    assert s["etoiles"] == 5, "aucune addition GitHub + Codeberg"
    assert s["releases_total"] == 10, "aucune addition releases GitHub + Codeberg"
    assert s["codeberg"]["etats"]["archives"] == "MESUREE"

    svg = m.rendre_svg(s)
    ET.fromstring(svg)
    assert "★ 11 · forks 3 · watchers 7" in svg
    assert "zip 14 · tar.gz 7" in svg
    assert "assets : 20" in svg
    assert "n/d (non mesuré)" in svg


def test_stat_007_codeberg_champ_absent_non_mesuree_jamais_zero(monkeypatch):
    import xml.etree.ElementTree as ET

    m = _module()

    def faux_get_absent(url, jeton=None):
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}":
            return {"stars_count": 4}
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}/releases":
            return [{"tag_name": "v0.20.12", "assets": [{"name": "pack.tar.gz"}]}]
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}/tags":
            return [{"name": "v0.20.12"}]
        return _faux_get(url, jeton)

    monkeypatch.setattr(m, "_get_json", faux_get_absent)
    r = m.collecter("Nokido-labs/nokido", "j", "j", TAMPON)
    cb = r["codeberg"]
    assert cb["etoiles"] == 4 and cb["etats"]["etoiles"] == "MESUREE"
    assert cb["forks"] is None and cb["etats"]["forks"] == "NON_MESUREE"
    assert cb["watchers"] is None and cb["etats"]["watchers"] == "NON_MESUREE"
    assert cb["archives_par_tag"] == {"v0.20.12": {"zip": None, "tar_gz": None}}
    assert cb["archives_par_type"] == {"zip": None, "tar_gz": None}
    assert cb["etats"]["archives_zip"] == "NON_MESUREE"
    assert cb["etats"]["archives_tar_gz"] == "NON_MESUREE"
    assert cb["etats"]["archives"] == "NON_MESUREE"
    assert cb["assets"] == {"pack.tar.gz": None}
    assert cb["assets_total"] is None
    assert cb["etats"]["assets"] == "NON_MESUREE"

    svg = m.rendre_svg(m.resume(m.fusionner({}, r)))
    root = ET.fromstring(svg)
    bloc = next(e for e in root.iter() if e.attrib.get("id") == "codeberg")
    texte_bloc = "".join(bloc.itertext())
    assert "forks n/d" in texte_bloc
    assert "watchers n/d" in texte_bloc
    assert "zip n/d · tar.gz n/d" in texte_bloc
    assert "assets : n/d" in texte_bloc
    assert "forks 0" not in texte_bloc and "zip 0" not in texte_bloc and "tar.gz 0" not in texte_bloc


def test_stat_007_codeberg_erreur_api_etat_dit_rien_d_autre_casse(monkeypatch):
    import xml.etree.ElementTree as ET

    m = _module()

    def faux_get_err(url, jeton=None):
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}":
            return {"stars_count": 9, "forks_count": 2, "watchers_count": 4}
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}/releases":
            return [{"tag_name": "v0.20.12", "assets": [{"name": "a.whl", "download_count": 3}]}]
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}/tags":
            raise OSError("codeberg 503")
        return _faux_get(url, jeton)

    monkeypatch.setattr(m, "_get_json", faux_get_err)
    r = m.collecter("Nokido-labs/nokido", "j", "j", TAMPON)
    assert "codeberg_tags" in r["manques"]
    assert "tags" in r["codeberg"]["manques"]
    assert r["codeberg"]["archives_par_tag"] is None
    assert r["codeberg"]["archives_par_type"] == {"zip": None, "tar_gz": None}
    assert r["codeberg"]["etats"]["archives"] == "NON_MESUREE"
    assert r["codeberg"]["etats"]["etoiles"] == "MESUREE"
    assert r["codeberg"]["etats"]["assets"] == "MESUREE"

    s = m.resume(m.fusionner({}, r))
    assert s["vues"] == 3 and s["clones"] == 40 and s["etoiles"] == 5 and s["releases_total"] == 10
    assert s["pypi_30j"] == 360
    assert s["codeberg"]["etats"]["archives"] == "NON_MESUREE"

    svg = m.rendre_svg(s)
    root = ET.fromstring(svg)
    bloc = next(e for e in root.iter() if e.attrib.get("id") == "codeberg")
    assert "erreur API" in "".join(bloc.itertext())


def test_stat_007_codeberg_svg_jamais_visiteurs_ni_clones_et_cible_workflow(tmp_path, monkeypatch):
    import xml.etree.ElementTree as ET

    m = _module()

    def faux_get_cb(url, jeton=None):
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}":
            return {"stars_count": 2, "forks_count": 1, "watchers_count": 1}
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}/releases":
            return []
        if url == f"https://codeberg.org/api/v1/repos/{_CODEBERG_DEPOT_ATTENDU}/tags":
            return [{"name": "v0.20.12", "archive_download_count": {"zip": 1, "tar_gz": 2}}]
        return _faux_get(url, jeton)

    monkeypatch.setattr(m, "_get_json", faux_get_cb)
    svg = m.rendre_svg(m.resume(m.fusionner({}, m.collecter("Nokido-labs/nokido", "j", "j", TAMPON))))
    root = ET.fromstring(svg)
    bloc = next(e for e in root.iter() if e.attrib.get("id") == "codeberg")
    texte_bloc = "".join(bloc.itertext()).lower()
    assert "visiteur" not in texte_bloc
    assert "clone" not in texte_bloc

    assert m._depot_codeberg() == _CODEBERG_DEPOT_ATTENDU
    wf_test = tmp_path / "miroirs.yml"
    wf_test.write_text('run: git push "https://codeberg.org/autre/miroir.git"\n', encoding="utf-8")
    assert m._depot_codeberg(wf_test) == "autre/miroir"
