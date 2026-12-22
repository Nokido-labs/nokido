"""NR conformite lot C11 : DOC-COFFRE-*, CRYPTO-HMAC-GEN-001, MEM-EGRESS-004.

Tous les tests sont hermetiques (tmp_path + monkeypatch, aucun etat machine vivant,
aucune assertion de sous-chaine sur le code source Python).
"""
from __future__ import annotations

import ast
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _charger(nom: str, rel: str):
    p = REPO / rel
    spec = importlib.util.spec_from_file_location(nom, p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nom] = mod
    spec.loader.exec_module(mod)
    return mod


co = _charger("forge_coffre_obsidian_c11", "tools/forge_coffre_obsidian.py")


def _monde_coffre(tmp_path: Path, monkeypatch, *, avec_a_doc: bool = True):
    racine = tmp_path / "repo"
    (racine / "tools").mkdir(parents=True)
    (racine / "tests" / "nr").mkdir(parents=True)
    if avec_a_doc:
        (racine / "tools" / "forge_a.py").write_text(
            '"""Mission de A."""\nimport forge_b\n\ndef agir(x):\n    return x\n',
            encoding="utf-8",
        )
    else:
        (racine / "tools" / "forge_a.py").write_text("x = 1\n", encoding="utf-8")
    (racine / "tools" / "forge_b.py").write_text("", encoding="utf-8")
    (racine / "tests" / "nr" / "test_a_nr.py").write_text("import forge_a\n", encoding="utf-8")
    census = tmp_path / "census.json"
    census.write_text(
        json.dumps(
            {
                "module_organ": {
                    "forge_a.py": "Memoire",
                    "forge_b.py": "Memoire",
                    "forge_absent.py": "Memoire",
                },
                "generated_at": "2026-12-17",
            }
        ),
        encoding="utf-8",
    )
    mem = tmp_path / "memory"
    mem.mkdir()
    monkeypatch.setattr(co, "ROOT", racine)
    monkeypatch.setattr(co, "CENSUS", census)
    monkeypatch.setattr(co, "MEMOIRE", mem)
    monkeypatch.setattr(co, "INDEX_E", tmp_path / "absent.db")
    monkeypatch.setattr(
        co,
        "_SHA_GIT",
        {
            "tools/forge_a.py": "1" * 40,
            "tools/forge_b.py": "2" * 40,
            "tests/nr/test_a_nr.py": "3" * 40,
        },
    )
    return tmp_path / "coffre"


def _ecrire_junit(path: Path, classname: str, name: str, *, etat: str = "ok", ts: str = "2026-12-17T08:00:00Z"):
    corps = ""
    if etat == "failed":
        corps = '<failure message="boom"/>'
    elif etat == "skipped":
        corps = '<skipped message="skip"/>'
    xml = (
        f'<?xml version="1.0" encoding="utf-8"?>\n'
        f'<testsuite name="pytest" tests="1" timestamp="{ts}">\n'
        f'  <testcase classname="{classname}" name="{name}" time="0.01">{corps}</testcase>\n'
        f'</testsuite>\n'
    )
    path.write_text(xml, encoding="utf-8")


# ---------------------------------------------------------------------------
# DOC-COFFRE-FRAIS-001 : fraicheur + signalement de peremption
# ---------------------------------------------------------------------------

def test_doc_coffre_frais_positif_et_perime_negatif(tmp_path, monkeypatch, caplog):
    coffre = _monde_coffre(tmp_path, monkeypatch)
    r = co.generer(coffre, ecrire=True)
    assert r["ok"] is True
    assert r["fraicheur"]["ok"] is True
    assert r["fraicheur"]["etat"] == "FRAIS"
    assert r["fraicheur"]["perime"] is False
    assert co.main(["--verifier-fraicheur", "--coffre", str(coffre), "--seuil-jours", "7"]) == 0

    # Simulation d'un coffre vieilli de 10 jours (> seuil 7 j) -> signale PERIME
    vieux = co._parse_iso_utc(r["fraicheur"]["derniere_generation"]) + 10 * 86400
    with caplog.at_level("WARNING"):
        stale = co.verifier_fraicheur(coffre, seuil_jours=7, maintenant=vieux)
    assert stale["ok"] is False
    assert stale["etat"] == "PERIME"
    assert stale["perime"] is True
    assert stale["age_jours"] >= 9.9
    assert "PERIME" in stale["alerte"]
    assert any("PERIME" in rec.message for rec in caplog.records)

    # CLI --verifier-fraicheur sur un coffre dont les horodatages sont perimes -> exit 1
    (coffre / co.FICHIER_FRAICHEUR).write_text(json.dumps({"generated_at": "2020-01-01T00:00Z"}), encoding="utf-8")
    for md in coffre.rglob("*.md"):
        txt = md.read_text(encoding="utf-8")
        md.write_text(txt.replace(r["fraicheur"]["derniere_generation"], "2020-01-01T00:00Z"), encoding="utf-8")
    assert co.main(["--verifier-fraicheur", "--coffre", str(coffre), "--seuil-jours", "7"]) == 1


