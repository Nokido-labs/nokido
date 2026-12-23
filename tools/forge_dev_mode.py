"""forge_dev_mode.py -- arm/disarm the privileged-execution escape hatch.

When armed, the hub may honour `privileged=true` on run/orchestrate for a
recognised interactive agent (CLAUDE / CODEX / GEMINI) -> that call runs as
the real user instead of the sandbox, for Nokido development work.

sudo-semantics: the window is short-lived (30 min), opened only by this
interactive command (mints an HMAC DEV capability token via forge_integrity
-- a prompt-injected agent cannot mint one), and every privileged execution
is audit-logged by the hub.

    LAFORGE_PYTHON tools/forge_dev_mode.py arm        # open a 30-min window
    LAFORGE_PYTHON tools/forge_dev_mode.py disarm     # close it now
    LAFORGE_PYTHON tools/forge_dev_mode.py status
    LAFORGE_PYTHON tools/forge_dev_mode.py init-cle     # ADMIN, une fois : paire Ed25519 (EXG-C11)
    LAFORGE_PYTHON tools/forge_dev_mode.py attestation  # ce que voient les gardes client

See docs/sandbox_user_plan.md sections 12-13.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TOKEN_FILE = ROOT / "sandbox" / ".dev_mode_token"
TTL_S = 1800  # 30 minutes


def _manager():
    from nokido_agent.app.forge_integrity import IntegrityManager

    return IntegrityManager.from_env()


def _restrict_acl(chemin: Path | None = None) -> tuple:
    """Restreint le jeton a SYSTEM + Administrateurs. Rend (pose, motif).

    Mesure 2026-09-19 : cette fonction LANCAIT `icacls` sans jamais lire son
    `returncode`, et avalait toute exception. Sa docstring promettait « readable
    only by SYSTEM + Administrators » ; le code ne verifiait pas que l'ACL avait
    mordu. Lance par un compte NON-ADMIN, `icacls /inheritance:r` echoue -- et le
    jeton restait lisible par le compte qui venait de l'ecrire.

    Une protection tentee n'est pas une protection posee. On rend donc un verdict
    que l'appelant DOIT regarder, au lieu d'un `None` qui se lit comme un succes.
    """
    try:
        r = subprocess.run(
            [
                "icacls",
                str(chemin or TOKEN_FILE),
                "/inheritance:r",
                # SID BIEN CONNUS, jamais des noms de groupe. Mesure 2026-09-19 :
                # la version precedente nommait « SYSTEM », « Administrateurs » ET
                # « Administrators » -- et `icacls` s'arrete au PREMIER nom qu'il ne
                # sait pas resoudre. Sur un Windows francais, « Administrators »
                # n'existe pas : rc=1332, « le mappage entre les noms de compte et
                # les ID de securite n'a pas ete effectue ». L'ACL echouait donc
                # pour TOUT LE MONDE, admin compris, et l'echec etait avale.
                # `*S-1-5-18` = SYSTEM, `*S-1-5-32-544` = groupe Administrateurs
                # integre : les SID ne dependent ni de la langue ni du renommage.
                "/grant",
                "*S-1-5-18:(F)",
                "/grant",
                "*S-1-5-32-544:(F)",
            ],
            capture_output=True,
            text=True,
            timeout=20,
            errors="replace",
        )
    except Exception as e:  # noqa: BLE001
        return False, "icacls injoignable (%s)" % type(e).__name__
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip().splitlines()
        return False, "icacls rc=%d : %s" % (
            r.returncode, detail[0][:120] if detail else "sans message")
    return True, ""


def _est_admin() -> bool:
    """True si ce process peut gouverner le jeton (le poser ET le reprendre)."""
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def _etat_jeton_par_date() -> str:
    """Etat du jeton lu par sa DATE (stat, sans lire son contenu protege) : absent, ACTIF ou EXPIRE."""
    try:
        age = time.time() - TOKEN_FILE.stat().st_mtime
    except FileNotFoundError:
        return "absent"
    except OSError as e:
        return "date ILLISIBLE (%s)" % type(e).__name__
    if age > TTL_S:
        return "EXPIRE depuis %d min (sans effet ; un armement admin l'ecrase)" % ((age - TTL_S) // 60)
    return "ACTIF encore %d min" % ((TTL_S - age) // 60)


def _diagnostic_jeton() -> str:
    """'' si la voie est libre, sinon ce qui bloque ET comment en sortir."""
    if not TOKEN_FILE.exists():
        return ""
    try:
        TOKEN_FILE.read_text(encoding="utf-8")
    except PermissionError:
        return (
            "un jeton PROTEGE subsiste et ce compte n'a pas autorite dessus.\n"
            "  Sortie (console ADMINISTRATEUR) :\n"
            "    & \"%s\" \"%s\" disarm" % (sys.executable, __file__)
        )
    except OSError as e:
        return "jeton illisible (%s) -- etat INDETERMINE, ne pas forcer" % type(e).__name__
    return ""


def arm() -> str:
    from nokido_agent.app.forge_integrity import IntegrityRing

    # VERIFIER AVANT D'ECRIRE. Mesure 2026-09-19 : la version precedente ecrivait
    # le jeton PUIS posait l'ACL PUIS refusait si l'ACL n'avait pas mordu -- en
    # laissant derriere elle un fichier que le compte venait de se rendre
    # inaccessible. Resultat : plus d'armement possible (le fichier existe), plus
    # de desarmement possible (l'ACL l'interdit). Un etat SANS ISSUE, cree par le
    # garde lui-meme.
    #
    # REGLE : ne jamais poser un verrou dont on n'a pas d'abord verifie qu'on
    # saurait le reprendre. On teste donc l'autorite AVANT la moindre ecriture,
    # et un blocage existant est signale AVEC sa voie de sortie.
    # LA CAUSE D'ABORD (owner 21/10). Hors console admin, l'armement est impossible par construction ; accuser
    # d'abord « un jeton protege subsiste » (souvent EXPIRE, donc sans effet) faisait chercher une panne absente.
    if not _est_admin():
        etat = _etat_jeton_par_date()
        sortie = ("" if etat == "absent" else
                  "\n  Fermer le jeton existant (console ADMINISTRATEUR) :\n    & \"%s\" \"%s\" disarm"
                  % (sys.executable, __file__))
        raise SystemExit(
            "dev-mode REFUSE : console NON ADMINISTRATEUR.\n"
            "  Le jeton doit etre illisible par les comptes sandbox (c'est TOUTE\n"
            "  sa fonction) ; seul un admin peut poser cette ACL et la reprendre.\n"
            "  Jeton actuel : %s.\n"
            "  Rien n'a ete ecrit -- aucun residu a nettoyer.\n"
            "  Armer depuis une console ADMINISTRATEUR.%s" % (etat, sortie)
        )
    bloque = _diagnostic_jeton()
    if bloque:
        raise SystemExit("dev-mode REFUSE : " + bloque)

    mgr = _manager()
    token = mgr.create_manifest("dev-mode", IntegrityRing.DEV, duration_s=TTL_S)
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    # 20/12 (famille clear-text-storage) : le jeton etait ECRIT puis restreint ; entre les deux, un process sandboxe
    # pouvait le lire -- exactement ce que l'ACL doit empecher. ecrire_fichier_prive pose l'ACL SYSTEM+Administrateurs
    # sur le fichier VIDE, la relit, puis ecrit. La console est admin (verifie ci-dessus) : elle garde l'ecriture.
    from tools.forge_sandbox_setup import LECTEURS_PRIVES_BASE, ecrire_fichier_prive

    ok_prive, motif_prive = ecrire_fichier_prive(TOKEN_FILE, token, LECTEURS_PRIVES_BASE)
    if not ok_prive and motif_prive.startswith("PermissionError"):
        # Un jeton PROTEGE existe deja : son ACL interdit l'ecriture a ce compte.
        # C'est le garde qui fonctionne, pas une panne -- on le DIT au lieu de
        # laisser remonter une trace Python que personne ne sait interpreter.
        raise SystemExit(
            "dev-mode REFUSE : un jeton protege existe deja et ce compte ne peut "
            "pas l'ecraser.\n"
            "  C'est le comportement voulu : seul un ADMINISTRATEUR gouverne ce "
            "jeton.\n"
            "  Fermer la fenetre depuis une console admin : "
            "forge_dev_mode.py disarm"
        ) from None

    # PAS D'ACL, PAS DE JETON. Le jeton n'a de sens que s'il est illisible par un
    # process sandboxe : c'est TOUTE sa fonction. Si l'ACL n'a pas pu etre posee,
    # on retire ce qu'on vient d'ecrire plutot que de laisser un secret ouvert,
    # et on refuse en le DISANT.
    #
    # Effet de bord VOULU : un appelant non-admin ne peut plus armer, parce qu'il
    # est incapable de poser la protection -- borne par ce que ca FAIT, jamais par
    # un test d'identite qui se contourne. Un admin arme normalement.
    if not ok_prive:
        # ecrire_fichier_prive a deja retire le fichier : rien d'ouvert ne reste.
        motif = motif_prive
        raise SystemExit(
            "dev-mode REFUSE : le jeton ne peut pas etre protege (%s).\n"
            "  Sans ACL SYSTEM+Administrateurs, un process sandboxe le lirait --\n"
            "  et le mode dev perdrait sa seule garantie.\n"
            "  Armer depuis une console ADMINISTRATEUR." % motif
        )
    # EXG-C11 : attestation signee lisible par TOUS les gardes (le jeton ne l'est que par un process eleve).
    # Un echec ne defait pas l'armement du hub : il est DIT, et les gardes client restent « non arme » (fail-closed).
    ok_att, motif_att = emettre_attestation(int(time.time()), int(time.time()) + TTL_S)
    if not ok_att:
        print("[dev-mode] attestation NON emise (%s) : les gardes client resteront NON armes" % motif_att)
    return token


# ── EXG-C11 (SPEC constitution rev3) : attestation signee Ed25519, verifiable SANS secret ─────────────────────────
# Un HMAC obligerait chaque verificateur a detenir le secret, donc a pouvoir forger ; le hub partage son compte avec
# les jobs. Cle privee : ACL SYSTEM+Administrateurs. Cle publique : VERSIONNEE dans tools/ (lecture seule pour la
# sandbox et le compte trusted, mesure job_ae73de242d06). Toute incertitude -> NON arme.
PUBKEY_FILE = ROOT / "tools" / "dev_mode_pubkey.pem"
SIGNING_KEY_FILE = ROOT / "sandbox" / ".dev_mode_signing_key"
ATTESTATION_FILE = ROOT / "sandbox" / "dev_mode_attestation.json"


def _canonique(iat: int, exp: int, nonce: str) -> bytes:
    import json
    return json.dumps({"exp": int(exp), "iat": int(iat), "nonce": str(nonce), "objet": "nokido-dev-mode"},
                      sort_keys=True, separators=(",", ":")).encode("utf-8")


def init_cle(cle_privee: Path | None = None, cle_publique: Path | None = None, proteger=None) -> str:
    """Console ADMINISTRATEUR, une fois : cree la paire Ed25519. Refuse d'ecraser une cle existante (rotation =
    geste explicite : retirer d'abord l'ancienne). Rend l'empreinte de la cle publique, a versionner."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    priv_p, pub_p = cle_privee or SIGNING_KEY_FILE, cle_publique or PUBKEY_FILE
    if priv_p.exists():
        raise SystemExit("init-cle REFUSE : une cle privee existe deja (%s) ; rotation = la retirer d'abord" % priv_p)
    k = Ed25519PrivateKey.generate()
    priv_p.parent.mkdir(parents=True, exist_ok=True)
    priv_p.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    pose, motif = (proteger or _restrict_acl)(priv_p)
    if not pose:
        priv_p.unlink()
        raise SystemExit("init-cle REFUSE : la cle privee ne peut pas etre protegee (%s) ; rien n'est garde" % motif)
    pem = k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    pub_p.write_bytes(pem)
    import hashlib
    return hashlib.sha256(pem).hexdigest()[:16]


