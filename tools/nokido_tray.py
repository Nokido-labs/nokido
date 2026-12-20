"""
nokido_tray.py — Icône tray Windows Nokido
=============================================
Lance en arrière-plan au démarrage Windows.
Affiche l'état du hub, du mode, des agents dans le menu tray.

Installation :
  pip install pystray pillow --break-system-packages
  # Ajouter au démarrage Windows :
  # shell:startup → raccourci vers launch_tray.bat

Fonctionnalités :
  - Icône Nokido (marque du webhub, app/web_hub/static/nokido-mark-light.svg) ; l'état
    se lit sur le liseré et la pastille (vert=UP, rouge=DOWN, orange=CHEF, violet=admin)
  - Menu : état hub, mode actif, agents, liens rapides
  - Clic gauche → ouvre /forge/network
  - Gestes de stack CALQUÉS sur le panneau de contrôle (2026-09-26) : le tray LANCE
    `nokido_launcher.py --action <start|stop|restart|restart-hub|status>` dans une
    console visible — une seule implémentation, celle du panneau
  - Ordres de redémarrage CONFIRMÉS par l'owner (élicitation MCP) : pris au hub
    (`hub action=ordre_bureau`, app/forge_ordres_bureau.py) et exécutés par le panneau
  - Identité : jeton propre TRAY, ring 2 (décision owner 2026-09-26) ; instance unique
  - Notification Windows quand le mode change
  - Polling toutes les 10s

API ajoutee depuis le 2026-09-22 (premiere ligne de la docstring de chaque symbole) :
- `lancer_panneau` — `Nokido Control Panel.bat --action <action>` dans une console VISIBLE (`cmd /k`) ; rend False, et le DIT, si rien n'est lance.
- `ecrire_ico` — icone du raccourci Bureau « Nokido » en .ico multi-tailles (`--ecrire-ico <chemin>`, appele par install_shortcuts.ps1) ; rend False, et le DIT, si la marque est illisible.
"""

from __future__ import annotations

__FORGE_COLOR__ = "interface/ui_ : icone tray Windows lancee au demarrage"  # organe declare le 2026-09-06 (audit de raccordement)

import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

try:
    import pystray
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    pystray = None
    Image = ImageDraw = ImageFont = None
    if __name__ == "__main__":
        print("pip install pystray pillow")
        sys.exit(1)
    else:
        raise ImportError("Le module pystray est requis pour l'exécution du tray. Exécutez : pip install pystray pillow")

ROOT = Path(__file__).resolve().parent.parent
AUTH_F = ROOT / "config" / "authority_state.json"
HUB_URL = "http://127.0.0.1:8766"
POLL_SEC = 10
# Panneau de controle : SEULE implementation des gestes de stack (2026-09-26). Le tray le
# LANCE au lieu de copier ses .ps1 : le restart du panneau attend le signal de fin du stop
# avant le start, relance le tray, et dit ce qui s'est passe.
LANCEUR = ROOT / "tools" / "nokido_launcher.py"
# Le panneau de l'owner, celui du Bureau : le tray l'OUVRE (demande owner 2026-09-26),
# il ne lance plus le launcher en direct. Le .bat relaie ses arguments (`%*`).
PANNEAU_BAT = ROOT / "tools" / "Nokido Control Panel.bat"
# Gardien du Funnel (owner 2026-11-03) : le tray, SEULE session a laquelle l'API Tailscale
# repond, lance `nokido_launcher.py --action funnel-garder` a cette cadence. NR :
# tests/nr/test_gardien_funnel_tray_nr.py
GARDE_FUNNEL_SEC = 300
JOURNAL_GARDIEN_FUNNEL = ROOT / "logs" / "gardien_funnel.jsonl"
# Gardien de mise a jour d'Ollama (owner 3/11) : l'installateur doit tourner dans la session de l'owner, NokidoOllama
# arrete -- le tray est le seul organe dans cette session (cf. nokido_launcher._action_ollama_maj).
GARDE_OLLAMA_SEC = 900
JOURNAL_GARDIEN_OLLAMA = ROOT / "logs" / "gardien_maj_ollama.jsonl"
#: 3/11 E4 (plan OAuth MCP) : ordres qui demandent une DECISION de l'owner (fenetre Oui/Non), renvoyee au hub par
#: `demander_ordre decision-oui|decision-non` -- jamais une action du panneau. Miroir de forge_ordres_bureau.DECISIONS.
DECISIONS_TRAY = ("oauth-consentement", "oauth-revocation", "ci-lancement", "release-chaine-execution",
                  "go-accord", "integrer-critique", "pair-ordre", "moltbook-publier",
                  "gordon-consulter", "oauth-client-admin", "negociation-pare-feu", "chantier-ouverture",
                  "promo-next")
# 13/12 : le miroir ecrit a la main avait derive (gordon-consulter, oauth-client-admin, negociation-pare-feu absents :
# le Oui de l'owner n'etait jamais renvoye au hub, ordre `pris` sans decision -- logs/ordres_bureau.jsonl,
# ordre-474d3cac03cb). La SOURCE fait foi ; le miroir reste le repli si elle est illisible.
# NR tests/nr/test_tray_decisions_miroir_source_nr.py.
try:
    try:
        from nokido_agent.app.forge_ordres_bureau import DECISIONS as _DECISIONS_SOURCE
    except ImportError:
        from app.forge_ordres_bureau import DECISIONS as _DECISIONS_SOURCE
    DECISIONS_TRAY = tuple(DECISIONS_TRAY) + tuple(d for d in _DECISIONS_SOURCE if d not in DECISIONS_TRAY)
except Exception:  # noqa: BLE001  # muet-ok : source illisible = miroir seul, couvert par le NR de parite
    pass
ACTIONS_PANNEAU = ("start", "stop", "restart", "restart-hub", "status",
                   # Tailscale (2026-09-29) : seule la session owner peut le piloter.
                   "tailscale-statut", "funnel-ouvrir", "funnel-fermer",
                   # Audit des processus (6/11) : l'UAC n'apparait que dans la session de l'owner.
                   "audit-processus",
                   # Mode DEV (2026-10-16) : console administrateur, l'UAC est le geste owner.
                   "dev-armer")
# 31/10 (owner) : « audio-relancer » RETIRE du tray -- la fuite de handles d'audiodg venait de l'APO Razer 7.1
# (RZSurroundApo.dll), Razer desinstalle par l'owner ; pente mesuree +1,1 handles/min (30 min) puis 463 handles a 12:41.
# L'ordre et l'action restent au panneau (nokido_launcher, UAC) si la fuite revenait.
MARQUE_SVG = ROOT / "app" / "web_hub" / "static" / "nokido-mark-light.svg"
TRAY_DEJA_ACTIF = 3  # code de sortie d'une seconde instance, lu par nokido_launcher._start_tray

sys.path.insert(0, str(ROOT))
try:
    from nokido_agent.app.forge_secrets import get_secret  # noqa: E402
    TRAY_TOKEN = get_secret("FORGE_TOKEN_TRAY") or ""
except Exception:
    # Le tray doit charger meme si forge_secrets/ses deps manquent dans l'env GUI :
    # le menu flotte (nokido_start/stop.ps1) n'a pas besoin du token.
    TRAY_TOKEN = ""


