"""NR : le manifeste d'index lit un modele d'embedding REEL, sans injection.

Revue du 22/11 (livraison 090feaa9e) : `_declared_embed_model` lisait `forge_embed_router.EMBED_MODEL_ID`, attribut
qui n'existait pas, par un import `from app import ...` que le depot n'emploie nulle part. Resultat : modele toujours
None, manifeste toujours INCONNU, jamais CONFORME ni DERIVE -- un garde-fou INERTE, alors que ses tests etaient verts
(ils injectaient `embed_model`). Ce NR passe par le chemin reel : aucune injection, aucun faiss requis.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_embed_router as er  # noqa: E402
from nokido_agent.app import forge_vector_index as fvi  # noqa: E402


def test_le_routeur_declare_son_espace_vectoriel():
    assert er.EMBED_MODEL_ID == "BAAI/bge-m3"
    assert er.EMBED_DIM == 1024


def test_le_manifeste_lit_le_modele_declare_sans_injection():
    assert fvi._declared_embed_model() == er.EMBED_MODEL_ID
