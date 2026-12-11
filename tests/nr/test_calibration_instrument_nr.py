"""NR 07/12 : l'instrument de calibration du tri mesurait faux (job_74a94e58644f, 20 calibrations).

1. Strate toujours `?/?` : la regex attendait « score deterministe NN/100 » ; le motif reel de disposition s'ecrit
   « tri deterministe : score 85/100, triage pertinence_incertaine (...) » ou « tri deterministe : triage sans escalade ».
2. Juges = `_GRANDS_REDACTION` (chaine gratuite servie en PETIT modele, mesure 06/12) : 11/20 ILLISIBLE (juge 1 sans
   JSON, juge 2 sans fragment cite). Les juges sont ceux du jury (`_JURY_GRANDS` : Claude / Gemini, familles
   disjointes), comme le veut la decision « juge = grand modele, palier L »."""
# pylint: disable=protected-access  # NR : il teste justement les fonctions privees de l'organe
from nokido_agent.app import forge_watch_agent as wa


def test_strate_lit_le_motif_reel():
    assert wa._strate_calibration(
        "tri deterministe : score 85/100, triage pertinence_incertaine (brouillon_wj_3d66.md)") == "80-100/pertinence_incertaine"
    assert wa._strate_calibration("tri deterministe : score 58/100, triage hors_sujet (b.md)") == "40-59/hors_sujet"
    assert wa._strate_calibration("tri deterministe : triage sans escalade (brouillon_wj_9b.md)") == "?/sans"
    assert wa._strate_calibration(None) == "?/?"


def test_rouvrir_une_veille_deja_rouverte_n_est_pas_illisible(tmp_path):
    """07/12 : 36/66 reouvertures rendaient ILLISIBLE (FileNotFound wj_X.json) alors que la disposition etait deja
    archivee wj_X.rouverte_<ts>.json -- un etat CONNU, pas une source muette (UNKNOWN != NO)."""
    d = tmp_path / "docs" / "veilles" / wa.ZONE_CANDIDATS / wa._REP_DISPOSITIONS
    d.mkdir(parents=True)
    (d / "wj_x.rouverte_1796593163.json").write_text('{"statut": "ecartee_par_tri"}', encoding="utf-8")
    r = wa.rouvrir_veille(None, "wj_x", racine=tmp_path)
    assert r["statut"] == "DEJA_ROUVERTE" and r["archive"] == "wj_x.rouverte_1796593163.json"
    assert wa.rouvrir_veille(None, "wj_absente", racine=tmp_path)["statut"] == "ILLISIBLE"


def test_juges_de_calibration_sont_ceux_du_jury(monkeypatch):
    vus = []
    monkeypatch.setattr(wa, "_llm_grand_modele", lambda prompt, *, fournisseurs, **kw: vus.append(tuple(fournisseurs)) or "[]")
    monkeypatch.setattr(wa, "_reveiller_relais_jures", lambda: "OK")
    juges = wa._juges_calibration_defaut()
    for j in juges:
        j("p")
    assert vus == [tuple(f) for f in wa._JURY_GRANDS]
    assert vus[0][0] == "claude_cli" and vus[1][0] == "gemini_cli"
