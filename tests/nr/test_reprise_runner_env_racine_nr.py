"""NR -- le runner retrouve l'env du lock : racine partagee DECLAREE (lot 2 bis, 11/12).

Sans NOKIDO_ENV_LOCK_RACINE, _poser_env_lock cherche sous ROOT/sandbox/env_lock, c'est-a-dire sous le checkout du runner,
nettoye a chaque job : l'env y est absent et serait reconstruit (reseau). La racine est declaree dans le workflow, comme
NOKIDO_PREUVES_PARTAGEES. Env absent ou divergent -> aucune reprise, motif nomme ; jamais un vert."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_ci_proof as P  # noqa: E402

SUBSTRAT = {"os": "w", "arch": "a", "modele_cpu": "r", "processeur": "p"}


def _bloc_pytest_pur():
    src = (ROOT / ".github" / "workflows" / "ci-selfhosted.yml").read_text(encoding="utf-8")
    debut = src.index("  pytest-pur:")
    fin = src.index("\n  integration:", debut)
    return src[debut:fin]


def test_racine_partagee_declaree_dans_pytest_pur():
    bloc = _bloc_pytest_pur()
    m = re.search(r"NOKIDO_ENV_LOCK_RACINE: '([^']+)'", bloc)
    assert m, "pytest-pur ne declare pas NOKIDO_ENV_LOCK_RACINE"
    assert m.group(1).endswith("Nokido\\sandbox\\env_lock")
    p = re.search(r"NOKIDO_PREUVES_PARTAGEES: '([^']+)'", bloc).group(1)
    assert m.group(1).split("\\sandbox")[0] == p.split("\\sandbox")[0]   # meme arbre principal


def test_racine_lue_et_ne_change_pas_le_caractere_certifiant():
    import ci_local

    class A:
        reference = None
    env = {ci_local._VAR_ENV_LOCK_RACINE: "C:\\partage\\env_lock"}
    o = ci_local._options_env_lock(A(), env)
    assert str(o["racine"]).endswith("env_lock") and o["certifiant"] is False
    assert ci_local._VAR_ENV_LOCK_RACINE not in env   # consommee : pas d'heritage par les sous-processus
    assert ci_local._options_env_lock(A(), {})["racine"] is None


def test_env_absent_echec_aucune_reprise_motif_nomme():
    import ci_local
    vus = {}

    def assurer(lock, fichier, racine):
        vus["racine"] = racine
        return {"etat": "ECHEC", "cle": "k", "match": "ILLISIBLE", "duree": 0.0, "python": "x",
                "details": {"motif": "construction rc=1", "etape": "pip"}}
    py0, el0 = ci_local.PY, ci_local._ENV_LOCK
    try:
        r = ci_local._poser_env_lock(racine=Path("C:\\partage\\env_lock"), assurer=assurer,
                                     fichier=ci_local._chemin_lock_env(ci_local.LOCK_ENV_DEFAUT))
        assert r["etat"] == "ECHEC" and ci_local.PY == py0     # PY inchange : pas de faux env
        assert Path(vus["racine"]) == Path("C:\\partage\\env_lock")
    finally:
        ci_local.PY, ci_local._ENV_LOCK = py0, el0


def test_env_divergent_refuse_avec_motif():
    att = {"plan": "p", "contrat": "c", "lock": "L", "match": "ECARTS", "substrat": dict(SUBSTRAT), "tree": "t" * 40}
    m = P.manifeste(target_sha="a" * 9, process_state="CAPTURED", certification_state="SUITE_COMPLETE",
                    test_plan_hash="p", ci_contract_hash="c", environment_fingerprint="e", observed_head="a" * 40,
                    observed_tree="t" * 40, failure_stage=None, proof_root="x", execution_id="x",
                    dependency_lock_hash="L", dependency_match="CONFORME", contrat_illisible=[], extra=None,
                    substrat=dict(SUBSTRAT), proof_write_error=None)
    ok, pourquoi = P.reprenable(m, "a" * 40, att)
    assert not ok and "repreneur" in pourquoi