def emettre_attestation(iat: int, exp: int, cle_privee: Path | None = None,
                        sortie: Path | None = None) -> tuple[bool, str]:
    """Signe {iat, exp, nonce}. Rend (ok, motif) : jamais d'exception vers l'appelant."""
    import json
    import secrets as _s
    try:
        from cryptography.hazmat.primitives import serialization
        k = serialization.load_pem_private_key((cle_privee or SIGNING_KEY_FILE).read_bytes(), password=None)
        nonce = _s.token_hex(8)
        sig = k.sign(_canonique(iat, exp, nonce)).hex()
        cible = sortie or ATTESTATION_FILE
        tmp = cible.with_suffix(".tmp")
        tmp.write_text(json.dumps({"iat": int(iat), "exp": int(exp), "nonce": nonce, "sig": sig}), encoding="utf-8")
        import os
        os.replace(tmp, cible)
        return True, str(cible)
    except FileNotFoundError:
        return False, "cle privee absente : `forge_dev_mode.py init-cle` (console admin)"
    except Exception as e:  # noqa: BLE001 -- dit, jamais avale
        return False, "%s: %s" % (type(e).__name__, str(e)[:120])


def verifier_attestation(maintenant: float | None = None, attestation: Path | None = None,
                         cle_publique: Path | None = None) -> tuple[bool, int, str]:
    """(arme, secondes_restantes, motif). Liste BLANCHE : arme seulement si TOUT est prouve."""
    import json
    t = time.time() if maintenant is None else maintenant
    try:
        from cryptography.hazmat.primitives import serialization
        pub = serialization.load_pem_public_key((cle_publique or PUBKEY_FILE).read_bytes())
    except FileNotFoundError:
        return False, 0, "cle publique absente (non arme)"
    except Exception as e:  # noqa: BLE001
        return False, 0, "cle publique illisible (%s)" % type(e).__name__
    try:
        d = json.loads((attestation or ATTESTATION_FILE).read_text(encoding="utf-8"))
        iat, exp, nonce, sig = int(d["iat"]), int(d["exp"]), str(d["nonce"]), bytes.fromhex(d["sig"])
    except FileNotFoundError:
        return False, 0, "aucune attestation (non arme)"
    except Exception as e:  # noqa: BLE001
        return False, 0, "attestation illisible (%s)" % type(e).__name__
    try:
        pub.verify(sig, _canonique(iat, exp, nonce))
    except Exception:  # noqa: BLE001 -- InvalidSignature ou cle d'un autre type
        return False, 0, "signature invalide (non arme)"
    if exp - iat > TTL_S or exp <= iat:
        return False, 0, "duree hors contrat (> %d s)" % TTL_S
    if iat > t + 120:
        return False, 0, "attestation datee du futur"
    if exp <= t:
        return False, 0, "attestation expiree"
    return True, int(exp - t), "attestation valide"


