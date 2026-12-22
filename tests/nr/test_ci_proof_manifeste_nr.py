"""NR — le manifeste de certification distingue le SUJET de ce qui a ete JUGE.

Mesure fondatrice, 2026-09-19 : `e5ab874eb` (certifie) et `01ad657eb` (publie)
different par **une seule entree de `PURE_TESTS`**. Zero fichier produit ne change
entre les deux. Sans `test_plan_hash`, les deux certifications seraient
indiscernables tout en n'ayant pas juge le meme perimetre — et le raisonnement
« meme produit, donc meme certification » passerait pour valide.

Ces tests gardent les quatre proprietes qui font qu'une preuve est une preuve :
canonique (l'ordre d'ecriture ne la change pas) · discriminante (une entree de
plus la change) · honnete sur ses angles morts · et RECALCULEE a la lecture,
jamais recopiee.
"""
import importlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
fcp = importlib.import_module("forge_ci_proof")

PLAN = ["tests/nr/test_a_nr.py", "tests/nr/test_b_nr.py"]
BLOCS = [("tests/nr/test_hub_auth.py", "motif"), ("tests/nr/test_x.py", "motif")]


def _m(**kw):
    base = dict(target_sha="e5ab874eb3af", observed_head="e5ab874eb3af",
                process_state="CAPTURED", certification_state="SUITE_COMPLETE",
                test_plan_hash="p", ci_contract_hash="c",
                environment_fingerprint="e",
                dependency_lock_hash="lockhash", dependency_match="CONFORME",
                execution_id="run-1")
    base.update(kw)
    return fcp.manifeste(**base)


# ───────────────────────────────── canonique ────────────────────────────────

def test_l_ordre_d_ecriture_ne_change_PAS_l_empreinte_du_plan():
    """Sinon l'empreinte cesse de mesurer le PLAN pour mesurer sa mise en page."""
    assert fcp.hash_plan(PLAN, BLOCS) == fcp.hash_plan(list(reversed(PLAN)),
                                                       list(reversed(BLOCS)))
    assert fcp.hash_plan(PLAN + PLAN, BLOCS) == fcp.hash_plan(PLAN, BLOCS), \
        "un doublon n'ajoute rien au perimetre declare"


def test_UNE_entree_de_plus_change_l_empreinte(
):
    """Le cas MESURE : e5ab874eb vs 01ad657eb, une seule entree d'ecart."""
    avant = fcp.hash_plan(PLAN, BLOCS)
    apres = fcp.hash_plan(PLAN + ["tests/nr/test_bump_superrepo_ordre_nr.py"], BLOCS)
    assert avant != apres


def test_une_EXCLUSION_explicite_fait_partie_du_plan():
    """Un test retire change le plan autant qu'un test ajoute ; le taire rendrait
    un retrait invisible."""
    assert fcp.hash_plan(PLAN, BLOCS) != fcp.hash_plan(PLAN, BLOCS, exclusions=["x"])


def test_un_bloc_isole_compte_dans_le_plan():
    assert fcp.hash_plan(PLAN, BLOCS) != fcp.hash_plan(PLAN, BLOCS[:1])


# ───────────────────────────────── contrat ──────────────────────────────────

def test_le_contrat_change_avec_le_contenu_des_regles(tmp_path):
    f = tmp_path / "regle.py"
    f.write_text("A", encoding="utf-8")
    h1, ill1 = fcp.hash_contrat([f])
    f.write_text("B", encoding="utf-8")
    h2, ill2 = fcp.hash_contrat([f])
    assert h1 != h2 and ill1 == [] and ill2 == []


def test_un_fichier_de_contrat_ILLISIBLE_est_NOMME_pas_ignore(tmp_path):
    """Hacher ce qu'on a pu lire en se taisant sur le reste produirait une
    empreinte qui a l'air complete."""
    ok = tmp_path / "ok.py"
    ok.write_text("A", encoding="utf-8")
    _h, illisibles = fcp.hash_contrat([ok, tmp_path / "absent.py"])
    assert len(illisibles) == 1 and "absent.py" in illisibles[0]


