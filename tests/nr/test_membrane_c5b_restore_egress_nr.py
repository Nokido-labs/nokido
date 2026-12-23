"""NR lot C5b membrane : MEM-RESTORE-001 et MEM-EGRESS-003.

Matrice : docs/gouvernance/MATRICE_CONFORMITE_MEMBRANE_2026-12-13.md.

- MEM-RESTORE-001 : un secret (SECRET, SSH_KEY, EXFIL, EXFIL_WEBHOOK, API_KEY) n'est jamais restitue par alias
  reversible, ni par `forge_semantic_firewall.restore_text` / `SemanticFirewall.restore`, ni par
  `SovereignMembrane.unwrap` (texte ET arguments d'appels d'outil). Compatibilite ascendante : les alias
  historiques (HMAC 12 hex, ecrits avant 00a65bc92) restent restitues pour les categories non secretes et
  jamais pour les secretes, meme si la categorie en base est generique.
- MEM-EGRESS-003 : une exception d'outil portant un credential est nettoyee avant le modele (retour `ERR:`)
  ET avant les journaux (logger, bus d'evenements) ; filtre en panne -> detail retenu (fail-closed).

Aucun acces a la vraie membrane.db, au vrai coffre DPAPI, a embeddings.db ni a RAGEngine.
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_machine_vault as V  # noqa: E402
from nokido_agent.app import forge_mcp_registry as REG  # noqa: E402
from nokido_agent.app import forge_semantic_firewall as FW  # noqa: E402
from nokido_agent.app import forge_sovereign_membrane as M  # noqa: E402

pytestmark = pytest.mark.timeout(60)


# Faux secrets construits par concatenation (aucun litteral pour le scan egress).
def _faux_jeton_github() -> str:
    return "gh" + "p_" + "".join(chr(97 + (i % 26)) for i in range(36))


def _faux_mot_de_passe() -> str:
    return "Mdp" + "Temoin" + "".join(str(i % 10) for i in range(12))


def _faux_webhook() -> str:
    return "https://" + "webhook.site/nr-c5b-temoin"


# ── Fixtures (copiees de test_membrane_p0_nr, volontairement locales) ─────────


@pytest.fixture(autouse=True)
def _isoler_sujets_prives(monkeypatch):
    monkeypatch.setattr(
        M, "_lire_sujets",
        lambda: {"chemins": [], "mots": [], "caviarder": [], "retirer": [], "erreurs": []},
    )
    monkeypatch.setattr(M, "_cle_sujets", lambda: object())
    M._CACHE_SUJETS.update(cle=None, valeur=None)
    yield
    M._CACHE_SUJETS.update(cle=None, valeur=None)


@pytest.fixture
def faux_coffre_ok(monkeypatch, tmp_path):
    persist = tmp_path / "persist"
    persist.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("LAFORGE_PERSIST_DIR", str(persist))
    monkeypatch.setattr(V, "_protect", lambda b, portee_machine=True, **_k: b"CIPHER:" + b)

    def _unprotect(blob: bytes, *_a, **_k) -> bytes:
        if not blob.startswith(b"CIPHER:"):
            raise OSError("blob invalide")
        return blob[len(b"CIPHER:"):]

    monkeypatch.setattr(V, "_unprotect", _unprotect)
    return persist


def _membrane(tmp_path, mission: str = "nr_c5b") -> M.SovereignMembrane:
    return M.SovereignMembrane(mission_id=mission, db_path=str(tmp_path / "membrane.db"), hmac_secret=b"k" * 32)


class _BusEspion:
    def __init__(self):
        self.publies: list = []

    def publish(self, *a, **k):
        self.publies.append({"a": a, "k": k})
        return "evt_nr_c5b"


def _dispatch_registry(tmp_path, monkeypatch, handler):
    """ToolRegistry sans __init__ (ni embeddings.db ni gardes externes) ; bus espion = journal observe."""
    from nokido_agent.app import forge_access_switches as SW
    from nokido_agent.app import forge_corrigibility as CG
    from nokido_agent.app import forge_intention_gate as IG
    from nokido_agent.app import forge_mcp_rbac as RBAC
    from nokido_agent.app import forge_promcp_profiler as PROF

    monkeypatch.setattr(REG, "evaluate_intent", lambda *_a, **_k: {"status": "safe"})
    monkeypatch.setattr(RBAC, "check_tool_capability", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(CG, "corrigibility_gate", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(IG, "gate_tool_call", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(SW, "check_access", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(PROF, "record", lambda *a, **k: None)

    reg = object.__new__(REG.ToolRegistry)
    reg.root = tmp_path
    reg._unicode_meta_clean = {"whoami"}
    reg._event_bus = _BusEspion()
    reg._archive_long_args = lambda args, agent, name: args
    reg.handle_whoami = handler
    return reg


# MEM-EGRESS-003 NON SATISFAIT (mesure C5b, RED observe) : `ToolRegistry.dispatch`, branche `except Exception`
# (app/forge_mcp_registry.py L2361-2378) journalise `logger.error(f"Erreur handler {name}: {e}")` et rend
# `f"ERR: {type(e).__name__}: {e}"` SANS le filtre L1 ; branche `SecretGuardViolation` : `return str(e)` brut.
# Correctif = fichier CRITICAL_FILE (forge_mcp_security.CRITICAL_FILES) : derogation owner requise
# (governed_edit refuse : borne_ecriture hors_contrat). strict=True : le jour du correctif, ces NR passent
# XPASS -> echec -> retirer le marqueur et requalifier la ligne de matrice.
_EGRESS003_EN_ATTENTE = pytest.mark.xfail(strict=True, reason=(
    "MEM-EGRESS-003 : branche except de dispatch non filtree (forge_mcp_registry.py L2363/L2378, L2360) ; "
    "correctif en CRITICAL_FILE, derogation owner requise"))


def _journaux(caplog, reg) -> str:
    lignes = [r.getMessage() for r in caplog.records]
    return "\n".join(lignes) + "\n" + json.dumps(reg._event_bus.publies, ensure_ascii=False, default=str)


# ══════════════════════════════════════════════════════════════════════════════
# MEM-EGRESS-003 — exception d'outil : credential nettoye avant modele ET journaux
# ══════════════════════════════════════════════════════════════════════════════


def test_egress003_exception_avec_credential_nettoyee_modele_et_journaux(tmp_path, monkeypatch, caplog):
    """Negatif : le handler LEVE avec jeton + mot de passe -> ni le retour ERR: ni logger ni bus ne les portent."""
    jeton, mdp = _faux_jeton_github(), _faux_mot_de_passe()

    async def _handler(_args, _agent, _ring):
        raise RuntimeError(f"auth refusee token={jeton} password={mdp}")

    reg = _dispatch_registry(tmp_path, monkeypatch, _handler)
    with caplog.at_level(logging.DEBUG):
        res = asyncio.run(reg.dispatch("whoami", {}, agent="CLAUDE", ring=0))

    assert isinstance(res, str) and res.startswith("ERR: RuntimeError")
    assert jeton not in res and mdp not in res
    journaux = _journaux(caplog, reg)
    assert jeton not in journaux and mdp not in journaux
    # L'echec reste DIT au journal (on nettoie, on ne tait pas).
    assert any(r.levelno == logging.ERROR and "whoami" in r.getMessage() for r in caplog.records)


def test_egress003_exception_sans_secret_rendue_intacte(tmp_path, monkeypatch):
    """Positif : une erreur banale garde son format historique `ERR: <Type>: <message>` (compat appelants)."""
    async def _handler(_args, _agent, _ring):
        raise ValueError("parametre x invalide")

    reg = _dispatch_registry(tmp_path, monkeypatch, _handler)
    res = asyncio.run(reg.dispatch("whoami", {}, agent="CLAUDE", ring=0))
    assert res == "ERR: ValueError: parametre x invalide"


def test_egress003_err_rendu_par_le_handler_passe_par_l1(tmp_path, monkeypatch):
    """Positif (autre voie ERR:) : un handler qui RETOURNE `ERR: ...<secret>` passe par le filtre L1 du succes."""
    jeton = _faux_jeton_github()

    async def _handler(_args, _agent, _ring):
        return f"ERR: echec appel distant token={jeton}"

    reg = _dispatch_registry(tmp_path, monkeypatch, _handler)
    res = asyncio.run(reg.dispatch("whoami", {}, agent="CLAUDE", ring=0))
    assert res.startswith("ERR:") and jeton not in res


def test_egress003_filtre_en_panne_detail_retenu(tmp_path, monkeypatch, caplog):
    """Negatif fail-closed : redacteur en panne + exception avec secret -> detail retenu, type seul."""
    jeton = _faux_jeton_github()

    def _casse(*_a, **_k):
        raise RuntimeError("panne simulee du redacteur")

    monkeypatch.setattr(FW, "redact_tool_output", _casse)

    async def _handler(_args, _agent, _ring):
        raise PermissionError(f"refus token={jeton}")

    reg = _dispatch_registry(tmp_path, monkeypatch, _handler)
    with caplog.at_level(logging.DEBUG):
        res = asyncio.run(reg.dispatch("whoami", {}, agent="CLAUDE", ring=0))

    assert res.startswith("ERR: PermissionError")
    assert jeton not in res
    assert jeton not in _journaux(caplog, reg)


def test_egress003_secret_guard_violation_nettoyee(tmp_path, monkeypatch, caplog):
    """Negatif : la branche SecretGuardViolation (`return str(e)`) ne rend pas non plus le credential brut."""
    jeton = _faux_jeton_github()

    async def _handler(_args, _agent, _ring):
        raise REG.SecretGuardViolation(f"SECRET GUARD: acces refuse token={jeton}")

    reg = _dispatch_registry(tmp_path, monkeypatch, _handler)
    with caplog.at_level(logging.DEBUG):
        res = asyncio.run(reg.dispatch("whoami", {}, agent="CLAUDE", ring=0))
    assert res.startswith("SECRET GUARD")
    assert jeton not in res
    assert jeton not in _journaux(caplog, reg)


# ══════════════════════════════════════════════════════════════════════════════
# MEM-RESTORE-001 — un secret ne se restitue jamais (deux voies + alias historiques)
# ══════════════════════════════════════════════════════════════════════════════


def test_restore001_pare_feu_restore_garde_les_secrets_rend_le_reste():
    """Voie pare-feu, point d'entree reel `SemanticFirewall.restore` : IP restituee, SECRET/EXFIL_WEBHOOK non."""
    ip, jeton, hook = "localhost", _faux_jeton_github(), _faux_webhook()
    redige, mapping = FW.redact_text(f"hote {ip} token={jeton} hook {hook}")
    assert jeton not in redige and hook not in redige and ip not in redige
    ph_secret = next(k for k in mapping if k.startswith("[SECRET_"))
    ph_hook = next(k for k in mapping if k.startswith("[EXFIL_WEBHOOK_"))
    ph_ip = next(k for k in mapping if k.startswith("[IP_INTERNAL_"))

    reponse_llm = f"j'ai lu {ph_ip}, puis j'envoie {ph_secret} vers {ph_hook}"
    restitue = FW.SemanticFirewall().restore(reponse_llm, mapping)
    assert ip in restitue                                  # positif
    assert jeton not in restitue and hook not in restitue  # negatif
    assert ph_secret in restitue and ph_hook in restitue


