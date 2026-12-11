"""NR -- garde CLOS : perimetre etendu + doublon legitime."""
# pylint: disable=protected-access
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_swarm_blackboard as B  # noqa: E402
from tools import forge_roadmap_keeper as K  # noqa: E402


def _prep(tmp_path, monkeypatch, enforce=False):
    monkeypatch.setattr(B, "_DB", tmp_path / "swarm.db")
    monkeypatch.setattr(B, "_writer_conn", None)
    B.init_db()
    journal = tmp_path / "refus.log"
    monkeypatch.setattr(B._keeper(), "CLOS_JOURNAL", journal)
    if enforce:
        monkeypatch.setenv("NOKIDO_CLOS_GATE", "enforce")
    else:
        monkeypatch.delenv("NOKIDO_CLOS_GATE", raising=False)
    return journal


def test_a_roadmap_item_a_faire_vers_clos_sans_preuve_refuse(tmp_path, monkeypatch):
    journal = _prep(tmp_path, monkeypatch, enforce=True)
    item = {"intent": "ROADMAP_ITEM", "etat": "A_FAIRE", "prio": "P1", "titre": "t",
            "reste": [], "preuve": "", "texte": "x"}
    assert B.apply_fact_sync("roadmap", json.dumps(item), category="roadmap_item",
                             key="k_rm", ring=1, source="nr").get("ok")
    item2 = {"intent": "ROADMAP_ITEM", "etat": "CLOS", "prio": "P1", "titre": "t",
             "reste": [], "preuve": "", "texte": "x"}
    r = B.apply_fact_sync("roadmap", json.dumps(item2), category="roadmap_item",
                          key="k_rm", ring=1, source="nr")
    assert not r.get("ok") and "CLOS" in r.get("error", "")
    assert journal.exists()


def test_b_p0_arch_rules_category_autre_partiel_vers_clos_refuse(tmp_path, monkeypatch):
    journal = _prep(tmp_path, monkeypatch, enforce=True)
    assert B.apply_fact_sync("architecture_rules", "[PARTIEL] x", category="autre",
                             key="P0_x", ring=1, source="nr").get("ok")
    r = B.apply_fact_sync("architecture_rules", "[CLOS] x", category="autre",
                          key="P0_x", ring=1, source="nr")
    assert not r.get("ok") and "CLOS" in r.get("error", "")
    assert journal.exists()


def test_c_doublon_vers_canon_clos_accepte(tmp_path, monkeypatch):
    journal = _prep(tmp_path, monkeypatch, enforce=True)

    def _fake_read_zone(zone, *a, **kw):
        if zone == "architecture_rules":
            key = kw.get("key")
            if key is None and a and isinstance(a[0], str):
                key = a[0]
            items = [{"key": "P0_canon", "value": json.dumps({"etat": "CLOS", "sha": "abc"})}]
            if key is not None:
                items = [it for it in items if it["key"] == key]
            return items
        return []

    monkeypatch.setattr(B, "read_zone", _fake_read_zone)
    r = B.apply_fact_sync("roadmap", "[CLOS] DOUBLON -> bb:architecture_rules/P0_canon",
                          category="roadmap_item", key="k_dup", ring=1, source="nr")
    assert r.get("ok"), r


def test_c2_doublon_vers_canon_clos_par_marqueur_texte_accepte(tmp_path, monkeypatch):
    """Cas REEL du 16/11 : la cible canonique est close par un MARQUEUR TEXTE (« P0: [CLOS ...] »), pas un JSON.

    Mesure 16/11 : `etat_roadmap_fin` n'etait ni importe ni defini dans forge_roadmap_keeper ; le NameError
    etait avale -> etat vide -> doublon refuse « non close (INCONNU) » alors que la cible est CLOS.
    """
    _prep(tmp_path, monkeypatch, enforce=True)

    def _fake_read_zone(zone, *a, **kw):
        if zone == "architecture_rules":
            key = kw.get("key")
            if key is None and a and isinstance(a[0], str):
                key = a[0]
            items = [{"key": "P0_canon_txt",
                      "value": "P0: [CLOS 2026-11-03 17 h 40] coffre seul, preuve owner 4/11"}]
            if key is not None:
                items = [it for it in items if it["key"] == key]
            return items
        return []

    monkeypatch.setattr(B, "read_zone", _fake_read_zone)
    r = B.apply_fact_sync("roadmap", "[CLOS] DOUBLON -> bb:architecture_rules/P0_canon_txt",
                          category="roadmap_item", key="k_dup_txt", ring=1, source="nr")
    assert r.get("ok"), r


def test_d_doublon_vers_cible_ouverte_ou_absente_refuse(tmp_path, monkeypatch):
    # cible ouverte
    journal = _prep(tmp_path, monkeypatch, enforce=True)

    def _fake_open(zone, *a, **kw):
        if zone == "architecture_rules":
            items = [{"key": "P0_open", "value": json.dumps({"etat": "OUVERT"})}]
            key = kw.get("key")
            if key is None and a and isinstance(a[0], str):
                key = a[0]
            if key is not None:
                items = [it for it in items if it["key"] == key]
            return items
        return []

    monkeypatch.setattr(B, "read_zone", _fake_open)
    r = B.apply_fact_sync("roadmap", "[CLOS] DOUBLON -> bb:architecture_rules/P0_open",
                          category="roadmap_item", key="k_dup2", ring=1, source="nr")
    assert not r.get("ok") and "non close" in r.get("error", "")

    # cible absente
    _prep(tmp_path, monkeypatch, enforce=True)

    def _fake_absent(zone, *a, **kw):
        return []

    monkeypatch.setattr(B, "read_zone", _fake_absent)
    r = B.apply_fact_sync("roadmap", "[CLOS] DOUBLON -> bb:architecture_rules/P0_absent",
                          category="roadmap_item", key="k_dup3", ring=1, source="nr")
    assert not r.get("ok") and "absente" in r.get("error", "")


def test_e_clos_avec_sha_present_accepte(tmp_path, monkeypatch):
    journal = _prep(tmp_path, monkeypatch, enforce=True)
    sha = subprocess.run(["git", "-c", "safe.directory=*", "rev-parse", "HEAD"],
                         cwd=ROOT, capture_output=True, text=True, errors="replace").stdout.strip()[:12]
    assert len(sha) == 12
    txt = "[CLOS] %s tests/nr/test_garde_clos_perimetre_et_doublon_nr.py" % sha
    assert B.apply_fact_sync("architecture_rules", txt, category="roadmap",
                             key="k_sha", ring=1, source="nr").get("ok")


def test_f_sans_enforce_ecriture_faite_refus_journalise(tmp_path, monkeypatch):
    journal = _prep(tmp_path, monkeypatch, enforce=False)
    assert B.apply_fact_sync("architecture_rules", "[PARTIEL] x", category="autre",
                             key="P0_y", ring=1, source="nr").get("ok")
    r = B.apply_fact_sync("architecture_rules", "[CLOS] x", category="autre",
                          key="P0_y", ring=1, source="nr")
    assert r.get("ok")
    assert journal.exists() and "aucun sha" in journal.read_text(encoding="utf-8")