# ─────────────────────────────── certification ──────────────────────────────

def test_seule_une_suite_COMPLETE_certifie():
    for etat in ("SUITE_INCOMPLETE", "SUITE_PARTIELLE", "NON_CERTIFIANT",
                 "UNKNOWN", ""):
        ok, motif = fcp.certifie(_m(certification_state=etat))
        assert not ok, etat
    assert fcp.certifie(_m())[0]


def test_un_process_state_non_CAPTURE_ne_certifie_JAMAIS():
    """L'etat de PREUVE prime sur l'etat de TEST.

    Une suite declaree complete sur un sujet qu'on n'a pas su identifier ne
    certifie rien : sans capture, `observed_head` est inconnu, donc la suite
    n'a pas de sujet PROUVE. Le manifeste le dit au lieu de le normaliser.
    """
    for etat in ("NO_CAPTURE", "CAPTURE_REFUSED", "INCONNU"):
        m = _m(process_state=etat)
        ok, motif = fcp.certifie(m)
        assert not ok, etat
        assert m["incoherences"], "la contradiction doit etre DITE, pas tue"


def test_sujet_promouvable_rend_l_OBSERVE_jamais_le_DECLARE():
    """`target_sha` est une DEMANDE, `observed_head` une MESURE.

    Promouvoir le sha declare reviendrait a certifier un arbre qu'on n'a pas
    juge. Le contre-cas le prouve : quand les deux different, le manifeste
    refuse AVANT de rendre quoi que ce soit.
    """
    sujet, motif = fcp.sujet_promouvable(_m())
    assert sujet == "e5ab874eb3af", motif
    m = _m(observed_head="ffffffffffff")
    assert m["incoherences"], "divergence declare/observe non signalee"
    sujet2, motif2 = fcp.sujet_promouvable(m)
    assert sujet2 is None and "observed_head" in motif2


def test_une_capture_manquante_laisse_observed_head_a_None_pas_au_declare():
    """Taire l'inconnu, jamais le combler avec ce qu'on esperait.

    Recopier `target_sha` dans `observed_head` ferait d'une DEMANDE une MESURE
    — c'est exactement la confusion que la paire de champs existe pour tuer.
    """
    m = _m(observed_head=None, process_state="NO_CAPTURE",
           certification_state="NON_CERTIFIANT")
    assert m["observed_head"] is None
    assert m["target_sha"] == "e5ab874eb3af"
    ok, motif = fcp.certifie(m)
    assert not ok and "observed_head" in motif


def test_un_champ_absent_REFUSE_et_le_NOMME():
    ok, motif = fcp.certifie(_m(test_plan_hash=None))
    assert not ok and "test_plan_hash" in motif


def test_un_contrat_illisible_REFUSE_la_certification():
    ok, motif = fcp.certifie(_m(contrat_illisible=["tools/ci_local.py (OSError)"]))
    assert not ok and "ILLISIBLE" in motif


def test_un_schema_inconnu_REFUSE():
    m = _m()
    m["schema_version"] = 999
    ok, motif = fcp.certifie(m)
    assert not ok and "schema" in motif


def test_la_promotion_peut_EXIGER_davantage():
    """`dependency_lock_hash` arrive avec le chantier B : aujourd'hui absent,
    donc DECLARE non couvert. Une promotion qui l'exige doit etre refusee."""
    m = _m(dependency_lock_hash=None, dependency_match=None)
    assert "dependency_lock_hash" in m["non_couvert"], \
        "un manque tu se lirait comme un poste couvert"
    ok, motif = fcp.certifie(m, exiger=("dependency_lock_hash",))
    assert not ok and "dependency_lock_hash" in motif

    # Contrat DURCI par B (2026-09-19) : le hash seul ne suffit plus, la
    # reconciliation avec l'installe doit l'accompagner. Ce test portait
    # l'ancien contrat et l'a signale en tombant — c'est son role.
    # 14/12 : `contexte_reprise_hash` rejoint le denominateur (reprise, SPEC CI l.104) ; fourni ici pour isoler le lock.
    m2 = _m(dependency_lock_hash="abc", dependency_match="CONFORME", contexte_reprise_hash="ctx")
    assert m2["non_couvert"] == []
    assert fcp.certifie(m2, exiger=("dependency_lock_hash",))[0]


