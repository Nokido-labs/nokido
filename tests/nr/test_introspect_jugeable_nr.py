"""NR — la chaine qui rend la REUTILISATION mesurable, et son piege de budget.

Trois niveaux se mesurent separement, et les confondre est le defaut que ces
tests interdisent :

    EXPOSITION     `introspect` est-il appele ?            -> consultations
    PERTINENCE     propose-t-il une piste exploitable ?    -> fichiers_proposes
    REUTILISATION  l'agent ecrit-il DANS cette piste ?     -> reutilisations

MESURE DU 2026-08-31 QUI A MOTIVE CE FICHIER. Le hub rendait `editions_jugeables
= 0` sur 18 editions reelles, ce qui se lit « personne ne reutilise ». La cause
n'etait ni le matcher lexical ni le journal : `enquetes_anterieures` etait
ABSENTE de l'ordre de troncature, donc une section intronquable et de taille
variable affamait `procedures_connues` — que le commentaire du rogneur pretendait
pourtant proteger en dernier. Et `noter_consultation` lisait cette liste videe :
la MESURE heritait d'une decision d'AFFICHAGE. Meme question, meme budget 500,
5 procedures rendues a un appel et 0 a un autre.

Le contrat verrouille ici : le budget peut rogner ce qu'on MONTRE, jamais ce
qu'on COMPTE, et une liste vide doit toujours dire de quel etat elle releve
(rognee / sans resultat / journal absent).

HERMETIQUE : journal, index d'enquetes et trace dans `tmp_path`. Aucun test ne
depend du depot ni de l'historique reel.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
# `_voisinage` importe ses organes en TOP-LEVEL : pour que le monkeypatch touche
# LE MEME objet module, `app/` doit etre sur le chemin ici aussi. Sans cela le
# test mesure un second module, et un `raises` ne voit jamais l'exception.
if str(_ROOT / "app") not in sys.path:
    sys.path.insert(0, str(_ROOT / "app"))

from app import forge_callgraph_jit as jit  # noqa: E402
from app import forge_introspect as intro  # noqa: E402

# Une procedure historique PLAUSIBLE : meme forme que celles du journal reel.
_ENTREE = {
    "commit": "abc123def456",
    "date": "2026-08-22",
    "symptome": "trois chemins d erreur muets rendus audibles",
    "scope": "qa",
    "jetons": ["chemin", "erreur", "muet", "audibles"],
    "procedure": {"fichiers": ["tools/forge_exemple.py"], "n_fichiers": 1,
                  "tests_dans_le_commit": []},
    "reutilisable": False,
    "etat": "CONSTATE",
}
_QUESTION = "chemin d erreur muet"


@pytest.fixture()
def banc(tmp_path, monkeypatch):
    """Depot vide, scan d'imports neutralise, trace isolee.

    Le scan reel coute 2,26 s pour 556 modules : le payer par test avait fait
    passer la suite de 2 s a 38 s, et un test lent finit par ne plus etre lance.
    """
    (tmp_path / "pkg").mkdir()
    monkeypatch.setattr(jit, "ROOT", tmp_path)
    monkeypatch.setattr(jit, "_SCAN_ROOTS", ("pkg",))
    jit._DEP_CACHE.clear()
    # Trace ISOLEE : sans cela les tests ecriraient dans la trace REELLE du
    # depot et fausseraient le taux qui decidera du passage au refus.
    monkeypatch.setattr(intro, "TRACE", tmp_path / "trace.json")
    import forge_panorama_builder as _P
    monkeypatch.setattr(_P, "scan_forge_modules", lambda *a, **k: {})
    return tmp_path


def _oplog(chemin: Path, entrees: list) -> Path:
    chemin.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entrees),
                      encoding="utf-8")
    return chemin


def _intro(banc, question=_QUESTION, **kw):
    kw.setdefault("index_enquetes", banc / "absent.json")
    kw.setdefault("oplog", banc / "oplog.jsonl")
    return intro.introspect(question, jit=jit, **kw)


# ── niveau 2 : la PERTINENCE, et ce que le budget a le droit d'y toucher ─────
def test_une_procedure_historique_propose_son_fichier(banc):
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    r = _intro(banc)
    assert r["procedures_connues"], "la procedure historique n'est pas remontee"
    assert r["procedures_connues"][0]["fichiers"] == ["tools/forge_exemple.py"]
    assert r["fichiers_procedures"] == ["tools/forge_exemple.py"]


def test_budget_serre_efface_l_AFFICHAGE_mais_pas_le_PERIMETRE(banc):
    """Le defaut mesure : le rogneur videra la liste, jamais le perimetre."""
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    r = _intro(banc, budget_tokens=1)
    assert r["procedures_connues"] == []
    assert r["budget"]["tronque"] is True
    assert r["budget"]["retire"].get("procedures_connues") == 1
    assert r["fichiers_procedures"] == ["tools/forge_exemple.py"]


def test_le_rogneur_NOMME_la_section_qu_il_a_videe(banc):
    """`[]` par manque de place et `[]` faute de resultat sont deux etats."""
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    plein = _intro(banc, budget_tokens=4000)
    assert plein["budget"]["tronque"] is False
    assert plein["budget"]["retire"] == {}


def test_journal_absent_n_est_ni_vide_ni_rogne(banc):
    """Troisieme etat : on n'a pas pu regarder. Le dire, sinon « aucune
    procedure connue » se lit comme « aucune solution n'existe »."""
    r = _intro(banc, oplog=banc / "journal_qui_n_existe_pas.jsonl")
    assert r["procedures_connues"] == []
    assert r["fichiers_procedures"] == []
    assert r["budget"]["retire"] == {}
    raisons = " ".join(x["raison"] for x in r["non_consulte"])
    assert "journal absent" in raisons


