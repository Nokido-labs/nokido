"""NR 20/10 -- tools/dist_promotion.py : les gardes de la promotion du dist ne laissent passer
qu'une certification VERTE et UNIQUE pour le sha, et le scan du tarball compte sans rien rendre."""
import importlib.util
import io
import json
import sys
import tarfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _module():
    # L'entree sys.modules n'est necessaire QUE pendant exec_module ; la laisser remplacait le module
    # des fichiers suivants du bloc pur (famille D du pre-vol job_78ff0afe59db, NR
    # test_dist_promotion_sans_pollution_nr) : on rend l'entree precedente.
    spec = importlib.util.spec_from_file_location("dist_promotion", RACINE / "tools" / "dist_promotion.py")
    mod = importlib.util.module_from_spec(spec)
    absent = object()
    precedent = sys.modules.get("dist_promotion", absent)
    sys.modules["dist_promotion"] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        if precedent is absent:
            sys.modules.pop("dist_promotion", None)
        else:
            sys.modules["dist_promotion"] = precedent
    # 12/12 : le juge des criteres est forge_ci_proof.certifie() (NR test_promotion_certifie_canonique_nr). Ces cas
    # jugent l'IDENTITE (sha, unicite, cible courte) : doublure declaree du juge, aux criteres d'avant.
    mod._juge = _juge_doublure
    # 15/12 FERMETURE_167 lot 1 : signature jugee par test_promotion_preuve_signee_nr ; doublure declaree ici.
    mod._signature = lambda p, sha, octets: (True, "doublure")
    return mod


def _juge_doublure(j):
    ok = (j.get("certification_state") == "SUITE_COMPLETE" and j.get("process_state") == "CAPTURED"
          and not j.get("incoherences"))
    return ok, "" if ok else "doublure : preuve incomplete"


SHA = "d8e8b7b0c" + "0" * 31