def test_un_lock_DECLARE_sans_reconciliation_ne_certifie_PAS():
    """Le coeur de B (owner 2026-09-19) : un hash de lock affirme quelque chose
    sur un FICHIER. Sans reconciliation, il n'affirme rien sur l'environnement
    qui a produit la preuve — et avec un env PERMANENT partage avec le hub, c'est
    precisement l'ecart a fermer.
    """
    ok, motif = fcp.certifie(_m(dependency_lock_hash="abc", dependency_match=None))
    assert not ok and "NON RECONCILIE" in motif

    for etat in ("DIVERGENT", "ILLISIBLE"):
        ok2, motif2 = fcp.certifie(_m(dependency_lock_hash="abc",
                                      dependency_match=etat))
        assert not ok2 and etat in motif2

    assert fcp.certifie(_m(dependency_lock_hash="abc",
                           dependency_match="CONFORME"))[0]


def test_sans_lock_du_tout_ne_certifie_PAS_et_le_motif_est_lisible():
    """P0-C : liste BLANCHE, n'est certifiant que ce qui est prouve."""
    m = _m(dependency_lock_hash=None, dependency_match=None)
    ok, motif = fcp.certifie(m)
    assert not ok and "lock" in motif and "absent" in motif
    assert "dependency_lock_hash" in m["non_couvert"]
    ok, motif = fcp.certifie(_m(dependency_lock_hash=None, dependency_match="ILLISIBLE"))
    assert not ok and "lock" in motif
    assert fcp.certifie(_m())[0]
    assert not fcp.certifie(_m(dependency_match="DIVERGENT"))[0]


def test_le_manifeste_ne_PORTE_pas_de_booleen_certified():
    """Un booleen transporte survit a la raison qui l'a rendu vrai."""
    m = _m()
    assert "certified" not in m and "certifie" not in m
    assert isinstance(fcp.certifie(m), tuple)


# ──────────────────────────────── substrat ──────────────────────────────────

def test_le_substrat_REJOINT_l_empreinte_d_environnement():
    """Owner 2026-09-19 : deux runs du meme sha sur des materiels differents ne
    sont pas la meme experience. Le materiel n'etait meme pas un angle mort
    DECLARE de `empreinte_contexte`.
    """
    a = fcp.manifeste(target_sha="s", observed_head="s", process_state="CAPTURED",
                      certification_state="SUITE_COMPLETE", test_plan_hash="p",
                      ci_contract_hash="c", environment_fingerprint="e",
                      substrat={"cpu_count": 16, "modele_cpu": "Ryzen 7 8700G"})
    b = fcp.manifeste(target_sha="s", observed_head="s", process_state="CAPTURED",
                      certification_state="SUITE_COMPLETE", test_plan_hash="p",
                      ci_contract_hash="c", environment_fingerprint="e",
                      substrat={"cpu_count": 8, "modele_cpu": "Ryzen 7 8700G"})
    assert a["environment_fingerprint"] != b["environment_fingerprint"], \
        "un substrat different doit donner une empreinte differente"


def test_le_substrat_reste_LISIBLE_a_cote_du_hash():
    """Un hash seul ne se diagnostique pas : « les empreintes different » n'apprend
    rien sans le detail."""
    m = _m(substrat={"cpu_count": 16, "modele_cpu": "Ryzen 7 8700G"})
    assert m["substrate"]["modele_cpu"] == "Ryzen 7 8700G"


