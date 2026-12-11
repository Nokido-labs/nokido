"""NR 03/12 (owner : « tu avais encore mis des commentaires dans la commande !!! ») : le texte d'une commande
deposee au tray est la COMMANDE SEULE, copiable telle quelle dans PowerShell. Prose en tete ou commentaire `#`
en fin partent dans `raison`. Vecu : cmd-7975506192b5 = « AVANT 22 h (charger 81e2f6f3d ...) : "C:\\...python.exe" ... »."""
from __future__ import annotations

from nokido_agent.app import forge_ordres_bureau as ob


def test_prose_en_tete_part_dans_la_raison():
    texte, raison = ob._separer_commande(
        'AVANT 22 h (charger 81e2f6f3d digestion nocturne) : "C:\\py\\python.exe" "C:\\x\\ctl.py" restart W', "")
    assert texte == '"C:\\py\\python.exe" "C:\\x\\ctl.py" restart W'
    assert "AVANT 22 h" in raison


def test_commentaire_final_part_dans_la_raison():
    texte, raison = ob._separer_commande('"C:\\py\\python.exe" outil.py --go  # a lancer ce soir', "deja")
    assert texte == '"C:\\py\\python.exe" outil.py --go'
    assert "a lancer ce soir" in raison and "deja" in raison


def test_commande_pure_inchangee():
    for c in ('"C:\\py\\python.exe" "C:\\x\\ctl.py" restart W', '& "C:\\a b\\x.exe" --y', "git status",
              'Get-Process -Name "x" | Select-Object -First 3'):
        assert ob._separer_commande(c, "") == (c, "")


def test_un_diese_dans_une_chaine_n_est_pas_un_commentaire():
    c = 'git commit -m "fix #12"'
    assert ob._separer_commande(c, "") == (c, "")


def test_le_depot_stocke_la_commande_pure(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, "COMMANDES", tmp_path / "commandes.jsonl")
    c = ob.deposer_commande("TEST", 'Avant ce soir : "C:\\py\\python.exe" outil.py', "")
    assert c["texte"] == '& "C:\\py\\python.exe" outil.py'
    assert "Avant ce soir" in c["raison"]