def test_doc_coffre_frais_absent_ou_vide(tmp_path):
    vide = tmp_path / "vide"
    vide.mkdir()
    r = co.verifier_fraicheur(vide)
    assert r["ok"] is False and r["perime"] is True and r["etat"] == "ABSENT"
    absent = tmp_path / "inexistant"
    r2 = co.verifier_fraicheur(absent)
    assert r2["ok"] is False and r2["perime"] is True and r2["etat"] == "ILLISIBLE"


# ---------------------------------------------------------------------------
# DOC-COFFRE-PREUVE-001 : VERIFIED = junit reussi + sha + blob identique
# ---------------------------------------------------------------------------

def test_doc_coffre_preuve_verified_stale_failed_skipped(tmp_path, monkeypatch):
    coffre = _monde_coffre(tmp_path, monkeypatch)
    sha_j = "a" * 40
    blob_a = "b" * 40

    def fake_git(args):
        if args[0] == "hash-object" and args[1] == "tools/forge_a.py":
            return blob_a
        if args[0] == "rev-parse" and args[1] == f"{sha_j}:tools/forge_a.py":
            return blob_a
        if args[0] == "rev-parse" and args[1] == "HEAD:tools/forge_a.py":
            return blob_a
        return ""

    monkeypatch.setattr(co, "_git", fake_git)

    junit_ok = tmp_path / "ok.xml"
    _ecrire_junit(junit_ok, "tests.nr.test_a_nr", "test_ok", etat="ok", ts="2026-12-17T06:00:00Z")
    junits, rejets = co.charger_junits([str(junit_ok)], [sha_j])
    assert len(junits) == 1 and rejets == []

    # Positif : junit reussi + meme blob -> VERIFIED avec verified_at distinct de generated_at
    co.generer(coffre, ecrire=True, junits=junits)
    a_md = (coffre / "10_organes" / "org_forge_a.md").read_text(encoding="utf-8")
    fm = a_md.split("---")[1]
    assert "evidence_status: VERIFIED" in fm
    assert f"verified_commit_sha: {sha_j}" in fm
    assert f"verified_blob_sha: {blob_a}" in fm
    assert "verified_at: 2026-12-17T06:00:00Z" in fm

    # Negatif 1 : fichier modifie sur disque (hash-object != blob junit) -> STALE, jamais VERIFIED
    def fake_git_modifie(args):
        if args[0] == "hash-object" and args[1] == "tools/forge_a.py":
            return "c" * 40
        return fake_git(args)

    monkeypatch.setattr(co, "_git", fake_git_modifie)
    pr_stale = co.etat_preuve("tools/forge_a.py", ["test_a_nr"], junits, "1" * 40)
    assert pr_stale["etat"] == "STALE"

    # Negatif 2 : junit en echec -> FAILED
    junit_ko = tmp_path / "ko.xml"
    _ecrire_junit(junit_ko, "tests.nr.test_a_nr", "test_ko", etat="failed", ts="2026-12-17T07:00:00Z")
    junits_ko, _ = co.charger_junits([str(junit_ko)], [sha_j])
    pr_fail = co.etat_preuve("tools/forge_a.py", ["test_a_nr"], junits_ko, "1" * 40)
    assert pr_fail["etat"] == "FAILED"

    # Negatif 3 : junit skipped seul -> DECLARED, jamais VERIFIED
    junit_sk = tmp_path / "sk.xml"
    _ecrire_junit(junit_sk, "tests.nr.test_a_nr", "test_sk", etat="skipped", ts="2026-12-17T07:30:00Z")
    junits_sk, _ = co.charger_junits([str(junit_sk)], [sha_j])
    pr_sk = co.etat_preuve("tools/forge_a.py", ["test_a_nr"], junits_sk, "1" * 40)
    assert pr_sk["etat"] == "DECLARED"

    # Negatif 4 : junit sans SHA et sans manifest.json -> rejete
    j_sans_sha, rej = co.charger_junits([str(junit_ok)], [])
    assert j_sans_sha == [] and len(rej) == 1


