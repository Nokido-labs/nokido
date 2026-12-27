# -*- coding: utf-8 -*-
"""NR — provenance et fraîcheur dans le pipeline de publication (audit z.ai D3, D4, A7, owner 26/11).

Chaque point est éprouvé sur le chemin RÉEL (dépôts git factices dans `tmp_path`,
fonctions réelles du pipeline, jamais de simulation du code testé) :
  1. D3 : `distribution/SOURCES.md` — extraction SHA depuis « Curated snapshot of source <sha> »,
     ajout `| <tag> | <sha> | <date ISO> |`, conservation entre snapshots, refus sur tag dupliqué.
  2. D4 : régénération `CHANGELOG.md` via `tools/forge_changelog.py` avant le snapshot,
     refus nommé si une version n'a aucune entrée, présence de la ligne MIRROR.md en tête.
  3. Vérifications auxiliaires : `forge_llms_txt.py --check` et `forge_docs_index.py --check`
     (présents OK / échec refusé ; absents loggués et sautés).
  4. A7 : `forge_wiki_modules` calcule l'empreinte réelle (SHA du corps) et le `status` OKF
     depuis `revu-le`, idempotent et sensible aux modifications ; `docs/GUIDE_SURVIE.md`
     sans chemins machine (variables de `PATHS.md`).
  5. Séquence réelle dans `forge_dist_publish.main`.
"""
from __future__ import annotations

import ast
import importlib.util
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(120)

ROOT = Path(__file__).resolve().parents[2]


