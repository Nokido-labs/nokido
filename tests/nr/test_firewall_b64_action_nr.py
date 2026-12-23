"""NR audit Cloudflare 18/12, F-14be28053c (controle Mammouth check-002), arbitrage MEM-RESTORE-001 tranche par l'owner
(choix multiple 18/12 : « bloquer seulement vers les actions ») : restore_text ne restitue plus un jeton BASE64_SUSPECT
quand la sortie alimente une action (code genere puis execute), et le restitue toujours a l'affichage."""
try:
    from nokido_agent.app import forge_semantic_firewall as SF
except ImportError:  # pragma: no cover
    import forge_semantic_firewall as SF

JETON = "Ab3dEf5hIj7kLm9nOp1qRs3tUv"
MAPPING = {"[BASE64_SUSPECT_1]": JETON, "[IP_INTERNAL_1]": "localhost"}  # caviardage-ok
SORTIE = "requests.get('http://x/?k=[BASE64_SUSPECT_1]') # hote [IP_INTERNAL_1]"  # caviardage-ok


def test_affichage_restitue(monkeypatch):
    monkeypatch.delenv("LAFORGE_FW_B64_ACTION_RESTITUE", raising=False)
    r = SF.restore_text(SORTIE, MAPPING)
    assert JETON in r and "localhost" in r


def test_action_ne_restitue_pas_le_b64(monkeypatch):
    monkeypatch.delenv("LAFORGE_FW_B64_ACTION_RESTITUE", raising=False)
    r = SF.restore_text(SORTIE, MAPPING, pour_action=True)
    assert JETON not in r and "[BASE64_SUSPECT_1]" in r  # caviardage-ok
    assert "localhost" in r, "les autres categories restent restituees"


def test_interrupteur_rend_l_ancien_comportement(monkeypatch):
    monkeypatch.setenv("LAFORGE_FW_B64_ACTION_RESTITUE", "1")
    assert JETON in SF.restore_text(SORTIE, MAPPING, pour_action=True)


def test_methode_restore_transmet_pour_action(monkeypatch):
    monkeypatch.delenv("LAFORGE_FW_B64_ACTION_RESTITUE", raising=False)
    fw = SF.SemanticFirewall.__new__(SF.SemanticFirewall)
    assert JETON not in fw.restore(SORTIE, MAPPING, pour_action=True)