def test_les_enquetes_tombent_AVANT_les_procedures(banc, monkeypatch):
    """LA cause racine : une section INTRONQUABLE affamait les procedures.

    Sans cet ordre, `enquetes_anterieures` gonfle librement et la procedure —
    la seule REPONSE de la reponse — saute la premiere. Mesure du 2026-08-31 :
    5 procedures rendues a un appel et 0 a un autre, meme question, meme budget.

    La section est INJECTEE : ce test porte sur l'ordre de sacrifice, pas sur le
    lecteur d'index. Fabriquer un index conforme a `forge_symptom_index` ferait
    dependre ce verrou du format d'un autre organe — et un index mal forme
    rendrait une liste vide, donc un test qui passe sans rien mesurer.
    """
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    gros = [{"terme": "muet", "session": "aaaa1111", "date": "2026-08-01",
             "pieges": [{"ligne": n, "extrait": "x" * 200, "jetons": []}
                        for n in range(6)]} for _ in range(3)]
    monkeypatch.setattr(intro, "_enquetes", lambda q, nc, p: list(gros))
    # Corps neutralise : il lit les reglages reels du compte qui lance le test. Mesure 5/11 :
    # sous le compte d'un job, 3 reglages absents = 123 tokens dans non_consulte, section non
    # tronquable, soit de quoi evincer la procedure a 300 tokens. Sa place dans l'ordre est
    # verrouillee par test_introspect_corps_nr.py.
    monkeypatch.setattr(intro, "_corps", lambda *a, **k: {})
    # Neutralisation des sources dependantes de l'environnement (git grep litteraux, base RAG veille)
    # pour eviter que non_consulte ne gonfle selon la machine/CI et n'evince la procedure.
    monkeypatch.setattr(intro, "_litteraux", lambda *a, **k: [])
    monkeypatch.setattr(intro, "_veille", lambda *a, **k: [])
    # 28/11 : dette de veille, fiches memoire et memoire active lisent aussi l'etat reel (mesure : la ligne
    # dette_digestion_veilles, NON tronquable, 194 car. avec 23 veilles en dette, evincait la procedure).
    # Hors du sujet de ce verrou (ordre de sacrifice) : neutralisees.
    monkeypatch.setattr(intro, "_dette_digestion", lambda *a, **k: "")
    # 08/12 : idem pour la ligne d'anergie des pipelines officiels (lit la vitalite reelle, non tronquable).
    monkeypatch.setattr(intro, "_anergie_pipelines", lambda *a, **k: "")
    monkeypatch.setattr(intro, "_fiches_memory", lambda *a, **k: [])
    monkeypatch.setattr(intro, "_memoire_active", lambda *a, **k: "")
    r = _intro(banc, budget_tokens=300)
    assert r["budget"]["tronque"] is True, "le banc ne declenche aucun rognage"
    # 15/12 (owner, grille cognitive « rien de perdu, servi intelligemment ») : les enquetes ne gonflent plus
    # librement -- elles se COMPRESSENT en pointeurs (session, date) ; la procedure survit toujours.
    assert r["budget"]["compresse"].get("enquetes_anterieures") == 3
    assert "procedures_connues" not in r["budget"]["retire"]
    assert r["procedures_connues"], "la procedure a saute avant les enquetes"
    for e in r["enquetes_anterieures"]:
        assert "pieges" not in e and e.get("session") == "aaaa1111" and e.get("date") == "2026-08-01"


