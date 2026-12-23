"""NR audit Cloudflare 18/12, F-6970c907a1 (second controle Mammouth, confirme sur alpha) : un jeton a haute
entropie classe BASE64_SUSPECT (pas SECRET) n'est plus restitue en clair dans les ARGUMENTS d'un appel d'outil
renvoye par le fournisseur cloud ; il reste restitue dans le texte rendu localement. LAFORGE_MEMBRANE_B64_OUTIL_RESTITUE=1
rend le comportement d'avant."""
import json

try:
    from nokido_agent.app import forge_sovereign_membrane as M
except ImportError:  # pragma: no cover
    import forge_sovereign_membrane as M

JETON = "Ab3dEf5hIj7kLm9nOp1qRs3tUv"  # 26 car., majuscule + chiffre : BASE64_SUSPECT, sous le seuil SECRET


def _membrane(tmp_path):
    return M.SovereignMembrane(mission_id="nr_b64_outil", db_path=str(tmp_path / "membrane.db"), hmac_secret=b"k" * 32)


def _aller_retour(tmp_path):
    m = _membrane(tmp_path)
    w = m.wrap(f"utilise {JETON} pour la suite", reversible=True)
    assert JETON not in w.content, "le jeton devait etre aliase a l'aller"
    alias = w.alias_map[JETON]
    appels = [{"function": {"name": "http_get", "arguments": json.dumps({"h": alias})}}]
    texte = m.unwrap(f"je reprends {alias}", tool_calls=appels)
    return texte, json.loads(appels[0]["function"]["arguments"])["h"], alias


def test_jeton_b64_reste_alias_dans_l_argument_d_outil(tmp_path, monkeypatch):
    monkeypatch.delenv("LAFORGE_MEMBRANE_B64_OUTIL_RESTITUE", raising=False)
    texte, arg, alias = _aller_retour(tmp_path)
    assert arg == alias, "jeton BASE64_SUSPECT restitue en clair dans un argument d'outil choisi par le fournisseur"
    assert JETON in texte, "le texte rendu localement doit rester restitue"


def test_unwrap_objet_garde_l_alias_dans_les_arguments(tmp_path, monkeypatch):
    monkeypatch.delenv("LAFORGE_MEMBRANE_B64_OUTIL_RESTITUE", raising=False)
    m = _membrane(tmp_path)
    alias = m.wrap(f"utilise {JETON}", reversible=True).alias_map[JETON]
    msg = {"content": f"je reprends {alias}",
           "tool_calls": [{"function": {"name": "http_get", "arguments": json.dumps({"h": alias})}}]}
    out = m.unwrap_objet(msg)
    assert json.loads(out["tool_calls"][0]["function"]["arguments"])["h"] == alias
    assert JETON in out["content"]


def test_interrupteur_rend_la_restitution_dans_l_outil(tmp_path, monkeypatch):
    monkeypatch.setenv("LAFORGE_MEMBRANE_B64_OUTIL_RESTITUE", "1")
    _texte, arg, _alias = _aller_retour(tmp_path)
    assert arg == JETON