def test_verificateur_de_signature_chargeable_lance_en_script(tmp_path):
    """22/12 (job_6bf6b7371d7c) : run_job lance le SCRIPT, sys.path ne porte que tools/ ; le verificateur importe
    `app.*` et rendait « No module named 'app' » : une preuve signee etait ecartee. Vrai processus, vrai verificateur."""
    import os
    import subprocess
    (tmp_path / "ci_proof.json").write_text("{}", encoding="utf-8")
    (tmp_path / "ci_proof.jws").write_text("a.b.c", encoding="utf-8")
    code = (
        "import sys, pathlib\n"
        "racine, dossier = sys.argv[1], pathlib.Path(sys.argv[2])\n"
        "sys.path[:] = [racine + '/tools'] + [p for p in sys.path if p and pathlib.Path(p).resolve() != pathlib.Path(racine)]\n"
        "import dist_promotion as d\n"
        "ok, motif = d._signature_valide(dossier / 'ci_proof.json', 'f' * 40, b'{}')\n"
        "assert ok is False, motif\n"
        "import app.forge_secrets\n"
        "print('CHARGE', motif)\n")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run([sys.executable, "-c", code, str(RACINE), str(tmp_path)], cwd=tmp_path, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0 and "CHARGE" in r.stdout, r.stderr[-1500:]


def test_preuve_verte_accepte_le_sha_complet():
    """22/12 (job_34c4cccd70c9) : le journal porte 12 caracteres, un --sha complet etait refuse."""
    mod = _module()
    ligne = "[preuve] sha=%s x echecs=0 y erreurs=0 z etat=SUITE_COMPLETE"
    assert mod.preuve_verte(ligne % SHA[:12], SHA) and mod.preuve_verte(ligne % SHA[:12], SHA[:9])
    assert not mod.preuve_verte(ligne % SHA[:12], "f" * 40)
    assert not mod.preuve_verte(ligne % SHA[:7], SHA)      # trop court pour identifier un commit
    assert not mod.preuve_verte(ligne % SHA[:12], "")


def _preuve(racine, nom, **champs):
    j = {"target_sha": SHA, "observed_head": SHA, "certification_state": "SUITE_COMPLETE",
         "process_state": "CAPTURED", "incoherences": [], "non_couvert": []}
    j.update(champs)
    d = racine / nom / "artefacts"
    d.mkdir(parents=True)
    (d / "ci_proof.json").write_text(json.dumps(j), encoding="utf-8")


def test_seule_une_preuve_complete_pour_ce_sha_compte(tmp_path):
    m = _module()
    _preuve(tmp_path, "ci-reference-a")
    _preuve(tmp_path, "ci-reference-b", observed_head="f" * 40)
    _preuve(tmp_path, "ci-reference-c", certification_state="PARTIELLE")
    _preuve(tmp_path, "ci-reference-d", incoherences=["x"])
    (tmp_path / "ci-reference-e" / "artefacts").mkdir(parents=True)
    (tmp_path / "ci-reference-e" / "artefacts" / "ci_proof.json").write_text("{", encoding="utf-8")
    certs = m.certifications(SHA, tmp_path)
    assert [c.parent.name for c in certs] == ["ci-reference-a"]


def test_cible_courte_acceptee_si_la_tete_observee_est_le_sha(tmp_path):
    # 20/10 mesure : forge_ci_reference --sha d8e8b7b0c ecrit target_sha court, observed_head complet
    m = _module()
    _preuve(tmp_path, "ci-reference-a", target_sha=SHA[:9])
    _preuve(tmp_path, "ci-reference-b", target_sha="abc1234", observed_head=SHA)
    _preuve(tmp_path, "ci-reference-c", target_sha=SHA[:4])
    assert [c.parent.name for c in m.certifications(SHA, tmp_path)] == ["ci-reference-a"]


def test_deux_preuves_vertes_sont_ambigues(tmp_path):
    m = _module()
    _preuve(tmp_path, "ci-reference-a")
    _preuve(tmp_path, "ci-reference-b")
    assert len(m.certifications(SHA, tmp_path)) == 2  # main() refuse tout sauf exactement 1


def test_preuve_du_journal_exige_zero_echec_pour_ce_sha():
    m = _module()
    vert = "[preuve] sha=d8e8b7b0c00 x echecs=0 y erreurs=0 z etat=SUITE_COMPLETE"
    assert m.preuve_verte(vert, "d8e8b7b0c")
    assert not m.preuve_verte(vert, "abcdef123")
    assert not m.preuve_verte(vert.replace("echecs=0", "echecs=2"), "d8e8b7b0c")
    assert not m.preuve_verte(vert.replace("erreurs=0", "erreurs=1"), "d8e8b7b0c")
    assert not m.preuve_verte(vert.replace("SUITE_COMPLETE", "PARTIELLE"), "d8e8b7b0c")
    assert not m.preuve_verte("rien", "d8e8b7b0c")


def test_version_non_semver_refusee_avant_toute_lecture():
    m = _module()
    assert m.main(["--version", "0.20", "--sha", "abc", "--job", "inexistant"]) == 3


def test_promotion_sans_job_refusee():
    m = _module()
    assert m.main(["--version", "0.20.13", "--sha", "abc"]) == 3


def test_scan_compte_bloques_et_marqueurs_sans_valeur(tmp_path):
    m = _module()
    regles = tmp_path / "regles.json"
    regles.write_text(json.dumps({"profiles": {"public": {"blocked_paths": ["secret/*"]}}}), encoding="utf-8")
    tgz = tmp_path / "src.tar.gz"
    marqueur = "C:" + "/Users/" + "user" + "/x"
    with tarfile.open(tgz, "w:gz") as t:
        for nom, data in (("nokido/secret/a.txt", b"x"), ("nokido/ok.py", b"print(1)"),
                          ("nokido/fuite.md", marqueur.encode())):
            info = tarfile.TarInfo(nom)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    s = m.scan_tarball(str(tgz), regles)
    assert s["fichiers"] == 3
    assert s["sous_blocked_paths"] == 1
    assert s["marques"] == [("fuite.md", "owner")]
    assert marqueur not in json.dumps(s)