def test_un_module_absent_n_est_PAS_une_capacite_absente():
    """Mesure 2026-08-30 : `crawl4ai` conteneurise, lu ABSENT par find_spec dans
    trois environnements. Le vocabulaire doit interdire la sur-deduction.
    """
    sub = fcp.empreinte_substrat()
    for m, etat in sub["modules"].items():
        assert etat == "present" or etat.startswith(("module_absent", "ILLISIBLE")), \
            "%s -> %r : ni 'absent' ni False, qui se liraient comme une capacite absente" % (m, etat)
    assert any("SERVICE" in x or "CONTENEURISEES" in x for x in sub["NON_COUVERT"]), \
        "l'angle mort doit etre DECLARE, sinon l'empreinte se lit comme exhaustive"


def test_le_substrat_dit_ce_qu_il_n_a_pas_pu_lire(monkeypatch):
    """ILLISIBLE n'est pas INCONNU : sur un compte bride, on le DIT."""
    import builtins
    vrai = builtins.__import__

    def _ko(nom, *a, **k):
        if nom == "winreg":
            raise ImportError("pas de registre ici")
        return vrai(nom, *a, **k)

    monkeypatch.setattr(builtins, "__import__", _ko)
    assert fcp.empreinte_substrat()["modele_cpu"].startswith("ILLISIBLE")


def test_le_substrat_reel_de_cette_machine_est_renseigne():
    """Chemin reel : sur la machine de certification, ces champs ne doivent pas
    etre vides — une empreinte vide se lirait comme un substrat neutre."""
    sub = fcp.empreinte_substrat()
    assert sub["arch"] and sub["cpu_count"] and sub["os"]
    assert set(sub["modules"]) >= {"torch", "faiss", "onnxruntime"}


# ──────────────────────────────── ecriture ──────────────────────────────────

def test_ecrire_RELIT_ce_qu_il_a_ecrit(tmp_path):
    """Conclure sur l'absence d'erreur d'ecriture laisse passer une preuve
    tronquee."""
    cible = tmp_path / "sous" / "ci_proof.json"
    ok, motif = fcp.ecrire(cible, _m())
    assert ok, motif
    assert json.loads(cible.read_text(encoding="utf-8"))["target_sha"] == "e5ab874eb3af"


def test_lire_distingue_ABSENT_de_ILLISIBLE(tmp_path):
    m, motif = fcp.lire(tmp_path / "jamais_ecrit.json")
    assert m is None and motif.startswith("ABSENT")

    casse = tmp_path / "casse.json"
    casse.write_text("{ pas du json", encoding="utf-8")
    m2, motif2 = fcp.lire(casse)
    assert m2 is None and motif2.startswith("ILLISIBLE")


def test_le_manifeste_relu_reste_certifiable(tmp_path):
    """Chemin reel : ecrire -> relire -> juger. Un manifeste qui ne survit pas a
    son propre aller-retour n'est pas portable."""
    cible = tmp_path / "ci_proof.json"
    assert fcp.ecrire(cible, _m())[0]
    relu, motif = fcp.lire(cible)
    assert relu is not None, motif
    assert fcp.certifie(relu)[0]


# ───────── LOT C2 + correctif (17/12) : PROV-GIT/REGLE/EXEC/TEMPS/FILI/LOCKH/ETAT ─────────
# Correctif de revue : (1) ci_local GENERE execution_id quand NOKIDO_EXECUTION_ID manque ; (2) schema 3 : les preuves
# schema 2 (d'avant execution_id requis) restent certifiables, toute NOUVELLE signature exige execution_id ;
# (3) `hash_lock` (v1) est GELE -- l'empreinte du lock actuel ne bouge pas -- l'integrite (--hash=, index) est une
# empreinte VERSIONNEE a part (`hash_lock_v2`, champ `dependency_lock_hash_v2`).

import subprocess  # noqa: E402
import uuid  # noqa: E402

SHA40 = "805a17b721217f14db35aa44907c501e8f876a27"
MACHINE = {"os": "Windows 11", "arch": "AMD64", "modele_cpu": "Ryzen", "processeur": "x86"}


def _cl():
    return importlib.import_module("ci_local")


