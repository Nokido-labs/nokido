"""NR 10/12 (owner « fait travailler l'api avec advisor » ; « l'optimisation du cache token ? ») -- consigne C1
lot_advisor_cache_trace : par tache CLAUDE_HEADLESS, le releve du conseiller natif (`--advisor`, iterations
`advisor_message` de `usage.iterations`) et du cache (`cache_read/creation_input_tokens`) est CONSERVE dans
`tasks.scorecard_json["tokens"]` et journalise `[advisor] tache=.. appels=.. modele=.. cache_lu=.. cache_cree=..`.
Sortie illisible = ILLISIBLE, jamais 0. Quand un conseiller est configure, `claude -p` recoit une invite systeme
(moments de consultation, doc advisor-tool) STABLE octet pour octet d'une tache a l'autre (prefixe cacheable).

Chemin reel : sortie JSON factice de `claude -p --output-format json` -> les fonctions que `_delegate_to_claude`
appelle sur `res["output"]` -> base sqlite temporaire (jamais sandbox/tasks.db)."""
import contextlib
import json
import logging
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))
import forge_task_executor as TE  # noqa: E402

pytestmark = pytest.mark.timeout(30)


def _sortie(iterations=None, cache=True):
    usage = {"input_tokens": 1200, "output_tokens": 300}
    if cache:
        usage.update({"cache_read_input_tokens": 45000, "cache_creation_input_tokens": 3000})
    if iterations is not None:
        usage["iterations"] = iterations
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.42,
                       "result": "fini", "usage": usage})


