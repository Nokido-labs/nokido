"""NR PUB-INTERIM-003 (owner 20/12 03 h 05) : promotion publique `next` par double confirmation au tray.

« demande moi plutot via le tray double confirmation, pour creer temporairement les deux go publics juste sur cet
envoi ». Le hub depose l'ordre `promo-next` (revision scellee), le tray pose deux fenetres Oui, le decideur du hub
re-verifie le sceau, et les confirmations GO_PUBLIC n'existent que dans l'environnement du processus enfant.
"""
import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app import forge_ordres_bureau as OB  # noqa: E402

SHA = "79dde622a88e1e0955d02902a5d1dcc9f4253a43"


def _deposer(cible=SHA):
    return asyncio.run(OB.demander_ordre("CLAUDE_TEST", "promo-next", raison="nr", cible=cible))


def test_cible_non_hex_refusee():
    for c in ("", "79dde622a", "alpha", SHA + "0", SHA.upper(), SHA[:-1] + "g"):
        assert _deposer(c)["etat"] == OB.REFUSE, c


def test_depot_scelle_puis_decideur_autorise():
    r = _deposer()
    assert r["etat"] == OB.DEPOSE and r.get("a_valider") is True
    res = OB.decideur_promo_next(SHA, True, parametres={"sha": SHA}, ordre_id=r["ordre"])
    assert isinstance(res, dict) and res.get("ok") is True and res.get("sha") == SHA


def test_non_et_parametres_alteres_refuses():
    r = _deposer()
    assert isinstance(OB.decideur_promo_next(SHA, False, parametres={"sha": SHA}, ordre_id=r["ordre"]), str)
    r = _deposer()
    autre = "0" * 40
    res = OB.decideur_promo_next(autre, True, parametres={"sha": autre}, ordre_id=r["ordre"])
    assert isinstance(res, dict) and res.get("ok") is False
    res = OB.decideur_promo_next(SHA, True, parametres={"sha": SHA}, ordre_id="ordre-inconnu")
    assert isinstance(res, dict) and res.get("ok") is False


def test_chemin_reel_tray_prend_puis_decide():
    """20/12 03 h 13 (ordre-22fcb830751b, deux Oui owner) : `decider` ne passait pas les parametres scelles a
    promo-next -> « REFUS : parametres absents ». Le NR appelait le decideur en direct : il passe par le chemin
    reel (prise par le TRAY, puis decider)."""
    r = _deposer()
    pris = None
    for _ in range(50):
        p = OB.prendre("TRAY")
        o = (p or {}).get("ordre") or {}
        if o.get("id") == r["ordre"]:
            pris = o
            break
        if not o:
            break
    assert pris is not None and pris.get("action") == "promo-next"
    d = OB.decider("TRAY", r["ordre"], True)
    retour = d.get("retour")
    assert isinstance(retour, dict) and retour.get("ok") is True and retour.get("sha") == SHA, d


def test_go_public_seulement_dans_l_env_enfant(monkeypatch):
    monkeypatch.delenv("NOKIDO_GO_PUBLIC_1", raising=False)
    monkeypatch.delenv("NOKIDO_GO_PUBLIC_2", raising=False)
    from tools.forge_publication_gate import CONFIRM_1, CONFIRM_2
    argv, env = OB.preparer_promo_next(SHA, os.environ)
    assert env["NOKIDO_GO_PUBLIC_1"] == CONFIRM_1 and env["NOKIDO_GO_PUBLIC_2"] == CONFIRM_2
    assert "NOKIDO_GO_PUBLIC_1" not in os.environ and "NOKIDO_GO_PUBLIC_2" not in os.environ
    assert argv[-5:] == ["--interim", "--source", SHA, "--push", "--assume-yes"] or \
        argv[-4:] == ["--interim", "--source", SHA, "--push"]
    try:
        OB.preparer_promo_next("abc", os.environ)
    except ValueError:
        pass
    else:
        raise AssertionError("revision non hex acceptee")


def test_tray_deux_fenetres_et_aucun_go_public_durable():
    # 20/12 (cliquet CI-HERM-SOURCE-002) : lu sur l'ARBRE syntaxique, plus sur une sous-chaine du texte source.
    import ast
    arbre = ast.parse((ROOT / "tools" / "nokido_tray.py").read_text(encoding="utf-8"))

    def _nom(f):
        return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)

    assert any(isinstance(n, ast.FunctionDef) and n.name == "_confirmer_publication_par_fenetre" for n in ast.walk(arbre))
    appels = [c for c in ast.walk(arbre) if isinstance(c, ast.Call)]
    assert any(_nom(c.func) == "preparer_promo_next" for c in appels)
    # aucun GO public DURABLE : ni os.environ["NOKIDO_GO_PUBLIC..."] ecrit, ni putenv
    assert not any(isinstance(s, ast.Subscript) and isinstance(s.value, ast.Attribute) and s.value.attr == "environ"
                   and str(getattr(s.slice, "value", "")).startswith("NOKIDO_GO_PUBLIC") for s in ast.walk(arbre))
    assert not any(_nom(c.func) == "putenv" for c in appels)
