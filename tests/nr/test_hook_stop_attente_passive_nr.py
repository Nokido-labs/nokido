"""NR -- un tour ne se termine plus sur une ATTENTE PASSIVE (consigne owner 09/10, 13/10, 14/10 ; 3e recidive).

Les cas « bloque » sont les fins de tour REELLES de la nuit du 13 au 14/10, recopiees mot pour mot dans leur partie
fautive. Les cas « laisse passer » sont des rendus de main legitimes : geste owner, decision qui lui revient,
question posee. Le dernier test passe par le point d'entree REEL (`__main__`, stdin JSON, transcript sur disque).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import hook_stop_attente_passive as H  # noqa: E402

FAUTIFS = [
    "Le parcours paquet complet (`job_41abcef736dd`) tourne toujours ; je reprends dès son verdict.",
    "La mesure locale tourne encore (je serai prévenu à la fin). Voici le point sur ce qui dépend de toi.",
    "En attendant le verdict, rien d'autre à signaler.",
]
LEGITIMES = [
    "Le job tourne toujours. Il te reste à coller le secret puis cliquer « Add webhook ».",
    "La CI tourne encore ; le choix entre les deux options te revient.",
    "Le job tourne toujours. Je l'applique ?",
    "Lot clos, commits 21e1f907b et ca3e85314 ; aucun job en cours.",
]


@pytest.mark.timeout(60)
@pytest.mark.parametrize("texte", FAUTIFS)
def test_une_attente_passive_bloque_la_fin_du_tour(texte):
    raison = H.decider(texte, deja_relance=False)
    assert raison and "backlog" in raison


@pytest.mark.timeout(60)
@pytest.mark.parametrize("texte", LEGITIMES)
def test_un_rendu_de_main_legitime_passe(texte):
    assert H.decider(texte, deja_relance=False) is None


def test_jamais_de_boucle_une_seule_relance():
    assert H.decider(FAUTIFS[0], deja_relance=True) is None


def _transcript(tmp_path, owner, agent):
    lignes = [
        {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": owner}]}},
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": agent}]}},
        {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]}},
    ]
    p = tmp_path / "t.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in lignes), encoding="utf-8")
    return p


def _env_isole(tmp_path, monitors=None, rc=()):
    """Etat du garde anti-polling ISOLE : jamais le gate_state.json vivant (un Monitor arme ailleurs rendrait muet)."""
    import os
    etat = tmp_path / "gate_state.json"
    jobs = tmp_path / "jobs"
    jobs.mkdir(exist_ok=True)
    if monitors is not None:
        etat.write_text(json.dumps({"monitors": monitors}), encoding="utf-8")
    for jid in rc:
        (jobs / ("%s.rc" % jid)).write_text("0", encoding="utf-8")
    # job_watch_etat absent -> barriere inactive, sauf ce que le test eprouve
    job_watch = tmp_path / "job_watch_etat.json"
    return dict(os.environ, NOKIDO_GATE_ETAT=str(etat), NOKIDO_GATE_JOBS=str(jobs),
                NOKIDO_JOB_WATCH_ETAT=str(job_watch))

@pytest.mark.timeout(60)
def test_point_d_entree_reel_bloque_et_journalise(tmp_path, monkeypatch):
    t = _transcript(tmp_path, "ok fait, vérifie", FAUTIFS[0])
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "hook_stop_attente_passive.py")],
                       input=json.dumps({"transcript_path": str(t), "stop_hook_active": False}),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                       env=_env_isole(tmp_path))
    assert r.returncode == 0
    assert json.loads(r.stdout)["decision"] == "block"

@pytest.mark.timeout(60)
def test_la_raison_arrive_intacte_quel_que_soit_l_encodage_du_tube(tmp_path):
    """Mesure du 14/10, premier tir reel : « » arrivaient en U+FFFD. Sous Windows, stdout d'un tube est en cp1252 ;
    Claude Code lit de l'UTF-8. On lit donc les OCTETS : un JSON en ASCII pur passe quel que soit l'encodage."""
    t = _transcript(tmp_path, "ok fait, vérifie", FAUTIFS[0])
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "hook_stop_attente_passive.py")],
                       input=json.dumps({"transcript_path": str(t), "stop_hook_active": False}).encode("utf-8"),
                       capture_output=True, timeout=30, env=_env_isole(tmp_path))
    assert r.returncode == 0
    brut = r.stdout.decode("ascii")             # UnicodeDecodeError = un octet non ASCII est parti dans le tube
    assert "«" in json.loads(brut)["reason"]


def test_l_ancien_tour_ne_contamine_pas_le_dernier(tmp_path):
    """Une parole de l'owner en BLOCS remet le compteur a zero : seul le dernier message de l'agent est juge."""
    lignes = [
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": FAUTIFS[0]}]}},
        {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": "continue"}]}},
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": LEGITIMES[3]}]}},
    ]
    p = tmp_path / "t.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in lignes), encoding="utf-8")
    assert H.decider(H.dernier_message(p), deja_relance=False) is None


# Owner 1/11 (quota : 20 % consommes, chaque relance re-facture tout le contexte) : un Monitor ARME reveillera le
# tour au verdict -- forcer un tour de plus pendant qu'il veille ne fait que payer l'historique une fois de plus.
def _lancer(tmp_path, env):
    t = _transcript(tmp_path, "go", FAUTIFS[0])
    return subprocess.run([sys.executable, str(ROOT / "tools" / "hook_stop_attente_passive.py")],
                          input=json.dumps({"transcript_path": str(t), "stop_hook_active": False}),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, env=env)


def test_muet_quand_un_monitor_est_arme_sur_un_job_en_vol(tmp_path):
    import time
    r = _lancer(tmp_path, _env_isole(tmp_path, monitors={"job_en_vol": time.time() + 600}))
    assert r.returncode == 0
    assert r.stdout.strip() == "", r.stdout


def test_relance_si_le_monitor_a_expire_ou_si_le_job_est_fini(tmp_path):
    import time
    expire = _lancer(tmp_path, _env_isole(tmp_path, monitors={"job_vieux": time.time() - 5}))
    assert json.loads(expire.stdout)["decision"] == "block"
    fini = _lancer(tmp_path, _env_isole(tmp_path, monitors={"job_fini": time.time() + 600}, rc=["job_fini"]))
    assert json.loads(fini.stdout)["decision"] == "block"


def test_etat_illisible_ne_rend_pas_muet(tmp_path):
    """UNKNOWN n'est pas OUI : un gate_state corrompu ne prouve aucun Monitor arme -> le rappel reste."""
    env = _env_isole(tmp_path)
    (tmp_path / "gate_state.json").write_text("{pas du json", encoding="utf-8")
    assert json.loads(_lancer(tmp_path, env).stdout)["decision"] == "block"
