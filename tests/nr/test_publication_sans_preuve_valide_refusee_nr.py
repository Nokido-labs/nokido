"""NR PROOF-PROMO-001 (matrice §8, owner 15/12) : aucune publication sans preuve CI CERTIFIEE du sha promu.

Mesure 15/12 (job_d3353e51f889) : le juge canonique `forge_ci_proof.certifie()` ne vivait que dans
`tools/dist_promotion.py` ; la chaine reellement utilisee (`forge_dist_publish` puis l'ordre tray `dist-pousser`,
`forge_release_chaine.pousser_dist`) publiait SANS preuve (`--certification` absent -> `ABSENTE`, et on continuait)
et rendait `LUE` sans juger la preuve.

Positif : preuve certifiee du sha -> publication admise, et pousser_dist pousse.
Negatif : pas de dossier, dossier sans ci_proof.json, preuve non certifiee (juge REEL), preuve d'un autre sha,
manifeste absent / d'un autre dist / sans verdict -> refus DIT, rien pousse.

`NR_RACINE_CODE` (facultatif) designe l'arbre dont on charge le code : il sert a voir ce NR ROUGE sur alpha
avant le correctif ; par defaut, l'arbre qui porte ce fichier.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(os.environ.get("NR_RACINE_CODE") or Path(__file__).resolve().parents[2])
SHA = "23c70e225a81ca6dfa21baa16d9ed107aac72449"
AUTRE = "b" * 40


def _charger(nom, rel):
    spec = importlib.util.spec_from_file_location(nom, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    precedent = sys.modules.get(nom)
    sys.modules[nom] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        if precedent is None:
            sys.modules.pop(nom, None)
        else:
            sys.modules[nom] = precedent
    return mod


@pytest.fixture
def fdp(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    return _charger("fdp_preuve_promo_nr", "tools/forge_dist_publish.py")


@pytest.fixture
def rc(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    return _charger("frc_preuve_promo_nr", "tools/forge_release_chaine.py")


def _preuve(tmp_path, **champs):
    art = tmp_path / "nokido_proof" / "ci-reference-essai" / "artefacts"
    art.mkdir(parents=True)
    j = {"target_sha": SHA[:12], "observed_head": SHA, "non_couvert": []}
    j.update(champs)
    (art / "ci_proof.json").write_text(json.dumps(j), encoding="utf-8")
    return art


def _certifie_si(sha_attendu):
    """Doublure de `dist_promotion.certifications` : certifie les dossiers du seul sha attendu."""
    def certs(sha, racine):
        return sorted(Path(racine).glob("ci-reference-*/artefacts")) if sha == sha_attendu else []
    return certs


# --- construction : forge_dist_publish.verdict_preuve_promotion -------------------------------------------------

def test_sans_dossier_la_publication_est_refusee(fdp):
    v = fdp.verdict_preuve_promotion(None, SHA)
    assert v["ok"] is False and "aucune preuve" in v["motif"]


def test_dossier_sans_ci_proof_refuse(fdp, tmp_path):
    vide = tmp_path / "vide"
    vide.mkdir()
    v = fdp.verdict_preuve_promotion(str(vide), SHA, certifications=_certifie_si(SHA))
    assert v["ok"] is False and "ci_proof.json" in v["motif"]


def test_preuve_certifiee_du_sha_admise(fdp, tmp_path):
    art = _preuve(tmp_path)
    v = fdp.verdict_preuve_promotion(str(art), SHA, certifications=_certifie_si(SHA))
    assert v["ok"] is True and v["sha_preuve"] == SHA
    assert v["preuve"] == "ci-reference-essai/artefacts"  # nom RELATIF : le manifeste part avec la vitrine


def test_le_dossier_parent_de_la_preuve_est_admis_aussi(fdp, tmp_path):
    art = _preuve(tmp_path)
    v = fdp.verdict_preuve_promotion(str(art.parent), SHA, certifications=_certifie_si(SHA))
    assert v["ok"] is True


def test_preuve_d_un_autre_sha_refusee(fdp, tmp_path):
    art = _preuve(tmp_path)
    v = fdp.verdict_preuve_promotion(str(art), SHA, certifications=_certifie_si(AUTRE))
    assert v["ok"] is False and "certifie" in v["motif"]


def test_heritage_juge_la_preuve_de_l_ancetre(fdp, tmp_path):
    art = _preuve(tmp_path)
    v = fdp.verdict_preuve_promotion(str(art), AUTRE, herite_de=SHA, certifications=_certifie_si(SHA))
    assert v["ok"] is True and v["sha_preuve"] == SHA


def test_juge_reel_refuse_une_preuve_incomplete(fdp, tmp_path):
    """Chemin REEL, sans doublure : dist_promotion.certifications -> forge_ci_proof.certifie(). Une preuve du bon
    sha mais sans schema ni etat capture n'est pas certifiante."""
    art = _preuve(tmp_path)
    v = fdp.verdict_preuve_promotion(str(art), SHA)
    assert v["ok"] is False


