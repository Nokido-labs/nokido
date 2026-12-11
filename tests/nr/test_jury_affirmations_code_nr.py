"""NR 05/12 (owner, plan colle : « existence du symbole != preuve de la capacite ») : les affirmations de
NOKIDO_EXISTING n'etaient JAMAIS jugees -- le garde verifiait seulement que fichier/symbole existent. Chaque affirmation
recoit un dossier de preuve PRODUIT PAR LE CODE (extrait reel AST, lignes, empreinte, sha) et le jury la juge sur cet
extrait, assaini fail-closed. Cas adversariaux : symbole introuvable (present en commentaire seulement), fichier
illisible, affirmation sans citation, verdict contraire, TEST_VERIFIED sans test, reference sur un autre sha."""
import json
import re

from nokido_agent.app import forge_watch_agent as W

M_PY = ("class Cadence:\n    def tick(self):\n        return 1\n\n"
        "# def reflechir(): consigne de reflexion (commentaire seulement)\n"
        "def jamais_appele():\n    return 2\n")
CORPS = ("## 2. NOKIDO_EXISTING\n"
         "- [OBSERVED] Le pouls bat par `app/m.py:Cadence`.\n"
         "- [TEST_VERIFIED] Le controleur reflechit via `app/m.py:reflechir`.\n"
         "- [OBSERVED] La definition `app/m.py:6` existe.\n"
         "- [OBSERVED] Rien de cite ici.\n"
         "- [OBSERVED] Illisible `app/casse.py:f`.\n"
         "- [TEST_VERIFIED] tick existe `app/m.py:Cadence`.\n"
         "## 3. EVIDENCE\n- [DECLARED] x (preuve: E1)\n")


def _racine(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "m.py").write_text(M_PY, encoding="utf-8")
    (tmp_path / "app" / "casse.py").write_text("def f(:\n", encoding="utf-8")
    return tmp_path


def _juge(verdicts=None, vus=None):
    def juge(prompt, meta=None):
        if vus is not None:
            vus.append(prompt)
        out = []
        for bloc in re.split(r"(?m)(?=^AFFIRMATION \d+ :)", prompt):
            m = re.match(r"AFFIRMATION (\d+) :", bloc)
            if m:
                n = int(m.group(1))
                out.append({"n": n, "verdict": (verdicts or {}).get(n, "SUPPORTED"),
                            "preuves": sorted(set(re.findall(r"\[(C\d+)\]", bloc))), "raison": "faux juge"})
        return json.dumps(out)
    return juge


def test_extrait_reel_versionne(tmp_path):
    d = W.preuves_de_code(CORPS, racine=_racine(tmp_path), code_head="abc123")
    m = {e["citation"]: e for e in d["manifeste"]}
    assert m["app/m.py:Cadence"]["statut"] == "RESOLU" and len(m["app/m.py:Cadence"]["empreinte"]) == 12
    c = m["app/m.py:Cadence"]["id"]
    assert "1 | class Cadence:" in d["preuves"][c] and "abc123" in d["preuves"][c]
    assert m["app/m.py:6"]["statut"] == "RESOLU" and "def jamais_appele" in d["preuves"][m["app/m.py:6"]["id"]]
    assert m["app/m.py:reflechir"]["statut"] == "INTROUVABLE"  # present en commentaire seulement
    assert m["app/casse.py:f"]["statut"] == "ILLISIBLE"


def test_non_resolu_ou_sans_citation_devient_unknown(tmp_path):
    v = W.verifier_affirmations_code(CORPS, racine=_racine(tmp_path), juge_fn=_juge(), code_head="abc123")
    lignes = v["corps"].splitlines()
    assert lignes[2].startswith("- [UNKNOWN]") and "reflechir" in lignes[2]
    assert lignes[4].startswith("- [UNKNOWN]") and "Rien de cite" in lignes[4]
    assert lignes[5].startswith("- [UNKNOWN]") and "casse" in lignes[5]
    assert lignes[1].startswith("- [OBSERVED]") and "C" in lignes[1] and "abc123"[:12] in lignes[1]


def test_verdict_contraire_retrograde(tmp_path):
    v = W.verifier_affirmations_code(CORPS, racine=_racine(tmp_path), juge_fn=_juge({1: "CONTRADICTED"}),
                                     code_head="abc123")
    assert v["corps"].splitlines()[1].startswith("- [UNKNOWN]") and "CONTRADICTED" in v["corps"].splitlines()[1]


def test_test_verified_sans_test_cite_redescend(tmp_path):
    v = W.verifier_affirmations_code(CORPS, racine=_racine(tmp_path), juge_fn=_juge(), code_head="abc123")
    assert "[TEST_VERIFIED]" not in v["corps"].split("## 3.")[0]
    assert v["corps"].splitlines()[6].startswith("- [OBSERVED]")


def test_juge_recoit_l_extrait_et_les_pieges_du_code(tmp_path):
    vus = []
    W.verifier_affirmations_code(CORPS, racine=_racine(tmp_path), juge_fn=_juge(vus=vus), code_head="abc123")
    assert vus and "class Cadence:" in vus[0]
    assert "raccord" in vus[0] and "commentaire" in vus[0]


def test_reference_sur_un_autre_sha_signalee(tmp_path):
    v = W.verifier_affirmations_code(CORPS, racine=_racine(tmp_path), juge_fn=_juge(), code_head="abc123",
                                     code_head_candidat="def456")
    assert v["reference_perimee"] is True and v["code_head"] == "abc123"


def test_evidence_intacte(tmp_path):
    v = W.verifier_affirmations_code(CORPS, racine=_racine(tmp_path), juge_fn=_juge(), code_head="abc123")
    assert v["corps"].split("## 3.")[1] == CORPS.split("## 3.")[1]
