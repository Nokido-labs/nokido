"""NR 22/11 (owner : « fais travailler mammouth ») : avec le couple groq/openai/gpt-oss-120b, Mammouth rendait une
session ACP VIDE (0 token en entree comme en sortie), six fois, jusqu'a ouvrir son coupe-circuit, sans motif nomme.
`_env_mammouth` lancait l'enfant SANS la cle du fournisseur quand elle etait illisible au coffre (source qui se tait).
Contrat : cle illisible -> refus NOMME avant tout lancement ; cle presente -> posee dans l'env."""
import importlib

import pytest

te = importlib.import_module("nokido_agent.tools.forge_task_executor")


def _profil_autorise(monkeypatch, tmp_path):
    monkeypatch.setattr(te, "preparer_profil_mammouth", lambda slot: tmp_path)
    monkeypatch.setattr(te, "_slot_autorise", lambda profil: True)
    monkeypatch.setattr(te, "_env_profil_mammouth", lambda profil: {})


def test_cle_illisible_refus_nomme_avant_lancement(monkeypatch, tmp_path):
    _profil_autorise(monkeypatch, tmp_path)
    monkeypatch.setattr(te, "_lire_cle_fournisseur", lambda nom: None)
    with pytest.raises(te.CleFournisseurIllisible) as exc:
        te._env_mammouth("groq/openai/gpt-oss-120b")
    assert "groq/openai/gpt-oss-120b" in str(exc.value)


def test_cle_presente_posee_dans_l_env(monkeypatch, tmp_path):
    _profil_autorise(monkeypatch, tmp_path)
    monkeypatch.setattr(te, "_lire_cle_fournisseur", lambda nom: "valeur-factice")
    env = te._env_mammouth("groq/openai/gpt-oss-120b")
    assert env.get(te._env_cle_fournisseur("groq/openai/gpt-oss-120b")) == "valeur-factice"