def _track_pid(role: str, pid: int):
    import datetime as _dt
    import json as _j

    try:
        dp = ROOT / "DIRECTORY.json"
        d = _j.loads(dp.read_text(encoding="utf-8"))
        k = f"TRAY_{role.upper()}"
        if k not in d["correspondents"]:
            d["correspondents"][k] = {"type": "tray_spawn"}
        d["correspondents"][k].update(
            {"pid": pid, "role": role, "ts": _dt.datetime.now().isoformat(), "auto": True}
        )
        dp.write_text(_j.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:  # muet-ok : le suivi de PID est un confort, jamais bloquant
        pass


# ─────────────────────────────────────────────────────────────────────────────
# ÉTAT GLOBAL
# ─────────────────────────────────────────────────────────────────────────────

_state = {
    "hub_up": False,
    "master_dev": None,
    "master_ttl": 0,
    "master_expired": True,
    "ring": 4,
    "version": "?",
    "mode": "?",
    "agents": {},
    "errors": 0,
    "last_ok": None,
    "ordre_why": "",
}

# ─────────────────────────────────────────────────────────────────────────────
# ICÔNES — générées dynamiquement selon l'état
# ─────────────────────────────────────────────────────────────────────────────


_MARQUE: dict = {}


def _marque_nokido(taille: int = 60):
    """Marque Nokido (SVG du webhub) rendue par PyMuPDF, en cache ; None si illisible.

    MuPDF ne peint pas un trait en degrade : `url(#flux)` sortait NOIR (mesure 26/09).
    Le degrade du flux est remplace par sa teinte mediane avant le rendu."""
    if taille not in _MARQUE:
        img = None
        try:
            import io

            import fitz

            svg = MARQUE_SVG.read_bytes().replace(b'stroke="url(#flux)"', b'stroke="#F24F4F"')
            page = fitz.open(stream=svg, filetype="svg")[0]
            z = taille / max(page.rect.width, page.rect.height)
            pix = page.get_pixmap(matrix=fitz.Matrix(z, z), alpha=True)
            img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGBA")
        except Exception as exc:
            # DIT, pas tu : une icone de repli sans motif passerait pour un choix.
            print(f"[tray] marque Nokido illisible ({type(exc).__name__}: {exc}) : icone de repli")
        _MARQUE[taille] = img
    return _MARQUE[taille]


def _make_icon(state: str = "ok") -> Image.Image:
    """Icone 64x64 : la marque Nokido sur une tuile sombre. L'ETAT se lit sur le lisere et
    la pastille : ok vert, down rouge, chef orange, warn jaune, admin violet."""
    colors = {
        "ok": "#56d364",
        "down": "#f85149",
        "chef": "#ffd670",
        "warn": "#e3b341",
        "admin": "#a371f7",
    }
    accent = colors.get(state, colors["ok"])

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([1, 1, 62, 62], radius=14, fill="#1b1826", outline=accent, width=3)
    marque = _marque_nokido()
    if marque is not None:
        img.alpha_composite(marque, ((64 - marque.width) // 2, (64 - marque.height) // 2))
    else:
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 26)
        except Exception:  # muet-ok : police absente -> police par defaut, l'icone reste
            font = ImageFont.load_default()
        draw.text((30, 31), "N", fill=accent, font=font, anchor="mm")
    draw = ImageDraw.Draw(img)
    draw.ellipse([44, 44, 62, 62], fill=accent, outline="#1b1826", width=3)
    return img


def _icone_bureau(taille: int = 256) -> Image.Image | None:
    """Icone du raccourci Bureau (2026-10-13) : la tuile et la marque du tray, SANS lisere ni
    pastille -- un .ico est fige, une couleur d'etat y mentirait. None si la marque est illisible."""
    marque = _marque_nokido(taille * 15 // 16)
    if marque is None:
        return None
    img = Image.new("RGBA", (taille, taille), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle([0, 0, taille - 1, taille - 1], radius=taille * 7 // 32,
                                          fill="#1b1826")
    img.alpha_composite(marque, ((taille - marque.width) // 2, (taille - marque.height) // 2))
    return img


def ecrire_ico(chemin) -> bool:
    """Ecrit l'icone du raccourci Bureau en .ico multi-tailles ; False, et le DIT, si la marque
    est illisible -- une tuile vide passerait pour l'icone Nokido."""
    img = _icone_bureau(256)
    if img is None:
        print(f"[tray] icone NON ecrite : marque Nokido illisible ({MARQUE_SVG})")
        return False
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    img.save(chemin, format="ICO",
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"[tray] icone ecrite : {chemin}")
    return True


def _icon_state() -> str:
    if not _state["hub_up"]:
        return "down"
    mode = _state.get("mode", "")
    if mode == "CHEF":
        return "chef"
    if not _state.get("master_expired") and _state.get("master_dev") == "CLAUDE":
        return "admin"
    if _state["errors"] > 3:
        return "warn"
    return "ok"


# ─────────────────────────────────────────────────────────────────────────────
# POLLING HUB
# ─────────────────────────────────────────────────────────────────────────────


def _read_authority():
    try:
        d = json.loads(AUTH_F.read_text(encoding="utf-8"))
        md = d.get("master_dev", {})
        now = time.time()
        last = md.get("last_beat") or md.get("acquired_at") or 0
        ttl = md.get("ttl", 1800)
        exp = (now - last) > ttl if md.get("agent_id") else True
        _state["master_dev"] = md.get("agent_id")
        _state["master_ttl"] = max(0, int(ttl - (now - last))) if not exp else 0
        _state["master_expired"] = exp
    except Exception:  # muet-ok : fichier d'autorite absent = etat inconnu, pas une panne
        pass


def _mcp(tool, arguments=None):
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments or {}},
        }
    ).encode()
    req = urllib.request.Request(
        f"{HUB_URL}/mcp",
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-Agent-Name": "TRAY",
            "Authorization": f"Bearer {TRAY_TOKEN}",
            "Connection": "close",
        },
        method="POST",
    )
    res = json.loads(urllib.request.urlopen(req, timeout=5).read())
    txt = res.get("result", {}).get("content", [{}])[0].get("text", "{}")
    try:
        return json.loads(txt)
    except:
        return txt


def _poll_hub():
    """Interroge le hub et met à jour _state."""
    _read_authority()
    try:
        # Health
        resp = urllib.request.urlopen(f"{HUB_URL}/health", timeout=3)
        data = json.loads(resp.read())
        _state["hub_up"] = True
        _state["version"] = data.get("version", "?")
        _state["errors"] = 0
        _state["last_ok"] = time.strftime("%H:%M:%S")
    except Exception:
        _state["hub_up"] = False
        _state["errors"] += 1
        return

    # Mode + agents. Deux pieges mesures le 2026-08-17 :
    #   - cette requete etait construite A LA MAIN, SANS le jeton que _mcp()
    #     presente : le hub repondait 401 et l'exception muette laissait « ? » ;
    #   - le hub rend du TEXTE (« mode=AUTO  agent=... »), pas du JSON, et un
    #     refus de droits voyage dans un `result` JSON-RPC VALIDE
    #     (« GATE_DENIED: ring 4 <= requis 2 »).
    try:
        data = _mcp("get_mode")
        prev_mode = _state["mode"]
        if isinstance(data, dict):
            _state["mode"] = data.get("mode", "?")
            _state["agents"] = data.get("agents", {})
        elif str(data).startswith("GATE_DENIED"):
            _state["mode"] = "refusé"
            _state["agents"] = {}
        else:
            txt = str(data)
            found = re.search(r"mode=(\S+)", txt)
            _state["mode"] = found.group(1) if found else "?"
            agents = {}
            for line in txt.splitlines()[1:]:
                agent, sep, status = line.partition(":")
                if sep and agent.strip():
                    agents[agent.strip()] = status.strip()
            _state["agents"] = agents
        _state["mode_why"] = ""
        # Notif si mode change
        if prev_mode != "?" and prev_mode != _state["mode"]:
            _notify(f"Nokido mode → {_state['mode']}")
    except Exception as exc:
        # Garder la RAISON : un mode « ? » sans motif a caché un 401 pendant
        # des semaines. Elle remonte dans le menu du tray.
        _state["mode"] = "?"
        _state["mode_why"] = str(exc)[:80]


# Le message n'entre JAMAIS dans le texte du script PowerShell : il passe par une variable d'environnement, que le
# script CONSTANT lit avec $env:. Revue du 13/11 (job_5dea2fb56c89) : doubler l'apostrophe ASCII ne suffisait pas,
# PowerShell ferme aussi une chaine entre apostrophes sur U+2018, U+2019, U+201A et U+201B, et la suite du message
# s'executait comme du code. Un script qui ne contient aucune donnee n'a plus rien a echapper.
_VAR_NOTIFICATION = "NOKIDO_NOTIF_MSG"
_SCRIPT_NOTIFICATION = (
    "Add-Type -AssemblyName System.Windows.Forms\n"
    "$n = New-Object System.Windows.Forms.NotifyIcon\n"
    "$n.Icon = [System.Drawing.SystemIcons]::Information\n"
    "$n.Visible = $true\n"
    "$n.ShowBalloonTip(3000, 'Nokido', $env:" + _VAR_NOTIFICATION + ", 'Info')\n"
    "Start-Sleep 4\n"
    "$n.Dispose()\n"
)


def _texte_notification(msg: str) -> str:
    """Texte affiche par la notification. Pure : caracteres de controle (0-31) remplaces par une espace, borne a
    240 caracteres. Aucun echappement : le texte ne traverse plus l'analyseur PowerShell."""
    return "".join(" " if ord(c) < 32 else c for c in str(msg))[:240]


def _notify(msg: str):
    """Notification Windows toast via PowerShell ; le message passe par l'environnement, jamais par le script."""
    try:
        import os as _os

        env = dict(_os.environ)
        env[_VAR_NOTIFICATION] = _texte_notification(msg)
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", _SCRIPT_NOTIFICATION],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            env=env,
        )
    except Exception:  # muet-ok : une notification perdue ne doit pas tuer le tray
        pass


# ─────────────────────────────────────────────────────────────────────────────
# ACTIONS MENU
# ─────────────────────────────────────────────────────────────────────────────


def _open_network(icon, item):
    webbrowser.open(f"{HUB_URL}/forge/network")


def _open_logs(icon, item):
    webbrowser.open(f"{HUB_URL}/api/network/history?limit=50")


# Gestes de stack = le PANNEAU DE CONTROLE (2026-09-26). Remplacent `Restart-Service
# NokidoMCP` / `Stop-Service NokidoMCP` et les .ps1 lances en fenetre cachee : le service
# NSSM NokidoMCP est arrete PAR DESIGN, le hub :8766 est un ENFANT du superviseur, et le
# relancer par NSSM ouvrait un second hub sur le meme port (voie retiree du panneau le
# 2026-09-06). Le tray ne garde plus de copie : il lance ce que lance le panneau.
def _garder_funnel(maintenant: float | None = None) -> bool:
    """Lance le gardien (sans console) si la cadence est echue. Rend True s'il est lance."""
    t = time.time() if maintenant is None else maintenant
    if t - float(_state.get("funnel_garde_ts") or 0.0) < GARDE_FUNNEL_SEC:
        return False
    _state["funnel_garde_ts"] = t
    try:
        subprocess.Popen([_python_console(), str(LANCEUR), "--action", "funnel-garder"],
                         cwd=str(ROOT), creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception as e:
        _notify(f"Gardien Funnel non lancé : {e}")
        return False
    return True


def _garder_ollama_maj(maintenant: float | None = None) -> bool:
    """Lance le gardien de mise a jour d'Ollama (sans console) si la cadence est echue."""
    t = time.time() if maintenant is None else maintenant
    if t - float(_state.get("ollama_garde_ts") or 0.0) < GARDE_OLLAMA_SEC:
        return False
    _state["ollama_garde_ts"] = t
    try:
        subprocess.Popen([_python_console(), str(LANCEUR), "--action", "ollama-maj"],
                         cwd=str(ROOT), creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception as e:
        _notify(f"Gardien Ollama non lancé : {e}")
        return False
    return True


def _relever_gardien_ollama() -> None:
    """Notifie UNE fois par passage : une installation faite, ou un echec."""
    try:
        with open(JOURNAL_GARDIEN_OLLAMA, "rb") as h:
            h.seek(0, 2)
            h.seek(max(0, h.tell() - 4000))
            derniere = h.read().decode("utf-8", "replace").strip().splitlines()[-1]
        e = json.loads(derniere)
    except Exception:  # muet-ok : pas encore de passage, ou ligne illisible
        return
    if e.get("ts") == _state.get("ollama_vu_ts"):
        return
    _state["ollama_vu_ts"] = e.get("ts")
    final = e.get("verdict_final")
    if final == "ok" and e.get("gestes"):
        _notify("Ollama mis à jour par Nokido : " + ", ".join(e.get("gestes") or []))
    elif final in ("echec_moteur_absent", "geste_owner"):
        _notify(f"Ollama : {final} (génération locale indisponible)")


def _relever_gardien_funnel() -> None:
    """Notifie UNE fois par passage nouveau : un geste fait, ou un etat final non sain."""
    try:
        with open(JOURNAL_GARDIEN_FUNNEL, "rb") as h:
            h.seek(0, 2)
            h.seek(max(0, h.tell() - 4000))
            derniere = h.read().decode("utf-8", "replace").strip().splitlines()[-1]
        e = json.loads(derniere)
    except Exception:  # muet-ok : pas encore de passage, ou ligne illisible
        return
    if e.get("ts") == _state.get("funnel_vu_ts"):
        return
    _state["funnel_vu_ts"] = e.get("ts")
    final, gestes = e.get("verdict_final"), e.get("gestes") or []
    if gestes and final == "ok":
        _notify(f"Funnel réparé : {', '.join(gestes)}")
    elif final not in ("ok", "rien") and final != _state.get("funnel_alerte"):
        _notify(f"Funnel non sain : {final} (claude.ai Nokido injoignable)")
    _state["funnel_alerte"] = final if final not in ("ok", "rien") else None


def _python_console() -> str:
    """L'interpreteur du tray, en version console : sous pythonw, la console du panneau
    resterait vide."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        return str(exe.parent / "python.exe")
    return str(exe)


def lancer_panneau(action: str, origine: str = "menu") -> bool:
    """`Nokido Control Panel.bat --action <action>` dans une console VISIBLE. Owner 30/10 :
    la fenetre se FERME quand l'action reussit (`cmd /c`) ; un echec la garde ouverte
    (`|| pause`), l'owner lit l'erreur. Rend False, et le DIT, si rien n'est lance."""
    if action not in ACTIONS_PANNEAU:
        _notify(f"Action inconnue du panneau : {action}")
        return False
    if not PANNEAU_BAT.exists():
        _notify(f"Panneau introuvable : {PANNEAU_BAT}")
        return False
    ligne = subprocess.list2cmdline([str(PANNEAU_BAT), "--action", action])
    try:
        # Guillemets EXTERIEURS : cmd /c retire le premier et le dernier guillemet de la
        # ligne ; sans eux, le chemin du lanceur (« Script python IA ») serait coupe.
        subprocess.Popen(f'cmd.exe /c "{ligne} || pause"', cwd=str(ROOT),
                         creationflags=subprocess.CREATE_NEW_CONSOLE)
    except Exception as e:
        _notify(f"Panneau non lancé ({action}) : {e}")
        return False
    _notify(f"Panneau : {action} ({origine})")
    _relancer_si_perime(action)
    return True


def _panneau(action: str):
    def _action(icon=None, item=None):
        lancer_panneau(action)

    return _action


# ── Self-heal au demarrage (main) — le tray tourne EN-SESSION donc le spawn interactif
#    des services :7400/:7420/:7500/:8099 marche (vs supervisor SYSTEM au boot qui ne
#    peut pas). Les gestes du MENU passent par le panneau (lancer_panneau).
def _restart_fleet(icon, item):
    """Stop PUIS start — attend la FERMETURE REELLE des ports avant de relancer.
    Le stop s'auto-eleve/detache : un Start-Sleep fixe ne suffit pas (le start
    partait avant la mort des process -> ports tenus -> remonte mal)."""
    try:
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass",
             "-File", str(ROOT / "tools" / "nokido_restart.ps1")],
            cwd=str(ROOT), creationflags=subprocess.CREATE_NO_WINDOW,
        )
        _notify("Flotte : stop → attente fermeture ports → start…")
    except Exception as e:
        _notify(f"Erreur restart flotte: {e}")


def _etat_moltbook() -> str:
    """Libelle du bouton Moltbook ; l'etat est lu a chaque construction du menu (jamais un cache du tray)."""
    try:
        from nokido_agent.tools import forge_moltbook as _mb
        e = _mb.etat()["etat"]
    except Exception as exc:  # noqa: BLE001 -- module illisible : dit, jamais « actif » par defaut
        return "🦞 Moltbook : ILLISIBLE (%s)" % type(exc).__name__
    return {"ACTIF": "🦞 Moltbook : ACTIF — cliquer pour DÉSACTIVER",
            "DESACTIVE": "🦞 Moltbook : DÉSACTIVÉ — cliquer pour RÉACTIVER"}.get(e, "🦞 Moltbook : %s" % e)


def _basculer_moltbook(icon, item):
    """Owner 07/12 « desactivable, bouton au tray » : un clic ici EST le geste owner (session owner). Coupe ou rouvre
    TOUT Moltbook (lecture, capture, redaction, publication) ; notifie l'etat CONSTATE apres le geste."""
    try:
        from nokido_agent.tools import forge_moltbook as _mb
        r = _mb.basculer(par="OWNER_TRAY")
    except Exception as exc:  # noqa: BLE001
        _notify("Moltbook : bascule impossible (%s)" % type(exc).__name__)
        return
    _notify("Moltbook : %s → %s%s" % (r.get("avant"), r.get("apres"),
                                      "" if r.get("ok") else " (%s)" % r.get("raison")))
    try:
        icon.menu = _build_menu(icon)
        icon.update_menu()
    except Exception:  # noqa: BLE001  # muet-ok : le menu se reconstruit au prochain sondage
        pass


def _set_mode(mode: str):
    def _action(icon, item):
        # 2026-09-26 : cet appel MUTANT partait SANS jeton (identite DECLAREE, jamais
        # prouvee) et le tray affichait le nouveau mode sans lire la reponse. set_mode
        # exige ring 0 : TRAY (ring 2) est refuse, et le tray le DIT au lieu d'afficher
        # un mode qui n'a pas change.
        try:
            r = _mcp("set_mode", {"mode": mode, "reason": "tray"})
        except Exception as e:
            _notify(f"Erreur set_mode: {e}")
            return
        txt = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
        if txt.startswith(("GATE_DENIED", "ERR", "Error")) or "refus" in txt.lower():
            _notify(f"set_mode refusé : {txt[:120]}")
            return
        _state["mode"] = mode
        icon.title = f"Nokido — {mode}"
        _notify(f"Mode → {mode}")

    return _action


def _titre_alerte(alert):
    """Retourne le libellé lisible d'une alerte."""
    sujet = str(alert.get("sujet", ""))
    detail = str(alert.get("detail", ""))
    max_len = 200
    if len(detail) > max_len:
        ecarte = len(detail) - max_len
        detail = f"{detail[:max_len]}… ({ecarte} car. écartés)"
    return f"{sujet} – {detail}"


def _fenetre_alertes(alertes: list):
    """Fenetre au premier plan, dans son propre fil : le tray continue de tourner tant qu'elle est ouverte.
    Les dicts d'alertes recus ne sont jamais mutes (owner 7/11)."""
    lignes = []
    for a in alertes:
        grav = a.get("gravite", "?")
        nom_lig = _titre_alerte(a)
        lignes.append(f"[{grav}] {nom_lig}")
    texte = "\n\n".join(lignes)
    try:
        import ctypes

        # MB_OK | MB_ICONWARNING | MB_SETFOREGROUND | MB_TOPMOST
        ctypes.windll.user32.MessageBoxW(None, texte, "Nokido — alerte", 0x30 | 0x10000 | 0x40000)
    except Exception as exc:  # noqa: BLE001 - fenetre impossible : le dire par l'autre canal du tray
        _notify(f"Alerte Nokido ({type(exc).__name__}, fenêtre impossible) : {texte[:150]}")


def _relever_alertes():
    """Alertes high et critical du registre owner (choix owner 4/11). Le registre illisible est dit au menu, jamais tu."""
    try:
        from nokido_agent.app.forge_critical_events import alertes_en_attente, marquer_vues

        alertes = alertes_en_attente("tray", gravite_min="high", limit=5)
        if alertes:
            marquer_vues([a["id"] for a in alertes], "tray")
            threading.Thread(target=_fenetre_alertes, args=(alertes,), name="tray-alertes", daemon=True).start()
        _state["alertes_why"] = ""
    except Exception as exc:  # noqa: BLE001
        _state["alertes_why"] = f"registre d'alertes illisible ({type(exc).__name__})"[:80]


def _relever_commandes():
    """Commandes a TAPER deposees par les agents (owner 2026-10-16, option a). Le tray les montre et les COPIE ; il
    n'en execute aucune. La liste se lit dans le JOURNAL local (le tray tourne sous le compte owner) : relevee par le
    hub, sa sortie est caviardee pour les clients cloud et la commande arrivait alteree au presse-papier (vecu 16/10,
    « C:/[BASE64_SUSPECT_1].exe »). La porte generique du hub reste le repli."""
    try:
        from nokido_agent.app.forge_ordres_bureau import commandes_en_attente
        _state["commandes"], _state["commandes_why"] = list(commandes_en_attente()), ""
        return
    except Exception as exc:  # noqa: BLE001
        _state["commandes_why"] = f"journal local illisible ({type(exc).__name__}) : repli sur le hub"[:80]
    if not _state["hub_up"]:
        return
    try:
        r = _mcp("hub", {"action": "demander_ordre", "ordre": "commandes-en-attente"})
    except Exception as exc:
        _state["commandes_why"] = f"{type(exc).__name__}: {exc}"[:80]
        return
    if isinstance(r, dict) and r.get("etat") == "LISTE":
        _state["commandes"], _state["commandes_why"] = list(r.get("commandes") or []), ""
    else:
        # hub pas encore relance (« ordre inconnu »), GATE_DENIED... : le DIRE au menu
        _state["commandes_why"] = str((r or {}).get("raison") if isinstance(r, dict) else r)[:80]


def _presse_papier(texte: str) -> bool:
    """Ecrit `texte` dans le presse-papier Windows (CF_UNICODETEXT) par l'API Win32 -- sans processus enfant : le texte
    d'une commande deposee n'atteint jamais un interpreteur."""
    import ctypes
    from ctypes import wintypes

    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.argtypes, k32.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], wintypes.HGLOBAL
    k32.GlobalLock.argtypes, k32.GlobalLock.restype = [wintypes.HGLOBAL], ctypes.c_void_p
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    u32.SetClipboardData.argtypes, u32.SetClipboardData.restype = [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE
    donnees = texte.encode("utf-16-le") + b"\x00\x00"
    if not u32.OpenClipboard(None):
        return False
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(donnees))      # GMEM_MOVEABLE
        p = k32.GlobalLock(h)
        if not p:
            return False
        ctypes.memmove(p, donnees, len(donnees))
        k32.GlobalUnlock(h)
        return bool(u32.SetClipboardData(13, h))     # CF_UNICODETEXT
    finally:
        u32.CloseClipboard()


