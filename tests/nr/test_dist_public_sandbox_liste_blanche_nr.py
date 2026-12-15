"""NR -- le dist public ne publie de sandbox/ QUE la liste blanche nommee (decision owner 13/12 ~22 h 10).

Mesure du 13/12 (gh api, depot public Nokido-labs/nokido) : presque tout sandbox/ publie -- 40 entrees, ~9 Mo :
refacto_backups, rebase_patches, claude_monitoring_wip.patch, login.js, agent_workspaces, kaggle_staging, captures,
spin_pilot (dont le Cargo.lock portait la moitie des crates « vulnerables » du rapport codeclanker). Principe : liste
BLANCHE -- n'est publie que ce qui est libere nommement (entree `!chemin` de `blocked_paths`), tout le reste de
sandbox/ est bloque, y compris une entree qui n'existe pas encore. Un seul juge : `forge_git_egress._path_blocked`,
appele SANS `degages` par le gate du push (`_sig_manifest`) et le miroir : c'est cette forme qu'on teste.
`ip_clearance` reste reserve a docs/ip (test_egress_profil_public_atteignable_nr).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_git_egress as eg  # noqa: E402

LISTE_BLANCHE = {"sandbox/.gitignore", "sandbox/workspace/organ_map_full.json"}


def _profil():
    m = json.loads((ROOT / ".git-publish-rules.json").read_text(encoding="utf-8"))
    p = m["profiles"]["public"]
    return p.get("blocked_paths") or [], None   # forme du gate du push : sans degages


def test_le_fouillis_publie_le_13_12_est_bloque():
    motifs, degages = _profil()
    for chemin in ("sandbox/refacto_backups/forge_ssh_before_dedup_1777061886.py",
                   "sandbox/rebase_patches/1282191.patch", "sandbox/claude_monitoring_wip.patch",
                   "sandbox/login.js", "sandbox/kaggle_staging/kaggle_export.json",
                   "sandbox/agent_workspaces/agt_mistral/new_instructions.json",
                   "sandbox/spin_pilot/health_poc/Cargo.lock", "sandbox/tui_screenshot.png"):
        assert eg._path_blocked(chemin, motifs, degages), chemin


def test_une_entree_sandbox_nouvelle_est_bloquee_par_defaut():
    motifs, degages = _profil()
    assert eg._path_blocked("sandbox/entree_qui_n_existe_pas_encore/x.json", motifs, degages)
    assert eg._path_blocked("sandbox/workspace/autre_fichier.json", motifs, degages)


def test_la_liste_blanche_seule_est_publiee():
    motifs, degages = _profil()
    for chemin in LISTE_BLANCHE:
        assert eg._path_blocked(chemin, motifs, degages) is None, chemin
    exceptions = {p[1:] for p in motifs if p.startswith("!")}
    assert {e for e in exceptions if e.startswith("sandbox/")} == LISTE_BLANCHE


def test_une_exception_est_un_chemin_exact_jamais_un_motif():
    motifs, _ = _profil()
    for p in motifs:
        if p.startswith("!"):
            assert "*" not in p and "?" not in p, f"exception non nominative : {p}"
    # une exception-motif ne libere rien (sinon liste noire deguisee)
    assert eg._path_blocked("sandbox/x/y.json", ["sandbox/**", "!sandbox/*"]) == "sandbox/**"


def test_le_scan_de_promotion_applique_la_meme_liste_blanche(tmp_path):
    """Second lecteur de blocked_paths (`dist_promotion.scan_tarball`, fnmatch direct) : il doit honorer
    l'exception `!chemin`, sinon il compte un fichier libere comme fuite -- et ignorer le `!` comme motif."""
    import io
    import tarfile
    sys.path.insert(0, str(ROOT / "tools"))
    import dist_promotion as dp
    tgz = tmp_path / "dist.tgz"
    with tarfile.open(tgz, "w:gz") as t:
        for nom in ("nokido-x/sandbox/workspace/organ_map_full.json", "nokido-x/sandbox/login.js",
                    "nokido-x/app/forge_git_egress.py"):
            data = b"{}"
            ti = tarfile.TarInfo(nom)
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
    r = dp.scan_tarball(str(tgz), ROOT / ".git-publish-rules.json")
    assert r["sous_blocked_paths"] == 1, r          # login.js seul
    assert not any(k.startswith("!") for k in r["par_motif"]), r


def test_le_scan_de_promotion_juge_exactement_comme_le_juge_unique(tmp_path):
    """College d'experts 13/12 (prisme architecture, AGY c872759d8) : `scan_tarball` reimplementait la regle
    (fnmatch + prefixe de dossier) au lieu d'appeler `_path_blocked` -- deux juges, deux verdicts possibles.
    Parite exigee sur des motifs pieges : `!` nominatif, `!` a joker, dossier nu, `*` vs `/`, extension."""
    import io
    import tarfile
    sys.path.insert(0, str(ROOT / "tools"))
    import dist_promotion as dp
    motifs = ["sandbox/**", "!sandbox/keep.json", "!sandbox/*", "secret_dir", "docs/*.md", "*.pem"]
    regles = tmp_path / "regles.json"
    regles.write_text(json.dumps({"profiles": {"public": {"blocked_paths": motifs}}}), encoding="utf-8")
    noms = ["sandbox/keep.json", "sandbox/x/y.json", "sandbox/top.json", "secret_dir/a.txt", "docs/a/b.md",
            "docs/c.md", "k/x.pem", "app/z.py"]
    tgz = tmp_path / "dist.tgz"
    with tarfile.open(tgz, "w:gz") as t:
        for nom in noms:
            ti = tarfile.TarInfo("nokido-x/" + nom)
            ti.size = 2
            t.addfile(ti, io.BytesIO(b"{}"))
    attendu: dict = {}
    for nom in noms:
        m = eg._path_blocked(nom, motifs)
        if m:
            attendu[m] = attendu.get(m, 0) + 1
    r = dp.scan_tarball(str(tgz), regles)
    assert r["par_motif"] == attendu, (r["par_motif"], attendu)
    assert r["sous_blocked_paths"] == sum(attendu.values())