def _advisor(n):
    return ([{"type": "message", "input_tokens": 100, "output_tokens": 20}]
            + [{"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 8000, "output_tokens": 600,
                "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}] * n)


@pytest.fixture
def base(tmp_path, monkeypatch):
    chemin = tmp_path / "tasks.db"
    conn = sqlite3.connect(chemin)
    conn.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT)")
    conn.execute("INSERT INTO tasks (id, status) VALUES ('job_avec', 'running'), ('job_sans', 'running'), "
                 "('job_tronque', 'running'), ('job_fusion', 'running')")
    conn.commit()
    conn.close()

    def _db():
        c = sqlite3.connect(str(chemin))
        c.row_factory = sqlite3.Row
        return c
    monkeypatch.setattr(TE, "_db", _db)
    return chemin


def _relu(chemin, tache):
    conn = sqlite3.connect(chemin)
    try:
        v = conn.execute("SELECT scorecard_json FROM tasks WHERE id=?", (tache,)).fetchone()[0]
    finally:
        conn.close()
    return json.loads(v)


def _conserver(tache, sortie, caplog):
    caplog.clear()
    with caplog.at_level(logging.INFO, logger=TE.log.name):
        assert TE._conserver_releve_claude(tache, TE._releve_advisor_claude(sortie)) is True
    return [r.getMessage() for r in caplog.records if "[advisor]" in r.getMessage()]


def test_deux_advisor_message_conserves_appels_2(base, caplog):
    lignes = _conserver("job_avec", _sortie(_advisor(2)), caplog)
    t = _relu(base, "job_avec")["tokens"]
    assert t["appels"] == 2
    assert t["tokens"]["conseiller"]["claude-opus-5-5"]["input"] == 16000      # retour de _tokens_claude conserve
    assert t["tokens"]["advisor_message"] == 2
    assert t["cache"]["cache_read"] == 45000 and t["cache"]["cache_creation"] == 3000
    assert lignes == ["[advisor] tache=job_avec appels=2 modele=claude-opus-5-5 cache_lu=45000 cache_cree=3000"]


def test_sans_advisor_message_illisible_jamais_0(base, caplog):
    # `usage.iterations` ne couvre que le DERNIER tour : n'y rien voir ne prouve pas l'absence de consultation
    lignes = _conserver("job_sans", _sortie(_advisor(0)), caplog)
    t = _relu(base, "job_sans")["tokens"]
    assert t["appels"] == "ILLISIBLE"
    assert t["tokens"]["conseiller"] == "ILLISIBLE" and t["tokens"]["advisor_message"] == "ILLISIBLE"
    assert lignes == ["[advisor] tache=job_sans appels=ILLISIBLE modele=ILLISIBLE cache_lu=45000 cache_cree=3000"]


_EXEC = "claude-sonnet-5-5"


def _usage_modele(entree, sortie, cout):
    return {"inputTokens": entree, "outputTokens": sortie, "cacheReadInputTokens": 11,
            "cacheCreationInputTokens": 7, "costUSD": cout}


def _avec_model_usage(model_usage, iterations=None):
    d = json.loads(_sortie(iterations))
    d["modelUsage"] = model_usage
    return json.dumps(d)


_DEUX = {_EXEC + "[1m]": _usage_modele(1200, 300, 0.10), "claude-opus-5-5": _usage_modele(175925, 4000, 1.21)}
_ATTENDU = {"input": 175925, "output": 4000, "cache_read": 11, "cache_creation": 7, "cout_usd": 1.21}


def test_conseiller_vu_dans_model_usage_seul():
    r = TE._releve_advisor_claude(_avec_model_usage(_DEUX), executant=_EXEC)
    assert r["modele"] == "claude-opus-5-5" and r["appels"] == "ILLISIBLE"      # nombre d'appels inconnu
    assert r["tokens"]["conseiller"] == {"claude-opus-5-5": _ATTENDU}
    assert r["tokens"]["input"] == 1200 + 175925 and r["tokens"]["output"] == 300 + 4000


def test_model_usage_fait_foi_jamais_compte_deux_fois():
    # iterations (dernier tour : 8000) incluses dans le cumul modelUsage (175925), id date = meme modele
    mu = {_EXEC: _usage_modele(1200, 300, 0.10), "claude-opus-5-5-20261101": _usage_modele(175925, 4000, 1.21)}
    r = TE._releve_advisor_claude(_avec_model_usage(mu, _advisor(1)), executant=_EXEC + "-20261001")
    assert r["tokens"]["conseiller"] == {"claude-opus-5-5-20261101": _ATTENDU}
    assert r["tokens"]["input"] == 1200 + 175925
    assert r["appels"] == "ILLISIBLE"       # le cumul depasse les iterations : le compte serait partiel


def test_iterations_couvrant_tout_le_cumul_gardent_le_compte():
    mu = {_EXEC: _usage_modele(1200, 300, 0.10),
          "claude-opus-5-5": {**_usage_modele(16000, 1200, 0.5), "cacheReadInputTokens": 0,
                              "cacheCreationInputTokens": 0}}
    r = TE._releve_advisor_claude(_avec_model_usage(mu, _advisor(2)), executant=_EXEC)
    assert r["appels"] == 2 and r["tokens"]["conseiller"]["claude-opus-5-5"]["input"] == 16000


@pytest.mark.parametrize("model_usage,executant", [
    ({_EXEC: _usage_modele(1200, 300, 0.1)}, _EXEC),                          # un seul modele
    ({"claude-opus-5-5": _usage_modele(9000, 300, 1.0)}, "claude-opus-5-5"),  # taille L : conseiller = executant
    (_DEUX, None),                                                            # executant inconnu
    (_DEUX, "claude-haiku-5-5"),                                              # executant absent de modelUsage
    ({_EXEC: _usage_modele(1200, 300, 0.1)}, "sonnet"),                       # alias : pas un conseiller
])
def test_rien_de_prouve_illisible(model_usage, executant):
    r = TE._releve_advisor_claude(_avec_model_usage(model_usage), executant=executant)
    assert r["appels"] == "ILLISIBLE" and r["modele"] == "ILLISIBLE"
    assert r["tokens"]["conseiller"] == "ILLISIBLE"


def test_champ_absent_de_model_usage_illisible_jamais_0():
    mu = {_EXEC: _usage_modele(1200, 300, 0.1), "claude-opus-5-5": {"inputTokens": 500}}
    r = TE._releve_advisor_claude(_avec_model_usage(mu), executant=_EXEC)
    c = r["tokens"]["conseiller"]["claude-opus-5-5"]
    assert c["input"] == 500 and c["output"] == "ILLISIBLE" and c["cout_usd"] == "ILLISIBLE"
    assert r["tokens"]["output"] == "ILLISIBLE"      # un total partiel mentirait


def test_iterations_absentes_illisible_jamais_zero():
    # champ absent != zero : la CLI qui ne rapporte pas les iterations ne prouve pas l'absence de consultation
    assert TE._releve_advisor_claude(_sortie(None))["appels"] == "ILLISIBLE"


def test_sortie_tronquee_illisible_partout(base, caplog):
    complete = _sortie(_advisor(2))
    lignes = _conserver("job_tronque", complete[: len(complete) // 2], caplog)
    t = _relu(base, "job_tronque")["tokens"]
    assert t["appels"] == "ILLISIBLE" and t["tokens"] == "ILLISIBLE" and t["cache"] == "ILLISIBLE"
    assert lignes == ["[advisor] tache=job_tronque appels=ILLISIBLE modele=ILLISIBLE cache_lu=ILLISIBLE "
                      "cache_cree=ILLISIBLE"]


def test_fusion_garde_le_scorecard_existant(base, caplog):
    conn = sqlite3.connect(base)
    conn.execute("ALTER TABLE tasks ADD COLUMN scorecard_json TEXT")
    conn.execute("UPDATE tasks SET scorecard_json=? WHERE id='job_fusion'",
                 (json.dumps({"grade": "OPTIMAL", "confidence_score": 1.0}),))
    conn.commit()
    conn.close()
    _conserver("job_fusion", _sortie(_advisor(1)), caplog)
    sc = _relu(base, "job_fusion")
    assert sc["grade"] == "OPTIMAL" and sc["tokens"]["appels"] == 1


def test_restauration_apres_ecrasement_du_registre_sans_ecraser_un_releve(base, caplog):
    releve = TE._releve_advisor_claude(_sortie(_advisor(2)))
    _conserver("job_fusion", _sortie(_advisor(2)), caplog)
    conn = sqlite3.connect(base)     # le registre (resultat M2M) remplace la colonne ENTIERE
    conn.execute("UPDATE tasks SET scorecard_json=? WHERE id='job_fusion'", (json.dumps({"grade": "UNRATED"}),))
    conn.commit()
    conn.close()
    assert TE._conserver_releve_claude("job_fusion", releve, journaliser=False, si_absent=True)
    sc = _relu(base, "job_fusion")
    assert sc["grade"] == "UNRATED" and sc["tokens"]["appels"] == 2
    autre = TE._releve_advisor_claude(_sortie(_advisor(0)))
    TE._conserver_releve_claude("job_fusion", autre, journaliser=False, si_absent=True)
    assert _relu(base, "job_fusion")["tokens"]["appels"] == 2      # cle presente : jamais ecrasee


def _doubler_delegation(monkeypatch, tmp_path):
    """Doublures du chemin reel `_delegate_to_claude` : ni harness, ni hub, ni git, ni etat du depot. Le releve et sa
    conservation ne sont PAS doubles."""
    wt = tmp_path / "wt"
    wt.mkdir()
    monkeypatch.setattr(TE, "SANDBOX", tmp_path / "sandbox")
    monkeypatch.setattr(TE, "_HARNESS_JOBS", tmp_path / "harness_jobs")
    for nom, doublure in {
        "_workdir_claude": lambda oauth=False: wt,
        # sinon : fichier de pouls, bail de mission et veto de sommeil REELS, au nom de l'executeur
        "_battement_delegation": lambda *a, **k: contextlib.nullcontext(),
        "_harness_vivant": lambda: (True, ""),
        "_harness_attente_oubli": lambda tid: None,
        "_avec_carte_attention": lambda s: s,
        "_resoudre_pointeurs_consigne": lambda s: s,
        "_extract_message": lambda s: s,
        "precharger_corps_consigne": lambda s, **kw: s,
        "servir_documents_cites": lambda s, **kw: (s, []),
        "_consigner_manifeste_contexte": lambda *a, **k: None,
        "_config_mcp_claude": lambda *a, **k: None,
        "_etat_git": lambda w: "abc",
        "_sales_avant_de": lambda w: set(),
        "_conseil_plan": lambda *a, **k: "",
        "_conseil_actif": lambda: False,
        "_committer_pour_agent": lambda *a, **k: "",
        "_ignorer_si_remplacee": lambda *a, **k: False,
        "_juger_livraison": lambda ok, detail, *a, **k: (False, "KO", ""),
        "_finaliser_effet": lambda tid, ok, effet: ok,
        "_conseil_compter": lambda *a, **k: None,
        "_consigner_verdict_auto": lambda *a, **k: None,
        "_motif_reaffectation_apres": lambda *a, **k: None,
        "_clore_delegation": lambda *a, **k: None,
        "ecrire_trace_tache": lambda *a, **k: None,
    }.items():
        monkeypatch.setattr(TE, nom, doublure)


def test_delegation_claude_conserve_le_releve_sur_la_sortie_complete(base, monkeypatch, tmp_path):
    _doubler_delegation(monkeypatch, tmp_path)
    # taille S : un modele executant DIFFERENT de celui de la taille par defaut, sinon l'assertion ne prouve rien
    executant = TE._MODELE_CLAUDE_PAR_TAILLE["S"]
    assert executant != TE._MODELE_CLAUDE_PAR_TAILLE["M"]
    # une seule ligne JSON de plus de 6000 caracteres : ses 6000 derniers (`detail`) sont illisibles
    resultat = json.loads(_sortie(_advisor(2)))
    resultat["result"] = "x" * 7000
    sortie = json.dumps(resultat)
    monkeypatch.setattr(TE, "_attendre_harness", lambda job, timeout, task_id=None: {"ok": True, "output": sortie})
    releves, vrai_releve = [], TE._releve_advisor_claude

    def _espion(texte, executant=None):
        releves.append((texte, executant))
        return vrai_releve(texte, executant=executant)

    monkeypatch.setattr(TE, "_releve_advisor_claude", _espion)
    TE._delegate_to_claude({"id": "job_avec", "description": "Fais le travail, taille S"}, "tok", oauth=True)
    assert releves == [(sortie, executant)]
    t = _relu(base, "job_avec")["tokens"]
    assert t["appels"] == 2 and t["cache"]["cache_read"] == 45000


def _cfg(monkeypatch, tmp_path, conseiller):
    p = tmp_path / "claude_headless.json"
    p.write_text(json.dumps({"conseiller": conseiller}), encoding="utf-8")
    monkeypatch.setattr(TE, "_CLAUDE_HEADLESS_CONFIG", p)


def _invite(args):
    return args[args.index("--append-system-prompt") + 1] if "--append-system-prompt" in args else None


def test_invite_conseiller_identique_sur_deux_taches(monkeypatch, tmp_path):
    _cfg(monkeypatch, tmp_path, "opus")
    a = _invite(TE._args_claude(tmp_path / "tache_1", "M"))
    b = _invite(TE._args_claude(tmp_path / "tache_2", "L"))
    assert a and a == b and a.encode("utf-8") == b.encode("utf-8")
    assert "advisor" in a.lower()
    # prefixe cacheable et sur sous cmd.exe : une ligne ASCII, sans id ni horodatage ni metacaractere de shell
    assert a.isascii() and "\n" not in a and not any(c in a for c in '"%&|^<>')
    assert "tache_" not in a and "job_" not in a


def test_sans_conseiller_aucune_invite(monkeypatch, tmp_path):
    _cfg(monkeypatch, tmp_path, "")
    args = TE._args_claude(tmp_path, "M")
    assert "--advisor" not in args and "--append-system-prompt" not in args
