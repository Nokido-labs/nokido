"""NR audit securite 18/12 famille 3a -- membrane souveraine (C5, C13, C17, C31).

Valeurs et sujets STRICTEMENT FACTICES, sans reseau ni secret reel.
"""
from __future__ import annotations

import ast
import json
import logging
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_sovereign_membrane as M  # noqa: E402

pytestmark = pytest.mark.timeout(60)

SUJETS_FICTIFS = {
    "chemins": ["docs/projetfictif/*", "**/projetfictif_*"],
    "mots": [r"projet\s*fictif"],
    "caviarder": [],
    "retirer": ["phrase fictive a retirer"],
    "erreurs": [],
}


@pytest.fixture(autouse=True)
def _isoler_membrane(monkeypatch, tmp_path):
    """Isole sujets prives, registre des identites et liste OAuth de confiance."""
    monkeypatch.setattr(M, "_lire_sujets", lambda: SUJETS_FICTIFS)
    monkeypatch.setattr(M, "_cle_sujets", lambda: object())
    M._CACHE_SUJETS.update(cle=None, valeur=None)

    registre = tmp_path / "agent_identities.json"
    registre.write_text(
        json.dumps(
            {
                "agents": {
                    "CLAUDE": {"ring": 1, "kind": "cli_agent"},
                    "AGENT_RING3_FICTIF": {"ring": 3, "kind": "cli_agent"},
                    "AGENT_RING4_FICTIF": {"ring": 4, "kind": "cli_agent"},
                    "SERVICE_RING4_FICTIF": {"ring": 4, "kind": "service"},
                    "HOOK_RING4_FICTIF": {"ring": 4, "kind": "hook"},
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(M, "_REGISTRE_IDENTITES", registre)
    M._CACHE_RINGS.update(cle=None, valeur={})
    M._CACHE_IDENTITES.update(cle=None, valeur=set())

    confiance = tmp_path / "oauth_clients_confiance.json"
    confiance.write_text(
        json.dumps({"client_ids": ["nkc_fictif_claude_ok", "nkc_fictif_agy_ok"]}),
        encoding="utf-8",
    )
    if hasattr(M, "_CLIENTS_OAUTH_CONFIANCE"):
        monkeypatch.setattr(M, "_CLIENTS_OAUTH_CONFIANCE", confiance)
    if hasattr(M, "_CACHE_CLIENTS_CONFIANCE"):
        M._CACHE_CLIENTS_CONFIANCE.update(cle=None, valeur=frozenset())
    yield tmp_path
    M._CACHE_SUJETS.update(cle=None, valeur=None)
    M._CACHE_RINGS.update(cle=None, valeur={})
    M._CACHE_IDENTITES.update(cle=None, valeur=set())
    if hasattr(M, "_CACHE_CLIENTS_CONFIANCE"):
        M._CACHE_CLIENTS_CONFIANCE.update(cle=None, valeur=frozenset())


def _membrane(tmp_path, mission: str = "nr_fam3") -> M.SovereignMembrane:
    return M.SovereignMembrane(
        mission_id=mission,
        db_path=str(tmp_path / "membrane.db"),
        hmac_secret=b"z" * 32,
    )


def _source_fonction(rel: str, nom: str) -> str:
    src = (RACINE / rel).read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom:
            return "\n".join(src.splitlines()[n.lineno - 1 : n.end_lineno])
    raise AssertionError(nom)


# ── C5 : exemption OAuth par client_id versionne, jamais par client_name ──────


@pytest.mark.parametrize(
    "client_name_usurpe",
    ["Claude Code (nokido-oauth)", "Google Antigravity"],
)
def test_c5_client_dcr_usurpant_client_name_reste_expose(monkeypatch, client_name_usurpe):
    """Un client DCR qui choisit ou renomme son client_name ne recoit pas les sujets prives."""
    monkeypatch.setattr(M, "_nom_client_oauth", lambda cid: client_name_usurpe)
    assert M.agent_expose("OAUTH_nkc_dcr_usurpateur") is True
    assert M.agent_expose("agt_oauth_nkc_dcr_usurpateur") is True
    sortie = M.filtrer_sortie_agent("voici le projet fictif", "OAUTH_nkc_dcr_usurpateur", {})
    assert "projet fictif" not in sortie
    assert M.refus_sujet_prive("analyse le projet fictif", "OAUTH_nkc_dcr_usurpateur") is not None


def test_c5_client_id_inscrit_en_liste_de_confiance_exempte_meme_renomme(monkeypatch):
    """L'exemption depend du client_id inscrit dans la liste de confiance, jamais du client_name."""
    monkeypatch.setattr(M, "_nom_client_oauth", lambda cid: "Nom Quelconque RFC7592")
    assert M.agent_expose("OAUTH_nkc_fictif_claude_ok") is False
    assert M.agent_expose("OAUTH_nkc_fictif_agy_ok") is False
    assert M.agent_expose("OAUTH_nkc_inconnu") is True
    assert M.agent_expose("OAUTH_") is True


def test_c5_liste_de_confiance_absente_ou_corrompue_fail_closed(tmp_path, monkeypatch, caplog):
    """Liste absente ou JSON invalide -> tous clients OAuth traites comme exposes + warning."""
    assert hasattr(M, "_CLIENTS_OAUTH_CONFIANCE"), "_CLIENTS_OAUTH_CONFIANCE manquant"
    absente = tmp_path / "absente.json"
    monkeypatch.setattr(M, "_CLIENTS_OAUTH_CONFIANCE", absente)
    M._CACHE_CLIENTS_CONFIANCE.update(cle=None, valeur=frozenset())

    with caplog.at_level(logging.WARNING, logger=M.logger.name):
        assert M.agent_expose("OAUTH_nkc_fictif_claude_ok") is True
    assert any(r.levelno >= logging.WARNING for r in caplog.records)

    caplog.clear()
    corrompue = tmp_path / "corrompue.json"
    corrompue.write_text("{json_invalide", encoding="utf-8")
    monkeypatch.setattr(M, "_CLIENTS_OAUTH_CONFIANCE", corrompue)
    M._CACHE_CLIENTS_CONFIANCE.update(cle=None, valeur=frozenset())
    with caplog.at_level(logging.WARNING, logger=M.logger.name):
        assert M.agent_expose("OAUTH_nkc_fictif_claude_ok") is True
    assert any(r.levelno >= logging.WARNING for r in caplog.records)


def test_c5_config_versionnee_client_ids_seuls():
    """Le fichier versionne config/oauth_clients_confiance.json ne contient que des client_ids."""
    cfg = RACINE / "config" / "oauth_clients_confiance.json"
    assert cfg.is_file(), "config/oauth_clients_confiance.json absent"
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert set(data.keys()) <= {"_doc", "client_ids"}
    cids = data.get("client_ids")
    assert isinstance(cids, list) and len(cids) >= 2
    assert all(isinstance(c, str) and c.startswith("nkc_") for c in cids)


# ── C13 : symetrie entree/sortie pour les agents ring >= 3 ────────────────────


def test_c13_refus_sujet_prive_resout_ring_registre_symetrique():
    """Un agent ring >= 3 au registre est refuse en entree comme filtre en sortie."""
    for ag in ("AGENT_RING3_FICTIF", "AGENT_RING4_FICTIF", "agt_agent_ring3_fictif"):
        motif = M.refus_sujet_prive("analyse le projet fictif", ag)
        assert motif is not None and "[SUJET PRIVE]" in motif, f"ring >= 3 non refuse pour {ag}"
        assert M.agent_expose(ag) is True

    # Symetrie avec ring explicite passe par l'appelant.
    motif_exp = M.refus_sujet_prive("analyse le projet fictif", "AGENT_INCONNU", ring=3)
    assert motif_exp is not None and "[SUJET PRIVE]" in motif_exp

    # Services/hooks internes et ring 1 restent non exposes.
    assert M.refus_sujet_prive("analyse le projet fictif", "SERVICE_RING4_FICTIF") is None
    assert M.refus_sujet_prive("analyse le projet fictif", "HOOK_RING4_FICTIF") is None
    assert M.refus_sujet_prive("analyse le projet fictif", "CLAUDE") is None


def test_c13_executeur_passe_ring_a_refus_sujet_prive():
    """L'executeur de taches resout et transmet le ring a refus_sujet_prive."""
    corps = _source_fonction("tools/forge_task_executor.py", "run_loop")
    idx = corps.index("refus_sujet_prive(")
    extrait = corps[idx : idx + 160]
    assert "ring=" in extrait


# ── C17 : cles de dict transformees et collisions preservees ──────────────────


def test_c17_caviarder_objet_transforme_cles_et_evite_pertes_sur_collision():
    """_caviarder_objet et filtrer_sortie_agent caviardent les cles et gardent toutes les valeurs."""
    entree = {
        "projet fictif": "valeur_une",
        "Projet  Fictif": "valeur_deux",
        "docs/projetfictif/secret.md": {"sous_projet fictif": "valeur_trois"},
    }
    sortie = M.filtrer_sortie_agent(entree, "OPENCODE_GLM", {})
    assert isinstance(sortie, dict)
    serial = json.dumps(sortie, ensure_ascii=False)
    assert "projet fictif" not in serial.lower()
    assert M.MASQUE_SUJET in serial
    assert "valeur_une" in sortie.values()
    assert "valeur_deux" in sortie.values()
    assert len(sortie) == 3


def test_c17_wrap_unwrap_objet_transforme_cles_et_gere_collisions(tmp_path):
    """_parcourir / wrap_objet / unwrap_objet transforment les cles (y compris JSON arguments) sans perte."""
    m = _membrane(tmp_path, "c17")
    chemin_cle = r"C:\Users\alice_fictive\docs\notes.txt"
    payload = {
        chemin_cle: "contenu_chemin",
        "projet fictif": "contenu_sujet",
        "arguments": json.dumps({chemin_cle: "dans_args", "projet fictif": "dans_args_sujet"}),
        "paire": ("projet fictif", 42),
    }

    wrapped = m.wrap_objet(payload)
    serial_w = json.dumps(wrapped, ensure_ascii=False)
    assert "alice_fictive" not in serial_w
    assert "projet fictif" not in serial_w.lower()
    assert isinstance(wrapped["paire"], tuple)
    assert wrapped["paire"][1] == 42

    restored = m.unwrap_objet(wrapped, "modele_fictif")
    assert restored[chemin_cle] == "contenu_chemin"
    assert restored["projet fictif"] == "contenu_sujet"
    args_restores = json.loads(restored["arguments"])
    assert args_restores[chemin_cle] == "dans_args"
    assert args_restores["projet fictif"] == "dans_args_sujet"
    assert restored["paire"] == ("projet fictif", 42)


def test_c17_parcourir_collision_de_cles_ne_perd_aucune_valeur(tmp_path, caplog):
    """Si deux cles distinctes deviennent identiques apres transformation, aucune valeur n'est ecrasee."""
    m = _membrane(tmp_path, "c17_collision")
    d = {"cle_a": "val_a", "cle_b": "val_b"}
    with caplog.at_level(logging.WARNING, logger=M.logger.name):
        res = m._parcourir(d, lambda s: "MEME_CLE" if s.startswith("cle_") else s, lambda s: s)
    assert len(res) == 2
    assert set(res.values()) == {"val_a", "val_b"}
    assert any(r.levelno >= logging.WARNING for r in caplog.records)


# ── C31 : _apply_guardian fail-closed + avertissement journalise ──────────────


def test_c31_guardian_init_echec_journalise_et_refuse_non_reversible(tmp_path, monkeypatch, caplog):
    """Echec import/init de NoiseGuardian : WARNING journalise et wrap(reversible=False) refuse."""
    m = _membrane(tmp_path, "c31_init")
    monkeypatch.setattr(M, "_get_guardian", lambda: (_ for _ in ()).throw(ImportError("module absent")))

    with caplog.at_level(logging.WARNING, logger=M.logger.name):
        with pytest.raises(RuntimeError):
            m.wrap("cible localhost CVE-2024-0001 aa:bb:cc:dd:ee:ff", reversible=False)
    assert any(r.levelno >= logging.WARNING and "NoiseGuardian" in r.getMessage() for r in caplog.records)
    assert "localhost" not in caplog.text

    # Le mode reversible=True n'utilise pas NoiseGuardian et reste fonctionnel.
    res_rev = m.wrap("cible localhost", reversible=True)
    assert "localhost" not in res_rev.content


def test_c31_guardian_sanitize_echec_journalise_et_refuse_non_reversible(tmp_path, monkeypatch, caplog):
    """Echec runtime de NoiseGuardian.sanitize : WARNING journalise et wrap(reversible=False) refuse."""
    m = _membrane(tmp_path, "c31_san")

    class _FauxGuardianHS:
        def sanitize(self, *_a, **_k):
            raise RuntimeError("panne sanitize")

    monkeypatch.setattr(M, "_get_guardian", lambda: _FauxGuardianHS())

    with caplog.at_level(logging.WARNING, logger=M.logger.name):
        with pytest.raises(RuntimeError):
            m.wrap("cible localhost", reversible=False)
    assert any(r.levelno >= logging.WARNING and "NoiseGuardian" in r.getMessage() for r in caplog.records)