def _charger(nom: str):
    chemin = ROOT / "tools" / f"{nom}.py"
    spec = importlib.util.spec_from_file_location(nom, chemin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git(depot: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(depot), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return r.stdout.strip()


def _init_repo(depot: Path) -> Path:
    depot.mkdir(parents=True, exist_ok=True)
    _git(depot, "init", "-q")
    _git(depot, "config", "user.email", "nr@local")
    _git(depot, "config", "user.name", "nr")
    return depot


# ---------------------------------------------------------------------------
# 1. D3 — distribution/SOURCES.md
# ---------------------------------------------------------------------------

def test_d3_sources_extrait_sha_et_cumule_entre_snapshots(tmp_path):
    dp = _charger("forge_dist_publish")
    dist = _init_repo(tmp_path / "dist")
    sha1 = "a" * 40
    sha2 = "b" * 40

    msg1 = dp._message_snapshot("0.21.0", sha1)
    assert dp.extraire_sha_message(msg1) == sha1

    cible = dp.mettre_a_jour_sources(dist, "0.21.0", sha1, date_iso="2026-11-26")
    assert cible == dist / "distribution" / "SOURCES.md"
    txt1 = cible.read_text(encoding="utf-8")
    assert f"| v0.21.0 | {sha1} | 2026-11-26 |" in txt1

    # Commit dans le dépôt dist factice, puis simulation d'un wipe par sync_snapshot
    assert dp.commit_version(dist, "0.21.0", sha1)
    cible.unlink()
    assert not cible.exists()

    # Second snapshot : l'entrée précédente (HEAD:distribution/SOURCES.md) est préservée
    cible2 = dp.mettre_a_jour_sources(dist, "0.22.0", sha2, date_iso="2026-11-27")
    txt2 = cible2.read_text(encoding="utf-8")
    assert f"| v0.21.0 | {sha1} | 2026-11-26 |" in txt2
    assert f"| v0.22.0 | {sha2} | 2026-11-27 |" in txt2


def test_d3_tag_duplique_refuse(tmp_path):
    dp = _charger("forge_dist_publish")
    dist = tmp_path / "dist"
    dist.mkdir()
    sha1 = "1" * 40
    sha2 = "2" * 40
    dp.mettre_a_jour_sources(dist, "0.21.0", sha1, date_iso="2026-11-26")
    with pytest.raises(SystemExit) as exc:
        dp.mettre_a_jour_sources(dist, "0.21.0", sha2, date_iso="2026-11-27")
    assert "v0.21.0" in str(exc.value)


def test_d3_meme_tag_meme_sha_idempotent(tmp_path):
    dp = _charger("forge_dist_publish")
    dist = _init_repo(tmp_path / "dist")
    sha1 = "a" * 40
    cible = dp.mettre_a_jour_sources(dist, "0.21.0", sha1, date_iso="2026-11-26")
    assert dp.commit_version(dist, "0.21.0", sha1)
    # Simule une relance --push sur le même tag et le même SHA après wipe par sync_snapshot
    cible.unlink()
    cible2 = dp.mettre_a_jour_sources(dist, "0.21.0", sha1, date_iso="2026-11-27")
    txt = cible2.read_text(encoding="utf-8")
    assert txt.count("| v0.21.0 |") == 1
    assert f"| v0.21.0 | {sha1} | 2026-11-26 |" in txt
    assert not dp.commit_version(dist, "0.21.0", sha1)


def test_d3_message_sans_sha_refuse(tmp_path):
    dp = _charger("forge_dist_publish")
    dist = tmp_path / "dist"
    dist.mkdir()
    with pytest.raises(SystemExit) as exc:
        dp.mettre_a_jour_sources(dist, "0.21.0", message="Curated snapshot of source INCONNU")
    assert "v0.21.0" in str(exc.value)


def test_d3_sources_md_present_dans_le_depot():
    p = ROOT / "distribution" / "SOURCES.md"
    assert p.is_file(), "distribution/SOURCES.md doit exister dans le dépôt"
    txt = p.read_text(encoding="utf-8")
    assert "| Tag | SHA source privé | Date |" in txt


# ---------------------------------------------------------------------------
# 2. D4 — CHANGELOG.md + tools/forge_changelog.py
# ---------------------------------------------------------------------------

def test_d4_regenerer_changelog_avant_snapshot_sur_depot_factice(tmp_path):
    dp = _charger("forge_dist_publish")
    src = _init_repo(tmp_path / "src")
    (src / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(src, "add", "a.py")
    _git(src, "commit", "-q", "-m", "chore: socle initial")
    base = _git(src, "rev-parse", "HEAD")

    (src / "b.py").write_text("y = 2\n", encoding="utf-8")
    _git(src, "add", "b.py")
    _git(src, "commit", "-q", "-m", "feat(pipeline): fraicheur et provenance")
    head = _git(src, "rev-parse", "HEAD")

    out = dp.regenerer_et_verifier_changelog(
        "0.21.0",
        head,
        racine=src,
        changelog_path=src / "CHANGELOG.md",
        depuis=base,
        script=ROOT / "tools" / "forge_changelog.py",
    )
    txt = out.read_text(encoding="utf-8")
    assert dp.NOTE_PROVENANCE_CHANGELOG in txt
    assert "fraicheur et provenance" in txt
    assert txt.index(dp.NOTE_PROVENANCE_CHANGELOG) < txt.index("<!-- changelog:")


def test_d4_version_sans_entree_refus_nomme(tmp_path):
    dp = _charger("forge_dist_publish")
    src = _init_repo(tmp_path / "src")
    (src / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(src, "add", "a.py")
    _git(src, "commit", "-q", "-m", "chore: base")
    head = _git(src, "rev-parse", "HEAD")

    # Plage vide (depuis == jusqua) et CHANGELOG absent -> aucune entrée pour v0.21.0
    with pytest.raises(SystemExit) as exc:
        dp.regenerer_et_verifier_changelog(
            "0.21.0",
            head,
            racine=src,
            changelog_path=src / "CHANGELOG.md",
            depuis=head,
            script=ROOT / "tools" / "forge_changelog.py",
        )
    msg = str(exc.value)
    assert "v0.21.0" in msg and "sans entrée" in msg


def test_d4_changelog_depot_porte_ligne_provenance_en_tete():
    p = ROOT / "CHANGELOG.md"
    entete = "\n".join(p.read_text(encoding="utf-8").splitlines()[:10])
    assert "les SHA cités sont ceux du dépôt privé de développement (MIRROR.md)" in entete


# ---------------------------------------------------------------------------
# 3. Vérifications auxiliaires (forge_llms_txt.py / forge_docs_index.py)
# ---------------------------------------------------------------------------

def test_auxiliaires_scripts_absents_loggues_et_sautes(tmp_path, capsys):
    dp = _charger("forge_dist_publish")
    res = dp.verifier_fraicheur_auxiliaire(racine=tmp_path)
    out = capsys.readouterr().out
    assert res == {"llms_txt": "SAUTE", "docs_index": "SAUTE"}
    assert "script forge_llms_txt.py absent, contrôle sauté" in out
    assert "script forge_docs_index.py absent, contrôle sauté" in out


def test_auxiliaires_scripts_presents_ok_et_echec(tmp_path):
    dp = _charger("forge_dist_publish")
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "forge_llms_txt.py").write_text(
        "import sys; assert '--check' in sys.argv; sys.exit(0)\n", encoding="utf-8"
    )
    (tools / "forge_docs_index.py").write_text(
        "import sys; assert '--check' in sys.argv; sys.exit(0)\n", encoding="utf-8"
    )
    assert dp.verifier_fraicheur_auxiliaire(racine=tmp_path) == {
        "llms_txt": "OK",
        "docs_index": "OK",
    }

    (tools / "forge_docs_index.py").write_text(
        "import sys; print('DIVERGENCE'); sys.exit(1)\n", encoding="utf-8"
    )
    with pytest.raises(SystemExit) as exc:
        dp.verifier_fraicheur_auxiliaire(racine=tmp_path)
    assert "forge_docs_index.py" in str(exc.value)


def _dist_avec_llms(tmp_path):
    """Dist factice portant le VRAI générateur, à jour, avant réécriture de son README."""
    dist = tmp_path / "dist"
    (dist / "tools").mkdir(parents=True)
    (dist / "tools" / "forge_llms_txt.py").write_text(
        (ROOT / "tools" / "forge_llms_txt.py").read_text(encoding="utf-8"), encoding="utf-8")
    (dist / "README.md").write_text(
        "# Nokido\n\n[![Branch](https://img.shields.io/badge/branch-alpha-orange)](https://example.org)\n\nRésumé.\n",
        encoding="utf-8")
    subprocess.run([sys.executable, str(dist / "tools" / "forge_llms_txt.py")], check=True, capture_output=True)
    return dist


def test_llms_regeneres_apres_reecriture_du_readme_du_dist(tmp_path):
    """23/12 : cartouches et bloc pip réécrivaient le README du dist, llms-full.txt publié restait celui de la source."""
    dp = _charger("forge_dist_publish")
    dist = _dist_avec_llms(tmp_path)
    seul = (("llms_txt", "tools/forge_llms_txt.py"),)
    assert dp._adapter_cartouches(dist) == 1
    with pytest.raises(SystemExit):
        dp.verifier_fraicheur_auxiliaire(racine=dist, scripts=seul)
    dp._regenerer_derives_dist(dist)
    assert dp.verifier_fraicheur_auxiliaire(racine=dist, scripts=seul) == {"llms_txt": "OK"}
    assert "branch-main-" in (dist / "llms-full.txt").read_text(encoding="utf-8")


def test_index_des_docs_du_dist_ne_liste_que_les_docs_publies(tmp_path):
    """S'il est publié, docs/INDEX.md ne pointe aucun document écarté de la publication."""
    dp = _charger("forge_dist_publish")
    dist = tmp_path / "dist"
    (dist / "tools").mkdir(parents=True)
    (dist / "docs").mkdir()
    (dist / "tools" / "forge_docs_index.py").write_text(
        (ROOT / "tools" / "forge_docs_index.py").read_text(encoding="utf-8"), encoding="utf-8")
    for nom in ("ANCIEN.md", "INDEX.md"):
        (dist / "docs" / nom).write_text("- [PRIVE.md](PRIVE.md)\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(dist)], check=True, capture_output=True)
    _git(dist, "add", "-A")
    (dist / "docs" / "NEUF.md").write_text("# Neuf\n", encoding="utf-8")  # snapshot posé, pas encore indexé par git
    dp._regenerer_derives_dist(dist)
    index = (dist / "docs" / "INDEX.md").read_text(encoding="utf-8")
    assert "(ANCIEN.md)" in index and "(NEUF.md)" in index and "PRIVE.md" not in index


def test_un_derive_ecarte_par_la_politique_n_est_pas_recree(tmp_path):
    """docs/INDEX.md écarté de la publication : ni recréé dans le dist, ni cité par llms.txt."""
    dp = _charger("forge_dist_publish")
    dist = _dist_avec_llms(tmp_path)
    (dist / "tools" / "forge_docs_index.py").write_text(
        (ROOT / "tools" / "forge_docs_index.py").read_text(encoding="utf-8"), encoding="utf-8")
    (dist / "llms.txt").write_text("- [docs/INDEX.md](docs/INDEX.md)\n", encoding="utf-8")
    dp._regenerer_derives_dist(dist)
    assert not (dist / "docs" / "INDEX.md").exists()
    llms = (dist / "llms.txt").read_text(encoding="utf-8")
    assert "INDEX.md" not in llms and "(README.md)" in llms


def test_liens_vers_documents_non_publies_delies(tmp_path):
    dp = _charger("forge_dist_publish")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "LA.md").write_text("x\n", encoding="utf-8")
    (tmp_path / "RULES_SHARED.md").write_text(
        "[`docs/ABSENT.md`](docs/ABSENT.md) [la](docs/LA.md#x) [web](https://example.org) [ici](#titre)\n",
        encoding="utf-8")
    (tmp_path / "README.md").write_text("[mort](docs/ABSENT.md)\n", encoding="utf-8")
    assert dp._delier_documents_non_publies(tmp_path) == 1
    assert (tmp_path / "RULES_SHARED.md").read_text(encoding="utf-8") == (
        "`docs/ABSENT.md` (non publié) [la](docs/LA.md#x) [web](https://example.org) [ici](#titre)\n")
    assert "](docs/ABSENT.md)" in (tmp_path / "README.md").read_text(encoding="utf-8")


def test_generateur_llms_en_echec_refuse_la_promotion(tmp_path):
    dp = _charger("forge_dist_publish")
    (tmp_path / "llms.txt").write_text("x\n", encoding="utf-8")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "forge_llms_txt.py").write_text("import sys; sys.exit(3)\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        dp._regenerer_derives_dist(tmp_path)
    assert "forge_llms_txt.py" in str(exc.value)


# ---------------------------------------------------------------------------
# 4. A7 — Frontmatter wiki (forge_wiki_modules) + docs/GUIDE_SURVIE.md
# ---------------------------------------------------------------------------

def test_a7_wiki_frontmatter_empreinte_et_status_depuis_revu_le(tmp_path):
    dp = _charger("forge_dist_publish")
    wm = _charger("forge_wiki_modules")
    dist = tmp_path / "dist"
    wiki = dist / "docs" / "wiki"
    wiki.mkdir(parents=True)

    def _page(nom: str, revu: str | None, corps: str) -> Path:
        lignes_revu = f"\n<!-- revu-le: {revu} -->\n" if revu else "\n"
        txt = (
            "---\n"
            "type: guide\n"
            f"title: {nom}\n"
            "status: draft\n"
            f"resource: repo://docs/wiki/{nom}\n"
            "generated: {by: forge_wiki_modules@INCONNU, at: 2026-09-22T13:02:47+00:00}\n"
            "empreinte: INCONNUE\n"
            "---\n\n"
            f"# {nom}\n"
            f"{lignes_revu}"
            f"{corps}\n"
        )
        p = wiki / nom
        p.write_text(txt, encoding="utf-8")
        return p

    p_frais = _page("01-Frais.md", "2026-11-20", "Contenu frais.")
    p_vieux = _page("02-Vieux.md", "2026-01-10", "Contenu ancien.")
    p_sans = _page("03-SansDate.md", None, "Contenu jamais revu.")

    ref = date(2026, 11, 26)
    sha = "a" * 40
    res = dp.actualiser_frontmatter_wiki(wiki, apply=True, aujourd_hui=ref, sha=sha)
    assert res["total"] == 3 and res["modifiees"] == 3
    assert res["par_statut"] == {"stable": 1, "draft": 1, "deprecated": 1}

    for p, attendu in ((p_frais, "stable"), (p_vieux, "deprecated"), (p_sans, "draft")):
        txt = p.read_text(encoding="utf-8")
        assert f"status: {attendu}\n" in txt
        assert "empreinte: INCONNUE" not in txt
        m = re.search(r"^empreinte:\s*([0-9a-f]{16})$", txt, re.MULTILINE)
        assert m is not None, f"empreinte réelle absente sur {p.name}"
        assert f"forge_wiki_modules@{sha}" in txt
        assert wm.valider_frontmatter_okf(txt) == []

    # Idempotence : un second passage sans changement ne modifie rien
    res2 = dp.actualiser_frontmatter_wiki(wiki, apply=True, aujourd_hui=ref, sha=sha)
    assert res2["modifiees"] == 0 and res2["inchangees"] == 3

    # Sensibilité au contenu : modifier le corps change l'empreinte
    emp_avant = dp.empreinte_contenu_wiki(p_frais.read_text(encoding="utf-8"))
    p_frais.write_text(
        p_frais.read_text(encoding="utf-8") + "\nParagraphe ajouté.\n",
        encoding="utf-8",
    )
    res3 = dp.actualiser_frontmatter_wiki(wiki, apply=True, aujourd_hui=ref, sha=sha)
    assert res3["modifiees"] == 1
    emp_apres = dp.empreinte_contenu_wiki(p_frais.read_text(encoding="utf-8"))
    assert emp_apres != emp_avant

    # Chemin pipeline dist : _actualiser_frontmatter_wiki_dist sur le dossier dist
    res_dist = dp._actualiser_frontmatter_wiki_dist(dist, source_sha=sha)
    assert res_dist["total"] == 3


def test_a7_guide_survie_chemins_machine_remplaces_par_variables_paths():
    p = ROOT / "docs" / "GUIDE_SURVIE.md"
    txt = p.read_text(encoding="utf-8")
    for interdit in ("~/Script python IA", "~\\Script python IA", "~/.gemini", "~/miniforge3",
                     "C:\\Users\\", "C:/Users/", "user"):
        assert interdit not in txt, f"chemin machine résiduel dans GUIDE_SURVIE.md : {interdit!r}"
    for var in ("%NOKIDO_ROOT%", "%NOKIDO_WORKSPACE%", "%USERPROFILE%", "PATHS.md"):
        assert var in txt, f"variable PATHS.md attendue dans GUIDE_SURVIE.md : {var!r}"
    for ref_prov in ("distribution/SOURCES.md", "CHANGELOG.md", "MIRROR.md"):
        assert ref_prov in txt, f"référence provenance/fraîcheur attendue dans GUIDE_SURVIE.md : {ref_prov!r}"


# ---------------------------------------------------------------------------
# 5. Câblage réel dans forge_dist_publish.main
# ---------------------------------------------------------------------------

def test_pipeline_cablage_ordre_dans_main():
    dp = _charger("forge_dist_publish")
    arbre = ast.parse(Path(dp.__file__).read_text(encoding="utf-8"))
    main_fn = next(
        n for n in ast.walk(arbre)
        if isinstance(n, ast.FunctionDef) and n.name == "main"
    )
    appels: dict[str, int] = {}
    cibles = {
        "regenerer_et_verifier_changelog",
        "verifier_fraicheur_auxiliaire",
        "sync_snapshot",
        "_actualiser_frontmatter_wiki_dist",
        "_aligner_bloc_pip",
        "_adapter_cartouches",
        "_delier_documents_non_publies",
        "_regenerer_derives_dist",
        "mettre_a_jour_sources",
        "commit_version",
    }
    for n in ast.walk(main_fn):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in cibles:
            appels.setdefault(n.func.id, n.lineno)
    manquants = cibles - set(appels)
    assert not manquants, f"étapes non câblées dans main() : {manquants}"
    assert appels["regenerer_et_verifier_changelog"] < appels["sync_snapshot"]
    assert appels["verifier_fraicheur_auxiliaire"] < appels["sync_snapshot"]
    assert appels["sync_snapshot"] < appels["_actualiser_frontmatter_wiki_dist"] < appels["commit_version"]
    assert appels["sync_snapshot"] < appels["mettre_a_jour_sources"] < appels["commit_version"]
    # llms-full.txt recopie le README : il se régénère APRÈS sa dernière réécriture, AVANT le commit
    assert max(appels["_aligner_bloc_pip"], appels["_adapter_cartouches"]) < appels["_regenerer_derives_dist"]
    assert appels["_delier_documents_non_publies"] < appels["_regenerer_derives_dist"] < appels["commit_version"]
