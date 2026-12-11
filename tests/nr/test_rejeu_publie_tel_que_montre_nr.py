# -*- coding: utf-8 -*-
"""NR 06/12 (faute : « v22 publiee identique a l'octet » etait FAUX) : --rejeu-publier REJUGEAIT -- second passage
du jury, verdicts differents (v22 : code 1/5 montre -> 2/6 publie, job_1e5150dcd7f6), et la scene reecrite rendait
le controle fc vacant. Publier = copier la fiche JUGEE EN SCENE (celle montree a l'owner) quand le journal prouve
qu'elle vient du MEME candidat, inchange depuis ; sinon rejuger, et le dire (montree=False)."""
import json
import os
import time
from pathlib import Path

from nokido_agent.app import forge_watch_agent as W

TS = "2026-12-06T05:20:10.056627+00:00"


def _racine(tmp_path, *, candidat_journal="c__organe.md", modifie_apres=False):
    r = tmp_path
    v = r / "docs" / "veilles"
    (v / "brouillons").mkdir(parents=True)
    (v / "candidats").mkdir(parents=True)
    scene = r / "sandbox" / "workspace" / "rejeu_legacy"
    scene.mkdir(parents=True)
    (v / "fiche_x.md").write_text("%s\n## PATTERNS\n- vieux (preuve: E1)\nveille wj_aaaaaaaaaa\n" % W.MARQUE_LEGACY,
                                  encoding="utf-8")
    (v / "brouillons" / "brouillon_wj_aaaaaaaaaa_t_2026-12-06.md").write_text("b\n", encoding="utf-8")
    cand = v / "candidats" / "c__organe.md"
    cand.write_text("---\nfiche: fiche_x.md\n---\n## PATTERNS\n- neuf\n", encoding="utf-8")
    montree = "## PATTERNS\n- neuf (preuve: E1)\n\n> Manifeste : modele m ; detail : journal de promotion, ligne du %s\n" % TS
    (scene / "fiche_x.md").write_text(montree, encoding="utf-8")
    (v / W.JOURNAL_PROMOTIONS).write_text(json.dumps({"ts": TS, "candidat": candidat_journal, "statut": "PROMUE",
                                                       "fiche": "fiche_x.md",
                                                       "fiche_sha256": W.empreinte_fiche(montree)}) + "\n",
                                          encoding="utf-8")
    t = time.mktime(time.strptime("2026-12-06 04:00:00", "%Y-%m-%d %H:%M:%S"))
    if modifie_apres:
        t = time.time()
    os.utime(cand, (t, t))
    return r, cand, montree


def test_publie_la_fiche_montree_sans_rejuger(tmp_path, monkeypatch):
    r, cand, montree = _racine(tmp_path)

    def interdit(*a, **k):
        raise AssertionError("second passage du jury")
    monkeypatch.setattr(W, "promouvoir_candidat", interdit)
    res = W.rejouer_jury_legacy(r, "fiche_x.md", candidat=cand, publier=True)
    assert res["etat"] == "REJUGEE_PUBLIEE" and res["montree"] is True, res
    assert (r / "docs" / "veilles" / "fiche_x.md").read_text(encoding="utf-8") == montree


def _deja_publiee(r, candidat_publie):
    """La fiche docs n'est plus LEGACY : publiee par un rejeu (2e jury) dont le journal nomme `candidat_publie`."""
    ts2 = "2026-12-06T05:27:07.545274+00:00"
    v = r / "docs" / "veilles"
    (v / "fiche_x.md").write_text("## PATTERNS\n- 2e jury\n\n> Manifeste : m ; detail : journal de promotion, ligne du "
                                  "%s\n" % ts2, encoding="utf-8")
    with (v / W.JOURNAL_PROMOTIONS).open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": ts2, "candidat": candidat_publie, "statut": "PROMUE", "fiche": "fiche_x.md"}) + "\n")


def test_restaure_la_montree_sur_une_fiche_publiee_du_meme_candidat(tmp_path, monkeypatch):
    # 06/12 (owner « restaurer les versions montrees ») : la fiche publiee par le 2e jury n'est plus LEGACY
    r, cand, montree = _racine(tmp_path)
    _deja_publiee(r, "c__organe.md")
    monkeypatch.setattr(W, "promouvoir_candidat", lambda *a, **k: (_ for _ in ()).throw(AssertionError("jury")))
    res = W.rejouer_jury_legacy(r, "fiche_x.md", candidat=cand, publier=True)
    assert res["etat"] == "REJUGEE_PUBLIEE" and res["montree"] is True, res
    assert (r / "docs" / "veilles" / "fiche_x.md").read_text(encoding="utf-8") == montree


