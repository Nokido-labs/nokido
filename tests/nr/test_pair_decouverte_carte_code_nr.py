# -*- coding: utf-8 -*-
"""NR -- le pair ring 2 DECOUVRE l'architecture : carte module -> organe et recherche dans le code d'alpha.

Owner 18/11 (« pourquoi ChatGPT en ring 2 n'a pas vu tout cela ? ») : le pair lisait deja le code (lire_vivant) mais ne
savait pas OU chercher ; recherche_rag n'expose que les sources web. Exigences : la recherche du pair TROUVE
forge_council ; ring > 2 ou inconnu = refus ; rien de prive (chemin, mot) ne sort, ni dans la carte ni dans un extrait ;
liste illisible = refus (fail-closed). Pur : census et git grep simules.
"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# « docs/prive/** » : un glob de DOSSIER (18/11, job_27de04bf9485 : 5 globs a feuille joker masquaient les 1 878
# modules du census, carte et recherche rendaient 0 resultat en reel alors que le NR etait vert).
SUJETS = {"chemins": ["app/forge_banc_prive*.py", "docs/prive/**", "forge_solo_prive.py"], "mots": [r"projet\s*zeta"],
          "caviarder": [], "retirer": [], "erreurs": []}
CENSUS = {"module_organ": {"forge_council.py": "Cognition/Agentique/Raisonnement",
                           "forge_rag_engine.py": "Memoire (hippocampe/RAG)",
                           "forge_banc_prive_x.py": "Qualite/Build/Spec",
                           "forge_solo_prive.py": "Qualite/Build/Spec"}}
GREP = ["alpha:app/forge_council.py:12:def convoquer_conseil(question):",
        "alpha:app/forge_banc_prive_x.py:3:# conseil prive",
        "alpha:tools/forge_ordinaire.py:9:# conseil lie au Projet Zeta",
        "alpha:config/sujets_prives.txt:1:mot conseil",
        "alpha:docs/prive/note.md:1:le conseil prive",
        "alpha:docs/RULES_SHARED.md:40:Le conseil delibere avant d'agir."]


@pytest.fixture()
def pair(monkeypatch):
    spec = importlib.util.spec_from_file_location("forge_pair_mcp_nr_decouverte", ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "_ring_du_pair", lambda client: 2)
    monkeypatch.setattr(m, "_sujets", lambda: SUJETS)
    monkeypatch.setattr(m, "_contenu_suivi", lambda chemin: ("abc123", json.dumps(CENSUS)))
    monkeypatch.setattr(m, "_git_grep", lambda requete: list(GREP))
    return m


def test_la_carte_rend_module_organe_sans_le_prive(pair):
    r = pair.carte_organes("gpt")
    texte = json.dumps(r, ensure_ascii=False)
    assert r["ok"] is True and "forge_council.py -> Cognition/Agentique/Raisonnement" in r["carte"]
    assert "banc_prive" not in texte and "solo_prive" not in texte and r["modules"] == 2


def test_la_carte_se_filtre_par_organe(pair):
    r = pair.carte_organes("gpt", "memoire")
    assert r["ok"] is True and r["carte"] == ["forge_rag_engine.py -> Memoire (hippocampe/RAG)"]


def test_la_recherche_trouve_forge_council_et_ecarte_le_prive(pair):
    r = pair.chercher_code("gpt", "conseil")
    chemins = [x["chemin"] for x in r["resultats"]]
    assert r["ok"] is True and "app/forge_council.py" in chemins and "docs/RULES_SHARED.md" in chemins
    assert not any("banc_prive" in c or "sujets_prives" in c or "forge_ordinaire" in c or "docs/prive" in c
                   for c in chemins)
    assert "zeta" not in json.dumps(r).lower()


def test_une_requete_privee_est_refusee(pair):
    r = pair.chercher_code("gpt", "projet zeta")
    assert r["ok"] is False and "sujet prive" in r["erreur"]


@pytest.mark.parametrize("ring", [None, 3])
def test_ring_inconnu_ou_insuffisant_refuse(pair, monkeypatch, ring):
    monkeypatch.setattr(pair, "_ring_du_pair", lambda client: ring)
    assert pair.carte_organes("x")["ok"] is False and pair.chercher_code("x", "conseil")["ok"] is False


def test_tools_list_d_un_pair_est_journalisee_avec_le_compte(tmp_path, monkeypatch):
    """18/11 : ChatGPT ne voyait pas les deux outils ; relit-il la liste ? Le journal doit le dire, compte compris."""
    import asyncio
    from types import SimpleNamespace
    spec = importlib.util.spec_from_file_location("forge_pair_mcp_nr_liste", ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "dossier_sandbox", lambda: tmp_path)
    monkeypatch.setattr(m, "client_courant", lambda mod: "gpt")
    monkeypatch.setattr(m, "_outils_permis", lambda client: None)
    from mcp import types
    outils = [SimpleNamespace(name=n) for n in ("lire_vivant", "carte_organes", "chercher_code")]

    async def d_origine(req):
        return SimpleNamespace(root=SimpleNamespace(tools=list(outils)))
    serveur = SimpleNamespace(_mcp_server=SimpleNamespace(request_handlers={types.ListToolsRequest: d_origine}))
    m._filtrer_liste_outils(serveur, None)
    asyncio.run(serveur._mcp_server.request_handlers[types.ListToolsRequest](None))
    ligne = json.loads((tmp_path / "logs" / "pair_acces.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert ligne["outil"] == "tools/list:3" and ligne["client"] == "gpt"
    assert set(ligne) == {"ts", "client", "outil", "decision", "code"}


def test_liste_illisible_fail_closed(pair, monkeypatch):
    def illisible():
        raise OSError("illisible")
    monkeypatch.setattr(pair, "_sujets", illisible)
    assert pair.carte_organes("gpt")["ok"] is False and pair.chercher_code("gpt", "conseil")["ok"] is False
