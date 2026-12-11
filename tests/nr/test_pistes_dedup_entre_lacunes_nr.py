"""NR 06/12 (RETENTION_ZERO x2 : job_0ea4c953cfab) : la soif a lance les MEMES 4 pistes en veille a 17 h 30 puis a
17 h 45 (wj_024ff76509 / wj_e897147a97 ...) pour la lacune f31b54584d5a425c. Son historique ne garde que le lancement
de 17 h 45 (job_b61ad321bc6e) : celui de 17 h 30 a ete PERDU (ecriture concurrente), refractaire et budget n'ont donc
rien vu. Un theme deja lance en 24 h -- d'apres l'historique de TOUTES les lacunes ET d'apres watch_jobs, source de
verite qui survit a une ecriture perdue -- est refuse et DIT."""
from nokido_agent.app import forge_epistemic_veille as ev


def _lacune():
    return {"etat": sorted(ev.ACTIVES)[0], "remesures_sans_effet": 99, "instrument": "banc", "historique": []}


def _commun(monkeypatch, etat, recents=()):
    monkeypatch.setattr(ev, "lire_lacunes", lambda: etat)
    monkeypatch.setattr(ev, "_ecrire_lacunes", lambda d: None)
    monkeypatch.setattr(ev, "pistes_pour_lacune", lambda lac: ["piste A", "piste B"])
    monkeypatch.setattr(ev, "corps_sous_tension", lambda: (False, ""))
    monkeypatch.setattr(ev, "theme_autorise", lambda t: (True, ""))
    monkeypatch.setattr(ev, "_themes_veilles_recentes", lambda t: dict(recents))


def test_une_piste_deja_en_veille_n_est_pas_relancee_meme_si_l_historique_l_a_perdue(monkeypatch):
    etat = {"L1": _lacune()}
    _commun(monkeypatch, etat, recents={"piste A": "wj_024ff76509"})
    crees = []
    r = ev.lancer_pistes("L1", creer=lambda theme, urls=None: crees.append(theme) or "wj_x", maintenant=1000.0)
    assert crees == ["piste B"]
    assert r["refusees"] == [{"theme": "piste A", "motif": "DEJA_LANCEE_24H (wj_024ff76509)"}]


def test_une_piste_deja_lancee_par_une_autre_lacune_n_est_pas_relancee(monkeypatch):
    etat = {"L1": _lacune(), "L2": _lacune()}
    _commun(monkeypatch, etat)
    crees = []

    def creer(theme, urls=None):
        crees.append(theme)
        return "wj_%d" % len(crees)

    r1 = ev.lancer_pistes("L1", creer=creer, maintenant=1000.0)
    r2 = ev.lancer_pistes("L2", creer=creer, maintenant=1900.0)
    assert r1["lancees"] == 2
    assert crees == ["piste A", "piste B"], "le meme theme ne repart pas en veille dans les 24 h"
    assert r2["lancees"] == 0
    assert {x["theme"] for x in r2["refusees"]} == {"piste A", "piste B"}
    assert all("L1" in x["motif"] for x in r2["refusees"])
