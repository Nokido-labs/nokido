"""NR CodeQL 217 (20/12) : settings.yml de searxng porte secret_key -> ecrit par ecrire_fichier_prive, jamais
write_text (ACL heritee). Etude docs/ci/LECTEURS_SEARXNG_20dec.md : le keeper tourne SYSTEM, Docker Desktop lit le
bind mount sous le compte OWNER (jeton filtre par l'UAC : l'ACE Administrateurs ne lui suffit pas) -> SID owner
ajoute aux lecteurs. SID owner illisible = rien n'est ecrit (echec ferme, dit). Famille : les 3 ecrivains."""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_searxng_keeper as M  # noqa: E402

SRC = ROOT / "tools" / "forge_searxng_keeper.py"
SID = "S-1-5-21-1111-2222-3333-1001"


def test_aucun_write_text_sur_settings():
    arbre = ast.parse(SRC.read_text(encoding="utf-8"))
    for n in ast.walk(arbre):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("write_text", "write_bytes"):
            cible = n.func.value
            assert not (isinstance(cible, ast.Name) and cible.id == "SETTINGS_FILE"), "write_text sur SETTINGS_FILE"


def _brancher(monkeypatch, tmp_path, sid=SID, ok=True):
    capt = {}
    f = tmp_path / "settings.yml"
    f.write_text('server:\n  secret_key: "' + "ab" * 32 + '"\n', encoding="utf-8")
    monkeypatch.setattr(M, "SETTINGS_FILE", f)
    monkeypatch.setattr(M, "_sid_owner_settings", lambda: sid)
    import importlib

    def _ecrire(chemin, contenu, lecteurs=None):
        capt["lecteurs"] = tuple(lecteurs or ())
        if ok:
            Path(chemin).write_text(contenu if isinstance(contenu, str) else contenu.decode(), encoding="utf-8")
        return (ok, "ok" if ok else "icacls_failed")
    # le keeper importe d'abord nokido_agent.tools..., puis tools... : patcher les DEUX objets module
    for nom in ("nokido_agent.tools.forge_sandbox_setup", "tools.forge_sandbox_setup"):
        try:
            monkeypatch.setattr(importlib.import_module(nom), "ecrire_fichier_prive", _ecrire)
        except ImportError:
            pass
    return f, capt


def test_rotation_ecrit_en_prive_avec_le_sid_owner(monkeypatch, tmp_path):
    f, capt = _brancher(monkeypatch, tmp_path)
    r = M.rotate_secret()
    assert r["ok"] is True
    assert "*" + SID in capt["lecteurs"]


def test_sid_owner_illisible_rien_n_est_ecrit(monkeypatch, tmp_path):
    f, capt = _brancher(monkeypatch, tmp_path, sid=None)
    avant = f.read_text(encoding="utf-8")
    r = M.rotate_secret()
    assert r["ok"] is False and "lecteurs" not in capt
    assert f.read_text(encoding="utf-8") == avant


# 23/12 (suite publique) : un depot hors de tout profil (D:\\nokido, C:\\tmp) rendait None -> settings.yml jamais ecrit,
# SearXNG impossible a demarrer sur une installation neuve hors de C:\\Users.
SID_DOSSIER = "S-1-5-21-1111-2222-3333-1002"
SID_PROCESSUS = "S-1-5-21-1111-2222-3333-1003"


def _sources_sid(monkeypatch, profil, dossier, processus):
    import importlib

    for module, attribut, valeur in (("forge_pair_quarantaine", "_sid_owner", profil),
                                     ("forge_runas_launcher", "_proprietaire", dossier),
                                     ("forge_sandbox_setup", "sid_processus_courant", processus)):
        poses = 0
        for paquet in ("nokido_agent.tools.", "tools."):
            try:
                mod = importlib.import_module(paquet + module)
            except ImportError:
                continue
            monkeypatch.setattr(mod, attribut, lambda *_a, _v=valeur: _v)
            poses += 1
        assert poses, f"{module} non importable : le NR ne prouverait rien"


def test_le_profil_qui_contient_le_depot_reste_prioritaire(monkeypatch):
    _sources_sid(monkeypatch, SID, SID_DOSSIER, SID_PROCESSUS)
    assert M._sid_owner_settings() == SID


def test_depot_hors_profil_prend_le_proprietaire_du_dossier(monkeypatch):
    _sources_sid(monkeypatch, None, SID_DOSSIER, "S-1-5-18")
    assert M._sid_owner_settings() == SID_DOSSIER


def test_dossier_aux_administrateurs_prend_le_compte_du_processus(monkeypatch):
    _sources_sid(monkeypatch, None, "S-1-5-32-544", SID_PROCESSUS)
    assert M._sid_owner_settings() == SID_PROCESSUS


def test_aucun_compte_utilisateur_reste_un_refus(monkeypatch):
    for dossier, processus in (("S-1-5-32-544", "S-1-5-18"), ("", None), ("S-1-1-0", "S-1-5-20")):
        _sources_sid(monkeypatch, None, dossier, processus)
        assert M._sid_owner_settings() is None, (dossier, processus)


def test_la_quarantaine_garde_son_refus_ferme(monkeypatch, tmp_path):
    """Le repli ne vaut que pour la lecture de settings.yml : approuver un pair exige toujours le profil."""
    import pytest
    if sys.platform != "win32":
        pytest.skip("ProfileList est un registre Windows")
    import tools.forge_pair_quarantaine as Q
    monkeypatch.setattr(Q, "ROOT", Path("Q:/hors/de/tout/profil"))
    assert Q._sid_owner() is None
