"""NR S1 (21/11) -- une meme identite OAuth vue depuis deux surfaces : alerte owner + refus.

STATUT : `clientInfo.name` est DECLARE par le client (MCP, `initialize`) : falsifiable. Ce lot est un SIGNAL de
defense en profondeur, JAMAIS un controle d'authentification ni d'autorisation. Le controle conforme est la liaison
DPoP (RFC 9449, lot S2) et la rotation avec detection de reutilisation (RFC 9700 §4.14.2).

Incident : AGY desktop a copie le jeton OAuth du CLI agy et s'est presente sous l'identite du CLI.
"""
from pathlib import Path

from app import forge_oauth_clients as C

RACINE = Path(__file__).resolve().parents[2]
ID = "OAUTH_NKC_AGY"
JETON = "eyJhbGciOiJFUzI1NiJ9.SECRET-JETON-NE-DOIT-PAS-FUITER.sig"


def _alertes():
    vues = []

    def alerter(sujet, gravite, detail, emetteur):
        vues.append((sujet, gravite, detail, emetteur))
        return "ok"
    return vues, alerter


def test_premier_initialize_lie_puis_meme_nom_accepte(tmp_path):
    vues, al = _alertes()
    assert C.lier_identite_surface(ID, "antigravity-cli", tmp_path, al)[0] is True
    assert C.lier_identite_surface(ID, "antigravity-cli", tmp_path, al)[0] is True
    assert vues == []


def test_second_nom_different_refuse_et_alerte(tmp_path):
    vues, al = _alertes()
    C.lier_identite_surface(ID, "antigravity-cli", tmp_path, al)
    ok, message = C.lier_identite_surface(ID, "Antigravity", tmp_path, al)
    assert ok is False
    assert "identité déjà liée à antigravity-cli" in message
    assert "re-consentement requis" in message
    assert len(vues) == 1
    sujet, gravite, detail, _ = vues[0]
    assert sujet == "oauth:identite_deux_surfaces:" + ID
    assert gravite == "high"


def test_liaison_persistee_entre_deux_instances(tmp_path):
    vues, al = _alertes()
    C.lier_identite_surface(ID, "antigravity-cli", tmp_path, al)
    assert C.lier_identite_surface(ID, "Antigravity", tmp_path, al)[0] is False


def test_identite_non_oauth_jamais_refusee(tmp_path):
    vues, al = _alertes()
    assert C.lier_identite_surface("CLAUDE_CLI", "a", tmp_path, al)[0] is True
    assert C.lier_identite_surface("CLAUDE_CLI", "b", tmp_path, al)[0] is True
    assert vues == [] and list(tmp_path.iterdir()) == []


def test_client_info_absent_observe_pas_refuse(tmp_path):
    vues, al = _alertes()
    C.lier_identite_surface(ID, "antigravity-cli", tmp_path, al)
    assert C.lier_identite_surface(ID, "", tmp_path, al)[0] is True
    assert C.lier_identite_surface(ID, None, tmp_path, al)[0] is True
    assert vues == []


def test_aucune_trace_ne_contient_le_jeton(tmp_path):
    vues, al = _alertes()
    C.lier_identite_surface(ID, "antigravity-cli", tmp_path, al)
    _, message = C.lier_identite_surface(ID, "Antigravity", tmp_path, al)
    corpus = message + repr(vues) + "".join(p.read_text(encoding="utf-8") for p in tmp_path.iterdir())
    assert JETON not in corpus and "SECRET" not in corpus


def test_hub_appelle_la_liaison_a_initialize():
    src = (RACINE / "tools" / "nokido_hub.py").read_text(encoding="utf-8")
    assert "lier_identite_surface" in src
    assert src.index("lier_identite_surface") > src.index('if method == "initialize"')