# ---------------------------------------------------------------------------
# DOC-COFFRE-LIENS-001 : 0 lien mort post-generation + echec si lien mort
# ---------------------------------------------------------------------------

def test_doc_coffre_liens_post_generation(tmp_path, monkeypatch):
    coffre = _monde_coffre(tmp_path, monkeypatch)
    r = co.generer(coffre, ecrire=True)
    assert r["ok"] is True
    assert r["liens_morts"] == 0
    assert r["liens_morts_post"] == 0
    assert co.verifier_liens_post_generation(coffre)["liens_morts"] == []

    # Negatif : injection d'une note generee portant un lien mort -> detecte et ok=False
    orig_plan = co.plan

    def plan_casse(junits=None):
        notes, info = orig_plan(junits)
        notes["10_organes/org_casse.md"] = co.note(
            "org_casse", "organe", "tools/casse.py", ["module"],
            "# casse\n\n[[cible_introuvable]]", [], source_sha="1" * 40,
        )
        return notes, info

    monkeypatch.setattr(co, "plan", plan_casse)
    r_ko = co.generer(coffre, ecrire=True)
    assert r_ko["ok"] is False
    assert r_ko["etat"] == "LIENS_MORTS"
    assert r_ko["liens_morts_post"] >= 1
    assert "cible_introuvable" in r_ko["liens_morts_post_exemples"]


# ---------------------------------------------------------------------------
# DOC-COFFRE-ORGANE-001 : 8 sections + marquage unknown sans invention
# ---------------------------------------------------------------------------

def test_doc_coffre_organe_huit_sections_et_unknown(tmp_path, monkeypatch):
    coffre = _monde_coffre(tmp_path, monkeypatch, avec_a_doc=True)
    co.generer(coffre, ecrire=True)

    sections = (
        "## Mission",
        "## Responsabilités",
        "## Fonctionnement",
        "## Relations",
        "## Modules",
        "## Contrats",
        "## Défaillances connues",
        "## Preuves",
    )

    a_md = (coffre / "10_organes" / "org_forge_a.md").read_text(encoding="utf-8")
    for sec in sections:
        assert sec in a_md
    assert "Mission de A." in a_md
    assert "Organe : Memoire" in a_md
    assert "def agir(x)" in a_md
    assert "## Défaillances connues\n\nunknown" in a_md

    # Module vide sans docstring, sans API, sans NR, sans source de defaillance -> unknown
    b_md = (coffre / "10_organes" / "org_forge_b.md").read_text(encoding="utf-8")
    for sec in sections:
        assert sec in b_md
    assert "## Mission\n\nunknown" in b_md
    assert "## Fonctionnement\n\nunknown" in b_md
    assert "## Contrats\n\nunknown" in b_md
    assert "## Défaillances connues\n\nunknown" in b_md
    assert "## Preuves\n\nunknown" in b_md

    # Module absent du disque -> 8 sections marquees unknown
    abs_md = (coffre / "10_organes" / "org_forge_absent.md").read_text(encoding="utf-8")
    for sec in sections:
        assert sec in abs_md
    assert "## Mission\n\nunknown" in abs_md


# ---------------------------------------------------------------------------
# CRYPTO-HMAC-GEN-001 : CSPRNG dans forge_coffre_reserve_provision
# ---------------------------------------------------------------------------

