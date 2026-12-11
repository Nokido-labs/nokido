"""NR : le middleware du hub ne MUTE jamais un argument (incident 03/12 : governed_edit a ecrit 16 000 caracteres d'un
contenu de 26 148, et a confirme « relecture disque identique » — il relisait ce qu'il avait RECU, deja tronque).
Cause : tools/hub_middleware.py sanitize_string coupait toute chaine > MAX_STRING_LEN avec un simple avertissement.
PIECE DE REVUE : a placer en tests/nr/test_hub_middleware_jamais_tronquer_nr.py."""
import importlib.util
import os
from pathlib import Path

def _racine() -> Path:
    """Racine Nokido sans chemin machine : NOKIDO_ROOT, sinon le premier parent qui porte tools/hub_middleware.py."""
    if os.environ.get("NOKIDO_ROOT"):
        return Path(os.environ["NOKIDO_ROOT"])
    for p in Path(__file__).resolve().parents:
        if (p / "tools" / "hub_middleware.py").is_file():
            return p
    raise RuntimeError("racine Nokido introuvable : definir NOKIDO_ROOT ou NOD_MW_PATH")


def _mw():
    p = os.environ.get("NOD_MW_PATH") or str(_racine() / "tools" / "hub_middleware.py")
    spec = importlib.util.spec_from_file_location("hub_middleware_sous_test", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_un_argument_trop_long_est_refuse_jamais_tronque():
    mw = _mw()
    long = "a = 1\n" * ((mw.MAX_STRING_LEN // 6) + 2000)
    ok, propre, erreurs = mw.validate_arguments({"content": long}, "governed_edit")
    assert not (ok and propre.get("content") != long), (
        f"argument TRONQUE en silence : {len(long)} -> {len(propre.get('content', ''))} caracteres")
    assert ok is False and any("STRING_TROP_LONG" in e for e in erreurs), erreurs


def test_un_argument_sous_le_plafond_passe_intact():
    mw = _mw()
    court = "a = 1\n" * 100
    ok, propre, erreurs = mw.validate_arguments({"content": court}, "governed_edit")
    assert ok is True and propre["content"] == court and erreurs == []