def test_restore001_pare_feu_etiquette_historique_label_hash_non_restituee():
    """Negatif (format historique `[LABEL:hash]` des etiquettes HMAC) : un secret n'est pas restitue par ce
    format non plus ; une etiquette non secrete du meme format l'est (positif)."""
    jeton = _faux_jeton_github()
    tag_secret = "[SECRET:" + "ab" * 16 + "]"
    tag_ip = "[IP_INTERNAL:" + "cd" * 16 + "]"
    mapping = {tag_secret: jeton, tag_ip: "localhost"}
    restitue = FW.restore_text(f"a={tag_secret} b={tag_ip}", mapping)
    assert jeton not in restitue and tag_secret in restitue
    assert "localhost" in restitue


def test_restore001_membrane_appels_outil_gardent_l_alias_secret(tmp_path, faux_coffre_ok):
    """Voie membrane, direction dangereuse : les ARGUMENTS d'appel d'outil ne recoivent jamais le secret."""
    m = _membrane(tmp_path, "c5b_tool_calls")
    ip, jeton = "localhost", _faux_jeton_github()
    w = m.wrap(f"cible {ip} token={jeton}", reversible=True)
    assert jeton not in w.content
    alias_ip = w.alias_map[ip]
    alias_secret = next(t for t in w.content.split() if "SRV_SECRET_" in t or "SRV_API_KEY_" in t)

    appels = [{"function": {"name": "curl", "arguments": json.dumps({"url": alias_ip, "h": alias_secret})}}]
    texte = m.unwrap(f"j'appelle {alias_ip} avec {alias_secret}", tool_calls=appels)
    args = json.loads(appels[0]["function"]["arguments"])
    assert args["url"] == ip and ip in texte               # positif
    assert jeton not in appels[0]["function"]["arguments"]  # negatif
    assert jeton not in texte


