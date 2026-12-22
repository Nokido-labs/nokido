"""NR -- le runner reprend la preuve du rejeu sous le LOCK DE LA SUITE (voie a, 11/12).

Base 21f103aee : le runner jugeait requirements-ci.lock dans son venv (pip/rich divergents) -> `dependency_lock_hash
different`. Voie a : `--env-lock` fait juger au runner le lock runtime de la suite, celui de la preuve. Aucun critere de
`reprenable` n'est retire ; chaque refus garde son motif."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_ci_proof as P  # noqa: E402

SHA = "a" * 40
TREE = "t" * 40
M = {"os": "Windows 11", "arch": "AMD64", "modele_cpu": "Ryzen", "processeur": "AMD64 F25"}
ATT = {"plan": "p1", "contrat": "c1", "lock": "L1", "match": "CONFORME", "substrat": dict(M), "tree": TREE,
       "contexte": "ctx-1"}


def _preuve(**sur):
    base = dict(target_sha=SHA[:9], process_state="CAPTURED", certification_state="SUITE_COMPLETE",
                test_plan_hash="p1", ci_contract_hash="c1", environment_fingerprint="env", observed_head=SHA,
                observed_tree=TREE, failure_stage=None, proof_root="x", execution_id="ci-reference-x",
                dependency_lock_hash="L1", dependency_match="CONFORME", contrat_illisible=[], extra=None,
                substrat=dict(M), proof_write_error=None, contexte_reprise_hash="ctx-1")
    base.update(sur)
    return P.manifeste(**base)


def _workflow():
    return (ROOT / ".github" / "workflows" / "ci-selfhosted.yml").read_text(encoding="utf-8")


def test_positif_le_runner_juge_le_lock_de_la_suite():
    # le job pytest-pur passe --env-lock avec --reprendre-preuve (rouge sur la base)
    src = _workflow()
    bloc = src[src.index("--only', 'pytest', '--turbo'"):][:1500]
    # CI-ENV-IDEM-002 (17/12) : `--env-lock` est pose SANS condition (rejeu complet compris) ; seule la reprise de
    # preuve reste conditionnee au dispatch. Le motif d'avant (env-lock colle a la reprise) est perime.
    assert re.search(r"^\s*\$opts \+= '--env-lock'\s*$", bloc, re.M), "le job pytest-pur ne pose plus --env-lock"
    assert "$opts += '--reprendre-preuve'" in bloc, "la reprise de preuve a disparu du job pytest-pur"
    assert P.reprenable(_preuve(), SHA, ATT) == (True, "")


def test_positif_lock_juge_est_celui_de_la_suite():
    import ci_local
    avant = ci_local._LOCK_JUGE
    try:
        ci_local._LOCK_JUGE = ci_local._chemin_lock_env(ci_local.LOCK_ENV_DEFAUT)
        assert ci_local._lock_juge().name == "requirements.nokido_py314.lock"
    finally:
        ci_local._LOCK_JUGE = avant


def test_negatifs_chacun_son_motif():
    cas = [
        (_preuve(target_sha="b" * 9, observed_head="b" * 40, observed_tree="u" * 40), ATT, "sha observe"),
        (_preuve(test_plan_hash="p2"), ATT, "test_plan_hash different"),
        (_preuve(ci_contract_hash="c2"), ATT, "ci_contract_hash different"),
        (_preuve(dependency_lock_hash="L2"), ATT, "dependency_lock_hash different"),
        (_preuve(certification_state="PARTIELLE"), ATT, "certification_state"),
        (_preuve(dependency_match="ECARTS"), ATT, "environnement"),
        (_preuve(substrat=dict(M, modele_cpu="Autre")), ATT, "substrat modele_cpu different"),
        (_preuve(test_plan_hash=None), ATT, "champ(s) absent(s)"),
        (None, ATT, "schema"),
    ]
    for m, att, motif in cas:
        ok, pourquoi = P.reprenable(m, SHA, att)
        assert not ok and motif in pourquoi, (motif, pourquoi)


def test_le_runner_non_conforme_refuse_toujours():
    ok, pourquoi = P.reprenable(_preuve(), SHA, dict(ATT, match="ECARTS"))
    assert not ok and "repreneur" in pourquoi
