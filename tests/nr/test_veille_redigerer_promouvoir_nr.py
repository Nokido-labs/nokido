"""NR 02/12 : le lanceur de l'organe (tools/forge_veille_redigerer.py) n'exposait pas la PROMOTION -- les candidats
s'accumulaient dans docs/veilles/candidats sans qu'aucune veille ne quitte `ingere_non_digere`. `--promouvoir` appelle
promouvoir_candidat avec la surface de l'ORGANE (seule autorisee), sur le candidat le plus recent de chaque brouillon,
et dit le statut de chacun ; la decision reste celle de promouvoir_candidat (aucun passage `completed` ici)."""
import importlib.util
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("forge_veille_redigerer_nr", RACINE / "tools" / "forge_veille_redigerer.py")
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)
W = sys.modules.get("nokido_agent.app.forge_watch_agent")


def test_un_seul_candidat_par_veille_le_plus_recent(tmp_path, monkeypatch, capsys):
    """Paye le 02/12 (7de4952bb) : candidats du 01/12 ET du 02/12 d'une meme veille -> 2 fiches promues en double.
    Regroupement par identifiant de veille (wj_...), le plus recent seulement."""
    import os
    import time

    ca = tmp_path / "docs" / "veilles" / "candidats"
    ca.mkdir(parents=True)
    # 05/12 soir : candidats __organe (un __deterministe n'est jamais promouvable seul, ecarte avant la limite)
    vieux = ca / "brouillon_wj_aa11_t_2026-12-01__organe.md"
    neuf = ca / "brouillon_wj_aa11_t_2026-12-02__organe.md"
    vieux.write_text("x", encoding="utf-8")
    neuf.write_text("y", encoding="utf-8")
    t = time.time()
    os.utime(vieux, (t - 100, t - 100))
    vus = []
    monkeypatch.setattr(W, "promouvoir_candidat",
                        lambda c, *, surface, **k: vus.append(Path(c).name) or {"statut": "PROMUE"})
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(L, "_veilles_a_digerer", lambda: None)
    assert L.main(["--promouvoir"]) == 0
    assert vus == [neuf.name]


def test_veille_deja_digeree_ne_consomme_pas_la_limite(tmp_path, monkeypatch, capsys):
    """NR 03/12 : --limite prenait les candidats les plus ANCIENS, ceux de veilles deja promues (DEJA_PROMUE) ;
    la promotion des nouveaux ne venait jamais. Une veille qui n'est plus `ingere_non_digere` est ecartee en le
    disant ; statut illisible = aucun filtre, dit aussi (jamais un ecart silencieux)."""
    import os
    import time

    ca = tmp_path / "docs" / "veilles" / "candidats"
    ca.mkdir(parents=True)
    t = time.time()
    for i, jid in enumerate(("wj_d1", "wj_d2", "wj_n1")):
        p = ca / f"brouillon_{jid}_t_2026-12-02__organe.md"
        p.write_text(jid, encoding="utf-8")
        os.utime(p, (t - 100 + i, t - 100 + i))
    vus = []
    monkeypatch.setattr(W, "promouvoir_candidat",
                        lambda c, *, surface, **k: vus.append(Path(c).name) or {"statut": "PROMUE"})
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(L, "_veilles_a_digerer", lambda: {"wj_n1"})
    assert L.main(["--promouvoir", "--limite", "1"]) == 0
    assert vus == ["brouillon_wj_n1_t_2026-12-02__organe.md"]
    assert "deja digerees : 2" in capsys.readouterr().out


def test_promouvoir_appelle_l_organe_avec_sa_surface(tmp_path, monkeypatch, capsys):
    ca = tmp_path / "docs" / "veilles" / "candidats"
    ca.mkdir(parents=True)
    (ca / "brouillon_wj_a_t__organe.md").write_text("x", encoding="utf-8")
    (ca / "brouillon_wj_b_t__organe.md").write_text("y", encoding="utf-8")
    vus = []

    def faux(candidat, *, surface, **k):
        vus.append((Path(candidat).name, surface))
        return {"ok": False, "statut": "INCOMPLET", "raison": "test"}

    monkeypatch.setattr(W, "promouvoir_candidat", faux)
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(L, "_veilles_a_digerer", lambda: None)
    assert L.main(["--promouvoir"]) == 0
    assert sorted(vus) == [("brouillon_wj_a_t__organe.md", W.SURFACE_ORGANE_VEILLE),
                           ("brouillon_wj_b_t__organe.md", W.SURFACE_ORGANE_VEILLE)]
    assert "BILAN promotion" in capsys.readouterr().out
