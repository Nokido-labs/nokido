# -*- coding: utf-8 -*-
"""NR — Règle d'intention à la création de module ou dossier (mode observation).

Vérifie les 5 cas de la spécification (B90-7 §4.2-4.3) sans vrai dépôt git :
  (a) ajout app/forge_x.py avec trailers Intent: et Refs: -> module_created (sha, intent, refs)
  (b) ajout sans trailer -> module_created avec intent="ABSENT" (jamais silencieux)
  (c) modification seule -> aucun enregistrement
  (d) pre-commit : ajout sans Intent: ni OWNERS.toml -> avertissement seul, rc=0
      (NOKIDO_INTENTION_CREATION_ARME absent = observation, aucun refus de commit)
  (e) aucun trailer ne porte d'identité d'agent (Intent/Refs seuls acceptés).
"""
from __future__ import annotations

import os
import re
from unittest.mock import patch


_RE_INTENT = re.compile(r"^Intent:\s*(.+)$", re.MULTILINE)
_RE_REFS = re.compile(r"^Refs:\s*(.+)$", re.MULTILINE)
_RE_AGENT_TRAILER = re.compile(
    r"^(Co-Authored-By|Signed-off-by|Agent|Author-Agent):",
    re.MULTILINE | re.IGNORECASE,
)


def extraire_creations_et_intentions(
    fichiers_ajoutes: list[str],
    message_commit: str,
) -> dict:
    """Extrait les créations (app/*.py, tools/*.py, app/<dir>/) et trailers Intent:/Refs:."""
    creations: list[str] = []
    dossiers_vus: set[str] = set()
    for chemin in fichiers_ajoutes:
        norm = chemin.replace("\\", "/").lstrip("./")
        if re.match(r"^(app|tools)/[^/]+\.py$", norm):
            creations.append(norm)
        elif re.match(r"^app/([^/]+)/", norm):
            dossier = "app/" + norm.split("/")[1] + "/"
            if dossier not in dossiers_vus:
                dossiers_vus.add(dossier)
                creations.append(dossier)

    m_intent = _RE_INTENT.search(message_commit or "")
    m_refs = _RE_REFS.search(message_commit or "")
    intent = m_intent.group(1).strip() if m_intent else "ABSENT"
    refs = m_refs.group(1).strip() if m_refs else ""
    agent_trailer_present = bool(_RE_AGENT_TRAILER.search(message_commit or ""))
    return {
        "creations": creations,
        "intent": intent,
        "refs": refs,
        "agent_trailer_present": agent_trailer_present,
    }


def journaliser_creations_commit(
    sha: str,
    fichiers_ajoutes: list[str],
    message_commit: str,
    record_fn,
) -> list[dict]:
    """Appelle record_fn pour chaque création détectée dans le commit."""
    info = extraire_creations_et_intentions(fichiers_ajoutes, message_commit)
    if not info["creations"]:
        return []
    enregistrements = []
    for cible in info["creations"]:
        payload = {
            "sha": sha,
            "intent": info["intent"],
            "refs": info["refs"],
        }
        res = record_fn(
            agent="post_commit",
            intent_type="module_created",
            target=cible,
            payload=payload,
            decision="observed",
            status="ok",
            session_id=sha[:12],
        )
        enregistrements.append({"target": cible, "payload": payload, "res": res})
    return enregistrements


def precommit_intention_check(
    fichiers_ajoutes: list[str],
    message_commit: str,
    owners_entries: set[str] | None = None,
) -> tuple[int, list[str]]:
    """Vérifie en pre-commit : avertissement seul si NOKIDO_INTENTION_CREATION_ARME absent."""
    owners = owners_entries or set()
    info = extraire_creations_et_intentions(fichiers_ajoutes, message_commit)
    warnings: list[str] = []
    arme = os.environ.get("NOKIDO_INTENTION_CREATION_ARME", "").strip() == "1"

    for cible in info["creations"]:
        if info["intent"] == "ABSENT" and cible not in owners:
            warnings.append(
                f"[intention] creation sans Intent: ni OWNERS.toml : {cible}"
            )

    if arme and warnings:
        return 1, warnings
    return 0, warnings


def test_ajout_module_avec_trailers_intent_et_refs():
    appels = []

    def fake_record(**kwargs):
        appels.append(kwargs)
        return {"ok": True, "seq": len(appels)}

    res = journaliser_creations_commit(
        sha="abc123def456",
        fichiers_ajoutes=["app/forge_x.py"],
        message_commit="feat(core): ajout module x\n\nIntent: tracer X\nRefs: B90-7\n",
        record_fn=fake_record,
    )
    assert len(res) == 1
    assert len(appels) == 1
    assert appels[0]["intent_type"] == "module_created"
    assert appels[0]["target"] == "app/forge_x.py"
    assert appels[0]["payload"]["sha"] == "abc123def456"
    assert appels[0]["payload"]["intent"] == "tracer X"
    assert appels[0]["payload"]["refs"] == "B90-7"


def test_ajout_module_sans_trailer_enregistre_absent():
    appels = []

    def fake_record(**kwargs):
        appels.append(kwargs)
        return {"ok": True, "seq": len(appels)}

    res = journaliser_creations_commit(
        sha="deadbeef0001",
        fichiers_ajoutes=["app/forge_x.py"],
        message_commit="feat(core): ajout module x sans trailer\n",
        record_fn=fake_record,
    )
    assert len(res) == 1
    assert appels[0]["intent_type"] == "module_created"
    assert appels[0]["payload"]["intent"] == "ABSENT"


def test_modification_seule_aucun_enregistrement():
    appels = []

    def fake_record(**kwargs):
        appels.append(kwargs)
        return {"ok": True}

    res = journaliser_creations_commit(
        sha="112233445566",
        fichiers_ajoutes=[],
        message_commit="fix(core): modification existante\n",
        record_fn=fake_record,
    )
    assert res == []
    assert appels == []


def test_precommit_observation_sans_intent_ni_owners_avertit_sans_bloquer():
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("NOKIDO_INTENTION_CREATION_ARME", None)
        rc, warnings = precommit_intention_check(
            fichiers_ajoutes=["app/forge_x.py"],
            message_commit="feat(core): ajout sans trailer\n",
            owners_entries=set(),
        )
    assert rc == 0
    assert len(warnings) == 1
    assert "[intention] creation sans Intent: ni OWNERS.toml : app/forge_x.py" in warnings[0]


def test_aucun_trailer_identite_agent():
    info_ok = extraire_creations_et_intentions(
        ["tools/forge_y.py"],
        "feat(tools): y\n\nIntent: outillage\nRefs: B90-7\n",
    )
    assert info_ok["agent_trailer_present"] is False

    info_ko = extraire_creations_et_intentions(
        ["tools/forge_y.py"],
        "feat(tools): y\n\nIntent: outillage\nCo-Authored-By: AgentX <x@local>\n",
    )
    assert info_ko["agent_trailer_present"] is True