def _fcl():
    return importlib.import_module("forge_ci_lock")


def _charge(**kw):
    m = _m(**kw)
    return fcp.charge_signee(m, b"{}", "INCHANGE", maintenant=1_700_000_000)


def _ecrire_reel(monkeypatch, tmp_path, ctx=None, **kw):
    """Point d'entree REEL de la CI locale : `ci_local._ecrire_ci_proof`."""
    cl = _cl()
    monkeypatch.delenv("NOKIDO_PROOF_DIR", raising=False)
    monkeypatch.setattr(cl, "_PROOF_DIR", str(tmp_path))
    monkeypatch.setattr(cl, "_ETAT_SUITE", "SUITE_COMPLETE")
    cl._ecrire_ci_proof("CAPTURED", ctx=ctx or {"proof_root": "/w", "head": "e5ab874eb3afeb55", "entrees": 0},
                        target_sha="e5ab874eb3afeb55", **kw)
    return json.loads((tmp_path / "ci_proof.json").read_text(encoding="utf-8"))


def _legacy_schema2(**kw):
    """Une preuve telle que l'ecrivait le manifeste AVANT ce lot : schema 2, execution_id None, sans les champs neufs."""
    m = _m(execution_id=None, target_sha=SHA40[:12], observed_head=SHA40, contexte_reprise_hash="ctx", **kw)
    for k in ("observed_parents", "materials", "dependency_lock_hash_v2"):
        m.pop(k, None)
    m["schema_version"] = 2
    return m


def _depose(racine, nom, m):
    d = racine / nom / "artefacts"
    d.mkdir(parents=True)
    (d / "ci_proof.json").write_text(json.dumps(m), encoding="utf-8")
    return d


# ── PROV-GIT-001 ──
def test_PROV_GIT_arbre_et_parents_sont_dans_la_charge_signee():
    c = _charge(observed_tree="t" * 40, observed_parents=["p" * 40, "q" * 40])
    assert c["git_tree"] == "t" * 40 and c["parents"] == ["p" * 40, "q" * 40]
    assert _charge(observed_tree="t" * 40, observed_parents=["z" * 40])["parents"] != c["parents"]
    assert _charge()["parents"] is None, "absent = None, jamais une liste vide qui dirait 'racine'"


def _git(depot, *args):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
                       cwd=str(depot), capture_output=True, text=True, errors="replace")
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_PROV_GIT_ci_local_mesure_les_parents_et_les_ecrit(monkeypatch, tmp_path):
    """Alimente par ci_local REELLEMENT : capture_depuis_worktree lit HEAD^@ ; le manifeste les porte."""
    depot = tmp_path / "depot"
    depot.mkdir()
    _git(depot, "init", "-q")
    (depot / "a.txt").write_text("a", encoding="utf-8")
    _git(depot, "add", "a.txt")
    _git(depot, "commit", "-q", "-m", "racine")
    racine_sha = _git(depot, "rev-parse", "HEAD")
    _git(depot, "checkout", "-q", "--detach")
    ok, motif, ctx = _cl().capture_depuis_worktree(depot, target_sha=racine_sha)
    assert ctx["parents"] == [], "commit racine : liste vide MESUREE (%s)" % motif
    _git(depot, "checkout", "-q", "-")
    (depot / "b.txt").write_text("b", encoding="utf-8")
    _git(depot, "add", "b.txt")
    _git(depot, "commit", "-q", "-m", "fils")
    fils = _git(depot, "rev-parse", "HEAD")
    _git(depot, "checkout", "-q", "--detach")
    ok, motif, ctx = _cl().capture_depuis_worktree(depot, target_sha=fils)
    assert ok, motif
    assert ctx["parents"] == [racine_sha]
    sortie = tmp_path / "preuve"
    sortie.mkdir()
    m = _ecrire_reel(monkeypatch, sortie, ctx=dict(ctx, head="e5ab874eb3afeb55"), execution_id="x")
    assert m["observed_parents"] == [racine_sha]
    # Negatif : ctx sans parents (avant capture) -> None, jamais [] (qui dirait « commit racine »).
    sortie2 = tmp_path / "preuve2"
    sortie2.mkdir()
    assert _ecrire_reel(monkeypatch, sortie2, execution_id="x")["observed_parents"] is None