def test_candidat_relatif_au_depot_hors_racine(tmp_path, monkeypatch):
    # 06/12 (restauration v22 : NON_LEGACY, diag job_65efe709f202 -- preuves presentes) : la CLI passe le candidat
    # RELATIF au depot et trusted_script ne tourne pas depuis la racine -> stat() echouait, preuve « inchange » perdue
    r, cand, montree = _racine(tmp_path / "depot")
    _deja_publiee(r, "c__organe.md")
    ailleurs = tmp_path / "ailleurs"
    ailleurs.mkdir()
    monkeypatch.chdir(ailleurs)
    monkeypatch.setattr(W, "promouvoir_candidat", lambda *a, **k: (_ for _ in ()).throw(AssertionError("jury")))
    res = W.rejouer_jury_legacy(r, "fiche_x.md", candidat="docs/veilles/candidats/c__organe.md", publier=True)
    assert res["etat"] == "REJUGEE_PUBLIEE" and res["montree"] is True, res


def test_fiche_non_legacy_d_un_autre_candidat_intouchee(tmp_path):
    r, cand, _m = _racine(tmp_path)
    _deja_publiee(r, "autre__organe.md")
    avant = (r / "docs" / "veilles" / "fiche_x.md").read_text(encoding="utf-8")
    assert W.rejouer_jury_legacy(r, "fiche_x.md", candidat=cand, publier=True)["etat"] == "NON_LEGACY"
    assert (r / "docs" / "veilles" / "fiche_x.md").read_text(encoding="utf-8") == avant


def test_promotion_journalise_l_empreinte_de_la_fiche_ecrite():
    # 3e critique ChatGPT P1-1 : le journal prouve le CONTENU juge, pas seulement l'identite du candidat
    t = "# T\n\nligne\n"
    assert W.empreinte_fiche(t) == W.empreinte_fiche(t.replace("\n", "\r\n"))  # fins de ligne Windows neutres
    assert W.empreinte_fiche(t) != W.empreinte_fiche(t + "x")


def test_fiche_de_scene_modifiee_apres_jugement_refusee(tmp_path, monkeypatch):
    # 3e critique ChatGPT P1-1 : la scene retouchee apres le jury ne se publie jamais ; on rejuge et on le dit
    r, cand, montree = _racine(tmp_path)
    scene = r / "sandbox" / "workspace" / "rejeu_legacy" / "fiche_x.md"
    scene.write_text(montree + "\nretouche apres jugement\n", encoding="utf-8")
    appels = []
    monkeypatch.setattr(W, "promouvoir_candidat", lambda *a, **k: appels.append(1) or {"statut": "JURY_REFUSE"})
    res = W.rejouer_jury_legacy(r, "fiche_x.md", candidat=cand, publier=True)
    assert res.get("montree") is not True, res
    assert W.MARQUE_LEGACY in (r / "docs" / "veilles" / "fiche_x.md").read_text(encoding="utf-8")


def _rejuge(tmp_path, monkeypatch, **kw):
    r, cand, _m = _racine(tmp_path, **kw)
    vus = []

    def promouvoir(c, **k):
        vus.append(c)
        (Path(k["docs_dir"]) / "fiche_x.md").write_text("rejugee\n", encoding="utf-8")
        return {"statut": "PROMUE", "raison": "ok"}
    monkeypatch.setattr(W, "promouvoir_candidat", promouvoir)
    return W.rejouer_jury_legacy(r, "fiche_x.md", candidat=cand, publier=True), vus


def test_autre_candidat_rejuge_et_le_dit(tmp_path, monkeypatch):
    res, vus = _rejuge(tmp_path, monkeypatch, candidat_journal="autre__organe.md")
    assert vus and res["etat"] == "REJUGEE_PUBLIEE" and res["montree"] is False


def test_candidat_modifie_depuis_rejuge(tmp_path, monkeypatch):
    res, vus = _rejuge(tmp_path, monkeypatch, modifie_apres=True)
    assert vus and res["montree"] is False
