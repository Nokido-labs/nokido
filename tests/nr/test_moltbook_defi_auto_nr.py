"""NR choix owner 07/12 « Hub + defi par LLM » (decision_moltbook_publication_hub_defi_llm_2026-12-07).
Le defi de verification est resolu par un grand modele, sous gardes : sortie STRICTE (un nombre, 2 decimales), sinon
AUCUNE reponse envoyee (jamais devinee) ; UNE tentative ; question + reponse gardees dans le brouillon ; coupe-circuit
a 3 VERIFICATION_ECHOUEE sur 24 h (une ligne illisible compte comme un echec), verifie AVANT tout envoi."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "tools", ROOT / "app", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_moltbook as M  # noqa: E402

CLE = "moltbook_sk_TESTCLE0123456789"
TEXTE = "Une commande acceptee n'est pas un etat atteint : nous verifions l'effet avant de conclure."
DEFI = json.dumps({"success": True, "comment": {"id": "c9", "verification_status": "pending", "verification": {
    "verification_code": "moltbook_verify_z", "challenge_text": "lOoObS tEr ClAw tWeNtY fIiVe pLuS fIfTeEn",
    "instructions": "2 decimales"}}})


class _PareFeu:
    def pre_flight(self, texte, **k):
        return SimpleNamespace(ok=True, safe_task=texte, reason="")

    def post_flight(self, texte, **k):
        return SimpleNamespace(ok=True, response=texte)


@pytest.fixture(autouse=True)
def _isole(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "JOURNAL", tmp_path / "journal.jsonl")
    monkeypatch.setattr(M, "BROUILLONS", tmp_path / "brouillons")
    monkeypatch.setattr(M, "_analyser_defaut", lambda t: {"ok": True, "motif": "test"})
    monkeypatch.setattr(M, "_sujet_prive_defaut", lambda t: None)
    M._reinitialiser_debit()
    yield


def _prep():
    return M.preparer("commentaire", post_id="abc_1", contenu=TEXTE, _pare_feu=_PareFeu())


def _pub(r, appels, llm, reponse=DEFI, **k):
    def poster(url, corps, headers, timeout):
        appels.append((url, corps))
        return 201, reponse
    base = dict(_poster=poster, _secret=lambda n: CLE, _est_owner=lambda: True, defi_auto=True, _llm_defi=llm)
    base.update(k)
    return M.publier(r["id"], r["sha12"], **base)


@pytest.mark.parametrize("sortie, attendu", [
    ("40.00", "40.00"), ("40", "40.00"), (" 12.5\n", "12.50"), ("-3.25", "-3.25"),
    ("the total is 40", ""), ("40.00 or 41.00", ""), ("", ""), ("ERR quota", "")])
def test_resoudre_defi_sortie_stricte(sortie, attendu):
    assert M.resoudre_defi("question", _llm=lambda p: sortie) == attendu


def test_resoudre_defi_modele_en_panne_aucune_reponse():
    def panne(p):
        raise TimeoutError("x")
    assert M.resoudre_defi("question", _llm=panne) == ""


def test_publier_defi_auto_soumet_une_fois_et_garde_la_trace():
    appels, vus = [], []
    r = _prep()
    res = _pub(r, appels, lambda p: vus.append(p) or "40.00")
    verif = [a for a in appels if a[0] == M.BASE + "verify"]
    assert len(vus) == 1 and "tWeNtY" in vus[0]
    assert len(verif) == 1 and json.loads(verif[0][1])["answer"] == "40.00"
    assert res["statut"] == "PUBLIE", res
    d = json.loads((M.BROUILLONS / ("%s.json" % r["id"])).read_text(encoding="utf-8"))
    assert d["defi"]["reponse"] == "40.00" and "tWeNtY" in d["defi"]["question"] and d["defi"]["voie"] == "llm"


def test_reponse_non_sure_aucune_verification_envoyee():
    appels = []
    res = _pub(_prep(), appels, lambda p: "je pense 40 ou 41")
    assert res["statut"] == "VERIFICATION_ABANDONNEE" and not [a for a in appels if a[0] == M.BASE + "verify"]


def test_coupe_circuit_trois_echecs_24h_aucun_envoi():
    now = time.time()
    lignes = [{"epoch": now - 3600 * i, "operation": "publier_commentaire", "verdict": "VERIFICATION_ECHOUEE"}
              for i in range(3)]
    M.JOURNAL.write_text("".join(json.dumps(l) + "\n" for l in lignes), encoding="utf-8")
    appels = []
    res = _pub(_prep(), appels, lambda p: "40.00")
    assert res["statut"] == "COUPE_CIRCUIT_DEFI" and not appels, res


def test_coupe_circuit_ligne_illisible_compte_comme_echec():
    now = time.time()
    M.JOURNAL.write_text(json.dumps({"epoch": now, "operation": "publier_post", "verdict": "VERIFICATION_ECHOUEE"})
                         + "\n{tronq\n{tronq\n", encoding="utf-8")
    appels = []
    assert _pub(_prep(), appels, lambda p: "40.00")["statut"] == "COUPE_CIRCUIT_DEFI" and not appels


def test_echecs_anciens_ne_coupent_pas():
    old = time.time() - 2 * 86400
    M.JOURNAL.write_text("".join(json.dumps({"epoch": old, "operation": "publier_post",
                                             "verdict": "VERIFICATION_ECHOUEE"}) + "\n" for _ in range(5)),
                         encoding="utf-8")
    appels = []
    assert _pub(_prep(), appels, lambda p: "40.00")["statut"] == "PUBLIE"


def test_cli_drapeau_defi_auto(monkeypatch):
    vus = {}
    monkeypatch.setattr(M, "publier", lambda i, s, **k: vus.update(id=i, sha=s, **k) or {"ok": True})
    assert M.main(["--publier", "mb_20261207122852_b55c45", "b55c45a783a1", "--defi-auto"]) == 0
    assert vus == {"id": "mb_20261207122852_b55c45", "sha": "b55c45a783a1", "defi_auto": True}


def test_cli_defi_auto_sans_bruit_ni_appel_huggingface(monkeypatch):
    """Owner 07/12 « y a plein d'erreurs ! » : la CLI --defi-auto affichait les INFO/WARNING des modules importes
    (tokenizer, langfuse, OTLP) et interrogeait huggingface.co a chaque lancement. Sortie = le JSON et les ERREURS."""
    import logging
    import os
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    monkeypatch.setattr(M, "publier", lambda i, s, **k: {"ok": True})
    avant = logging.root.manager.disable
    try:
        assert M.main(["--publier", "mb_20261207122852_b55c45", "b55c45a783a1", "--defi-auto"]) == 0
        assert os.environ.get("HF_HUB_OFFLINE") == "1"
        assert logging.root.manager.disable >= logging.WARNING
        assert logging.root.manager.disable < logging.ERROR
    finally:
        logging.disable(avant)