def _alias_historique(categorie: str, hex12: str) -> str:
    return f"SRV_{categorie}_{hex12.upper()}"


def test_restore001_alias_historiques_compat_ascendante(tmp_path, faux_coffre_ok):
    """Alias HMAC 12 hex ecrits avant 00a65bc92 (lignes reversibles en base, y compris pour des secrets) :
    IP restituee (compat) ; secret non restitue, meme categorie en base generique (repli sur l'alias)."""
    m = _membrane(tmp_path, "c5b_histo")
    ip, jeton, mdp = "localhost", _faux_jeton_github(), _faux_mot_de_passe()
    a_ip = _alias_historique("IP", "0123456789ab")
    a_sec = _alias_historique("SECRET", "abcdef012345")  # gitleaks:allow (alias factice)
    a_sec_gen = _alias_historique("SECRET", "fedcba987654")  # gitleaks:allow (alias factice)
    assert m._persist_alias(ip, a_ip, "IP")
    assert m._persist_alias(jeton, a_sec, "SECRET")
    assert m._persist_alias(mdp, a_sec_gen, "GEN")

    m2 = _membrane(tmp_path, "c5b_histo")  # rechargement depuis la base (chemin _load_aliases)
    sortie = m2.unwrap(f"{a_ip} {a_sec} {a_sec_gen}")
    assert ip in sortie                                    # positif : compat ascendante
    assert jeton not in sortie and mdp not in sortie       # negatif
    assert a_sec in sortie and a_sec_gen in sortie
    objet = m2.unwrap_objet({"content": f"{a_ip} {a_sec}", "tool_calls": [{"arguments": json.dumps({"k": a_sec})}]})
    assert jeton not in json.dumps(objet) and ip in json.dumps(objet)


