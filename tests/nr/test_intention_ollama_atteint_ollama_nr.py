"""NR 01/12 (arbre d'intentions, 1er cas) : l'intention d'utiliser Ollama doit atteindre OLLAMA, pas son voisin.

Mesure : la digestion (forge_watch_agent._llm_digest_souverain) declare `declare_ollama_intent` -> ecrivait
`llama.wanted`, que DEP_INTENT associe au port 8091 (llama-server) ; le port 11434 (Ollama) n'avait AUCUN drapeau,
donc intentionFraiche(11434)=null et la « GPU quarantine » du superviseur endormait Ollama en pleine generation
(statut sleeping 14:57:38, « modele local muet », ConnectionReset, toute la journee). Regle : ollama.wanted <-> 11434."""
import re
from pathlib import Path

from nokido_agent.app import forge_resource_manager as frm

TS = Path(__file__).resolve().parents[2] / "proxy_deno" / "core" / "supervisor_intention.ts"


def _dep_intent() -> dict:
    bloc = re.search(r"DEP_INTENT[^{]*\{(.*?)\};", TS.read_text(encoding="utf-8"), re.S).group(1)
    return {int(p): f for p, f in re.findall(r"(\d+)\s*:\s*\"([^\"]+)\"", bloc)}


def test_ollama_11434_a_son_drapeau():
    assert _dep_intent().get(11434) == "ollama.wanted"


def test_declare_ollama_intent_pose_ollama_wanted(tmp_path, monkeypatch):
    sb = tmp_path / "sandbox"
    monkeypatch.setattr(frm, "_INTENT_SANDBOX_DIR", sb, raising=False)
    frm.declare_ollama_intent("qwen2.5-coder:latest", "TEST", "nr", keep_alive_s=60)
    assert (sb / "ollama.wanted").exists()
    assert not (sb / "llama.wanted").exists(), "l'intention Ollama ne doit pas reveiller llama-server (8091)"