def _copier_commande(cid: str) -> None:
    c = next((x for x in _state.get("commandes") or [] if x.get("id") == cid), None)
    if not c:
        _notify("Commande introuvable (déjà traitée ?)")
        return
    texte = str(c.get("texte") or "")
    try:
        from nokido_agent.app.forge_ordres_bureau import sans_identifiant, texte_caviarde
        texte = sans_identifiant(texte)
        altere = texte_caviarde(texte)
    except Exception:  # noqa: BLE001
        altere = True  # controle impossible : on ne copie pas a l'aveugle
    if altere:
        _notify("Copie REFUSÉE : texte caviardé en transit — relire logs/commandes_owner.jsonl")
        return
    if _presse_papier(texte):
        _notify(f"Copiée — à coller toi-même : {texte[:150]}")
    else:
        _notify("Copie impossible : presse-papier occupé, réessayer")


#: Les commandes deposees AVANT ce demarrage ne sont pas recopiees (chaque relance doublonnerait l'historique Ditto).
_DEMARRAGE = time.time()
#: Ditto releve le presse-papier sur notification : deux ecritures collees pourraient n'en laisser qu'une.
PAUSE_ENTRE_COPIES_S = 0.6


def _copier_nouvelles_commandes() -> None:
    """08/12 (owner : « j'utilise Ditto ») : chaque NOUVELLE commande va au presse-papier, une copie par commande, dans
    l'ordre de depot. Texte seul (CF_UNICODETEXT), rien n'est execute, rien n'est ecrit dans la base de Ditto."""
    deja = _state.setdefault("copiees", set())
    depuis = _state.get("demarrage", _DEMARRAGE)
    nouvelles = [c for c in _state.get("commandes") or []
                 if c.get("id") not in deja and float(c.get("depose_a") or 0) >= depuis]
    if not nouvelles:
        return
    try:
        from nokido_agent.app.forge_ordres_bureau import sans_identifiant, texte_caviarde
    except Exception as exc:  # noqa: BLE001 - controle impossible : on ne copie pas a l'aveugle
        _notify(f"Copie suspendue : contrôle du texte impossible ({type(exc).__name__})")
        return
    copiees = 0
    for c in nouvelles:
        texte = sans_identifiant(c.get("texte"))
        if not texte or texte_caviarde(texte):
            deja.add(c.get("id"))
            _notify("Copie REFUSÉE : texte vide ou caviardé — relire logs/commandes_owner.jsonl")
            continue
        if copiees:
            time.sleep(PAUSE_ENTRE_COPIES_S)
        if not _presse_papier(texte):
            break  # presse-papier occupé : reprise au prochain relevé, l'ordre de dépôt est gardé
        deja.add(c.get("id"))
        copiees += 1
    if copiees:
        _notify("%d commande(s) au presse-papier (historique Ditto)" % copiees)