# ── PROV-TEMPS-001 ──
def test_PROV_TEMPS_horodatage_UTC_dans_le_contenu_signe():
    assert _charge()["horodatage_utc"] == "2023-11-14T22:13:20Z"
    assert _charge()["iat"] == 1_700_000_000


def _signataire():
    sys.path.insert(0, str(ROOT))
    from app import forge_signature_hub as S
    coffre = {}
    return S.obtenir_signataire(nom_cle="hub-c2", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)


def test_PROV_GIT_TEMPS_FILI_LOCKH_portes_par_la_VRAIE_signature(tmp_path):
    """Point d'entree reel : signer() (juge certifie() NON double) -> JWS -> verifier_signature()."""
    mat = [{"uri": "ci_reference", "digest": {"sha256": "a" * 64}}]
    m = _m(observed_tree="t" * 40, observed_parents=["p" * 40], materials=mat, dependency_lock_hash_v2="V")
    p = tmp_path / "ci_proof.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    s = _signataire()
    jwks = {s.kid: s.jwk_publique()}
    jeton, motif = fcp.signer(p, s, arbre="INCHANGE", maintenant=1_700_000_000)
    assert jeton and motif is None, motif
    charge, motif = fcp.verifier_signature(p, jeton, jwks)
    assert motif is None, motif
    assert charge["git_tree"] == "t" * 40 and charge["parents"] == ["p" * 40]
    assert charge["materials"] == mat and charge["dependency_lock_hash_v2"] == "V"
    assert charge["horodatage_utc"] == "2023-11-14T22:13:20Z" and charge["execution_id"] == "run-1"
    # TEMPS negatif : un autre instant de signature donne un autre horodatage signe.
    jeton2, _ = fcp.signer(p, s, arbre="INCHANGE", maintenant=1_700_000_060)
    assert fcp.verifier_signature(p, jeton2, jwks)[0]["horodatage_utc"] == "2023-11-14T22:14:20Z"


# ── PROV-FILI-001 ──
def test_PROV_FILI_materials_cite_les_attestations_amont():
    mat = [{"uri": "ci_reference", "digest": {"sha256": "a" * 64}}]
    assert _charge(materials=mat)["materials"] == mat
    assert _charge()["materials"] == []


# ── PROV-EXEC-001 ──
def test_PROV_EXEC_identifiant_nul_refuse_en_schema_courant():
    assert fcp.SCHEMA == 3
    ok, motif = fcp.certifie(_m(execution_id=None))
    assert not ok and "execution_id" in motif
    assert fcp.certifie(_m(execution_id="run-1"))[0]


def test_PROV_EXEC_ci_local_genere_un_uuid4_sans_la_variable(monkeypatch, tmp_path):
    """Correctif (1) : une CI locale sans NOKIDO_EXECUTION_ID ne produit plus une preuve NON certifiable."""
    monkeypatch.delenv("NOKIDO_EXECUTION_ID", raising=False)
    monkeypatch.setattr(_cl(), "_EXECUTION_ID_LOCAL", None)
    m = _ecrire_reel(monkeypatch, tmp_path)
    eid = m["execution_id"]
    assert eid and str(uuid.UUID(eid, version=4)) == eid, eid
    ok, motif = fcp.certifie(m)
    assert ok or "execution_id" not in motif, motif
    # Un run = un identifiant : un second manifeste du meme process garde le meme.
    assert _ecrire_reel(monkeypatch, tmp_path)["execution_id"] == eid
    assert "NOKIDO_EXECUTION_ID" not in __import__("os").environ, \
        "jamais pose dans l'environnement : la variable bascule basetemp en mode preuve"


