"""NR 20/11 -- fournisseur « mammouth » (quota Starter PETIT et PAYE) declare comme ses voisins OpenAI-compat.
Appel explicite seulement (jamais en cascade) ; cle lue par get_secret("MAMMOUTH_API_TOKEN") ; aucun reseau reel."""
import asyncio
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

AP = pytest.importorskip("nokido_agent.app.forge_agent_proxy")
FS = pytest.importorskip("nokido_agent.app.forge_secrets")

FAUX = "faux-secret-nr-mammouth-123"


def _prov():
    return AP._PROVIDERS.get("mammouth")


def test_mammouth_est_declare():
    p = _prov()
    assert p is not None, "fournisseur 'mammouth' absent du registre ask"
    assert p.model == "mammouth-recommended"
    assert p.api_key_env == "MAMMOUTH_API_TOKEN"
    assert p.cost_tier >= 1, "quota paye : jamais tier 0 (gratuit)"


def test_mammouth_hors_cascade_automatique():
    src = (ROOT / "app" / "forge_agent_proxy.py").read_text(encoding="utf-8")
    assert not re.search(r"""\[[^\]\n]*["']mammouth["'][^\]\n]*\]""", src), "mammouth dans une liste de repli"
    for rel in ("app/forge_econome.py", "app/forge_resolver.py", "app/forge_scalable_oversight.py",
                "tools/forge_cli_swarm.py", "app/forge_grounder.py"):
        f = ROOT / rel
        if f.exists():
            texte = f.read_text(encoding="utf-8")
            if rel == "app/forge_econome.py":
                # 28/11 : SURFACES_REELLES (LOT 2, 26/11) MESURE le quota des surfaces pour le cortisol ; y nommer
                # MAMMOUTH_HEADLESS ne l'inscrit dans aucune cascade. Le reste du fichier reste verrouille.
                texte = re.sub(r"SURFACES_REELLES = \([^)]*\)", "", texte)
            assert "mammouth" not in texte.lower(), rel


def test_mammouth_lit_la_cle_par_get_secret_et_bonne_url(monkeypatch):
    appels = []
    monkeypatch.setattr(FS, "get_secret", lambda k, required=False: appels.append(k) or FAUX)
    monkeypatch.setattr(AP, "_API_KEYS", {})
    monkeypatch.delenv("MAMMOUTH_API_TOKEN", raising=False)
    capt = {}

    class _Fake:
        def __init__(self, api_key=None, base_url=None, **kw):
            capt["base_url"], capt["key"] = base_url, api_key
            self.chat = type("C", (), {"completions": type("X", (), {
                "with_raw_response": type("R", (), {"create": staticmethod(self._create)})()
            })()})()

        @staticmethod
        async def _create(**kw):
            capt["model"] = kw.get("model")
            raise RuntimeError("stop-nr-pas-de-reseau")

    import openai
    monkeypatch.setattr(openai, "AsyncOpenAI", _Fake)
    p = _prov()
    assert p is not None
    with pytest.raises(RuntimeError, match="stop-nr"):
        asyncio.run(p.ask("salut", [], "", 5, 5))
    assert "MAMMOUTH_API_TOKEN" in appels
    assert capt["base_url"] == "https://api.mammouth.ai/v1"
    assert capt["key"] == FAUX
    assert capt["model"] == "mammouth-recommended"


def test_cle_absente_erreur_claire_sans_exception_ni_fuite(monkeypatch, tmp_path):
    monkeypatch.setattr(FS, "get_secret", lambda k, required=False: None)
    monkeypatch.setattr(AP, "ROOT", tmp_path)  # pas de Nokido.env reel
    KR = pytest.importorskip("nokido_agent.app.forge_key_rotation")
    monkeypatch.setattr(KR, "resolve", lambda n: (False, None))
    monkeypatch.setattr(AP, "_API_KEYS", {})
    monkeypatch.delenv("MAMMOUTH_API_TOKEN", raising=False)
    p = _prov()
    assert p is not None
    assert not AP._load_api_key("MAMMOUTH_API_TOKEN") or p.is_available()
    raison = p.unavailable_reason()
    assert "MAMMOUTH_API_TOKEN" in raison
    assert FAUX not in raison
