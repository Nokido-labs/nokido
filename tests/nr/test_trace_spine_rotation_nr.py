"""NR 04/12 (choix owner, libérer C:) : sandbox/trace_spine.jsonl atteignait 5,3 Go et grossissait (aucune rotation).
`ecrire` archive le journal au-delà du plafond en `<stem>.<horodatage>.jsonl` -- forme déjà relue par `relire`
(glob stem.*.jsonl) : la rotation ne rend aucune trace invisible. Rien n'est perdu ni supprimé."""
import json

from nokido_agent.app import forge_trace_spine as S


def test_rotation_au_dela_du_plafond(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "PLAFOND_JOURNAL_OCTETS", 2_000)
    monkeypatch.setattr(S, "_ROTATION_TOUS_LES", 1)
    j = tmp_path / "trace_spine.jsonl"
    for i in range(200):
        assert S.ecrire({"producteur": "nr", "i": i, "bourre": "x" * 40}, journal=j)
    archives = sorted(tmp_path.glob("trace_spine.*.jsonl"))
    assert archives, "aucune archive : pas de rotation"
    assert j.stat().st_size <= 2_000 + 200
    lignes = sum(1 for f in archives + [j] for _ in open(f, encoding="utf-8"))
    assert lignes == 200, lignes  # rien de perdu
    assert all(json.loads(open(f, encoding="utf-8").readline())["producteur"] == "nr" for f in archives)
