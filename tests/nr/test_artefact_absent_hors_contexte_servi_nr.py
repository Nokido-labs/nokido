"""NR 19/11 : jugement « artefact ABSENT » -- (a) chemin:symbole se juge sur le chemin, (b) un chemin du contrat n'est
jamais note absent, (c) chemin du seul contexte servi distinct = origine incertaine, sans contexte distinct = ABSENT."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402

CTX = "docs/contexte_servi_nr.md"
LIV = "docs/rapports/livrable_nr.md"


def _rep(ref):
    return '{"intent":"OK_DONE","pointer_ref":"%s"}' % ref


def test_a_reference_chemin_symbole_jugee_sur_le_chemin(tmp_path):
    for suffixe in (":_contenu_livre+_affaiblit_test", ":_f", ":_f+_g", ":L123"):
        assert T._artefact_declare_absent(_rep("tools/forge_task_executor.py" + suffixe), str(tmp_path)) is None, suffixe
    m = T._artefact_declare_absent(_rep("docs/inexistant_nr.py:_f+_g"), str(tmp_path))
    assert m and "docs/inexistant_nr.py" in m


def test_b_chemin_du_contrat_jamais_note_absent():
    desc = "tache %s %s" % (T._MARQUEUR_CONTRAT, json.dumps({"livrable": {"type": "fichier", "chemins": ["tests/nr/zz_livre_nr.py"]}}))
    notes = {}
    T._conseil_actif = lambda: True
    T._appeler_conseiller = lambda *a, **k: {"avis": "", "fournisseur": None}
    T._conseil_plan(desc, "claude", notes)
    assert "zz_livre_nr.py" not in " ".join(notes.get("notes", []))


def test_c_chemin_du_contexte_servi_distinct_incertain(tmp_path):
    ref = "commit abc1234 + %s" % CTX
    # 19/11 (lot 2-C3) : fixture au FORMAT REEL de consigne_servie = consigne, puis le bloc marque. Les deux
    # assertions sont inchangees ; sans marqueur, plus rien n'est d'origine incertaine (voir test_f).
    servie = "consigne sans chemin\n[CONTEXTE SERVI par Nokido]\nvoir %s\n" % CTX
    assert T._artefact_declare_absent(_rep(ref), str(tmp_path), None, servie, [LIV]) is None
    assert T._origines_incertaines(ref, T._morceaux_ref(ref), servie, [LIV]) == {CTX}


def test_c_contrat_et_pointer_nu_restent_absents(tmp_path):
    assert T._artefact_declare_absent(_rep("fait + %s" % LIV), str(tmp_path), None, "voir %s %s" % (CTX, LIV), [LIV])
    assert T._artefact_declare_absent(_rep(CTX), str(tmp_path), None, "voir %s" % CTX, [])


def test_c_sans_contexte_distinct_reste_absent_y_compris_compose(tmp_path):
    assert T._artefact_declare_absent(_rep("sandbox/x_nr.md"), str(tmp_path))
    m = T._artefact_declare_absent(_rep("0123abc + sandbox/x_nr.md"), str(tmp_path), None, None, [])
    assert m and "sandbox/x_nr.md" in m


CIBLE = "docs/rapports/cible_nr.md"
MARQUE_CTX = "[CONTEXTE SERVI par Nokido]"


def test_d_chemin_de_la_consigne_absent_reste_absent_meme_si_servie(tmp_path):
    """19/11 : le chemin nomme dans la consigne d'origine (desc), repris dans consigne_servie, n'est pas un contexte
    servi : reference composee + fichier absent = ABSENT, pas origine incertaine."""
    desc = "produire %s" % CIBLE
    servie = desc + "\n" + MARQUE_CTX + "\nrien a servir\n"
    ref = "abc1234 + " + CIBLE
    m = T._artefact_declare_absent(_rep(ref), str(tmp_path), None, servie, [])
    assert m and CIBLE in m


def test_e_chemin_seulement_apres_marqueur_est_incertain_pas_absent(tmp_path):
    servie = "consigne sans chemin\n" + MARQUE_CTX + "\nvoir " + CIBLE + "\n"
    ref = "abc1234 + " + CIBLE
    assert T._artefact_declare_absent(_rep(ref), str(tmp_path), None, servie, []) is None
    assert T._origines_incertaines(ref, T._morceaux_ref(ref), servie, []) == {CIBLE}


def test_f_sans_marqueur_de_contexte_servi_rien_d_incertain(tmp_path):
    servie = "produire " + CIBLE + " (consigne seule)"
    ref = "abc1234 + " + CIBLE
    m = T._artefact_declare_absent(_rep(ref), str(tmp_path), None, servie, [])
    assert m and CIBLE in m
    assert T._origines_incertaines(ref, T._morceaux_ref(ref), servie, []) == set()


def test_g_chemin_dans_la_consigne_et_dans_le_bloc_servi_reste_absent(tmp_path):
    """Le chemin est nomme par la consigne ET recopie dans le bloc servi : il n'apparait pas QUE dans le contexte,
    c'est donc l'artefact demande, juge absent."""
    servie = "produire " + CIBLE + "\n" + MARQUE_CTX + "\nvoir aussi " + CIBLE + "\n"
    ref = "abc1234 + " + CIBLE
    m = T._artefact_declare_absent(_rep(ref), str(tmp_path), None, servie, [])
    assert m and CIBLE in m
    assert T._origines_incertaines(ref, T._morceaux_ref(ref), servie, []) == set()
