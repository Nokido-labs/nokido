"""NR: embed_etat() distingue desactive_par_politique d'une panne reseau."""

from __future__ import annotations

from nokido_agent.app import forge_embed_router, forge_pillar_arbiter


def test_embed_etat_desactive_par_politique_sans_appel_embed(monkeypatch):
    """Quand backends_autorises('embed') -> [], etat='desactive_par_politique' sans appeler embed()."""
    appels_embed: list[str] = []

    def _faux_embed(text: str, prefer: str | None = None):
        appels_embed.append(text)
        return [0.1, 0.2]

    monkeypatch.setattr(forge_pillar_arbiter, "backends_autorises", lambda _pilier: [])
    monkeypatch.setattr(forge_embed_router, "embed", _faux_embed)

    res = forge_embed_router.embed_etat("texte de test")

    assert res == {"etat": "desactive_par_politique", "vecteur": None}
    assert appels_embed == []


def test_embed_etat_indisponible_quand_autorise_mais_embed_none(monkeypatch):
    """Quand un backend est autorise mais embed() retourne None, etat='indisponible'."""
    monkeypatch.setattr(
        forge_pillar_arbiter,
        "backends_autorises",
        lambda _pilier: ["cloudflare"],
    )
    monkeypatch.setattr(forge_embed_router, "embed", lambda _text, prefer=None: None)

    res = forge_embed_router.embed_etat("texte de test")

    assert res == {"etat": "indisponible", "vecteur": None}


def test_embed_etat_ok_quand_embed_retourne_vecteur(monkeypatch):
    """Quand embed() retourne un vecteur, etat='ok' et vecteur est retourne."""
    vecteur = [0.25, 0.5, 0.75]
    monkeypatch.setattr(
        forge_pillar_arbiter,
        "backends_autorises",
        lambda _pilier: ["cloudflare"],
    )
    monkeypatch.setattr(forge_embed_router, "embed", lambda _text, prefer=None: vecteur)

    res = forge_embed_router.embed_etat("texte de test")

    assert res == {"etat": "ok", "vecteur": vecteur}
