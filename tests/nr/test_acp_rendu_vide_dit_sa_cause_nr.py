"""NR : une session ACP qui rend VIDE doit dire pourquoi (stopReason, fragments, notes, usage)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_acp_client


class _FakeClient(forge_acp_client.ACPClient):
    """Client ACP double sans sous-processus."""

    def __init__(self, notes=None, chunks=None, stop_reason="end_turn", usage=None):
        super().__init__(cmd=["echo"], cwd=".")
        self._fake_notes = notes or []
        self._fake_chunks = chunks or []
        self._fake_stop_reason = stop_reason
        self._fake_usage = usage

    def request(self, method, params=None, timeout=60):
        for note in self._fake_notes:
            self._handle_note(note)
        for chunk in self._fake_chunks:
            self._chunks.append(chunk)
        res = {"stopReason": self._fake_stop_reason}
        if self._fake_usage is not None:
            res["usage"] = self._fake_usage
        return res


def test_acp_rendu_vide_end_turn_sans_fragment():
    c = _FakeClient(stop_reason="end_turn", usage={"input_tokens": 10, "output_tokens": 0})
    rep = c.prompt("sid-1", "bonjour")
    assert rep["stopReason"] == "end_turn"
    assert "[ACP vide]" in rep["text"]
    assert "stopReason=end_turn" in rep["text"]
    assert "fragments=0" in rep["text"]
    assert "input_tokens" in rep["text"]


def test_acp_rendu_vide_note_429_rate_limit():
    notes = [
        {
            "method": "session/update",
            "params": {
                "update": {
                    "sessionUpdate": "error",
                    "message": "429 rate limit exceeded",
                }
            },
        }
    ]
    c = _FakeClient(notes=notes, stop_reason="end_turn")
    rep = c.prompt("sid-2", "bonjour")
    assert "[ACP vide]" in rep["text"]
    assert "429 rate limit exceeded" in rep["text"]


def test_acp_rendu_vide_masque_jeton_dans_note():
    # 20/11 : une vraie cle groq = gsk_ + 52 car. ; le motif du redacteur exige {50,} (forge_secret_guard:671).
    # Le temoin d'origine etait trop court : le redacteur avait raison, le test non.
    faux_jeton = "gsk_" + "Z9" * 26 + "A1B2C3D4E5F6G7H8I9J0K1L2M3N4O5P6"
    notes = [
        {
            "method": "session/update",
            "params": {
                "update": {
                    "sessionUpdate": "warning",
                    "message": f"erreur auth avec {faux_jeton}",
                }
            },
        }
    ]
    c = _FakeClient(notes=notes, stop_reason="end_turn")
    rep = c.prompt("sid-3", "bonjour")
    assert "[ACP vide]" in rep["text"]
    assert faux_jeton not in rep["text"]


def test_acp_rendu_non_vide_inchange():
    c = _FakeClient(chunks=["Reponse ", "valide."], stop_reason="end_turn")
    rep = c.prompt("sid-4", "bonjour")
    assert rep["text"] == "Reponse valide."
    assert "[ACP vide]" not in rep["text"]
