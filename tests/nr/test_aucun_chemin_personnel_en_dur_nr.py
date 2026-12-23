"""NR : aucun chemin personnel en dur dans proxy_deno/main.ts ni dans les hooks git."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

CIBLES = [
    ROOT / "proxy_deno" / "main.ts",
    ROOT / ".githooks" / "pre-commit",
    ROOT / ".githooks" / "post-commit",
    ROOT / ".githooks" / "pre-push",
]

MOTIFS_INTERDITS = (
    "%USERPROFILE%",
    "Script python IA/LaForge",
)


def test_dossier_app_deno_decode() -> None:
    """URL.pathname est encode (%20) : le depot vit sous un chemin a espaces, un sys.path non decode est faux."""
    src = (ROOT / "proxy_deno" / "main.ts").read_text(encoding="utf-8")
    for ligne in src.splitlines():
        if 'new URL("../app/", import.meta.url)' in ligne:
            assert "decodeURIComponent(" in ligne, ligne.strip()
            break
    else:
        raise AssertionError("derivation du dossier app/ introuvable dans main.ts")


def test_aucun_chemin_personnel_en_dur() -> None:
    for cible in CIBLES:
        contenu = cible.read_text(encoding="utf-8")
        for motif in MOTIFS_INTERDITS:
            assert motif not in contenu, f"Chemin personnel en dur ({motif!r}) trouve dans {cible}"