def _marquer_commande(cid: str, silencieux: bool = False, texte: str | None = None) -> bool:
    args = {"action": "demander_ordre", "ordre": "commande-faite", "cible": cid}
    if texte:
        args["texte"] = texte
    try:
        r = _mcp("hub", args)
    except Exception as exc:
        if not silencieux:
            _notify(f"Marquage impossible : {exc}"[:120])
        return False
    if isinstance(r, dict) and r.get("etat") == "FAITE":
        _state["commandes"] = [x for x in _state.get("commandes") or [] if x.get("id") != cid]
        (_state.get("selection") or set()).discard(cid)
        if not silencieux:
            _notify("Commande marquée faite")
        return True
    if not silencieux:
        _notify("Marquage refusé : %s" % ((r or {}).get("raison") if isinstance(r, dict) else r))
    return False


def libelle_commande(n: int, c: dict) -> str:
    """04/12 (owner : « pas numérotées, je ne peux pas les identifier ») : `N. la commande  [id court]`, ≤ 78 car.
    L'id court (4 car. après « cmd- ») est celui que l'agent cite ; 08/12 : il suit la commande, jamais devant."""
    court = str(c.get("id") or "").replace("cmd-", "")[:4] or "?"
    texte = " ".join(str(c.get("texte") or c.get("raison") or "?").split())
    tete, queue = "%d. " % n, "  [%s]" % court
    place = 78 - len(tete) - len(queue)
    return tete + (texte if len(texte) <= place else texte[:place - 1] + "…") + queue


def retirer_selection(ids, marquer) -> tuple[int, int]:
    """Retrait groupé (owner 04/12) : un marquage par id sélectionné, par la voie existante ; échecs COMPTÉS."""
    ok = ko = 0
    for cid in list(ids):
        if marquer(cid):
            ok += 1
        else:
            ko += 1
    return ok, ko


def _basculer_selection(cid: str) -> None:
    sel = _state.setdefault("selection", set())
    if cid in sel:
        sel.discard(cid)
    else:
        sel.add(cid)


def _retirer_selection_menu(icon=None, item=None) -> None:
    sel = sorted(_state.get("selection") or ())
    if not sel:
        _notify("Aucune commande sélectionnée")
        return
    ok, ko = retirer_selection(sel, lambda c: _marquer_commande(c, silencieux=True,
                                                                 texte="ANNULÉE : retrait groupé par l'owner au tray"))
    _state["selection"] = set()
    _notify("%d commande(s) retirée(s)%s" % (ok, (", %d refusée(s)" % ko) if ko else ""))


def _action_commande(fn, cid):
    """pystray appelle action(icon, item) : on fige l'id de la commande dans une fermeture."""
    def _action(icon, item):
        fn(cid)
    return _action


def _menu_commandes():
    cmds = _state.get("commandes") or []
    if not cmds:
        why = f" ({_state['commandes_why']})" if _state.get("commandes_why") else ""
        return pystray.MenuItem("📋 Commandes à taper : aucune" + why, None, enabled=False)
    def _coche(cid):
        return lambda item: cid in (_state.get("selection") or ())

    items = []
    for n, c in enumerate(cmds, 1):
        cid = c.get("id")
        items.append(pystray.MenuItem(libelle_commande(n, c), pystray.Menu(
            pystray.MenuItem(("Raison : %s — %s" % (c.get("raison") or "?", c.get("demandeur") or "?"))[:110],
                             None, enabled=False),
            pystray.MenuItem("Copier dans le presse-papier", _action_commande(_copier_commande, cid)),
            pystray.MenuItem("Sélectionner (retrait groupé)", _action_commande(_basculer_selection, cid),
                             checked=_coche(cid)),
            pystray.MenuItem("✓ Marquer comme faite", _action_commande(_marquer_commande, cid)),
        )))
    tous = [c.get("id") for c in cmds]
    items += [
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(lambda item: "🗑 Retirer la sélection (%d)" % len(_state.get("selection") or ()),
                         _retirer_selection_menu, enabled=lambda item: bool(_state.get("selection"))),
        pystray.MenuItem("☑ Tout sélectionner", lambda icon, item: _state.__setitem__("selection", set(tous))),
        pystray.MenuItem("☐ Tout désélectionner", lambda icon, item: _state.__setitem__("selection", set())),
    ]
    return pystray.MenuItem(f"📋 Commandes à taper ({len(cmds)})", pystray.Menu(*items))


