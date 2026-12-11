"""NR 06/12 (decision owner « Incertain -> grand modele ») : `forge_veille_redigerer --rouvrir a,b` revise les
dispositions terminales par rouvrir_veille (geste de l'organe), une veille par identifiant, et dit ce qui n'a pas
rouvert."""
from nokido_agent.app import forge_watch_agent as W
from nokido_agent.tools import forge_veille_redigerer as R


class _Conn:
    def close(self):
        self.ferme = True


def test_rouvrir_appelle_l_organe_pour_chaque_veille(monkeypatch, capsys):
    vus = []
    conn = _Conn()
    monkeypatch.setattr(W, "_get_conn", lambda: conn)
    monkeypatch.setattr(W, "rouvrir_veille",
                        lambda c, j: vus.append(j) or {"statut": "ROUVERTE" if j == "wj_a" else "ILLISIBLE",
                                                        "job_id": j})
    assert R.main(["--rouvrir", "wj_a, wj_b,"]) == 0
    assert vus == ["wj_a", "wj_b"] and conn.ferme
    sortie = capsys.readouterr().out
    assert "NON" in sortie and "wj_b" in sortie and "'ROUVERTE': 1" in sortie
