"""NR 13/12 -- CI de reference 31521c596 : 4 NR `constantes_du_corps` rouges en CI sur un message muet,
« outil forge NON execute : execution en bac sans resultat (EXG-C15) », cause ILLISIBLE.

Deux defauts dans `app/forge_tool_forger.py` (enquete AGY 26ed356b4, verifiee) :
1. `if sandbox_ready():` testait un TUPLE (bool, motif) -> toujours vrai : « bac indisponible » n'etait jamais dit ;
2. `_call_sandboxed` rendait None sur TOUTE exception, sans motif : la cause du refus en CI etait perdue.
Attendu : le motif du bac remonte jusqu'au message d'erreur, et un bac non pret n'est jamais lance.
"""
from __future__ import annotations

from nokido_agent.app import forge_mcp_security as SEC
from nokido_agent.app import forge_sandbox_exec as SX
from nokido_agent.app import forge_tool_forger as F


def _sans_dev_ni_wasm(monkeypatch):
    monkeypatch.setattr(SEC, "_mode_dev_atteste", lambda *a, **k: False)
    monkeypatch.setattr(F, "_wasm_arme", lambda *a, **k: False)
    # SEC-COF-017 (17/12) : hermetique -- le compte du bac ne depend plus des vrais identifiants de la machine
    # (illisibles depuis le compte de test : avant, repli muet sur LaForgeSbxOffline ; desormais refus).
    import sys as _sys
    for _nom in ("app.forge_sandbox_exec", "forge_sandbox_exec"):
        _m = _sys.modules.get(_nom)
        if _m is not None:
            monkeypatch.setattr(_m, "_load_creds", lambda _m=_m: {_m.USER_EXEC: "x"})


def test_bac_non_pret_dit_son_motif_et_ne_lance_rien(monkeypatch):
    _sans_dev_ni_wasm(monkeypatch)
    monkeypatch.setattr(SX, "sandbox_ready", lambda: (False, "no creds simule"))
    lances = []
    monkeypatch.setattr(SX, "spawn_as_sandbox", lambda *a, **k: lances.append(a))
    r = F.forge_call_dynamic("constantes_du_corps", sandboxed=False, section="declare")
    assert "bac indisponible" in r.get("error", "") and "no creds simule" in r["error"], r
    assert not lances, "un bac NON pret a ete lance quand meme : %s" % lances


def test_exception_du_bac_nommee_dans_l_erreur(monkeypatch):
    _sans_dev_ni_wasm(monkeypatch)
    monkeypatch.setattr(SX, "sandbox_ready", lambda: (True, "ok"))

    def refus(*_a, **_k):
        raise RuntimeError("lanceur refuse simule")

    monkeypatch.setattr(SX, "spawn_as_sandbox", refus)
    r = F.forge_call_dynamic("constantes_du_corps", sandboxed=False, section="declare")
    err = r.get("error", "")
    assert "execution en bac sans resultat" in err and "RuntimeError" in err and "lanceur refuse simule" in err, r


def test_un_secret_dans_l_exception_du_bac_ne_remonte_pas(monkeypatch):
    """Revue Copilot v3 : le motif cite le message d'exception ; un identifiant qu'il porterait ne doit pas sortir."""
    _sans_dev_ni_wasm(monkeypatch)
    monkeypatch.setattr(SX, "sandbox_ready", lambda: (True, "ok"))
    faux = "sk-ant-api03-" + "Zq7" * 20

    def refus(*_a, **_k):
        raise RuntimeError("echec de connexion password=%s" % faux)

    monkeypatch.setattr(SX, "spawn_as_sandbox", refus)
    r = F.forge_call_dynamic("constantes_du_corps", sandboxed=False, section="declare")
    err = r.get("error", "")
    assert "RuntimeError" in err and faux not in err and "Zq7Zq7Zq7" not in err, r


def test_un_faux_booleen_de_sandbox_ready_ne_leve_pas(monkeypatch):
    """Regression de 510c30f71 (prouvee : 3 NR de test_exec_code_non_fiable_partout_nr rouges) : un booleen ne se
    deballe pas -> TypeError -> « bac en erreur ». Le booleen faux doit dire « bac indisponible », sans rien lancer."""
    _sans_dev_ni_wasm(monkeypatch)
    monkeypatch.setattr(SX, "sandbox_ready", lambda: False)
    r = F.forge_call_dynamic("constantes_du_corps", sandboxed=False, section="declare")
    assert "bac indisponible" in r.get("error", "") and "TypeError" not in r["error"], r