def _prendre_ordre():
    """Ordre CONFIRME par l'owner (elicitation, app/forge_ordres_bureau.py) : le prendre au
    hub et l'executer par le panneau. Le hub ne le rend qu'une fois ; le tray n'execute
    qu'une action connue du panneau."""
    if not _state["hub_up"]:
        return
    try:
        r = _mcp("hub", {"action": "ordre_bureau"})
    except Exception as exc:
        _state["ordre_why"] = f"{type(exc).__name__}: {exc}"[:80]
        return
    if not isinstance(r, dict):
        # GATE_DENIED, hub pas encore redemarre (« action inconnue »)... : le DIRE au menu.
        _state["ordre_why"] = str(r)[:80]
        return
    etat = r.get("etat")
    _state["ordre_why"] = "" if etat in ("RIEN", "ORDRE") else str(r.get("raison") or r)[:80]
    if etat != "ORDRE":
        return
    ordre = r.get("ordre") or {}
    action = ordre.get("action")
    if action in DECISIONS_TRAY:
        # 3/11 E4 (plan OAuth MCP) : une DECISION de l'owner (consentement d'un client OAuth), pas une action du
        # panneau. Fenetre Oui/Non ; la reponse revient au hub, qui n'admet que le tray qui a pris l'ordre.
        # Fenetre impossible = NON : rien n'est accorde sans le Oui.
        oui = _valider_par_fenetre(ordre)
        if oui and action == "promo-next":
            # PUB-INTERIM-003 (owner 20/12) : publication PUBLIQUE = deux Oui distincts ; le 2e Non annule tout.
            oui = _confirmer_publication_par_fenetre(ordre)
        # 3/11 (decision owner « ring choisi au tray + inscrit au registre ») : apres le Oui SEULEMENT, 2e fenetre ;
        # Oui = droits eleves (ring 1, inscrits au registre pour CE client), Non = ring 3 standard.
        # la 2e fenetre (droits eleves) n'existe QUE pour le consentement, jamais pour une revocation
        eleves = bool(oui) and action == "oauth-consentement" and _droits_eleves_par_fenetre(ordre)
        decision = _reponse_decision(oui, eleves, ordre)
        try:
            r2 = _mcp("hub", {"action": "demander_ordre", "ordre": decision, "cible": ordre.get("id")})
        except Exception as exc:  # noqa: BLE001 - dit : la decision n'a pas atteint le hub
            r2 = {"etat": "ERREUR", "raison": f"{type(exc).__name__}: {exc}"[:80]}
        etat2 = r2.get("etat") if isinstance(r2, dict) else str(r2)[:60]
        if ordre.get("_expire"):
            _notify(f"Décision {action} EXPIRÉE après {ordre['_expire']} s sans réponse : NON, rien n'est fait "
                    f"({ordre.get('cible') or ordre.get('id')}) — hub : {etat2}")
            return
        if action == "promo-next":
            retour = r2.get("retour") if isinstance(r2, dict) else None
            if not oui:
                _notify(f"Promotion next refusée ({ordre.get('cible')}) : rien n'est publié — hub : {etat2}")
            elif isinstance(retour, dict) and retour.get("ok") is True and retour.get("sha") == ordre.get("cible"):
                threading.Thread(target=_lancer_promo_next, args=(retour["sha"], str(ordre.get("id"))),
                                 daemon=True).start()
            else:
                _notify(f"Promotion next NON lancée : le hub n'a pas autorisé ({str(retour or etat2)[:120]})")
            return
        if action == "oauth-revocation":
            _notify(f"Révocation OAuth {'ACCORDÉE' if oui else 'refusée'} ({ordre.get('id')}) — hub : {etat2}")
            return
        if action == "ci-lancement":
            _notify(f"Lancement CI {'ACCORDÉ' if oui else 'refusé'} ({ordre.get('cible') or ordre.get('id')}) — hub : {etat2}")
            return
        if action == "go-accord":
            _notify(f"GO owner {'ACCORDÉ' if oui else 'refusé'} ({ordre.get('cible') or ordre.get('id')}) — hub : {etat2}")
            return
        if action == "release-chaine-execution":
            # 11/11 : le RESULTAT de l'ecriture revient dans `retour` ; ok=False se dit, un Oui n'est pas un succes.
            retour = r2.get("retour") if isinstance(r2, dict) else None
            reussi = isinstance(retour, dict) and retour.get("ok") is True
            suite = "refusée" if not oui else ("FAITE" if reussi else "EN ÉCHEC : %s" % str(retour)[:120])
            _notify(f"Écriture de release {suite} ({ordre.get('cible') or ordre.get('id')}) — hub : {etat2}")
            return
        if action == "integrer-critique":
            # 25/11 : le RESULTAT de la reconciliation revient dans `retour` ; ok=False se dit, un Oui != succes.
            retour = r2.get("retour") if isinstance(r2, dict) else None
            reussi = isinstance(retour, dict) and retour.get("ok") is True
            detail_echec = (retour.get("decision") or retour.get("error") or retour) if isinstance(retour, dict) else retour
            suite = "refusée" if not oui else ("FAITE" if reussi else "EN ÉCHEC : %s" % str(detail_echec)[:120])
            _notify(f"Intégration critique {suite} ({ordre.get('cible') or ordre.get('id')}) — hub : {etat2}")
            return
        if action == "pair-ordre":
            # 03/12 : le RESULTAT de l'envoi au pair revient dans `retour` ; ok=False se dit, un Oui != succes.
            retour = r2.get("retour") if isinstance(r2, dict) else None
            reussi = isinstance(retour, dict) and retour.get("ok") is True
            detail_echec = (retour.get("decision") or retour.get("resultat") or retour) if isinstance(retour, dict) \
                else retour
            suite = "refusé" if not oui else ("FAIT" if reussi else "EN ÉCHEC : %s" % str(detail_echec)[:120])
            _notify(f"Ordre du pair {suite} ({ordre.get('cible') or ordre.get('id')}) — hub : {etat2}")
            return
        _notify(f"Client OAuth {'AUTORISÉ' + (' (ring 1)' if eleves else ' (ring 3)') if oui else 'refusé'} "
                f"({ordre.get('id')}) — hub : {etat2}")
        return
    if action not in ACTIONS_PANNEAU:
        _notify(f"Ordre {ordre.get('id')} ignoré : action inconnue {action!r}")
        return
    if ordre.get("a_valider"):
        # Owner 30/10 : l'ordre demande par le CLI pilote se VALIDE ici, dans une fenetre ; rien sans le Oui.
        if not _valider_par_fenetre(ordre):
            if ordre.get("_expire"):
                _notify(f"Ordre {ordre.get('id')} ({action}) EXPIRÉ après {ordre['_expire']} s sans réponse : "
                        f"rien n'est exécuté")
            else:
                _notify(f"Ordre {ordre.get('id')} ({action}) NON validé : rien n'est exécuté")
            return
        lancer_panneau(action, origine=f"ordre {ordre.get('id')} de {ordre.get('demandeur')}, validé par fenêtre")
        return
    lancer_panneau(action, origine=f"ordre {ordre.get('id')} de {ordre.get('demandeur')}, confirmé par l'owner")


def _confirmer_publication_par_fenetre(ordre: dict) -> bool:
    """PUB-INTERIM-003 : 2e fenetre, distincte de la 1re (bouton par defaut = Non). Seul Oui rend True ; fenetre
    impossible = NON, et le dire."""
    try:
        import ctypes

        texte = ("CONFIRMATION 2/2 — publication PUBLIQUE\n\nPousser sur la branche next de Nokido-labs/nokido la "
                 "révision :\n%s\n\nOui : l'envoi part maintenant (gardes fail-closed du dist).\nNon : rien n'est publié."
                 % (ordre.get("cible") or "?"))
        rep = ctypes.windll.user32.MessageBoxW(None, texte, "Nokido — promotion publique next (2/2)",
                                               0x4 | 0x30 | 0x100 | 0x10000 | 0x40000)  # YESNO|WARN|DEFBUTTON2(Non)|fg|top
        return rep == 6
    except Exception as exc:  # noqa: BLE001 - fenetre impossible = rien n'est publie, et le dire
        _notify(f"Fenêtre de confirmation impossible ({type(exc).__name__}) : promotion annulée")
        return False