def test_PROV_EXEC_identifiant_fourni_garde(monkeypatch, tmp_path):
    monkeypatch.setenv("NOKIDO_EXECUTION_ID", "ci-reference-env")
    assert _ecrire_reel(monkeypatch, tmp_path)["execution_id"] == "ci-reference-env"
    assert _ecrire_reel(monkeypatch, tmp_path, execution_id="arg-1")["execution_id"] == "arg-1"


# ── Non-retroactivite (correctif 2) ──
def test_NONRETRO_preuve_schema2_sans_execution_id_reste_promue(monkeypatch, tmp_path):
    dp = importlib.import_module("dist_promotion")
    monkeypatch.setattr(dp, "_signature", lambda p, sha, octets: (True, "doublure"))
    m = _legacy_schema2()
    assert m["non_couvert"] == [] and m["execution_id"] is None
    d = _depose(tmp_path, "ci-reference-ancienne", m)
    assert dp.certifications(SHA40, racine=tmp_path) == [d]


def test_NONRETRO_schema3_sans_execution_id_n_est_pas_promue(monkeypatch, tmp_path, capsys):
    dp = importlib.import_module("dist_promotion")
    monkeypatch.setattr(dp, "_signature", lambda p, sha, octets: (True, "doublure"))
    m = _m(execution_id=None, target_sha=SHA40[:12], observed_head=SHA40, contexte_reprise_hash="ctx")
    _depose(tmp_path, "ci-reference-neuve", m)
    assert dp.certifications(SHA40, racine=tmp_path) == []
    assert "execution_id" in capsys.readouterr().out
    for schema in (1, 4):
        m2 = _legacy_schema2()
        m2["schema_version"] = schema
        assert not fcp.certifie(m2)[0], "schema %s inconnu : refuse" % schema


def test_NONRETRO_aucune_NOUVELLE_signature_sans_execution_id(tmp_path):
    """Regle datee par le code : schema 2 reste LU (preuves deja signees), jamais plus SIGNE sans identifiant."""
    p = tmp_path / "ci_proof.json"
    p.write_text(json.dumps(_legacy_schema2()), encoding="utf-8")
    assert fcp.certifie(json.loads(p.read_text(encoding="utf-8")))[0]
    jeton, motif = fcp.signer(p, signataire=None, arbre="INCHANGE")
    assert jeton is None and "execution_id" in motif


# ── PROV-REGLE-001 ──
def test_PROV_REGLE_le_contrat_couvre_le_lock_et_chaque_juge():
    cl = _cl()
    for f in ("tools/forge_ci_lock.py", "tools/dist_promotion.py", "tools/forge_ci_proof.py"):
        assert f in cl._CONTRAT_CI, f
    empreinte, illisibles = fcp.hash_contrat([ROOT / c for c in cl._CONTRAT_CI], racine=ROOT)
    assert illisibles == []
    sans = fcp.hash_contrat([ROOT / c for c in cl._CONTRAT_CI if c != "tools/forge_ci_lock.py"], racine=ROOT)[0]
    assert sans != empreinte, "le juge du lock fait partie de la regle hachee"