def disarm() -> None:
    # EXG-C11 : l'attestation part AVANT le jeton -- un desarmement partiel ne laisse jamais les gardes client armes.
    try:
        ATTESTATION_FILE.unlink()
    except FileNotFoundError:  # muet-ok : aucune attestation = rien a retirer, l'etat voulu est deja atteint
        pass
    except OSError as e:
        print("[dev-mode] attestation NON retiree (%s) : elle expirera a son echeance" % type(e).__name__)
    if not TOKEN_FILE.exists():
        return
    try:
        TOKEN_FILE.unlink()
    except PermissionError:
        # Symetrique de `arm` : le jeton est ACL'd SYSTEM+Administrateurs, donc
        # seul un admin le retire. Un compte sandbox qui echoue ici n'a rien
        # casse -- il n'avait simplement pas autorite sur ce jeton.
        raise SystemExit(
            "dev-mode : ce compte n'a pas autorite sur le jeton (ACL "
            "SYSTEM+Administrateurs).\n"
            "  Desarmer depuis une console ADMINISTRATEUR."
        ) from None


def is_armed() -> tuple[bool, int]:
    """(armed, seconds_remaining). The hub calls this before honouring
    `privileged=true`."""
    if not TOKEN_FILE.exists():
        return False, 0
    try:
        from nokido_agent.app.forge_integrity import CapabilityToken

        mgr = _manager()
        token_str = TOKEN_FILE.read_text(encoding="utf-8").strip()
        tok = CapabilityToken.decode(token_str, mgr._secret)
        remaining = int(tok.exp - time.time())
        if remaining <= 0:
            return False, 0
        if tok.ring != tok.ring.DEV:
            return False, 0
        return True, remaining
    except Exception:  # noqa: BLE001  (expired / tampered / bad secret)
        return False, 0