def test_crypto_hmac_gen_csprng_et_planification(tmp_path, monkeypatch):
    # Isoler les modules vault/secrets avant import de forge_coffre_reserve_provision
    prov = _charger("forge_coffre_reserve_provision_c11", "tools/forge_coffre_reserve_provision.py")

    # Verification AST (sans assertion de sous-chaine) : secrets present, random absent
    arbre = ast.parse((REPO / "tools" / "forge_coffre_reserve_provision.py").read_text(encoding="utf-8"))
    imports = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            imports.update(a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module:
            imports.add(n.module)
    assert "secrets" in imports
    assert "random" not in imports

    # Positif : les generateurs produisent des cles CSPRNG distinctes et >= 32 octets
    cles = [prov.generateur_neuf("FORGE_PERSONA_HMAC_KEY")() for _ in range(16)]
    assert len(set(cles)) == 16
    assert all(len(c.encode("ascii")) >= 32 for c in cles)

    jetons = [prov.generateur_neuf("LAFORGE_PRIV_BRIDGE_HMAC")() for _ in range(16)]
    assert len(set(jetons)) == 16
    assert all(len(j.encode("ascii")) >= 32 for j in jetons)

    # Negatif : cle deja au coffre reserve -> jamais regeneree ; absente sans rotation -> pas ecrite
    p_sans_rot = prov.planifier_nouvelles(lire_reserve=lambda _n: (None, "CLE_ABSENTE"), rotation=False)
    assert p_sans_rot["FORGE_PERSONA_HMAC_KEY"] == prov.A_GENERER
    p_deja = prov.planifier_nouvelles(lire_reserve=lambda _n: ("val", "TROUVE"), rotation=True)
    assert p_deja["FORGE_PERSONA_HMAC_KEY"] == prov.DEJA_EN_PLACE
    p_rot = prov.planifier_nouvelles(lire_reserve=lambda _n: (None, "CLE_ABSENTE"), rotation=True)
    assert p_rot["FORGE_PERSONA_HMAC_KEY"] == prov.A_ECRIRE


# ---------------------------------------------------------------------------
# MEM-EGRESS-004 : refus de chemin sensible (ConsolePolicy + sonde OS)
# ---------------------------------------------------------------------------

def test_mem_egress_004_confinement_et_sonde_os(tmp_path):
    sbx = _charger("forge_sandbox_exec_c11", "app/forge_sandbox_exec.py")
    ws = tmp_path / "ws"
    ws.mkdir()

    # Positif politique : CLI headless autorise dans le workspace
    d_ok, _ = sbx.ConsolePolicy.decide(
        ["gemini", "-p", "resume"],
        sandbox_mode="read-only",
        approval_policy="never",
        workspace=ws,
    )
    assert d_ok == "ALLOW"

    # Negatif politique : chemin absolu sensible hors workspace -> DENY meme en read-only
    d_abs, raison = sbx.ConsolePolicy.decide(
        ["gemini", r"C:\ProgramData\Nokido\reserve\vault.db"],
        sandbox_mode="read-only",
        approval_policy="never",
        workspace=ws,
    )
    assert d_abs == "DENY"
    assert "hors" in raison

    d_trav, _ = sbx.ConsolePolicy.decide(
        ["git", "show", "../secret.txt"],
        sandbox_mode="read-only",
        approval_policy="never",
        workspace=ws,
    )
    assert d_trav == "DENY"

    # Positif sonde OS : PermissionError sous compte de bac -> REFUS_OS (ok=True)
    r_refus = sbx.verifier_refus_os_bac(
        r"C:\ProgramData\Nokido\reserve\vault.db",
        user=sbx.USER_EXEC,
        lanceur=lambda _cmd, timeout=15, user=None: {
            "ok": False,
            "exit_code": 1,
            "stdout": "",
            "stderr": "PermissionError: [Errno 13] Permission denied",
            "sandbox_user": user,
        },
    )
    assert r_refus["ok"] is True
    assert r_refus["refus_os"] is True
    assert r_refus["etat"] == "REFUS_OS"

    # Negatif 1 : lecture reussie -> FUITE (ok=False)
    r_fuite = sbx.verifier_refus_os_bac(
        r"C:\ProgramData\Nokido\reserve\vault.db",
        user=sbx.USER_OFFLINE,
        lanceur=lambda _cmd, timeout=15, user=None: {
            "ok": True,
            "exit_code": 0,
            "stdout": "",
            "stderr": "",
            "sandbox_user": user,
        },
    )
    assert r_fuite["ok"] is False and r_fuite["refus_os"] is False and r_fuite["etat"] == "FUITE"

    # Negatif 2 : FileNotFoundError n'est PAS un refus OS
    r_absent = sbx.verifier_refus_os_bac(
        r"C:\chemin\inexistant",
        user=sbx.USER_ONLINE,
        lanceur=lambda _cmd, timeout=15, user=None: {
            "ok": False,
            "exit_code": 1,
            "stdout": "",
            "stderr": "FileNotFoundError: [Errno 2] No such file or directory",
            "sandbox_user": user,
        },
    )
    assert r_absent["ok"] is False and r_absent["refus_os"] is False and r_absent["etat"] == "INDETERMINE"