def test_le_push_refuse_avant_toute_mutation(fdp):
    with pytest.raises(SystemExit) as e:
        fdp.exiger_preuve_promotion({"ok": False, "motif": "aucune preuve fournie"}, push=True)
    assert "PROOF-PROMO-001" in str(e.value)


def test_a_blanc_le_refus_est_dit_sans_arret(fdp, capsys):
    fdp.exiger_preuve_promotion({"ok": False, "motif": "aucune preuve fournie"}, push=False)
    assert "serait REFUSEE" in capsys.readouterr().out


class _Arret(Exception):
    """Sentinelle : l'execution a atteint une etape qu'on ne veut pas jouer."""


def _main_double(fdp, monkeypatch, argv):
    """`main()` par son point d'entree reel, entrees externes doublees ; rend la liste des etapes atteintes.
    15/12 CI-HERM-SOURCE-002 : on OBSERVE l'ordre d'execution, jamais le texte source de main()."""
    vus = []
    monkeypatch.setattr(sys, "argv", ["forge_dist_publish.py"] + argv)
    monkeypatch.setattr(fdp, "_resoudre_sha", lambda rev: SHA)
    monkeypatch.setattr(fdp, "_verifier_version_du_paquet", lambda *a, **k: None)
    monkeypatch.setattr(fdp, "_lire_certification", lambda *a, **k: {"etat": "ABSENTE"})
    for nom in ("_nom_du_paquet", "_version_pypi_servie", "_verifier_negations_pip",
                "regenerer_et_verifier_changelog", "verifier_fraicheur_auxiliaire"):
        monkeypatch.setattr(fdp, nom, lambda *a, _n=nom, **k: vus.append(_n))

    def _premiere_mutation(*_a, **_k):
        vus.append("ensure_dist_repo")
        raise _Arret()
    monkeypatch.setattr(fdp, "ensure_dist_repo", _premiere_mutation)
    return vus


def test_main_push_sans_preuve_refuse_avant_toute_mutation(fdp, monkeypatch):
    """Chemin reel `--push` sans preuve : refus PROOF-PROMO-001 avant le clone ET avant tout appel externe."""
    vus = _main_double(fdp, monkeypatch, ["--version", "0.23.0", "--source", "x", "--push"])
    with pytest.raises(SystemExit) as e:
        fdp.main()
    assert "PROOF-PROMO-001" in str(e.value)
    assert vus == []


def test_main_a_blanc_sans_preuve_dit_le_refus_puis_continue(fdp, monkeypatch, capsys):
    """Temoin : sans --push, le refus a venir est DIT et le chemin atteint bien le clone (le garde est la seule
    difference entre les deux cas)."""
    vus = _main_double(fdp, monkeypatch, ["--version", "0.23.0", "--source", "x"])
    with pytest.raises(_Arret):
        fdp.main()
    assert "serait REFUSEE" in capsys.readouterr().out
    assert vus[-1] == "ensure_dist_repo"


# --- push public : forge_release_chaine.pousser_dist -----------------------------------------------------------

class _FauxGit:
    def __init__(self, tete="a" * 40):
        self.tete, self.appels = tete, []

    def __call__(self, argv, env=None):
        self.appels.append(list(argv))
        j = " ".join(argv)
        if "rev-parse" in j:
            return 0, self.tete
        return (0, "ok") if "push" in j else (0, "")


