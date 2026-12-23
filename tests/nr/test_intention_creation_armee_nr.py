"""NR B90-7 (16/12) : la regle « toute creation porte son intention » est ARMEE par defaut.

Mesure avant armement (job_551b7b858bb1) : 400 commits rejoues, 3 creations app/tools, 3 sans `Intent:`, 0 faux positif
(les 3 etaient de vrais manquements, dont une livraison AGY reprise a la main). Opt-out explicite et journalise :
NOKIDO_INTENTION_CREATION_ARME=0. Le commit automatique de preservation d'orphelin porte son intention (la tache),
sinon l'armement ferait perdre une livraison (refus_hook).
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
import forge_git_gate as G  # noqa: E402
import forge_worktree as W  # noqa: E402
from nokido_agent.app.forge_intention_journal import extraire_creations_et_intentions  # noqa: E402

NOUVEAU = ["app/forge_zz_nr_intention_armee.py"]


def test_creation_sans_intent_refusee_par_defaut(monkeypatch, capsys):
    monkeypatch.delenv("NOKIDO_INTENTION_CREATION_ARME", raising=False)
    assert G._intention_creation_warn(NOUVEAU, "feat: un module\n\nChangelog: aucun") == 1
    assert "[intention]" in capsys.readouterr().out


def test_creation_avec_intent_passe(monkeypatch):
    monkeypatch.delenv("NOKIDO_INTENTION_CREATION_ARME", raising=False)
    assert G._intention_creation_warn(NOUVEAU, "feat: un module\n\nIntent: B90-7 NR") == 0


def test_opt_out_explicite_ne_bloque_pas(monkeypatch, capsys):
    monkeypatch.setenv("NOKIDO_INTENTION_CREATION_ARME", "0")
    assert G._intention_creation_warn(NOUVEAU, "feat: un module") == 0
    assert "[intention]" in capsys.readouterr().out  # observe toujours


def test_fichier_hors_perimetre_jamais_bloque(monkeypatch):
    monkeypatch.delenv("NOKIDO_INTENTION_CREATION_ARME", raising=False)
    assert G._intention_creation_warn(["docs/x.md", "tests/nr/test_x_nr.py"], "docs: x") == 0


def test_owners_du_repertoire_courant_et_sous_chaine_ne_couvrent_rien(monkeypatch, tmp_path):
    """Bug 16/12 : OWNERS.toml lu dans le cwd et « app » en sous-chaine couvrait toute creation app/ (garde sans effet)."""
    (tmp_path / "OWNERS.toml").write_text('[owners]\napp = "user"\ntools = "user"\n', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("NOKIDO_INTENTION_CREATION_ARME", raising=False)
    assert G._dans_owners_toml(NOUVEAU[0]) is False
    assert G._intention_creation_warn(NOUVEAU, "feat: x") == 1


def test_commit_de_preservation_porte_son_intention():
    msg = W.message_preservation("ANTIGRAVITY", "job_abcd1234")
    info = extraire_creations_et_intentions(NOUVEAU, msg)
    assert info["intent"] != "ABSENT" and "job_abcd1234" in info["intent"]
