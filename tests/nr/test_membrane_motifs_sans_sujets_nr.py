"""NR audit Cloudflare 18/12, F-1117770a23 (primitive, controle Mammouth check-004, confirme sur alpha) : un seul try
couvrait la liste des sujets prives ET les motifs de secrets ; une liste illisible sautait aussi le masquage des jetons
prefixes. Les deux couvertures sont desormais independantes. (Nom sans « secrets » : .gitignore:106 `*_secrets*`.)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_membrane_b64_outil_nr import _membrane  # noqa: E402

try:
    from nokido_agent.app import forge_sovereign_membrane as M
except ImportError:  # pragma: no cover
    import forge_sovereign_membrane as M

JETON = "ghp" + "_" + "A1b2C3d4" * 4 + "E5f6"  # forme de jeton GitHub, construit (jamais un vrai)


def _sujets_illisibles():
    raise RuntimeError("liste des sujets corrompue")


def test_jeton_prefixe_masque_meme_si_sujets_illisibles(tmp_path, monkeypatch):
    """Chemin NON reversible (celui du constat) : les motifs de secrets s'appliquent sans la liste des sujets."""
    m = _membrane(tmp_path)
    monkeypatch.setattr(M, "_sujets_compiles", _sujets_illisibles)
    w = m.wrap(f"pousse avec {JETON} sur le depot", reversible=False)
    assert JETON not in w.content, "jeton prefixe envoye en clair parce que la liste des sujets etait illisible"


def test_chemin_reversible_ferme_si_sujets_illisibles(tmp_path, monkeypatch):
    """Chemin reversible : liste illisible = exception (fail-closed), jamais un envoi en clair."""
    m = _membrane(tmp_path)
    monkeypatch.setattr(M, "_sujets_compiles", _sujets_illisibles)
    try:
        w = m.wrap(f"pousse avec {JETON} sur le depot", reversible=True)
    except RuntimeError:
        return
    assert JETON not in w.content


def test_jeton_prefixe_masque_cas_nominal(tmp_path):
    w = _membrane(tmp_path).wrap(f"pousse avec {JETON} sur le depot", reversible=True)
    assert JETON not in w.content