def _lancer_promo_next(sha: str, ordre_id: str) -> None:
    """Envoi apres les deux Oui et l'autorisation du hub. GO_PUBLIC sur une COPIE de l'environnement (enfant seul) ;
    sortie complete dans logs/ (non inscriptible par les comptes du bac) ; verdict = rc ET ligne du dist, dits."""
    import re as _re
    racine = Path(__file__).resolve().parent.parent
    try:
        try:
            from nokido_agent.app.forge_ordres_bureau import preparer_promo_next
        except ImportError:
            from app.forge_ordres_bureau import preparer_promo_next
        argv, env = preparer_promo_next(sha, os.environ)
    except Exception as exc:  # noqa: BLE001 - preparation impossible = rien n'est publie, et le dire
        _notify(f"Promotion next NON lancée : {type(exc).__name__}: {str(exc)[:100]}")
        return
    if not _re.fullmatch(r"ordre-[0-9a-f]{12}", ordre_id or ""):
        ordre_id = "ordre-inconnu"
    journal = racine / "logs" / ("promo_next_%s.log" % ordre_id)
    _notify(f"Promotion next lancée ({sha[:12]}) : journal {journal.name}")
    try:
        with open(journal, "w", encoding="utf-8", errors="replace") as f:
            p = subprocess.run(argv, cwd=str(racine), env=env, stdout=f, stderr=subprocess.STDOUT, timeout=1800,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        rc = p.returncode
    except subprocess.TimeoutExpired:
        _notify(f"Promotion next : délai dépassé (30 min), état INCERTAIN — lire {journal.name}")
        return
    except Exception as exc:  # noqa: BLE001
        _notify(f"Promotion next en échec de lancement : {type(exc).__name__} — lire {journal.name}")
        return
    try:
        fin = [l for l in journal.read_text(encoding="utf-8", errors="replace").splitlines() if "done (interim)" in l]
    except OSError:
        fin = []
    _notify(f"Promotion next rc={rc} : {(fin[-1].strip() if fin else 'ligne de fin absente')[:120]} — {journal.name}")


def _droits_eleves_par_fenetre(ordre: dict) -> bool:
    """3/11 : 2e fenetre du consentement OAuth -- droits eleves (ring 1) pour CE client ? Seul Oui rend True ;
    fenetre impossible = NON (ring 3 standard), et le dire."""
    try:
        import ctypes

        texte = ("Accorder les DROITS ÉLEVÉS (ring 1) à ce client ?\n%s\n\nOui : ring 1, inscrit au registre pour CE "
                 "client.\nNon : ring 3 (standard)." % (ordre.get("raison") or ""))
        rep = ctypes.windll.user32.MessageBoxW(None, texte, "Nokido — droits du client OAuth",
                                               0x4 | 0x30 | 0x100 | 0x10000 | 0x40000)  # YESNO|WARN|DEFBUTTON2(Non)|fg|top
        return rep == 6
    except Exception as exc:  # noqa: BLE001 - fenetre impossible = ring 3, et le dire
        _notify(f"Fenêtre des droits impossible ({type(exc).__name__}) : client au ring 3")
        return False


# 14/12 (choix owner « délai puis NON, et le dire ») : une instance de tray a pris deux ordres (21:25, 21:42) sans
# fenetre visible ; MessageBoxW sans delai les a retenus jusqu'a la relance du tray. La fenetre expire desormais a
# l'echeance de l'ordre (bornee) et l'expiration vaut NON, notifiee. NR tests/nr/test_tray_validation_delai_nr.py
VALIDATION_DELAI_MIN_S = 30.0
VALIDATION_DELAI_MAX_S = float(os.environ.get("NOKIDO_TRAY_VALIDATION_S", "600") or 600)
MB_TIMEDOUT = 32000


def _delai_validation_s(ordre: dict, maintenant: float | None = None) -> float:
    """Delai de la fenetre : jusqu'a l'echeance de l'ordre, borne a [MIN, MAX] ; sans echeance lisible : MAX."""
    t = time.time() if maintenant is None else maintenant
    try:
        reste = float(ordre.get("echeance")) - t
    except (TypeError, ValueError):
        return VALIDATION_DELAI_MAX_S
    return max(VALIDATION_DELAI_MIN_S, min(VALIDATION_DELAI_MAX_S, reste))


def _boite_oui_non(ordre: dict, texte: str, user32=None) -> bool:
    """Oui/Non au premier plan, AVEC delai. Seul Oui rend True ; l'expiration rend False et le DIT."""
    if user32 is None:
        import ctypes
        user32 = ctypes.windll.user32
    # 14/12 : MB_DEFBUTTON2 (0x100) = Non par defaut. La fenetre passe au premier plan : avec Oui par defaut, une
    # touche Entree tapee ailleurs valait Oui (ordre-6a4eaac25701 9,3 s, ordre-ecaa11af67c0 2,4 s, sans clic voulu).
    styles = 0x4 | 0x20 | 0x100 | 0x10000 | 0x40000  # YESNO | ICONQUESTION | DEFBUTTON2 | SETFOREGROUND | TOPMOST ; IDYES = 6
    delai = _delai_validation_s(ordre)
    boite = getattr(user32, "MessageBoxTimeoutW", None)
    if boite is None:
        _notify("Fenêtre sans délai (MessageBoxTimeoutW absent) : ordre %s" % ordre.get("id"))
        return user32.MessageBoxW(None, texte, "Nokido — ordre à valider", styles) == 6
    rep = boite(None, texte, "Nokido — ordre à valider", styles, 0, int(delai * 1000))
    if rep == MB_TIMEDOUT:
        # delai en s, lu par _reponse_decision (le hub consigne EXPIRE, pas un refus de l'owner) et par l'appelant,
        # SEUL a notifier : un toast ici puis « refuse » chez l'appelant se contredisaient (14/12).
        ordre["_expire"] = max(1, int(delai))
        return False
    return rep == 6


def _reponse_decision(oui: bool, eleves: bool, ordre: dict) -> str:
    """Reponse renvoyee au hub pour une DECISION : une fenetre expiree n'est pas un Non de l'owner (14/12)."""
    if oui:
        return "decision-oui-ring1" if eleves else "decision-oui"
    return "decision-expiree" if ordre.get("_expire") else "decision-non"


def _valider_par_fenetre(ordre: dict) -> bool:
    """Fenetre Oui/Non au premier plan pour un ordre `a_valider` (owner 30/10). Seul Oui rend True ; une fenetre
    impossible a ouvrir rend False et le DIT : jamais une execution sans validation."""
    try:
        import ctypes

        action = ordre.get("action")
        if action == "ci-lancement":
            cible = str(ordre.get("cible") or "")
            wf, _, ref = cible.partition("@")
            texte = (
                f"Lancement de CI GitHub demande :\n"
                f"Workflow : {wf}\n"
                f"Branche/Ref : {ref or 'alpha'}\n"
                f"Demandeur : {ordre.get('demandeur') or '?'}\n"
                f"Raison : {ordre.get('raison') or '-'}\n\n"
                f"Attention : le lancement consomme du quota GitHub Actions.\n\n"
                f"Lancer ce workflow ?"
            )
        elif action == "go-accord":
            texte = (
                f"GO owner demandé pour l'item : {ordre.get('cible') or '?'}\n"
                f"Demandeur : {ordre.get('demandeur') or '?'}\n"
                f"Raison : {ordre.get('raison') or '-'}\n\n"
                f"Oui : l'item est inscrit à go_owner et débloqué pour le PUCT.\n\n"
                f"Accorder ce GO ?"
            )
        elif action == "release-chaine-execution":
            texte = (
                f"Écriture sur le dépôt PUBLIC Nokido-labs/nokido demandée :\n"
                f"Opération : {ordre.get('cible') or '?'}\n"
                f"Demandeur : {ordre.get('demandeur') or '?'}\n"
                f"Raison : {ordre.get('raison') or '-'}\n\n"
                f"Attention : une publication ne se retire pas (cache, miroirs, PyPI).\n\n"
                f"Exécuter cette écriture ?"
            )
        elif action == "integrer-critique":
            params = ordre.get("parametres") if isinstance(ordre.get("parametres"), dict) else {}
            mode = params.get("mode") or "reconcilier"
            ref = params.get("sha") if mode == "reconcilier" else (params.get("sauvegarde") or ordre.get("cible"))
            critiques = params.get("critiques") or params.get("fichiers") or []
            fichiers = params.get("fichiers") or []
            tests = params.get("tests") or []
            sujet = params.get("sujet") or "-"
            agent_p = params.get("agent") or ordre.get("demandeur") or "?"
            texte = (
                f"Intégration CRITIQUE dans alpha demandée (dérogation allow_critical) :\n"
                f"Mode : {mode}\n"
                f"Cible (sha/sauvegarde) : {ref or ordre.get('cible') or '?'}\n"
                f"Agent : {agent_p} (demandeur : {ordre.get('demandeur') or '?'})\n"
                f"Sujet : {sujet}\n"
                f"Fichiers critiques : {', '.join(map(str, critiques)) or '-'}\n"
                f"Fichiers du lot : {', '.join(map(str, fichiers)) or '-'}\n"
                f"Tests : {', '.join(map(str, tests)) or '-'}\n\n"
                f"Attention : dérogation CRITICAL_FILE sur la branche alpha.\n"
                f"Oui : le hub exécute la réconciliation (apply=True). Non : rien n'est appliqué.\n\n"
                f"Autoriser cette intégration critique ?"
            )
        elif action == "moltbook-publier":
            # 07/12 (choix owner « tray apres ») : le TEXTE EXACT qui sera publie, jamais un resume.
            params = ordre.get("parametres") if isinstance(ordre.get("parametres"), dict) else {}
            corps = str(params.get("texte") or "-")
            texte = (
                f"Publication sur Moltbook (compte Nokido) demandée :\n"
                f"{params.get('cible') or ordre.get('cible') or '?'}\n"
                f"Brouillon : {params.get('brouillon') or '?'} — empreinte {params.get('sha12') or '?'}\n"
                f"Demandeur : {params.get('demandeur') or ordre.get('demandeur') or '?'}\n\n"
                f"TEXTE EXACT qui sera publié :\n{corps[:6000]}"
                + ("\n[… affichage tronqué : refusez et relisez le brouillon]" if len(corps) > 6000 else "")
                + "\n\nOui : le hub envoie ce texte UNE fois (défi résolu par un grand modèle). "
                  "Non : rien n'est envoyé.\n\nPublier ?"
            )
        elif action == "pair-ordre":
            params = ordre.get("parametres") if isinstance(ordre.get("parametres"), dict) else {}
            sortie = params.get("ordre") == "pair-repondre"
            texte = (
                f"{'Réponse à ENVOYER' if sortie else 'Dépôt à APPROUVER'} — pair : {params.get('cible') or '?'}\n"
                f"Demandeur : {params.get('demandeur') or ordre.get('demandeur') or '?'}\n"
                + (f"Pointeur : {params.get('pointeur') or '-'}\n\nTexte qui SORT vers le cloud :\n"
                   f"{str(params.get('texte') or '-')[:900]}\n\n" if sortie else "\n")
                + f"Oui : le hub exécute. Non : rien n'est {'envoyé' if sortie else 'approuvé'}.\n\n"
                f"Valider ?"
            )
        else:
            texte = ("Nokido demande : %s\nDemandé par %s%s\n\nValider cet ordre ?"
                     % (ordre.get("action"), ordre.get("demandeur") or "?",
                        (" : %s" % ordre.get("raison")) if ordre.get("raison") else ""))
        return _boite_oui_non(ordre, texte)
    except Exception as exc:  # noqa: BLE001 - fenetre impossible = NON, et le dire
        _notify(f"Fenêtre de validation impossible ({type(exc).__name__}) : ordre {ordre.get('id')} NON exécuté")
        return False


def _quit(icon, item):
    icon.stop()


def _code_perime() -> list:
    """Fichiers du depot charges par CE tray dont le contenu a change depuis leur premier releve."""
    try:
        from nokido_agent.tools.forge_code_identity import fichiers_du_depot, perimes

        return perimes(fichiers_du_depot(list(sys.modules.values()), ROOT))
    except Exception as exc:  # noqa: BLE001
        print(f"[tray] identite du code illisible ({type(exc).__name__}) : pas de relance a l'aveugle")
        return []


def _relancer_si_perime(action: str) -> bool:
    """Apres un start/restart de stack, un tray dont le code a derive se relance.

    16/10 (bb:active_bugs/tray_jamais_recharge_et_mode_dev_illisible_20261016) : le stop epargne le tray et le
    lanceur s'arrete sur l'instance unique (code 3) -- le tray de 06:23 a survecu a deux relances sans jamais
    recharger son code. La nouvelle instance attend la sortie de celle-ci (`--attendre-pid`) pour prendre le mutex."""
    # 30/10 : TOUTE action de panneau, pas seulement start/restart -- l'owner n'utilise que « Restart HUB seul » ;
    # le tray de 09:11 n'a donc jamais recharge 66a76c36e (cmd /c) et sa fenetre restait ouverte.
    if action not in ACTIONS_PANNEAU:
        return False
    perimes = _code_perime()
    icon = _state.get("_icon")
    if not perimes or icon is None:
        return False
    try:
        with open(ROOT / "logs" / "tray.log", "a", encoding="utf-8", errors="replace") as log:
            log.write("\n=== %s relance par le tray lui-meme : code perime (%s)\n"
                      % (time.strftime("%Y-%m-%d %H:%M:%S"), ", ".join(perimes[:5])))
            log.flush()
            subprocess.Popen([sys.executable, "-u", str(Path(__file__).resolve()), "--no-selfheal",
                              "--attendre-pid", str(os.getpid())],
                             creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
                                            | subprocess.CREATE_NEW_PROCESS_GROUP),
                             stdout=log, stderr=subprocess.STDOUT)
    except Exception as exc:  # noqa: BLE001
        _notify(f"Tray périmé, relance impossible : {exc}")
        return False
    _notify(f"Tray relancé : code périmé ({', '.join(perimes[:3])})")
    icon.stop()
    return True


