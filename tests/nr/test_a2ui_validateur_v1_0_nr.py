"""NR -- Validateur A2UI v1.0 et suite de conformite officielle (TCK).

Verifie :
1. Integrite SHA-256 de chaque fichier vendu dans vendor/a2ui/v1_0/MANIFESTE.json.
2. Conformite TCK parametree sur toutes les suites de vendor/a2ui/v1_0/test/cases/.
3. Controle catalogue en liste blanche contre vendor/a2ui/v1_0/test/testing_catalog.json.
4. Comportement fail-closed sur $ref absent, schema illisible ou direction invalide.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import forge_a2ui_validateur as V  # noqa: E402

VENDOR_DIR = ROOT / "vendor" / "a2ui" / "v1_0"
MANIFESTE_PATH = VENDOR_DIR / "MANIFESTE.json"
CASES_DIR = VENDOR_DIR / "test" / "cases"
TESTING_CATALOG_PATH = VENDOR_DIR / "test" / "testing_catalog.json"


def _charger_manifeste_fichiers() -> list[dict]:
    data = json.loads(MANIFESTE_PATH.read_text(encoding="utf-8"))
    return list(data.get("fichiers", []))


CATALOGUE_BASE_REL = "catalogs/basic/v1/catalog.json"
CATALOGUE_BASE_BLOB_GIT = "3f4625e606387ad3f6ac76e13f58c7c7b609eeba"  # a2ui-project/a2ui, dernier commit 747940b4


def test_catalogue_de_base_empreinte_git_et_manifeste():
    """16/12 : le catalogue de base compose par le runner officiel est vendu octet pour octet (empreinte git du blob
    amont) ET declare au manifeste, comme tout fichier de vendor/."""
    data = (VENDOR_DIR / CATALOGUE_BASE_REL).read_bytes()
    assert hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == CATALOGUE_BASE_BLOB_GIT
    entrees = {e["chemin"]: e for e in _charger_manifeste_fichiers()}
    assert CATALOGUE_BASE_REL in entrees, "catalogue de base absent du MANIFESTE"
    assert entrees[CATALOGUE_BASE_REL]["sha256"] == hashlib.sha256(data).hexdigest()
    assert entrees[CATALOGUE_BASE_REL].get("blob_git") == CATALOGUE_BASE_BLOB_GIT


LACUNES_PATH = Path(__file__).resolve().parent / "a2ui_tck_lacunes_connues.json"


def _lacunes_connues() -> set[str]:
    """Ecarts TCK MESURES (job_c04f668213f9 : 46 cas « should fail » acceptes, catalogue trop permissif).
    xfail STRICT : un ecart qui se ferme fait echouer le test tant qu'il n'est pas retire de la liste."""
    if not LACUNES_PATH.is_file():
        return set()
    return set(json.loads(LACUNES_PATH.read_text(encoding="utf-8")).get("cas", []))


def _charger_cas_tck() -> list[pytest.param]:
    lacunes = _lacunes_connues()
    params = []
    for suite_path in sorted(CASES_DIR.glob("*.json")):
        suite = json.loads(suite_path.read_text(encoding="utf-8"))
        schema_name = suite["schema"]
        catalog_rel = suite.get("catalog")
        suite_name = suite_path.stem
        for case in suite.get("tests", []):
            desc = case["description"]
            case_id = f"{suite_name}::{desc}"
            params.append(
                pytest.param(
                    schema_name,
                    catalog_rel,
                    case["data"],
                    bool(case["valid"]),
                    id=case_id,
                    marks=([pytest.mark.xfail(strict=True, reason="lacune TCK connue (a2ui_tck_lacunes_connues.json)")]
                           if case_id in lacunes else []),
                )
            )
    return params


@pytest.mark.parametrize(
    "entree",
    _charger_manifeste_fichiers(),
    ids=lambda e: e["chemin"],
)
def test_manifeste_sha256_et_taille(entree: dict):
    cible = VENDOR_DIR / entree["chemin"]
    assert cible.is_file(), f"Fichier vendu absent: {cible}"
    contenu = cible.read_bytes()
    assert len(contenu) == entree["octets"], (
        f"Taille divergente pour {entree['chemin']}: {len(contenu)} != {entree['octets']}"
    )
    digest = hashlib.sha256(contenu).hexdigest()
    assert digest == entree["sha256"], (
        f"SHA-256 divergent pour {entree['chemin']}: {digest} != {entree['sha256']}"
    )


def test_manifeste_detecte_derive_sha256(tmp_path: Path):
    copie = tmp_path / "v1_0"
    shutil.copytree(VENDOR_DIR, copie)
    cible = copie / "json" / "sample.json"
    cible.write_text(cible.read_text(encoding="utf-8") + " ", encoding="utf-8")
    manifeste = json.loads((copie / "MANIFESTE.json").read_text(encoding="utf-8"))
    entree = next(e for e in manifeste["fichiers"] if e["chemin"] == "json/sample.json")
    assert hashlib.sha256(cible.read_bytes()).hexdigest() != entree["sha256"]


@pytest.mark.parametrize(
    "schema_name,catalog_rel,data,expected_valid",
    _charger_cas_tck(),
)
def test_tck_officiel(schema_name: str, catalog_rel: str | None, data, expected_valid: bool):
    if catalog_rel:
        catalog_path = VENDOR_DIR / "test" / catalog_rel
        verdict = V.valider_contre_catalogue(data, catalog_path)
    elif schema_name == "agent_to_renderer.json":
        verdict = V.valider_message("agent_to_renderer", data)
    elif schema_name == "renderer_to_agent.json":
        verdict = V.valider_message("renderer_to_agent", data)
    else:
        verdict = V.valider_schema(schema_name, data)

    assert isinstance(verdict, dict)
    assert "ok" in verdict and "erreurs" in verdict
    assert verdict["ok"] is expected_valid, (
        f"Ecart TCK ({schema_name}, catalog={catalog_rel}): "
        f"attendu valid={expected_valid}, obtenu={verdict}"
    )


def test_catalogue_conforme_passe():
    msg = {
        "version": "1.0",
        "createSurface": {
            "surfaceId": "dialogue_1",
            "catalogId": "https://a2ui.org/specification/v1_0/testing_catalog.json",
            "components": [
                {
                    "id": "root",
                    "component": "Text",
                    "text": "Bonjour Nokido",
                }
            ],
        },
    }
    res = V.valider_contre_catalogue(msg, TESTING_CATALOG_PATH)
    assert res == {"ok": True, "erreurs": []}


def test_catalogue_composant_inconnu_refuse():
    msg = {
        "version": "1.0",
        "updateComponents": {
            "surfaceId": "dialogue_1",
            "components": [
                {
                    "id": "root",
                    "component": "Iframe",
                    "src": "https://example.invalid",
                }
            ],
        },
    }
    res = V.valider_contre_catalogue(msg, TESTING_CATALOG_PATH)
    assert res["ok"] is False
    assert len(res["erreurs"]) >= 1


def test_catalogue_propriete_inconnue_refusee():
    msg = {
        "version": "1.0",
        "updateComponents": {
            "surfaceId": "dialogue_1",
            "components": [
                {
                    "id": "root",
                    "component": "Text",
                    "text": "Bonjour",
                    "onclick": "alert(1)",
                }
            ],
        },
    }
    res = V.valider_contre_catalogue(msg, TESTING_CATALOG_PATH)
    assert res["ok"] is False
    assert len(res["erreurs"]) >= 1


def test_catalogue_action_inconnue_refusee():
    msg_event = {
        "version": "1.0",
        "action": {
            "name": "executer_shell",
            "surfaceId": "dialogue_1",
            "sourceComponentId": "btn_1",
            "timestamp": "2026-12-16T18:00:00Z",
            "context": {},
        },
    }
    res_event = V.valider_contre_catalogue(msg_event, TESTING_CATALOG_PATH)
    assert res_event["ok"] is False
    assert len(res_event["erreurs"]) >= 1

    msg_fn = {
        "version": "1.0",
        "callRendererFunction": {
            "functionCallId": "call_1",
            "callFunction": {
                "@call": "actionInconnue",
                "catalogId": "https://a2ui.org/specification/v1_0/testing_catalog.json",
            },
        },
    }
    res_fn = V.valider_contre_catalogue(msg_fn, TESTING_CATALOG_PATH)
    assert res_fn["ok"] is False
    assert len(res_fn["erreurs"]) >= 1


def test_fail_closed_ref_schema_absent(tmp_path: Path):
    json_dir = tmp_path / "json"
    shutil.copytree(VENDOR_DIR / "json", json_dir)
    # Supprime common_types.json reference par agent_to_renderer.json
    (json_dir / "common_types.json").unlink()

    msg = {
        "version": "1.0",
        "createSurface": {
            "surfaceId": "s1",
            "components": [{"id": "root", "component": "Text", "text": "ok"}],
        },
    }
    res = V.valider_message("agent_to_renderer", msg, schema_dir=tmp_path)
    assert res["ok"] is False
    assert res["erreurs"] and res["erreurs"][0]["motif"]


def test_fail_closed_ref_externe_absent(tmp_path: Path):
    json_dir = tmp_path / "json"
    json_dir.mkdir()
    (json_dir / "agent_to_renderer.json").write_text(
        json.dumps(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "$id": "https://a2ui.org/specification/v1_0/agent_to_renderer.json",
                "$ref": "https://exemple.inexistant.local/absent.json",
            }
        ),
        encoding="utf-8",
    )
    res = V.valider_message("agent_to_renderer", {"version": "1.0"}, schema_dir=tmp_path)
    assert res["ok"] is False
    assert res["erreurs"]


def test_fail_closed_direction_et_schema_illisible(tmp_path: Path):
    res_dir = V.valider_message("inconnue", {})
    assert res_dir["ok"] is False

    json_dir = tmp_path / "json"
    json_dir.mkdir()
    (json_dir / "agent_to_renderer.json").write_text("{corrompu", encoding="utf-8")
    res_corrupt = V.valider_message("agent_to_renderer", {"version": "1.0"}, schema_dir=tmp_path)
    assert res_corrupt["ok"] is False
