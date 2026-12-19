"""NR VIT-001: coherence de la vitrine HF avec le README racine."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VITRINE_DIR = ROOT / "vitrine" / "hf_space"
VITRINE_FILES = [VITRINE_DIR / "README.md", VITRINE_DIR / "index.html"]
README_PATH = ROOT / "README.md"

_PIP_RE = re.compile(r"<!--\s*PIP:BEGIN\b.*?-->.*?<!--\s*PIP:END\s*-->", re.DOTALL)
_VERSION_RE = re.compile(r"\bv?0\.\d+\.\d+\b")
_FORGE_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:github\.com|gitlab\.com|codeberg\.org|sourceforge\.net|pypi\.org)/[^\s\"'<>)]+"
)


def _strip_pip_blocks(text: str) -> str:
    return _PIP_RE.sub("", text)


def test_vitrine_sans_version_en_dur():
    """Aucune chaine de version v?0.x.y dans la vitrine hors bloc PIP genere."""
    for path in VITRINE_FILES:
        content = path.read_text(encoding="utf-8")
        cleaned = _strip_pip_blocks(content)
        matches = _VERSION_RE.findall(cleaned)
        assert not matches, f"Version en dur trouvee dans {path.name}: {matches}"
        assert "not on pypi yet" not in cleaned.lower(), (
            f"Statut PyPI en dur trouve dans {path.name}"
        )


def test_vitrine_liens_presents_dans_readme():
    """Chaque lien http(s) vers github/gitlab/codeberg/sourceforge/pypi figure dans README.md."""
    readme_text = README_PATH.read_text(encoding="utf-8")
    for path in VITRINE_FILES:
        content = path.read_text(encoding="utf-8")
        for url in _FORGE_URL_RE.findall(content):
            base_url = url.split("#", 1)[0]
            assert base_url in readme_text, (
                f"Lien {url} dans {path.name} absent de README.md"
            )


def test_vitrine_bloc_pip_identique_au_readme():
    """Si un bloc PIP:BEGIN/PIP:END est present dans la vitrine, il est identique a README.md."""
    readme_pip = _PIP_RE.findall(README_PATH.read_text(encoding="utf-8"))
    for path in VITRINE_FILES:
        blocks = _PIP_RE.findall(path.read_text(encoding="utf-8"))
        for block in blocks:
            assert readme_pip and block == readme_pip[0], (
                f"Bloc PIP dans {path.name} different de README.md"
            )