def _attendre_sortie(pid: int, delai_s: float = 20.0) -> None:
    """Relance par le tray lui-meme : l'ancienne instance tient le mutex tant qu'elle vit."""
    try:
        import ctypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        h = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not h:
            return  # deja sortie
        k32.WaitForSingleObject(h, int(delai_s * 1000))
        k32.CloseHandle(h)
    except Exception as exc:  # noqa: BLE001
        print(f"[tray] attente de l'ancienne instance impossible ({type(exc).__name__}) : on continue")


# ─────────────────────────────────────────────────────────────────────────────
# MENU DYNAMIQUE
# ─────────────────────────────────────────────────────────────────────────────


FENETRE_AGENTS_S = 900  # « actif » = vu par la porte ou le hub dans les 15 dernieres minutes


def _mode_dev() -> str:
    """Mode DEV de l'owner (forge_dev_mode) : arme, desarme, ou jeton present mais non valide -- jamais « desarme »
    par defaut quand on ne sait pas lire (UNKNOWN != NO)."""
    try:
        from nokido_agent.tools import forge_dev_mode as dm

        e = dm.etat_lisible()
        if e["etat"] == "ARME":
            return f"ARMÉ — reste {max(1, e['reste_s'] // 60)} min"
        return {"ABSENT": "désarmé", "EXPIRE": "expiré (réarmer)",
                "NON_VALIDE": "jeton présent mais non valide",
                }.get(e["etat"], "illisible (%s)" % e.get("source", "?"))
    except Exception as exc:  # noqa: BLE001
        return f"illisible ({type(exc).__name__})"


def _lire_corps() -> None:
    """Etat LOCAL lu sans le hub (fichiers du corps) : presence fusionnee + provenance, ordres recents, mode DEV.
    Demande owner 15/10 : « le mode, les agents utilises (dynamiques, avec leur provenance exacte) et les ordres
    ne s'affichent pas ». La liste d'agents de get_mode etait un fichier d'etat FIGE (4 noms) : elle n'est plus lue."""
    try:
        from nokido_agent.tools.forge_presence import etat_presence

        _state["presence"] = etat_presence(FENETRE_AGENTS_S)
        _state["presence_why"] = ""
    except Exception as exc:  # noqa: BLE001
        _state["presence"], _state["presence_why"] = [], f"{type(exc).__name__}: {exc}"[:80]
    try:
        from nokido_agent.app.forge_ordres_bureau import recents

        _state["ordres"] = recents(6)
    except Exception as exc:  # noqa: BLE001
        _state["ordres"] = [{"evenement": f"journal illisible ({type(exc).__name__})"}]
    _state["mode_dev"] = _mode_dev()


def _ligne_agent(e: dict) -> str:
    age = e.get("age_s") or 0
    quand = f"{int(age)} s" if age < 90 else f"{int(age // 60)} min"
    if e.get("declare"):
        prov = f"{e.get('kind')} · {e.get('canal')}/{e.get('transport')} @{e.get('machine')}"
    else:
        prov = "provenance NON DÉCLARÉE"
    if e.get("client"):
        prov += f" · client {e['client']}" + (f" ({e['reseau']})" if e.get("reseau") else "")
    outil = f" · {e['dernier_outil']}" if e.get("dernier_outil") else ""
    try:
        import os
        import sys
        repo_root = os.getenv("REPO_ROOT") or str(Path(__file__).resolve().parents[1])
        if repo_root and repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from nokido_agent.tools.forge_presence import nom_lisible
        qui = nom_lisible(e.get("agent") or "")
        if qui == e.get("agent") and e.get("nom_reel"):
            qui = f"{e['nom_reel']} ({e['agent']})"
    except Exception:  # noqa: BLE001  # muet-ok : repli affichage historique
        qui = f"{e['nom_reel']} ({e['agent']})" if e.get("nom_reel") else e["agent"]
    if e.get("anonyme") or e.get("ring") is None and str(e.get("agent") or "").upper() == "NO_AUTH":
        ring_txt = "anonyme (sans jeton)"  # jamais « ring -1 » : -1 est le ring MAITRE
    else:
        ring_txt = f"ring {e.get('ring', '?')}"
    return f"{qui} — {quand} — {prov} — {ring_txt}{outil}"


def _ligne_ordre(o: dict) -> str:
    ts = o.get("ts")
    h = time.strftime("%H:%M", time.localtime(ts)) if isinstance(ts, (int, float)) else "--:--"
    quoi = o.get("ordre") or o.get("action") or o.get("id") or "?"
    qui = o.get("demandeur") or o.get("consommateur") or ""
    issue = {True: " ✓", False: " ✗"}.get(o.get("ok"), "")
    return f"{h}  {quoi} — {o.get('evenement', '?')}{(' — ' + qui) if qui else ''}{issue}"