def test_le_scan_ne_se_laisse_pas_contourner_par_un_nom_non_normalise(tmp_path):
    """College 13/12, prisme securite : `app/../sandbox/login.js` est `sandbox/login.js` ; un nom qui sort
    de la racine de l'archive est compte bloque, jamais publie en silence."""
    import io
    import tarfile
    sys.path.insert(0, str(ROOT / "tools"))
    import dist_promotion as dp
    regles = tmp_path / "regles.json"
    regles.write_text(json.dumps({"profiles": {"public": {"blocked_paths": ["sandbox/**"]}}}), encoding="utf-8")
    tgz = tmp_path / "dist.tgz"
    with tarfile.open(tgz, "w:gz") as t:
        for nom in ("nokido-x/app/../sandbox/login.js", "nokido-x/../../evade.py", "nokido-x/app/ok.py"):
            ti = tarfile.TarInfo(nom)
            ti.size = 2
            t.addfile(ti, io.BytesIO(b"{}"))
    r = dp.scan_tarball(str(tgz), regles)
    assert r["par_motif"] == {"sandbox/**": 1, "<hors racine>": 1}, r


def test_les_contournements_du_college_securite_sont_comptes(tmp_path):
    """Claude headless 046e51049 (college 13/12, prisme securite), une entree concrete par finding :
    lien dur et symbolique vers/sous sandbox/, prefixe `./racine/`, separateur `\\`, casse `Sandbox/`."""
    import io
    import tarfile
    sys.path.insert(0, str(ROOT / "tools"))
    import dist_promotion as dp
    regles = tmp_path / "regles.json"
    regles.write_text(json.dumps({"profiles": {"public": {"blocked_paths": ["sandbox/**"]}}}), encoding="utf-8")
    tgz = tmp_path / "dist.tgz"

    def ajouter(t, nom, type_=tarfile.REGTYPE, cible="", data=b"{}"):
        ti = tarfile.TarInfo(nom)
        ti.type, ti.linkname = type_, cible
        ti.size = len(data) if type_ == tarfile.REGTYPE else 0
        t.addfile(ti, io.BytesIO(data) if type_ == tarfile.REGTYPE else None)

    with tarfile.open(tgz, "w:gz") as t:
        ajouter(t, "nokido-x/app/a.py")
        ajouter(t, "nokido-x/sandbox/secret.json")                                       # bloque (1)
        ajouter(t, "nokido-x/sandbox/login.js", tarfile.LNKTYPE, "nokido-x/app/a.py")    # lien sous sandbox (2)
        ajouter(t, "nokido-x/app/fuite", tarfile.SYMTYPE, "../sandbox/secret.json")     # lien vers bloque
        ajouter(t, "nokido-x/app/evasion", tarfile.SYMTYPE, "../../etc/passwd")          # lien hors racine
        ajouter(t, "./nokido-x/sandbox/b.js")                                            # ./racine (3)
        ajouter(t, "nokido-x\\sandbox\\c.js")                                            # separateur (4)
        ajouter(t, "nokido-x/Sandbox/d.js")                                              # casse (5)
        ajouter(t, "nokido-x/app/gros.zip")                                              # contenu non scanne
    r = dp.scan_tarball(str(tgz), regles)
    assert r["par_motif"] == {"sandbox/**": 5, "<lien vers bloque>": 1, "<lien hors racine>": 1}, r
    assert r["marqueurs_non_scannes"] == 1 and r["marqueurs_non_scannes_ex"] == ["app/gros.zip"], r


def test_le_juge_unique_bloque_sans_egard_a_la_casse_et_libere_exactement():
    motifs = ["sandbox/**", "!sandbox/.gitignore"]
    assert eg._path_blocked("Sandbox/x.json", motifs) == "sandbox/**"
    assert eg._path_blocked("sandbox\\x.json", motifs) == "sandbox/**"
    assert eg._path_blocked("./sandbox/x.json", motifs) == "sandbox/**"
    assert eg._path_blocked("app/../sandbox/x.json", motifs) == "sandbox/**"
    assert eg._path_blocked("../x.json", motifs) == "<hors racine>"
    assert eg._path_blocked("sandbox/.gitignore", motifs) is None
    assert eg._path_blocked("./sandbox/.gitignore", motifs) is None          # canonique : meme fichier
    assert eg._path_blocked("SANDBOX/.gitignore", motifs) == "sandbox/**"   # liberer reste EXACT


def test_le_code_hors_sandbox_reste_publie():
    motifs, degages = _profil()
    assert eg._path_blocked("app/forge_git_egress.py", motifs, degages) is None
