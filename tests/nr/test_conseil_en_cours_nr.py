"""NR 26/11 (decision owner : outil hub `conseiller`, patron advisor transpose a tous les LLM joignables).

Un executeur delegue, BLOQUE en pleine tache, appelle le conseiller : Nokido reconstruit la capsule (question,
consigne resolue, derniers appels d'outils de CET agent lus dans le journal du hub) et la passe au point d'appel
unique `_appeler_conseiller` (borne en duree). Plafond d'appels par tache ; interrupteur LAFORGE_CONSEILLER respecte.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))
import forge_task_executor as TE  # noqa: E402

pytestmark = pytest.mark.timeout(30)


@pytest.fixture()
def banc(monkeypatch, tmp_path):
    journal = tmp_path / "actes_agents.jsonl"
    lignes = [
        {"ts": "t1", "sens": "APPEL", "agent": "AGY_X", "outil": "run", "action": "run_job", "extrait": "juge 967"},
        {"ts": "t2", "sens": "REPONSE", "agent": "AGY_X", "outil": "run", "reponse": "rc 0"},
        {"ts": "t3", "sens": "APPEL", "agent": "AUTRE", "outil": "read", "extrait": "secret d'un autre agent"},
        {"ts": "t4", "sens": "APPEL", "agent": "AGY_X", "outil": "governed_edit", "extrait": "genome_l1.py"},
    ]
    journal.write_text("\n".join(json.dumps(l) for l in lignes) + "\npas du json\n", encoding="utf-8")
    monkeypatch.setattr(TE, "_ACTES_AGENTS", journal)
    monkeypatch.setattr(TE, "_CONSEIL_EN_COURS_COMPTE", {})
    monkeypatch.setattr(TE, "_conseil_actif", lambda: True)
    monkeypatch.setattr(TE, "_resoudre_pointeurs_consigne", lambda s: "CONSIGNE RESOLUE <" + s + ">")
    vus = []

    def faux(tache, etape, ctx):
        vus.append((tache, etape, ctx))
        return {"avis": "Mesure d'abord les ops par round.", "fournisseur": "fort_x", "escalade": []}
    monkeypatch.setattr(TE, "_appeler_conseiller", faux)
    return vus


def test_capsule_question_consigne_et_actes_du_seul_agent(banc):
    r = TE.conseil_en_cours("AGY_X", "Bloque : aucun gain sous 967", task_id="job_1",
                            consigne="consigne:x.md@abcdef123456")
    assert r["ok"] is True and r["avis"].startswith("Mesure") and r["fournisseur"] == "fort_x"
    tache, etape, ctx = banc[0]
    assert etape == "en_cours" and "aucun gain sous 967" in ctx
    assert "CONSIGNE RESOLUE <consigne:x.md@abcdef123456>" in ctx
    assert "juge 967" in ctx and "genome_l1.py" in ctx      # ses appels, dans l'ordre
    assert "secret d'un autre agent" not in ctx              # jamais les actes d'un autre agent
    assert "rc 0" not in ctx                                  # les REPONSES ne sont pas recopiees


def test_question_requise(banc):
    r = TE.conseil_en_cours("AGY_X", "   ")
    assert r["ok"] is False and "question" in r["erreur"] and banc == []


def test_plafond_par_tache(banc, monkeypatch):
    monkeypatch.setattr(TE, "_CONSEIL_EN_COURS_MAX", 2)
    assert TE.conseil_en_cours("AGY_X", "q1", task_id="job_2")["ok"]
    assert TE.conseil_en_cours("AGY_X", "q2", task_id="job_2")["ok"]
    r = TE.conseil_en_cours("AGY_X", "q3", task_id="job_2")
    assert r["ok"] is False and "plafond" in r["erreur"] and len(banc) == 2
    assert TE.conseil_en_cours("AGY_X", "q1", task_id="job_3")["ok"]   # une autre tache a son propre compte


def test_interrupteur_coupe(banc, monkeypatch):
    monkeypatch.setattr(TE, "_conseil_actif", lambda: False)
    r = TE.conseil_en_cours("AGY_X", "q")
    assert r["ok"] is False and "desactive" in r["erreur"] and banc == []


def test_journal_illisible_dit_et_conseil_quand_meme(banc, monkeypatch, tmp_path):
    monkeypatch.setattr(TE, "_ACTES_AGENTS", tmp_path / "absent.jsonl")
    r = TE.conseil_en_cours("AGY_X", "q", task_id="job_4")
    assert r["ok"] is True and "journal illisible" in banc[0][2]


def test_conseiller_sans_avis_est_dit(banc, monkeypatch):
    monkeypatch.setattr(TE, "_appeler_conseiller", lambda t, e, c: {"avis": "", "fournisseur": None, "escalade": []})
    r = TE.conseil_en_cours("AGY_X", "q", task_id="job_5")
    assert r["ok"] is False and r["avis"] == "" and r["erreur"]