# ── PROV-LOCKH-001 (correctif 3 : empreinte versionnee) ──
def _v1_formule(lock):
    """La formule d'AVANT ce lot, recopiee : elle prouve que `hash_lock` n'a pas bouge."""
    import hashlib
    brut = json.dumps({"paquets": lock.get("paquets") or {}, "racines": sorted(lock.get("racines") or ())},
                      sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()


@pytest.mark.parametrize("nom", ["requirements-ci.lock", "requirements.nokido_py314.lock"])
def test_PROV_LOCKH_empreinte_v1_du_lock_actuel_inchangee(nom):
    fcl = _fcl()
    lock, motif = fcl.lire_lock(ROOT / nom)
    assert lock is not None, motif
    assert any(lock["hashes"].values()), "le lock actuel porte des --hash= : sinon ce NR ne prouverait rien"
    assert fcl.hash_lock(lock) == _v1_formule(lock), "hash_lock GELE : les preuves existantes restent CONFORMES"
    assert fcl.hash_lock_v2(lock) != fcl.hash_lock(lock)


def test_PROV_LOCKH_v2_change_si_hash_ou_index_change_v1_non():
    fcl = _fcl()
    base = {"paquets": {"a": "1"}, "racines": ["a"], "hashes": {"a": ["h" * 64]}, "extra_index": []}
    h0 = fcl.hash_lock_v2(base)
    assert fcl.hash_lock_v2({**base, "hashes": {"a": ["i" * 64]}}) != h0
    assert fcl.hash_lock_v2({**base, "extra_index": ["https://x"]}) != h0
    assert fcl.hash_lock_v2({**base, "hashes": {"a": ["h" * 64]}}) == h0
    assert fcl.hash_lock({**base, "hashes": {"a": ["i" * 64]}}) == fcl.hash_lock(base), "v1 gele"


def test_PROV_LOCKH_ci_local_ecrit_les_deux_empreintes(monkeypatch, tmp_path):
    cl, fcl = _cl(), _fcl()
    m = _ecrire_reel(monkeypatch, tmp_path, execution_id="x")
    lock, _ = fcl.lire_lock(cl._lock_juge())
    assert m["dependency_lock_hash"] == _v1_formule(lock)
    assert m["dependency_lock_hash_v2"] == fcl.hash_lock_v2(lock)
    sha, attendu, _ = cl._attendu_reprise("HEAD")
    assert sha and attendu["lock_v2"] == fcl.hash_lock_v2(lock) and attendu["lock"] == _v1_formule(lock)


def _att(**kw):
    a = {"plan": "p", "contrat": "c", "lock": "lockhash", "lock_v2": "V", "match": "CONFORME",
         "substrat": dict(MACHINE), "contexte": "ctx", "tree": None}
    a.update(kw)
    return a


def test_PROV_LOCKH_reprise_juge_l_empreinte_v2():
    m = _m(target_sha=SHA40[:12], observed_head=SHA40, substrat=dict(MACHINE), contexte_reprise_hash="ctx",
           dependency_lock_hash_v2="V")
    assert fcp.reprenable(m, SHA40, _att()) == (True, "")
    ok, motif = fcp.reprenable(m, SHA40, _att(lock_v2="W"))
    assert not ok and "dependency_lock_hash_v2" in motif
    # schema 3 sans v2 face a un repreneur qui la mesure : refus (jamais « pas de champ, donc pareil »)
    m3 = _m(target_sha=SHA40[:12], observed_head=SHA40, substrat=dict(MACHINE), contexte_reprise_hash="ctx")
    assert not fcp.reprenable(m3, SHA40, _att())[0]
    # schema 2 (avant le lot) : jugee par v1 seule, non retroactif
    legacy = _legacy_schema2(substrat=dict(MACHINE))
    assert fcp.reprenable(legacy, SHA40, _att()) == (True, "")


# ── PROV-ETAT-001 ──
def test_PROV_ETAT_certifie_rejuge_dependency_match():
    assert fcp.certifie(_m())[0]
    ok, motif = fcp.certifie(_m(extra={"dependances": {"ecarts": {"x": {}}, "manquants": []}}))
    assert not ok and "dependency_match" in motif
    assert not fcp.certifie(_m(extra={"dependances": {"manquants": ["y"]}}))[0]


def test_PROV_ETAT_la_promotion_ecarte_la_preuve_contradictoire(monkeypatch, tmp_path):
    dp = importlib.import_module("dist_promotion")
    monkeypatch.setattr(dp, "_signature", lambda p, sha, octets: (True, "doublure"))
    bonne = _m(target_sha=SHA40[:12], observed_head=SHA40, contexte_reprise_hash="ctx")
    d = _depose(tmp_path, "ci-reference-a", bonne)
    _depose(tmp_path, "ci-reference-b", dict(bonne, extra={"dependances": {"ecarts": {"x": {}}}}))
    assert dp.certifications(SHA40, racine=tmp_path) == [d]
