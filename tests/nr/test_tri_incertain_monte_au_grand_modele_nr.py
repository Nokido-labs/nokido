"""NR 06/12 (decision owner « Incertain -> grand modele ») : une veille triee `pertinence_incertaine` part en analyse
par le grand modele comme une veille admise. Mesure job_c60641b860b2 : 63 veilles bloquees dans la bande 0,52-0,585
(mediane 0,554), aucune escaladee, presque toutes au coeur de Nokido. Le seuil hors sujet reste ; le jury refuse deja
une fiche dont les affirmations ne sont pas soutenues par la matiere."""
import os
import sqlite3
import time

from nokido_agent.app import forge_watch_agent as W


def _brouillon(tmp_path, jid="wj_0000000001"):
    rep = tmp_path / "docs" / "veilles" / "brouillons"
    rep.mkdir(parents=True)
    br = rep / f"brouillon_{jid}_theme_2026-12-06.md"
    br.write_text("# brouillon\n`chunks_lus=12`\nmatiere\n", encoding="utf-8")
    return br


def test_un_tri_incertain_attend_l_analyse_au_lieu_d_etre_ecarte(tmp_path):
    br = _brouillon(tmp_path)
    cand = tmp_path / "docs" / "veilles" / "candidats"
    cand.mkdir(parents=True)
    det = cand / f"{br.stem}__deterministe.md"
    det.write_text("valeur: EXPERIENCE\n- triage pertinence_incertaine (cos moyen 0.554)\n", encoding="utf-8")
    t = time.time() + 5
    os.utime(det, (t, t))
    assert W._etat_analyse(cand, br) == "ANALYSE_ATTENDUE"


def test_la_vague_escalade_un_tri_incertain(tmp_path):
    _brouillon(tmp_path)
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT)")
    conn.execute("INSERT INTO watch_jobs VALUES ('wj_0000000001','theme neutre','ingere_non_digere','2026-12-06')")
    appels = []

    def det(br, racine=None, timeout=300):
        return {"statut": "CANDIDAT", "triage": "pertinence_incertaine", "candidat": "c.md"}

    def esc(br, racine=None, timeout=300):
        appels.append(br.name)
        return {"statut": "CANDIDAT", "candidat": "organe.md"}

    r = W.vague_candidats(conn, racine=tmp_path, candidat_fn=det, escalade_fn=esc)
    assert appels, "une veille incertaine doit monter au grand modele"
    assert r["resultats"][0]["escalade"]["statut"] == "CANDIDAT"


def test_le_hors_sujet_reste_ecarte(tmp_path):
    br = _brouillon(tmp_path)
    cand = tmp_path / "docs" / "veilles" / "candidats"
    cand.mkdir(parents=True)
    det = cand / f"{br.stem}__deterministe.md"
    det.write_text("valeur: A_ECARTER\n- triage hors_sujet\n", encoding="utf-8")
    t = time.time() + 5
    os.utime(det, (t, t))
    assert W._etat_analyse(cand, br) == "ECARTE_PAR_TRI"
