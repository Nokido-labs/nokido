"""NR 08/12 : /tui mourait au montage.

`app/Nokido.py::on_mount` construit `forge_core_models.SessionContext(nom)` ; le shim gelé
affecte `self.filename`, devenu une propriété SANS setter dans le canonique
(`forge_session_context.SessionContext.filename`). AttributeError avalé par Textual
(`_fatal_error`) -> session web fermée 0,3 s après le montage.
"""
import sys
import uuid
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE, RACINE / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app import forge_core_models as fcm  # noqa: E402


def test_shim_se_construit_et_garde_le_chemin_legacy():
    nom = f"nr_shim_{uuid.uuid4().hex[:8]}"
    ctx = fcm.SessionContext(nom)  # levait AttributeError: property 'filename' ... has no setter
    assert Path(ctx.filename).name == f"session_{nom}.json"
    assert not Path(ctx.filename).exists()  # nom neuf : rien chargé, rien écrit


def test_canonique_garde_son_chemin_sans_affectation():
    from app import forge_session_context as fsc

    c = fsc.SessionContext(name="nr_canon")
    assert c.filename == c._state_path()