def _lot(tmp_path, commit, verdict):
    d = tmp_path / "lot" / "v0.23.0"
    d.mkdir(parents=True)
    m = {"dist": {"commit": commit}, "certification": {"verdict_preuve": verdict} if verdict is not None else {}}
    (d / "dist-manifest.json").write_text(json.dumps(m), encoding="utf-8")
    return tmp_path / "lot"


def _pousses(git):
    return [a for a in git.appels if "push" in a]


def test_pousser_dist_sans_manifeste_refuse(rc, tmp_path):
    git = _FauxGit()
    r = rc.pousser_dist("v0.23.0", lancer=git, jeton="JETON-FACTICE", lot=tmp_path / "absent")
    assert r["ok"] is False and "PROOF-PROMO-001" in r["error"] and not _pousses(git)


def test_pousser_dist_verdict_negatif_refuse(rc, tmp_path):
    git = _FauxGit()
    lot = _lot(tmp_path, git.tete, {"ok": False, "motif": "aucune preuve fournie"})
    r = rc.pousser_dist("v0.23.0", lancer=git, jeton="JETON-FACTICE", lot=lot)
    assert r["ok"] is False and "aucune preuve" in r["error"] and not _pousses(git)


def test_pousser_dist_manifeste_sans_verdict_refuse(rc, tmp_path):
    git = _FauxGit()
    lot = _lot(tmp_path, git.tete, None)
    r = rc.pousser_dist("v0.23.0", lancer=git, jeton="JETON-FACTICE", lot=lot)
    assert r["ok"] is False and "verdict absent" in r["error"] and not _pousses(git)


def test_pousser_dist_manifeste_d_un_autre_dist_refuse(rc, tmp_path):
    git = _FauxGit()
    lot = _lot(tmp_path, "c" * 40, {"ok": True})
    r = rc.pousser_dist("v0.23.0", lancer=git, jeton="JETON-FACTICE", lot=lot)
    assert r["ok"] is False and "autre dist" in r["error"] and not _pousses(git)


def _verdict_signe(tmp_path, rc=None, monkeypatch=None):
    """15/12 FERMETURE_167 lot 1 : verdict tel que forge_dist_publish l'ecrit (nom RELATIF + empreintes des octets).
    Le chemin se reconstruit au push depuis la racine des preuves du workflow (doublee ici)."""
    import hashlib
    art = _preuve(tmp_path)
    (art / "ci_proof.jws").write_text("jeton.factice.signe", encoding="utf-8")
    emp = {f: hashlib.sha256((art / f).read_bytes()).hexdigest() for f in ("ci_proof.json", "ci_proof.jws")}
    if monkeypatch is not None:
        monkeypatch.setattr(rc, "_racine_preuves", lambda: str(tmp_path / "nokido_proof"))
    return art, {"ok": True, "motif": "", "sha_preuve": SHA, "preuve": "ci-reference-essai/artefacts",
                 "empreintes": emp}


def test_verdict_preuve_sans_chemin_local(fdp, tmp_path):
    """Fuite 15/12 : le manifeste (piece PUBLIQUE de la release) portait le chemin absolu local de la preuve, nom
    d'utilisateur compris. Le verdict ne porte plus que le nom relatif ; aucune valeur n'est un chemin absolu."""
    art = _preuve(tmp_path)
    (art / "ci_proof.jws").write_text("jeton.factice.signe", encoding="utf-8")
    v = fdp.verdict_preuve_promotion(str(art.parent), SHA, certifications=lambda sha, racine: [art])
    assert v["ok"] is True and v["preuve"] == "ci-reference-essai/artefacts"
    assert "chemin" not in v
    assert str(tmp_path) not in json.dumps(v) and str(tmp_path).replace("\\", "/") not in json.dumps(v)


