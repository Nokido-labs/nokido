"""NR audit Cloudflare 18/12, X-60e3a813fe (passe inter-unites, confirme sur alpha : 484 fichiers de sandbox/acp_jobs
lisibles par un compte de bac, job_07d6e72dbb33). Les fichiers ecrits par le worker portent une DACL protegee : aucun
groupe large ; un echec de pose d'ACL n'ecrit rien."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_acp_worker as W  # noqa: E402
import forge_identifiants_profil_garde as G  # noqa: E402

LARGES = {"S-1-1-0", "S-1-5-11", "S-1-5-32-545"}


@pytest.mark.skipif(os.name != "nt", reason="DACL Windows")
def test_resultat_ecrit_sans_groupe_large(tmp_path):
    cible = tmp_path / "job1.result.json"
    W._ecrire_atomique(cible, '{"ok": true}')
    assert cible.read_text(encoding="utf-8") == '{"ok": true}'
    sids = {sid for sid, _nom, _m in G._aces(str(cible))}
    assert not sids & LARGES, sids
    assert "S-1-5-18" in sids and "S-1-5-32-544" in sids


def test_echec_acl_n_ecrit_rien_et_nettoie(tmp_path, monkeypatch):
    def refus(chemin):
        raise OSError("SetNamedSecurityInfo refuse")
    monkeypatch.setattr(W, "_fermer_acl_fichier", refus)
    cible = tmp_path / "job2.result.json"
    with pytest.raises(OSError):
        W._ecrire_atomique(cible, "secret de session")
    assert not cible.exists()
    assert list(tmp_path.iterdir()) == [], "temporaire laisse sur disque"


def test_acl_posee_avant_le_contenu(tmp_path, monkeypatch):
    vus = []
    monkeypatch.setattr(W, "_fermer_acl_fichier", lambda c: vus.append(Path(c).stat().st_size))
    W._ecrire_atomique(tmp_path / "job3.result.json", "contenu")
    assert vus == [0], "ACL posee apres l'ecriture du contenu"