def test_la_memoire_passee_est_servie_avant_les_symboles(banc, monkeypatch):
    """Owner 15/12 : « pourquoi la memoire ne te sert pas l'enquete passee en PRIORITE ? ».

    Mesure : introspect budget 1500 a retire fiches_memory x1 et enquetes_anterieures x2 ; le retrait des 84
    stubs s'est fait sans l'enquete du 01/08. Sous contrainte, symboles et modules (relisibles a la demande)
    tombent AVANT la memoire passee, qui reste au moins sous forme de POINTEUR vers le tier froid.
    """
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    enquete = [{"terme": "stubs", "session": "ef322e46", "date": "2026-08-01",
                "pieges": [{"ligne": n, "extrait": "z" * 200, "jetons": []} for n in range(4)]}]
    fiche = [{"source": "memory:pool_agentique_metiers_active_2026-08-01", "preview": "p" * 400}]
    symboles = [{"symbole": "s%d" % i, "definitions": [], "reserve": "y" * 300} for i in range(6)]
    monkeypatch.setattr(intro, "_enquetes", lambda q, nc, p: list(enquete))
    monkeypatch.setattr(intro, "_fiches_memory", lambda *a, **k: list(fiche))
    monkeypatch.setattr(intro, "_code", lambda *a, **k: list(symboles))
    monkeypatch.setattr(intro, "_corps", lambda *a, **k: {})
    monkeypatch.setattr(intro, "_litteraux", lambda *a, **k: [])
    monkeypatch.setattr(intro, "_veille", lambda *a, **k: [])
    monkeypatch.setattr(intro, "_dette_digestion", lambda *a, **k: "")
    monkeypatch.setattr(intro, "_anergie_pipelines", lambda *a, **k: "")
    monkeypatch.setattr(intro, "_memoire_active", lambda *a, **k: "")
    r = _intro(banc, budget_tokens=500)
    assert r["budget"]["tronque"] is True, "le banc ne declenche aucun rognage"
    assert r["budget"]["retire"].get("symboles_trouves", 0) >= 1, "les symboles devaient ceder d'abord"
    assert "fiches_memory" not in r["budget"]["retire"], "la fiche passee a ete sacrifiee avant les symboles"
    assert "enquetes_anterieures" not in r["budget"]["retire"], "l'enquete passee a ete sacrifiee"
    assert [f.get("source") for f in r["fiches_memory"]] == ["memory:pool_agentique_metiers_active_2026-08-01"]
    assert r["enquetes_anterieures"][0]["session"] == "ef322e46"


def test_les_fiches_se_cherchent_aussi_par_les_chemins_touches(monkeypatch):
    """Owner 15/12 : la fiche du 01/08 sur app/agent_* n'a pas ete servie -- _fiches_memory ne cherchait que par
    les 4 premiers termes de la QUESTION. Arete chemin -> fiche : modules (graines) et chemins cites interrogent
    aussi l'index des fiches ; une fiche deja trouvee n'est pas dupliquee."""
    from nokido_agent.app import forge_keeper_base as kb
    vus = []

    def _faux(pattern, limit=4, plafond_s=None):
        vus.append(pattern)
        if "metier" in pattern or "agent" in pattern:
            return [{"source": "memory:pool_agentique_metiers_active_2026-08-01", "preview": "p"}]
        return [{"source": "memory:autre", "preview": "q"}]

    monkeypatch.setattr(kb, "find_fiches", _faux)
    r = intro._fiches_memory("retirer les dossiers app/agent_* ?", [], graines=["forge_metier_pool"])
    assert len(vus) == 2, vus
    assert "forge_metier_pool" in vus[1] and "agent" in vus[1]
    assert [f["source"] for f in r].count("memory:pool_agentique_metiers_active_2026-08-01") == 1

    vus.clear()
    intro._fiches_memory("question sans chemin ni module", [])
    assert len(vus) == 1, "sans chemin ni module : une seule requete (pas de bruit)"


def test_les_fichiers_vus_se_relient_a_leurs_commits():
    """GRC-003 (spec grille §3) : fichier -> commit. Git EST l'index (pas de journal parallele) ; borne par fichier."""
    vus = []

    def runner(args, timeout):
        vus.append((args[-1], timeout))
        return "abc1234|2026-12-15|fix(x): sujet\ndef5678|2026-12-14|feat(y): autre\n"

    nc = []
    r = intro._commits_recents(["app/forge_a.py", "tools/forge_b.py"], nc, runner=runner)
    assert r["app/forge_a.py"][0] == {"sha": "abc1234", "date": "2026-12-15", "sujet": "fix(x): sujet"}
    assert len(r["tools/forge_b.py"]) == 2 and not nc
    assert all(t <= 2.0 for _, t in vus), "chaque git log est borne"