@pytest.mark.parametrize("preuve", ["C:/ailleurs/artefacts", "../evasion/artefacts", "/abs/artefacts"])
def test_pousser_dist_nom_de_preuve_non_relatif_refuse(rc, tmp_path, monkeypatch, preuve):
    git = _FauxGit()
    _art, verdict = _verdict_signe(tmp_path, rc, monkeypatch)
    monkeypatch.setattr(rc, "_certifications_promotion", lambda sha, racine: [_art])
    lot = _lot(tmp_path, git.tete[:12], dict(verdict, preuve=preuve))
    r = rc.pousser_dist("v0.23.0", lancer=git, jeton="JETON-FACTICE", lot=lot)
    assert r["ok"] is False and "relatif" in r["error"] and _pousses(git) == []


def test_pousser_dist_preuve_certifiee_pousse(rc, tmp_path, monkeypatch):
    git = _FauxGit()
    art, verdict = _verdict_signe(tmp_path, rc, monkeypatch)
    monkeypatch.setattr(rc, "_certifications_promotion", lambda sha, racine: [art] if sha == SHA else [])
    lot = _lot(tmp_path, git.tete[:12], verdict)
    monkeypatch.setattr(rc, "_refus_brouillon", lambda version, jeton, lot, api=None: "")  # NR brouillon : dedie
    publies = []
    # REL-SIGN-001 (20/12) : le commit distant doit etre VERIFIE (signature GitHub) ; le faux lecteur le dit.
    monkeypatch.setattr(rc, "_bot_publieur", lambda: (
        lambda *a, **kw: publies.append(a) or {"verdict": True, "oid_final": "b" * 40, "verified": True},
        lambda *a, **kw: {}))
    # Mode DIRECT declare ici : la politique vivante (active depuis le 22/12) ne decide pas de ce NR.
    monkeypatch.setattr(rc, "_release_par_pr", lambda: (
        lambda: {"actif": False, "controles_requis": [], "merge_method": "merge"}, None,
        lambda *a, **k: None, lambda *a, **k: None))
    r = rc.pousser_dist("v0.23.0", lancer=git, jeton="JETON-FACTICE", lot=lot)
    # REL-SIGN-001 : la preuve certifiee laisse publier, par nokido-agent[bot] seulement
    assert r["ok"] is True and len(publies) == 1 and not _pousses(git)


def test_pousser_dist_booleen_seul_refuse(rc, tmp_path):
    """Manifeste falsifie : `ok: True` sans preuve re-jugeable ne pousse plus (avant : poussait)."""
    git = _FauxGit()
    lot = _lot(tmp_path, git.tete[:12], {"ok": True, "motif": ""})
    r = rc.pousser_dist("v0.23.0", lancer=git, jeton="JETON-FACTICE", lot=lot)
    assert r["ok"] is False and "rien a re-verifier" in r["error"] and _pousses(git) == []


def test_pousser_dist_preuve_modifiee_depuis_le_lot_refuse(rc, tmp_path, monkeypatch):
    git = _FauxGit()
    art, verdict = _verdict_signe(tmp_path, rc, monkeypatch)
    monkeypatch.setattr(rc, "_certifications_promotion", lambda sha, racine: [art])
    (art / "ci_proof.json").write_text(json.dumps({"observed_head": SHA, "trafique": True}), encoding="utf-8")
    lot = _lot(tmp_path, git.tete[:12], verdict)
    r = rc.pousser_dist("v0.23.0", lancer=git, jeton="JETON-FACTICE", lot=lot)
    assert r["ok"] is False and "modifie depuis la construction" in r["error"] and _pousses(git) == []


def test_pousser_dist_juge_refuse_au_push(rc, tmp_path, monkeypatch):
    """La signature a disparu ou n'est plus valide au moment du push : le juge re-execute refuse."""
    git = _FauxGit()
    _art, verdict = _verdict_signe(tmp_path, rc, monkeypatch)
    monkeypatch.setattr(rc, "_certifications_promotion", lambda sha, racine: [])
    lot = _lot(tmp_path, git.tete[:12], verdict)
    r = rc.pousser_dist("v0.23.0", lancer=git, jeton="JETON-FACTICE", lot=lot)
    assert r["ok"] is False and "RE-JUGEE" in r["error"] and _pousses(git) == []