def _build_menu(icon) -> pystray.Menu:
    hub_status = f"Hub v{_state['version']} — {'UP ✓' if _state['hub_up'] else 'DOWN ✗'}"
    last_ok = f"Dernier ping : {_state['last_ok'] or 'jamais'}"
    mode_why = _state.get("mode_why") or ""
    presence = _state.get("presence") or []
    try:  # owner 3/11 : no_auth n'est pas un agent -> colonne a part
        from nokido_agent.tools.forge_presence import repartir
        interlocuteurs, organes, anonymes = repartir(presence)
    except Exception:  # noqa: BLE001  # muet-ok : repli sur l'ancien partage, anonymes filtres sur le drapeau
        interlocuteurs = [e for e in presence if e.get("interlocuteur") and not e.get("anonyme")]
        organes = [e for e in presence if not e.get("interlocuteur") and not e.get("anonyme")]
        anonymes = [e for e in presence if e.get("anonyme")]

    def _sous_menu(titre, lignes, vide):
        if not lignes:
            return pystray.MenuItem(vide, None, enabled=False)
        return pystray.MenuItem(titre, pystray.Menu(*[pystray.MenuItem(t, None, enabled=False) for t in lignes]))

    autorite = []
    if _state.get("master_dev") and not _state.get("master_expired"):
        autorite = [pystray.MenuItem(f"Autorité dev : {_state['master_dev']} (reste {_state['master_ttl'] // 60} min)",
                                     None, enabled=False)]
    agents_items = [
        _sous_menu(f"Agents actifs ({len(interlocuteurs)}, < 15 min)", [_ligne_agent(e) for e in interlocuteurs],
                   "Agents actifs : aucun < 15 min" + (f" ({_state['presence_why']})" if _state.get("presence_why") else "")),
        _sous_menu(f"Organes internes ({len(organes)}, < 15 min)", [_ligne_agent(e) for e in organes],
                   "Organes internes : aucun < 15 min"),
        _sous_menu(f"Requêtes sans jeton refusées ({len(anonymes)} libellé(s), < 15 min)",
                   [_ligne_agent(e) for e in anonymes], "Requêtes sans jeton refusées : aucune < 15 min"),
    ]

    return pystray.Menu(
        pystray.MenuItem(hub_status, None, enabled=False),
        pystray.MenuItem(last_ok, None, enabled=False),
        *(
            [pystray.MenuItem(f"Mode hub {_state['mode']} — {mode_why}", None, enabled=False)]
            if mode_why
            else [pystray.MenuItem(f"Mode hub : {_state['mode']}", None, enabled=False)]
        ),
        pystray.MenuItem(f"Mode DEV : {_state.get('mode_dev') or '?'}", None, enabled=False),
        # le geste passe par le PANNEAU (calque) : console administrateur, l'UAC est le geste owner
        pystray.MenuItem("🔓 Armer le mode DEV (30 min, UAC)", _panneau("dev-armer")),
        *autorite,
        pystray.Menu.SEPARATOR,
        # Agents : presence REELLE (porte + hub) et provenance, plus la liste figee de get_mode
        *agents_items,
        pystray.Menu.SEPARATOR,
        # Navigation
        pystray.MenuItem("📊 Network Monitor", _open_network, default=True),
        pystray.MenuItem("📋 Audit Logs", _open_logs),
        pystray.Menu.SEPARATOR,
        # Gestes de stack = ceux du PANNEAU DE CONTROLE (nokido_launcher.py), memes libelles
        pystray.MenuItem("▶ Start full-stack", _panneau("start")),
        pystray.MenuItem("■ Stop full-stack", _panneau("stop")),
        pystray.MenuItem("↻ Restart full-stack", _panneau("restart")),
        pystray.MenuItem("↺ Restart HUB seul (superviseur)", _panneau("restart-hub")),
        pystray.MenuItem("ℹ Statut", _panneau("status")),
        pystray.Menu.SEPARATOR,
        # Tailscale (2026-09-29) : seule la session owner peut le piloter ; un clic ici EST le geste
        # owner. Un agent passe par `hub action=demander_ordre` (question par elicitation).
        pystray.MenuItem("🌐 Tailscale : statut du Funnel", _panneau("tailscale-statut")),
        pystray.MenuItem("🌐 Tailscale : OUVRIR le Funnel (:8793)", _panneau("funnel-ouvrir")),
        pystray.MenuItem("🌐 Tailscale : FERMER le Funnel", _panneau("funnel-fermer")),
        _sous_menu("Ordres récents (journal)", [_ligne_ordre(o) for o in reversed(_state.get("ordres") or [])],
                   "Ordres récents : aucun"),
        pystray.MenuItem("🔎 Activer l'audit des processus (UAC)", _panneau("audit-processus")),
        pystray.MenuItem(_etat_moltbook(), _basculer_moltbook),  # owner 07/12 : Moltbook desactivable au tray
        _menu_commandes(),
        *(
            [pystray.MenuItem(f"Ordres : {_state['ordre_why']}", None, enabled=False)]
            if _state.get("ordre_why")
            else []
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("✕ Quitter le tray", _quit),
    )


# ─────────────────────────────────────────────────────────────────────────────
# BOUCLE POLLING + UPDATE ICÔNE
# ─────────────────────────────────────────────────────────────────────────────


def _poll_loop(icon: pystray.Icon):
    while True:
        _lire_corps()
        _poll_hub()
        _prendre_ordre()
        _relever_commandes()
        _copier_nouvelles_commandes()
        _relever_alertes()
        _relever_gardien_funnel()
        _garder_funnel()
        _relever_gardien_ollama()
        _garder_ollama_maj()
        # Mettre à jour icône + title + menu
        state_key = _icon_state()
        icon.icon = _make_icon(state_key)
        mode = _state.get("mode", "?")
        hub_v = _state.get("version", "?")
        icon.title = f"Nokido v{hub_v} — {mode} — {'UP' if _state['hub_up'] else 'DOWN'}"
        icon.menu = _build_menu(icon)
        time.sleep(POLL_SEC)


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────


def _instance_unique() -> bool:
    """Vrai si ce tray est le seul. Mutex NOMME de session : Windows le libere a la mort
    du process, il ne peut donc pas etre perime (un fichier-verrou le serait apres un
    kill). Cas vise : un restart lance DEPUIS le tray -- le panneau relance un tray alors
    que celui-ci vit encore (le stop l'epargne)."""
    try:
        import ctypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _state["_mutex"] = k32.CreateMutexW(None, False, "Local\\NokidoTray")
        return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
    except Exception as exc:
        print(f"[tray] instance unique non verifiable ({type(exc).__name__}: {exc}) : on continue")
        return True


def _horodater_sorties():
    """3/11 (bilan a 100) : stdout/stderr rediriges vers logs/tray.log (nokido_launcher) -> chaque ligne datee.
    Console interactive ou flux absent (pythonw) : rien a faire."""
    try:
        from nokido_agent.app.forge_timecode import FluxHorodate
    except ImportError:  # muet-ok : sans forge_timecode le tray marche, ses lignes restent non datees
        return
    for nom in ("stdout", "stderr"):
        flux = getattr(sys, nom, None)
        if flux is None or isinstance(flux, FluxHorodate):
            continue
        try:
            if flux.isatty():
                continue
        except (AttributeError, ValueError):  # muet-ok : flux sans isatty ou ferme -> on le laisse tel quel
            continue
        setattr(sys, nom, FluxHorodate(flux))


def main():
    _horodater_sorties()
    if "--attendre-pid" in sys.argv:
        _i = sys.argv.index("--attendre-pid")
        if _i + 1 < len(sys.argv) and sys.argv[_i + 1].isdigit():
            _attendre_sortie(int(sys.argv[_i + 1]))
    if not _instance_unique():
        print(f"[tray] deja actif : cette instance sort (code {TRAY_DEJA_ACTIF})")
        sys.exit(TRAY_DEJA_ACTIF)
    # Premier poll
    _poll_hub()

    # Self-heal post-reboot : le tray tourne EN-SESSION -> si la flotte web (:7400)
    # est down au lancement, on la demarre (le supervisor SYSTEM ne peut pas au boot).
    if "--no-selfheal" in sys.argv:
        # Lance dans la foulee d'un start : la flotte vient d'etre demarree, il n'y
        # a rien a soigner. Sans ce garde, le tray sabordait le start qui venait
        # de le lancer.
        print("[tray] self-heal desactive (--no-selfheal)")
    else:
        try:
            import socket as _sk

            # La flotte web (:7400) monte APRES le hub. Un test UNIQUE et immediat
            # fabrique un faux « down » -> _restart_fleet() -> nokido_stop.ps1 :
            # un Start se transformait en Stop quelques secondes plus tard. On
            # laisse donc le port monter avant de conclure.
            _down = True
            for _ in range(20):
                _s = _sk.socket()
                _s.settimeout(0.5)
                _down = _s.connect_ex(("127.0.0.1", 7400)) != 0
                _s.close()
                if not _down:
                    break
                time.sleep(1.0)
            if _down:
                # stop+start (jamais un start nu : evite les process zombies / ports tenus
                # par une tentative supervisor en crash-loop).
                _restart_fleet(None, None)
                _notify("Flotte web down au demarrage → stop+start auto (en-session).")
        except Exception:  # muet-ok : le self-heal est opportuniste, le tray doit vivre sans
            pass

    icon = pystray.Icon(
        name="Nokido",
        icon=_make_icon(_icon_state()),
        title="Nokido — hub & flotte web",
        menu=pystray.Menu(pystray.MenuItem("Chargement...", None, enabled=False)),
    )

    _state["_icon"] = icon
    _code_perime()  # premier releve : le code charge au demarrage fait reference

    # Clic gauche → Network Monitor
    icon.default_action = _open_network

    # Polling dans un thread daemon
    t = threading.Thread(target=_poll_loop, args=(icon,), daemon=True)
    t.start()

    print("[tray] Nokido tray démarré")
    icon.run()


if __name__ == "__main__":
    # `--ecrire-ico <chemin>` (2026-10-13) : ecrit l'icone du raccourci Bureau et SORT, sans tray
    # ni verrou d'instance -- install_shortcuts.ps1 l'appelle pendant qu'un tray tourne.
    if "--ecrire-ico" in sys.argv:
        _i = sys.argv.index("--ecrire-ico")
        if _i + 1 >= len(sys.argv):
            print("usage : nokido_tray.py --ecrire-ico <chemin.ico>")
            raise SystemExit(2)
        raise SystemExit(0 if ecrire_ico(sys.argv[_i + 1]) else 1)
    main()