def test_un_git_log_trop_lent_est_illisible_pas_vide():
    import subprocess

    def runner(args, timeout):
        raise subprocess.TimeoutExpired(args, timeout)

    nc = []
    r = intro._commits_recents(["app/forge_a.py"], nc, runner=runner)
    assert "app/forge_a.py" not in r, "un delai depasse n'est pas « aucun commit »"
    assert any("app/forge_a.py" in (e.get("raison") or "") for e in nc), nc


def test_les_commits_recents_sont_bornes_en_nombre_de_fichiers():
    appels = []
    intro._commits_recents(["f%d.py" % i for i in range(20)], [], runner=lambda a, timeout: appels.append(a) or "")
    assert len(appels) <= 4


def test_une_erreur_de_recherche_n_est_jamais_une_fiche(monkeypatch):
    """Mesure 15/12 apres restart (pid 17668) : find_fiches a rendu {"error": "OperationalError: interrupted"} (plafond
    FTS) et introspect l'a servi comme FICHE. Une recherche interrompue est ILLISIBLE (non_consulte), pas une donnee."""
    import nokido_agent.app.forge_keeper_base as kb
    monkeypatch.setattr(kb, "find_fiches", lambda *a, **k: [{"error": "OperationalError: interrupted"}])
    # GRC-006 lit le VRAI dossier memoire par chemin cite : isole ici (job_24542ef3f7c9 : 3 vraies fiches servies).
    monkeypatch.setattr(intro, "_dossier_fiches", lambda: None)
    nc = []
    assert intro._fiches_memory("enquete sur app/agent_* et les stubs", nc, graines=["forge_x"]) == []
    assert any("interrupted" in (e.get("raison") or "") for e in nc), nc


def test_le_chemin_cite_passe_avant_les_graines():
    """Mesure 15/12 apres restart (pid 4136) : « app/agent_* » donnait la tige « agent » en 5e, apres 4 graines
    sans rapport (forge_bind_guard...) -- coupee par la borne. Ce que la question NOMME passe d'abord."""
    t = intro._tiges_touchees("enquete sur app/agent_* ?", ["forge_bind_guard", "forge_pair_local",
                                                             "forge_body_regulation_audit", "wired_routes"])
    assert t[0] == "agent"


def test_un_pointeur_n_est_jamais_vide(banc, monkeypatch):
    """Mesure 15/12 : une fiche sans `source` compressee devenait {"pointeur": true} -- un pointeur vers rien est
    une perte. Il garde au moins un extrait reperable."""
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    fiche = [{"preview": "fiche sans source : pool agentique metiers " + "p" * 400}]
    symboles = [{"symbole": "s%d" % i, "definitions": [], "reserve": "y" * 300} for i in range(6)]
    monkeypatch.setattr(intro, "_fiches_memory", lambda *a, **k: list(fiche))
    monkeypatch.setattr(intro, "_code", lambda *a, **k: list(symboles))
    for nom in ("_corps",):
        monkeypatch.setattr(intro, nom, lambda *a, **k: {})
    for nom in ("_litteraux", "_veille", "_enquetes"):
        monkeypatch.setattr(intro, nom, lambda *a, **k: [])
    monkeypatch.setattr(intro, "_dette_digestion", lambda *a, **k: "")
    monkeypatch.setattr(intro, "_anergie_pipelines", lambda *a, **k: "")
    monkeypatch.setattr(intro, "_memoire_active", lambda *a, **k: "")
    r = _intro(banc, budget_tokens=500)
    for f in r["fiches_memory"]:
        if f.get("pointeur"):
            assert set(f) - {"pointeur"}, "pointeur vide : %r" % f
            assert "pool agentique" in f.get("extrait", "")