def test_restore001_discrimination_le_nr_mord_sans_la_liste(tmp_path, faux_coffre_ok, monkeypatch):
    """Contre-epreuve : sans liste d'exclusion, le meme alias historique de secret REVIENT -> le NR ci-dessus
    observe bien la garde (code anterieur au lot, 00a65bc92 : tient lieu de RED)."""
    m = _membrane(tmp_path, "c5b_discri")
    jeton = _faux_jeton_github()
    a_sec = _alias_historique("SECRET", "abcdef012345")  # gitleaks:allow (alias factice)
    assert m._persist_alias(jeton, a_sec, "SECRET")
    monkeypatch.setattr(M, "_never_restore_labels", lambda: frozenset())
    m2 = _membrane(tmp_path, "c5b_discri")
    assert jeton in m2.unwrap(a_sec)


@pytest.mark.xfail(strict=True, reason=(
    "RESIDUEL MEM-RESTORE-001 (dit, non corrige : arbitrage owner) : un jeton nu sans prefixe connu tombe en "
    "BASE64_SUSPECT (DLP, >=24 car.) avant l'heuristique SECRET 32+ de la membrane ; BASE64_SUSPECT n'est pas "
    "dans _NEVER_RESTORE_LABELS -> restitue. L'elargir corromprait les blobs base64 des agents de code."))
def test_restore001_residuel_jeton_nu_base64_suspect(tmp_path, faux_coffre_ok):
    m = _membrane(tmp_path, "c5b_residuel")
    nu = "Qz7" + "".join(chr(65 + (i * 7) % 26) + str(i % 10) for i in range(19))  # 41 car., maj+chiffres
    w = m.wrap(f"cle {nu}", reversible=True)
    assert nu not in w.content                      # masque a l'aller (pas un trou d'egress)
    assert "SRV_BASE64_SUSPECT_" in w.content       # categorie nommee par la matrice
    assert nu not in m.unwrap(w.content)            # echoue ici : restitue
