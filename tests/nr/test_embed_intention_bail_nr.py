"""NR 09/12 : `embed.wanted` ne se nourrit plus du travail qu'elle permet (bail du demandeur, pose tracee,
requete interactive en FTS seul sans reveil)."""
import json
import os
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE.parent), str(RACINE)]
from nokido_agent.app import forge_embed_router as er  # noqa: E402
from nokido_agent.app import forge_pillar_arbiter, forge_signal_coupling  # noqa: E402


@pytest.fixture()
def bac(monkeypatch, tmp_path):
    monkeypatch.setattr(er, "SANDBOX_INTENTIONS", tmp_path)
    monkeypatch.setattr(er, "_WANT_TS", {})
    monkeypatch.setattr(er, "_campagne_cloud_bat", lambda: False)
    monkeypatch.setattr(forge_pillar_arbiter, "reclamer", lambda *a, **k: {"accorde": True})
    monkeypatch.setattr(forge_signal_coupling, "emit_signal", lambda *a, **k: None)
    return tmp_path


def _fiche(bac):
    return json.loads((bac / "embed.wanted").read_text(encoding="utf-8"))


def _journal(bac):
    return [json.loads(x) for x in (bac / "intentions_journal.jsonl").read_text(encoding="utf-8").splitlines()]


def test_succes_sans_demandeur_ne_prolonge_pas(bac):
    er._tenir_intention_8099()
    assert not (bac / "embed.wanted").exists()
    assert _journal(bac)[-1]["acte"] == "tenue_refusee"


def test_demandeur_actif_prolonge_sans_allonger_son_bail(bac):
    assert er.declare_wanted("embed.wanted", 0.0, "campagne") is True
    bail = _fiche(bac)["bail_fin"]
    er._tenir_intention_8099()
    f = _fiche(bac)
    assert f["nature"] == "tenue" and f["bail_fin"] == bail
    assert f["demandeur"].endswith("test_demandeur_actif_prolonge_sans_allonger_son_bail")


def test_demande_posterieure_a_un_arret_passe_le_frein(bac):
    assert er.declare_wanted("embed.wanted", 300.0, "campagne") is True
    assert er.declare_wanted("embed.wanted", 300.0, "campagne") is False
    marque = bac / "embed.wanted.arret_externe"
    marque.write_text("x", encoding="utf-8")
    t = (bac / "embed.wanted").stat().st_mtime + 1
    os.utime(marque, (t, t))
    assert er.declare_wanted("embed.wanted", 300.0, "campagne") is True


def test_bail_echu_ne_prolonge_plus(bac):
    (bac / "embed.wanted").write_text(json.dumps({"ts": 1.0, "bail_fin": 2.0, "demandeur": "x:y"}), encoding="utf-8")
    er._tenir_intention_8099()
    assert _fiche(bac)["ts"] == 1.0


def test_pose_ecrit_appelant_et_motif_au_fichier_et_au_journal(bac):
    er.declare_wanted("embed.wanted", 0.0, "pack")
    f = _fiche(bac)
    assert f["appelant"].endswith("test_pose_ecrit_appelant_et_motif_au_fichier_et_au_journal")
    assert f["motif"] == "pack" and _journal(bac)[-1]["appelant"] == f["appelant"]


def test_appelant_introuvable_est_etiquete_et_horodatage_nu_illisible(bac, monkeypatch, caplog):
    monkeypatch.setattr(er, "_appelant", lambda: "ILLISIBLE")
    er.declare_wanted("embed.wanted", 0.0, "m")
    assert _fiche(bac)["appelant"] == "ILLISIBLE" and "ILLISIBLE" in caplog.text
    (bac / "embed.wanted").write_text("1789922503.11", encoding="utf-8")
    assert er.lire_intention(bac / "embed.wanted")["appelant"] == "ILLISIBLE"


def test_journal_borne(bac, monkeypatch):
    monkeypatch.setattr(er, "_JOURNAL_MAX_OCTETS", 2000)
    for _ in range(60):
        er.declare_wanted("embed.wanted", 0.0, "m")
    assert (bac / "intentions_journal.jsonl").stat().st_size < 2600


def _depuis(module, monkeypatch, **kw):
    def _boom(*a, **k):
        raise ConnectionError("endormi")

    monkeypatch.setattr(er, "_appel_8099", _boom)
    monkeypatch.setattr(er, "_limite_8099", lambda: 10 ** 6)
    monkeypatch.setattr(er, "_role_embed_local_autorise", lambda: True)
    espace = {"__name__": module, "er": er, "kw": kw}
    exec("def interroger():\n    return er._llama8099_call(['q'], **kw)\n", espace)
    return espace["interroger"]()


def test_requete_interactive_endormi_degrade_nomme_sans_reveil(bac, monkeypatch, caplog):
    assert _depuis("nokido_agent.app.forge_mcp_registry", monkeypatch) is None
    assert not (bac / "embed.wanted").exists()
    assert "FTS seul" in caplog.text


@pytest.mark.parametrize("module,kw", [
    ("nokido_agent.app.forge_mcp_registry", {"exige_vectoriel": True}),
    ("nokido_agent.app.forge_epistemic_veille", {}),
])
def test_vectoriel_exige_ou_appelant_de_fond_reveille(bac, monkeypatch, module, kw):
    _depuis(module, monkeypatch, **kw)
    assert _fiche(bac)["nature"] == "demande"