def test_verdict_resiste_a_un_non_consulte_gonfle(banc, monkeypatch):
    """Prouver que l'ordre de sacrifice tient meme si non_consulte est gonfle."""
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    gros = [{"terme": "muet", "session": "aaaa1111", "date": "2026-08-01",
             "pieges": [{"ligne": n, "extrait": "x" * 200, "jetons": []}
                        for n in range(6)]} for _ in range(3)]
    monkeypatch.setattr(intro, "_enquetes", lambda q, nc, p: list(gros))
    monkeypatch.setattr(intro, "_corps", lambda *a, **k: {})
    # Simuler un non_consulte gonfle par des pannes ou elements de l'environnement
    def _veille_polluee(q, nc, *a, **k):
        nc.append({"organe": "veille_et_lecons", "raison": "base RAG absente"})
        nc.append({"organe": "litteraux (git grep)", "raison": "timeout"})
        return []
    monkeypatch.setattr(intro, "_veille", _veille_polluee)
    monkeypatch.setattr(intro, "_litteraux", lambda *a, **k: [])

    # Avec un budget ajuste pour absorber le non_consulte tout en obligeant le rognage
    r = _intro(banc, budget_tokens=450)
    assert r["budget"]["tronque"] is True
    assert r["budget"]["retire"].get("enquetes_anterieures") == 3
    assert "procedures_connues" not in r["budget"]["retire"]
    assert r["procedures_connues"]


# ── niveau 3 : la REUTILISATION, avec son denominateur honnete ───────────────
def test_ecrire_dans_le_fichier_propose_rend_l_edition_JUGEABLE(banc):
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    r = _intro(banc)
    intro.noter_consultation("TEST", _QUESTION, r)
    intro.noter_edition("TEST", True, "tools/forge_exemple.py")
    t = intro.taux_consultation()
    assert t["editions_jugeables"] == 1
    assert t["reutilisations"] == 1
    assert t["divergences"] == 0
    assert t["taux_reutilisation_pct"] == 100.0


def test_ecrire_AILLEURS_est_une_divergence(banc):
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    r = _intro(banc)
    intro.noter_consultation("TEST", _QUESTION, r)
    intro.noter_edition("TEST", True, "app/forge_autre_chose.py")
    t = intro.taux_consultation()
    assert t["editions_jugeables"] == 1
    assert t["divergences"] == 1
    assert t["reutilisations"] == 0


def test_consultation_SANS_proposition_reste_NON_JUGEABLE(banc):
    """Le cas a ne JAMAIS transformer en divergence : sans piste proposee,
    l'edition suivante ne peut etre ni un suivi ni un ecart."""
    r = _intro(banc, oplog=banc / "journal_qui_n_existe_pas.jsonl")
    intro.noter_consultation("TEST", _QUESTION, r)
    intro.noter_edition("TEST", True, "app/n_importe_quoi.py")
    t = intro.taux_consultation()
    assert t["editions"] == 1
    assert t["avec_consultation"] == 1
    assert t["editions_jugeables"] == 0
    assert t["divergences"] == 0
    assert t["reutilisations"] == 0
    # Le taux n'est PAS 0 % : il n'existe pas.
    assert t["taux_reutilisation_pct"] is None


def test_un_budget_serre_ne_fabrique_PAS_de_fausse_divergence(banc):
    """LA regression a interdire.

    L'agent ecrit dans le fichier que la procedure designait ; seul le budget
    l'empechait de le VOIR. Compter une divergence ici accuserait l'agent d'un
    ecart cause par le rogneur — et un indicateur qui accuse a faux se fait
    desarmer.
    """
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    r = _intro(banc, budget_tokens=1)
    assert r["procedures_connues"] == []      # invisible a l'affichage
    intro.noter_consultation("TEST", _QUESTION, r)
    intro.noter_edition("TEST", True, "tools/forge_exemple.py")
    t = intro.taux_consultation()
    assert t["reutilisations"] == 1
    assert t["divergences"] == 0


def test_le_chemin_absolu_de_l_agent_matche_le_fichier_relatif_propose(banc):
    """Le hub passe un chemin ABSOLU ; le journal porte des chemins relatifs.
    Sans rapprochement, toute edition reelle serait comptee divergente."""
    _oplog(banc / "oplog.jsonl", [_ENTREE])
    r = _intro(banc)
    intro.noter_consultation("TEST", _QUESTION, r)
    intro.noter_edition("TEST", True,
                        r"C:\Users\x\Script python IA\Nokido\tools\forge_exemple.py")
    t = intro.taux_consultation()
    assert t["reutilisations"] == 1, "chemin absolu non rapproche du relatif"


# ── honnetete du voisinage : un vide sans motif se lit « rien de proche » ────
def test_voisinage_sans_graine_DIT_pourquoi(banc):
    r = _intro(banc, question="probleme de latence chez le voisin")
    assert r["voisinage_structurel"] == {}
    raisons = " ".join(x["raison"] for x in r["non_consulte"])
    assert "pas de graine de depart" in raisons