def etat_lisible() -> dict:
    """Etat AFFICHABLE du mode DEV pour un compte qui VOIT le jeton sans pouvoir le LIRE (tray de l'owner non eleve).

    16/10 (bb:active_bugs/tray_jamais_recharge_et_mode_dev_illisible_20261016) : l'ACL SYSTEM+Administrateurs rend le
    jeton illisible au compte owner ; `is_armed` avalait l'exception et le tray affichait « non valide » pendant que le
    garde etait ARME. L'horodatage se lit sans ACL : echeance = horodatage + TTL_S. Seul un admin ecrit ce jeton, donc
    l'affichage ne se fabrique pas depuis un sandbox. Le garde du hub, lui, continue de decider par `is_armed`."""
    if not TOKEN_FILE.exists():
        return {"etat": "ABSENT", "reste_s": 0, "source": "aucun jeton"}
    try:
        TOKEN_FILE.read_text(encoding="utf-8")
    except PermissionError:
        try:
            reste = int(TOKEN_FILE.stat().st_mtime + TTL_S - time.time())
        except OSError as exc:
            return {"etat": "ILLISIBLE", "reste_s": 0, "source": "jeton protege, horodatage illisible (%s)"
                    % type(exc).__name__}
        return {"etat": "ARME" if reste > 0 else "EXPIRE", "reste_s": max(0, reste),
                "source": "horodatage du jeton protege"}
    arme, reste = is_armed()
    return {"etat": "ARME" if arme else "NON_VALIDE", "reste_s": reste, "source": "jeton lu"}


def main() -> int:
    action = (sys.argv[1] if len(sys.argv) > 1 else "status").lower()

    if action == "arm":
        arm()
        ok, rem = is_armed()
        if ok:
            print(
                f"dev-mode ARMED -- privileged execution allowed for "
                f"{rem // 60} min. Disarm: forge_dev_mode.py disarm"
            )
            return 0
        print("ERROR: armed but token does not verify")
        return 1

    if action == "init-cle":
        empreinte = init_cle()
        print("cle Ed25519 creee ; cle publique %s (empreinte %s) A VERSIONNER" % (PUBKEY_FILE, empreinte))
        return 0

    if action == "attestation":
        ok, rem, motif = verifier_attestation()
        print("attestation : %s (%s)" % ("ARMEE %d min" % (rem // 60) if ok else "NON armee", motif))
        return 0

    if action == "disarm":
        disarm()
        print("dev-mode DISARMED -- run/orchestrate back to sandbox-only")
        return 0

    if action == "status":
        ok, rem = is_armed()
        if ok:
            print(f"dev-mode: ARMED ({rem // 60}m{rem % 60:02d}s remaining)")
        else:
            print("dev-mode: disarmed (sandbox-only)")
        return 0

    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
