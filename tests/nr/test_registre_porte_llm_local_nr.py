import re
import sys
from pathlib import Path

import pytest

from tools import forge_intent_verifier as V


def _candidat(texte: str, nature: str = "demande") -> dict:
    return {
        "texte": texte,
        "nature": nature,
        "occurrences": 1,
        "vu_le": "2026-11-22",
        "revu_le": "2026-11-22",
        "verdict": "ABSENT",
        "surfaces": ["conversations"],
    }


def test_exclusions_deterministes_sans_appel_llm(monkeypatch):
    appels_llm = []
    monkeypatch.setattr(V, "_appeler_llm_local", lambda p: appels_llm.append(p) or '{"classe":"DEMANDE","raison":"ok"}')

    bloc = (
        "<event>JOB 123 TOUJOURS EN COURS</event>\n"
        "<task-notification>Ajoute cette tache en fond</task-notification>\n"
        "<system-reminder>Verifie le fichier</system-reminder>\n"
        "[SYSTEM NOTIFICATION] Ajoute un log ici\n"
        "=== journaux : test ===\n"
        "--- separateur ---\n"
        "*** banniere ***\n"
        "Ajoute une porte LLM locale avant toute inscription au registre.\n"
    )
    vus = {}
    V._accumuler(vus, bloc, "2026-11-22", re.compile(r"^$"), surface="claude", session="s1")

    textes = [v["texte"] for v in vus.values()]
    assert len(textes) == 1
    assert "porte LLM locale" in textes[0]
    assert appels_llm == []


def test_bruit_non_inscrit_et_compte(monkeypatch):
    ecrits = []
    monkeypatch.setattr(V, "_ecrire_fait", lambda *a, **kw: ecrits.append((a, kw)) or {"ok": True})

    def faux_llm(prompt: str) -> str:
        if "banniere" in prompt:
            return '{"classe":"BRUIT","raison":"banniere shell"}'
        return '{"classe":"DEMANDE","raison":"action demandee"}'

    monkeypatch.setattr(V, "_appeler_llm_local", faux_llm)

    orph = [
        _candidat("Ajoute une banniere de test dans le journal"),
        _candidat("Corrige le filtre du registre avant minuit"),
    ]
    compte = V.inscrire_demandes(orph)

    assert compte["bruit"] == 1
    assert compte["ok"] == 1
    assert len(ecrits) == 1
    assert "Corrige le filtre" in ecrits[0][0][1]


def test_llm_en_panne_zero_inscription_etat_non_classe(monkeypatch):
    ecrits = []
    monkeypatch.setattr(V, "_ecrire_fait", lambda *a, **kw: ecrits.append((a, kw)) or {"ok": True})

    def llm_hs(_prompt: str) -> str:
        raise RuntimeError("Ollama hors ligne")

    monkeypatch.setattr(V, "_appeler_llm_local", llm_hs)

    orph = [_candidat("Ajoute une verification sur le routeur local")]
    compte = V.inscrire_demandes(orph)

    assert compte["ok"] == 0
    assert compte["non_classe"] == 1
    assert len(ecrits) == 0
    assert orph[0].get("etat") == "NON_CLASSE"


def test_echantillon_necrit_rien(monkeypatch, tmp_path, capsys):
    ecrits = []
    registre_tmp = tmp_path / "registre.json"
    monkeypatch.setattr(V, "REGISTRE", registre_tmp)
    monkeypatch.setattr(V, "_enonces", lambda: [_candidat("Ajoute un test de non regression")])
    monkeypatch.setattr(V, "_enonces_captures", lambda: [])
    monkeypatch.setattr(V, "_index", lambda: ({}, 10))
    monkeypatch.setattr(V, "_verdicts", lambda ens, idx, nfic: (ens, {"ABSENT": len(ens)}))
    monkeypatch.setattr(V, "_supersessions", lambda res: None)
    monkeypatch.setattr(V, "_suivis_ssot", lambda: [])
    monkeypatch.setattr(V, "_ecrire_fait", lambda *a, **kw: ecrits.append((a, kw)) or {"ok": True})
    monkeypatch.setattr(V, "_appeler_llm_local", lambda _p: '{"classe":"PISTE","raison":"idee"}')
    monkeypatch.setattr(sys, "argv", ["forge_intent_verifier.py", "--registre", "--echantillon", "5"])

    rc = V._main_registre()
    sortie = capsys.readouterr().out

    assert rc == 0
    assert ecrits == []
    assert not registre_tmp.exists()
    assert "[registre:echantillon]" in sortie
    assert "PISTE=1" in sortie
