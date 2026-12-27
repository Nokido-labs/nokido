"""
forge_searxng_keeper.py — wrapper supervisor pour conteneur Docker SearXNG.

Conçu comme service [[service]] NokidoSearxng dans services.toml. Pattern
réutilisable pour tout container Docker à intégrer à l'arborescence
Nokido (clawhub, ollama-cloud, exegol, etc.).

Cycle :
  1. Probe Docker daemon (npipe Windows). Si down → log + exit non-zero
     (supervisor relance avec backoff).
  2. Inspect container `searxng-nokido`.
     - absent → `docker run -d --name searxng-nokido -p 8080:8080
                --restart unless-stopped searxng/searxng:latest`
     - stopped → `docker start searxng-nokido`
     - running → laisser
  3. Boucle foreground : probe HTTP :8080 toutes INTERVAL_S secondes,
     écrit heartbeat sandbox/searxng_keeper.heartbeat.
  4. SIGTERM/SIGINT → `docker stop searxng-nokido` proprement.

Ségrégation respectée : supervisor.ts inchangé. Le wrapper expose un
process foreground standard que le supervisor gère comme tout autre
daemon (status/pid/restarts/uptime).
"""

from __future__ import annotations

import json
import os
import secrets
import signal
import subprocess
import sys
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

ROOT = Path(__file__).resolve().parent.parent
SANDBOX = ROOT / "sandbox"
HEARTBEAT = SANDBOX / "searxng_keeper.heartbeat"
CONTAINER = "searxng-laforge"
IMAGE = "searxng/searxng:latest"
HOST_PORT = 8080
PROBE_URL = f"http://127.0.0.1:{HOST_PORT}/search?q=ping&format=json"
INTERVAL_S = 30
DAEMON_PROBE_TIMEOUT_S = 5
# Le bind Docker ECHOUE quand le chemin HOTE contient des ESPACES : mesure
# 2026-07-25 dans le monitor.log de Docker Desktop — « hostPathOfVolume
# /run/desktop/mnt/host/c/Users/user/Script python IA/LaForge/sandbox/searxng/
# settings.yml failed, skipping bind ». Consequence silencieuse : le conteneur
# tournait SANS notre config (limiter actif, format json a la merci du defaut de
# l'image) alors que tout avait l'air normal cote keeper. On materialise donc la
# config dans un chemin SANS espace, hors du depot. Override :
# LAFORGE_SEARXNG_CONF_DIR. Fallback = l'ancien emplacement si ce chemin est
# inutilisable (on prefere un bind imparfait a un keeper qui ne demarre pas).
SETTINGS_DIR = Path(os.environ.get("LAFORGE_SEARXNG_CONF_DIR", r"C:\nokido\searxng"))
try:
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    SETTINGS_DIR = SANDBOX / "searxng"
SETTINGS_FILE = SETTINGS_DIR / "settings.yml"

_STOP = False


def _ts() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _log(msg: str) -> None:
    line = f"[{_ts()}] searxng_keeper: {msg}"
    try:
        print(line, flush=True)
    except UnicodeEncodeError:
        # stdout cp1252 (hub Windows console) ne peut pas encoder certains
        # caracteres (ex: fleche) -> fallback ASCII, ne jamais crasher le keeper.
        print(line.encode("ascii", "replace").decode("ascii"), flush=True)


_CONFIG_DOCKER_PUBLIQUE = Path(__file__).resolve().parents[1] / "sandbox" / "docker_config_publique"


def _env_docker() -> dict | None:
    """16/11 (bascule Docker VMM, NR test_searxng_keeper_image_publique_nr) : sous le compte de service, la config docker
    par defaut impose un credsStore lie a une session ouverte -> « A specified logon session does not exist » au pull de
    l'image PUBLIQUE searxng/searxng. Config dediee, vide (sans credsStore ni currentContext : npipe par defaut)."""
    import os as _os

    try:
        _CONFIG_DOCKER_PUBLIQUE.mkdir(parents=True, exist_ok=True)
        f = _CONFIG_DOCKER_PUBLIQUE / "config.json"
        if not f.exists():
            f.write_text("{}", encoding="utf-8")
        return dict(_os.environ, DOCKER_CONFIG=str(_CONFIG_DOCKER_PUBLIQUE))
    except OSError as e:
        _log(f"config docker publique indisponible ({type(e).__name__}) : config par defaut, pull public peut echouer")
        return None


def _docker(*args: str, capture: bool = True, timeout: int = 15) -> subprocess.CompletedProcess:
    # CONTEXTE DOCKER PAR DÉFAUT (npipe Docker Desktop) — ne JAMAIS forcer
    # DOCKER_HOST=tcp://127.0.0.1:2375. Le pivot dockerd-natif-WSL (8ef7a38d,
    # tagué UNTESTED) exigeait un portproxy 127.0.0.1->IP_WSL : ce crossing
    # Windows->WSL est structurellement instable sur ce poste (mesuré
    # 2026-08-02 : 2375 ET 8080 à 0/6 depuis le hub, quel que soit le mode —
    # NAT+portproxy, mirrored, host-net, bridge, firewall Hyper-V Allow, reboot ;
    # searxng SAIN dans la VM). Docker Desktop publie `-p 8080` sur
    # 127.0.0.1 NATIVEMENT, sans portproxy. Sa stabilité est un problème SÉPARÉ
    # (resource saver / wsl-integration / verrou VHD), à traiter par ses remèdes,
    # PAS en cassant la joignabilité.
    # errors="replace" : en mode texte SANS ce garde, une sortie docker non-UTF8
    # fait crasher le _readerthread de subprocess (anti-regression incident 47GB,
    # signale par le gate firehose au commit du 2026-07-25).
    return subprocess.run(["docker", *args], capture_output=capture, text=True,
                          errors="replace", timeout=timeout, env=_env_docker())


def _docker_daemon_up() -> bool:
    """Probe Docker named pipe / API rapide."""
    try:
        r = _docker("version", "--format", "{{.Server.Version}}", timeout=DAEMON_PROBE_TIMEOUT_S)
        return r.returncode == 0 and r.stdout.strip() != ""
    except Exception:
        return False


def _container_state() -> str:
    """Retourne 'running', 'stopped', ou 'absent'."""
    r = _docker("inspect", "--format", "{{.State.Status}}", CONTAINER)
    if r.returncode != 0:
        return "absent"
    return r.stdout.strip() or "absent"


DEFAULT_REQUEST_TIMEOUT_S = 5.0
DEFAULT_MAX_REQUEST_TIMEOUT_S = 20.0


def _outgoing_timeouts() -> tuple[float, float]:
    """Lit les timeouts outgoing depuis l'environnement (repli sur des valeurs sures)."""
    def _lire_pos(var: str, defaut: float) -> float:
        brut = os.environ.get(var, "").strip()
        if not brut:
            return defaut
        try:
            val = float(brut)
            return val if val > 0 else defaut
        except ValueError:
            return defaut

    req_to = _lire_pos("LAFORGE_SEARXNG_REQUEST_TIMEOUT", DEFAULT_REQUEST_TIMEOUT_S)
    max_to = _lire_pos("LAFORGE_SEARXNG_MAX_REQUEST_TIMEOUT", DEFAULT_MAX_REQUEST_TIMEOUT_S)
    if max_to < req_to:
        max_to = req_to
    return req_to, max_to


def _sid_owner_settings() -> str | None:
    """SID du compte owner (profil qui contient le depot, ProfileList) : Docker Desktop lit le bind mount sous ce
    compte (docs/ci/LECTEURS_SEARXNG_20dec.md). Illisible = None (jamais deduit d'un nom).

    23/12, depot hors de tout profil (D:\\nokido) : proprietaire MESURE du dossier du depot, puis compte de CE
    processus, et seulement un compte UTILISATEUR. Aucun acces neuf : le proprietaire du dossier en controle deja
    l'ACL, le compte du processus est deja lecteur. Ce repli ne vaut pas pour la quarantaine des pairs."""
    try:
        try:
            from nokido_agent.tools.forge_pair_quarantaine import _sid_owner
            from nokido_agent.tools.forge_runas_launcher import _proprietaire
            from nokido_agent.tools.forge_sandbox_setup import sid_processus_courant
        except ImportError:
            from tools.forge_pair_quarantaine import _sid_owner
            from tools.forge_runas_launcher import _proprietaire
            from tools.forge_sandbox_setup import sid_processus_courant
        sid = _sid_owner()
        if sid:
            return sid
        for source, lire in (("proprietaire du dossier", lambda: _proprietaire(Path(__file__).resolve().parents[1])),
                             ("compte du processus", sid_processus_courant)):
            sid = lire()
            # S-1-5-21 = compte local ou de domaine, S-1-12-1 = compte Entra ; ni SYSTEM, ni groupe integre
            if sid and sid.startswith(("S-1-5-21-", "S-1-12-1-")):
                _log(f"depot hors de tout profil Windows : lecteur de settings.yml = {source}")
                return sid
        return None
    except Exception as e:  # noqa: BLE001 -- illisible, dit par l'appelant
        _log(f"SID owner illisible ({type(e).__name__})")
        return None


def _ecrire_settings(texte: str) -> tuple[bool, str]:
    """CodeQL 217 (20/12) : settings.yml porte secret_key -> ACL restreinte AVANT les octets (ecrire_fichier_prive),
    jamais write_text (ACL heritee du depot). Lecteurs : base (SYSTEM + Administrateurs) + compte du keeper + compte
    owner (Docker Desktop, jeton filtre par l'UAC). SID owner illisible = RIEN n'est ecrit (echec ferme, dit).
    NR : tests/nr/test_searxng_settings_prive_nr.py"""
    try:
        from nokido_agent.tools.forge_sandbox_setup import LECTEURS_PRIVES_BASE, ecrire_fichier_prive, sid_processus_courant
    except ImportError:
        from tools.forge_sandbox_setup import LECTEURS_PRIVES_BASE, ecrire_fichier_prive, sid_processus_courant
    owner = _sid_owner_settings()
    if not owner:
        return False, "SID owner illisible : settings.yml non ecrit (Docker Desktop ne pourrait pas le lire)"
    lecteurs = list(LECTEURS_PRIVES_BASE)
    for sid in (sid_processus_courant(), owner):
        if sid and "*" + sid not in lecteurs:
            lecteurs.append("*" + sid)
    return ecrire_fichier_prive(SETTINGS_FILE, texte, lecteurs=tuple(lecteurs))


def _write_settings() -> None:
    """Écrit settings.yml (API json activée + limiter off) si absent.

    Le FICHIER doit exister avant `docker run -v` : sinon docker auto-crée un
    dossier côté hôte et le bind dir↔fichier échoue (OCI mount error vécu
    2026-05-29). secret_key généré une seule fois et persisté (pas régénéré →
    pas d'invalidation de session). Gitignoré (sous sandbox/), aucun secret commité.
    """
    if SETTINGS_FILE.exists():
        return
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    secret = secrets.token_hex(32)
    ok, motif = _ecrire_settings(
        # 19/11 : ahmia/torch exigent Tor (absent) -> « can't register engine » a chaque demarrage ; un moteur
        # seulement « disabled » est quand meme charge, il faut le RETIRER. wikipedia/wikidata/openstreetmap
        # refusent de se charger sans general.contact_url (choix owner : le depot public, aucune donnee perso).
        "use_default_settings:\n"
        "  engines:\n"
        "    remove:\n"
        "      - ahmia\n"
        "      - torch\n"
        "general:\n"
        '  contact_url: "https://github.com/Nokido-labs/nokido"\n'
        "server:\n"
        f'  secret_key: "{secret}"\n'
        "  limiter: false\n"
        '  bind_address: "0.0.0.0"\n'
        "search:\n"
        "  formats:\n"
        "    - html\n"
        "    - json\n"
        # 30/11 (job_9a120daffbc3, job_d84dfe42bb96) : request_timeout=3.0s par defaut faisait expirer arxiv et
        # wikidata ; max_request_timeout=20.0s (configurable via LAFORGE_SEARXNG_MAX_REQUEST_TIMEOUT) laisse
        # la marge aux moteurs academiques lents tout en bornant les moteurs a 30s par defaut (crossref).
        # Aucune donnee perso ni cle.
        + _bloc_outgoing() + _BLOC_API,
    )
    if not ok:
        raise RuntimeError(f"settings.yml non ecrit en prive : {motif}")
    _log(f"settings.yml généré → {SETTINGS_FILE}")


def rotate_secret() -> dict:
    """Fait tourner la secret_key de settings.yml (meme generateur que `_write_settings`), sans l'afficher.

    Owner 2026-10-18 : « systematiquement si ca fuite tu fais tourner ». La cle avait ete lue en clair dans une
    session agent ; seul le keeper ecrit ce fichier (un script jetable est refuse par le garde d'infra). Le reste
    du fichier est conserve octet pour octet. Prise d'effet : redemarrage du conteneur (sessions invalidees, rien
    d'autre). Rend des booleens et des longueurs, JAMAIS une valeur.
    """
    import re  # noqa: PLC0415

    motif = re.compile(r'^(\s*secret_key:\s*")([0-9a-fA-F]+)(")', re.M)
    try:
        txt = SETTINGS_FILE.read_text(encoding="utf-8")
    except OSError as e:
        return {"ok": False, "motif": "settings.yml illisible (%s)" % type(e).__name__}
    m = motif.search(txt)
    if not m:
        return {"ok": False, "motif": "secret_key introuvable au format attendu : rien n'est modifie"}
    ancienne, neuve = m.group(2), secrets.token_hex(32)
    ok, pourquoi = _ecrire_settings(motif.sub(lambda x: x.group(1) + neuve + x.group(3), txt, count=1))
    if not ok:
        return {"ok": False, "motif": pourquoi}
    relue = motif.search(SETTINGS_FILE.read_text(encoding="utf-8")).group(2)
    return {"ok": relue == neuve and relue != ancienne, "longueur": len(relue),
            "effet": "au prochain demarrage du conteneur searxng"}


_MARQUEUR_API = "# nokido: moteurs a API dans general (decision owner 2026-10-18)"
# 30/11 (NR test_searxng_bloc_api_migration_nr) : bloc VERSIONNE -- une version anterieure est REMPLACEE dans le
# settings.yml vivant ; sans cela un gabarit corrige n'atteignait jamais l'instance en service.
_VERSION_BLOC_API = "# nokido-bloc-api: v2-20261130"
_BLOC_API = (
    "engines:\n"
    "  " + _VERSION_BLOC_API + "\n"
    "  " + _MARQUEUR_API + " -- la categorie general est bloquee (brave, duckduckgo,\n"
    "  # startpage, karmasearch : CAPTCHA/suspension) ; ces moteurs passent par une API officielle, aucun CAPTCHA\n"
    "  # contourne. Mesure 18/10 : it/science repondaient (50 et 30 resultats) quand general rendait 0.\n"
    "  # Mesure 30/11 (image 2026.11.15) : arxiv/semantic scholar/wikidata a timeout 3.0s par defaut ; openalex et\n"
    "  # crossref presents dans l'image (sans cle) mais desactives (et crossref a timeout=30s) ; google scholar\n"
    "  # (unexpected crash), google cse (too many requests), qwant (access denied), yep (HTTP error), duckduckgo\n"
    "  # (CAPTCHA) cassent ou suspendent les veilles.\n"
    "  - name: github\n"
    "    categories: [general, it]\n"
    "    timeout: 8.0\n"
    "    disabled: false\n"
    "  - name: arxiv\n"
    "    categories: [general, science]\n"
    "    timeout: 12.0\n"
    "    disabled: false\n"
    "  - name: semantic scholar\n"
    "    categories: [general, science]\n"
    "    timeout: 12.0\n"
    "    disabled: false\n"
    "  - name: openalex\n"
    "    categories: [general, science]\n"
    "    timeout: 10.0\n"
    "    disabled: false\n"
    "  - name: crossref\n"
    "    categories: [general, science]\n"
    "    timeout: 12.0\n"
    "    disabled: false\n"
    "  - name: wikidata\n"
    "    categories: [general]\n"
    "    timeout: 8.0\n"
    "    disabled: false\n"
    "  - name: wikipedia\n"
    "    categories: [general]\n"
    "    timeout: 6.0\n"
    "    disabled: false\n"
    "  - name: gentoo\n"
    "    timeout: 5.0\n"
    "    disabled: false\n"
    "  - name: google scholar\n"
    "    disabled: true\n"
    "  - name: google cse\n"
    "    disabled: true\n"
    "  - name: qwant\n"
    "    disabled: true\n"
    "  - name: yep\n"
    "    disabled: true\n"
    "  - name: duckduckgo\n"
    "    disabled: true\n"
)


def ensure_engines_api() -> dict:
    """Ajoute (une fois) des moteurs a API officielle a la categorie `general` de settings.yml.

    Nokido a 7 clients SearXNG distincts qui n'interrogent que `general` : la configuration est le SEUL point
    unique. Idempotent par marqueur ; ne touche a rien si une cle `engines:` existe deja sans le marqueur (on ne
    fusionne pas a l'aveugle une config ecrite par quelqu'un d'autre). Prise d'effet : redemarrage du conteneur.
    """
    try:
        txt = SETTINGS_FILE.read_text(encoding="utf-8")
    except OSError as e:
        return {"ok": False, "motif": "settings.yml illisible (%s)" % type(e).__name__}
    if _VERSION_BLOC_API in txt:
        return {"ok": True, "motif": "deja a jour", "migre": False}
    lignes = txt.splitlines(keepends=True)
    migre = False
    if _MARQUEUR_API in txt:
        # bloc d'une version anterieure : de la ligne `engines:` qui precede le marqueur jusqu'a la cle de premier
        # niveau suivante (ou la fin) ; le reste du fichier (secret_key, general, server) est garde tel quel.
        i_m = next(i for i, l in enumerate(lignes) if _MARQUEUR_API in l)
        debuts = [i for i in range(i_m + 1) if lignes[i].startswith("engines:")]
        if not debuts:
            return {"ok": False, "motif": "marqueur sans cle engines: : fusion a faire a la main"}
        fin = next((j for j in range(i_m + 1, len(lignes)) if lignes[j][:1] not in (" ", "-", "#", "\n", "\r")),
                   len(lignes))
        txt = "".join(lignes[:debuts[-1]] + lignes[fin:])
        migre = True
    elif any(l.startswith("engines:") for l in lignes):
        return {"ok": False, "motif": "une cle engines: existe deja sans le marqueur : fusion a faire a la main"}
    if not any(l.startswith("outgoing:") for l in txt.splitlines()):
        txt = txt + ("" if (not txt or txt.endswith("\n")) else "\n") + _bloc_outgoing()
    ok, pourquoi = _ecrire_settings(txt + ("" if (not txt or txt.endswith("\n")) else "\n") + _BLOC_API)
    if not ok:
        return {"ok": False, "motif": pourquoi}
    return {"ok": _VERSION_BLOC_API in SETTINGS_FILE.read_text(encoding="utf-8"), "migre": migre,
            "effet": "au prochain demarrage du conteneur searxng"}


def _bloc_outgoing() -> str:
    """Section `outgoing:` (timeouts bornes, configurables) ; l'agent utilisateur pointe le depot public (choix owner
    19/11 pour contact_url, aucune donnee perso)."""
    req_to, max_to = _outgoing_timeouts()
    return ("outgoing:\n"
            f"  request_timeout: {req_to}\n"
            f"  max_request_timeout: {max_to}\n"
            "  pool_connections: 100\n"
            "  enable_http2: true\n"
            '  useragent_suffix: "Nokido (+https://github.com/Nokido-labs/nokido)"\n')


def _settings_mounted() -> bool:
    """Le container porte-t-il NOTRE configuration, montée en DOSSIER sur /etc/searxng ? Vérif STABLE via
    `docker inspect .Mounts` — jamais une probe HTTP fragile.

    03/12 : le montage du FICHIER settings.yml seul coïncidait 3 fois sur 3 avec la mort du backend Docker VMM
    (sailor_fs_cache os error 183, puis backend exit < 1 s) ; le keeper Docker suspendait alors toute relance.
    Un conteneur qui monte encore le fichier n'est donc PAS bien configuré : il sera recréé."""
    r = _docker(
        "inspect",
        "--format",
        "{{range .Mounts}}{{.Destination}} {{end}}",
        CONTAINER,
        timeout=DAEMON_PROBE_TIMEOUT_S,
    )
    destinations = (r.stdout or "").split()
    return r.returncode == 0 and "/etc/searxng" in destinations and "/etc/searxng/settings.yml" not in destinations


def _ensure_running() -> None:
    state = _container_state()
    if state == "running":
        # Container up. Un container nu (sans settings.yml) renvoie 403 sur
        # format=json → il FAUT le recréer. Mais on distingue "mauvaise config"
        # (STABLE, via inspect .Mounts) d'un "blip réseau" (probe HTTP
        # TRANSITOIRE) : ne JAMAIS rm -f un container SAIN sur un simple échec de
        # probe. Le path Windows→WSL blipe → l'ancien code entrait en boucle de
        # recréation (rm+run infini, RAM saturée, mesuré 2026-08-02). Config
        # bonne = on garde, quoi que dise la probe HTTP.
        if _settings_mounted():
            _log(f"container {CONTAINER}: running + settings montés → OK")
            return
        _log(f"container {CONTAINER}: running SANS settings montés → rm -f + run frais (config)")
        _docker("rm", "-f", CONTAINER, timeout=30)
    elif state != "absent":
        # docker reporte "exited"/"created"/"dead"/"paused"/"restarting" —
        # JAMAIS "stopped". L'ancien test `== "stopped"` ne matchait donc rien
        # et tombait dans `docker run --name` → "Conflict: name already in use".
        if not _settings_mounted():
            # Ancien montage (fichier seul) : relancer tel quel referait tomber Docker VMM. On recrée.
            _log(f"container {CONTAINER}: {state} avec l'ancien montage → rm -f + run frais (dossier)")
            _docker("rm", "-f", CONTAINER, timeout=30)
        else:
            _log(f"container {CONTAINER}: {state} → start")
            r = _docker("start", CONTAINER, timeout=30)
            if r.returncode == 0:
                return
            # start KO (container dead/corrompu) → rm -f puis run frais (fall-through)
            _log(f"start failed ({r.stderr.strip()}) → rm -f + run frais")
            _docker("rm", "-f", CONTAINER, timeout=30)
    # run frais avec le DOSSIER de configuration monté (settings.yml dedans : json + limiter off).
    _write_settings()
    _log(f"container {CONTAINER}: run -d ({IMAGE}) + dossier {SETTINGS_DIR.as_posix()}")
    r = _docker(
        "run",
        "-d",
        "--name",
        CONTAINER,
        "-p",
        f"{HOST_PORT}:8080",
        "-v",
        f"{SETTINGS_DIR.as_posix()}:/etc/searxng",
        "--restart",
        "unless-stopped",
        IMAGE,
        timeout=120,
    )
    if r.returncode != 0:
        raise RuntimeError(f"docker run failed: {r.stderr.strip()}")


_PROXIES_DOCKER = ("com.docker.backend", "wslrelay", "vpnkit", "docker-proxy", "wslhost")


def _ecouteurs_port(port: int = HOST_PORT) -> list[int]:
    """Pids en LISTEN sur le port (psutil)."""
    import psutil
    return sorted({c.pid for c in psutil.net_connections("tcp")
                   if c.status == "LISTEN" and c.pid and c.laddr and c.laddr.port == port})


def _est_descendant(pid: int) -> bool:
    import psutil
    me = os.getpid()
    if pid == me:
        return True
    try:
        return any(p.pid == me for p in psutil.Process(pid).parents())
    except Exception:  # muet-ok : preuve impossible = non prouve
        return False


def _nom_processus(pid: int) -> str:
    import psutil
    try:
        return psutil.Process(pid).name().lower()
    except Exception:  # muet-ok : nom illisible = inconnu
        return ""


def _conteneur_publie_port() -> bool:
    """Le conteneur CONTAINER (meme arrete) est-il declare publier HOST_PORT ? (docker inspect)"""
    try:
        r = _docker("inspect", "-f", "{{json .HostConfig.PortBindings}}", CONTAINER, timeout=15)
        if r.returncode != 0:
            return False
        liaisons = json.loads(r.stdout.strip() or "null") or {}
    except Exception:  # muet-ok : preuve impossible = non prouve
        return False
    return any(str(b.get("HostPort")) == str(HOST_PORT)
               for lst in liaisons.values() for b in (lst or []))


def _classer_ecouteur(pid: int) -> str | None:
    """'descendant' (arbre du keeper, tuable) | 'proxy_conteneur' (proxy Docker/WSL d'un
    conteneur NOTRE publiant HOST_PORT : la propriete se prouve par le conteneur, pas par
    l'ascendance ; jamais tue) | None (tiers)."""
    if _est_descendant(pid):
        return "descendant"
    nom = _nom_processus(pid)
    if any(nom.startswith(p) for p in _PROXIES_DOCKER) and _conteneur_publie_port():
        return "proxy_conteneur"
    return None


def _tuer_arbre(pid: int) -> None:
    import psutil
    p = psutil.Process(pid)
    for c in p.children(recursive=True):
        try:
            c.kill()
        except Exception:  # muet-ok : deja mort
            pass
    p.kill()


def redemarrer_sans_orphelin(*, delai_s: float = 20.0, pas_s: float = 1.0) -> dict:
    """Arrete, ATTEND la liberation du port, puis relance : jamais deux ecouteurs.

    Ecouteur restant : descendant du keeper -> arbre tue ; proxy du conteneur NOTRE ->
    relance autorisee (Docker rebind) ; processus etranger -> refus PORT_TENU_PAR_TIERS."""
    def _attendre_libre() -> list[int]:
        ecoule = 0.0
        pids = list(_ecouteurs_port())
        while pids and ecoule < delai_s:
            time.sleep(pas_s)
            ecoule += pas_s
            pids = list(_ecouteurs_port())
        return pids

    _docker("stop", CONTAINER, timeout=30)
    restants = _attendre_libre()
    if restants:
        classes = {p: _classer_ecouteur(p) for p in restants}
        tiers = [p for p, c in classes.items() if c is None]
        if tiers:
            _log(f"redemarrage refuse : port {HOST_PORT} tenu par {tiers} (non prouve nous)")
            return {"ok": False, "refus": "PORT_TENU_PAR_TIERS", "pids": tiers}
        for p, c in classes.items():
            if c == "descendant":
                _tuer_arbre(p)
        restants = [p for p in _attendre_libre() if classes.get(p) != "proxy_conteneur"]
        if restants:
            return {"ok": False, "refus": "PORT_NON_LIBERE", "pids": restants}
    _ensure_running()
    return {"ok": True}


def _probe_http() -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(PROBE_URL, timeout=5) as r:
            body = r.read(2048).decode("utf-8", errors="replace")
            return True, body[:200]
    except Exception as e:
        return False, type(e).__name__


def _code_identity() -> dict:
    """Identité du code RÉELLEMENT CHARGÉ (cf tools/forge_code_identity.py).

    Mesuré le 02/08 : après un revert sur disque, un keeper continuait de publier un
    état SAIN en exécutant l'ancien code. Un battement qui ne dit pas QUEL code bat
    rend cette panne invisible.
    """
    try:
        from nokido_agent.tools.forge_code_identity import fields
        return fields(__file__)
    except Exception:  # muet-ok : diagnostic, jamais un SPOF pour le keeper
        return {}


def _heartbeat(state: dict) -> None:
    SANDBOX.mkdir(exist_ok=True)
    HEARTBEAT.write_text(
        json.dumps({"ts": _ts(), "pid": os.getpid(), **_code_identity(), **state}, indent=2),
        encoding="utf-8",
    )


def _handle_signal(signum, _frame):
    global _STOP
    _STOP = True
    _log(f"signal {signum} reçu → stop demandé")


def main() -> int:
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    # one-shot : applique _ensure_running() une fois puis sort (run via
    # trusted_script LaForgeTrusted). Le container reste vivant grâce au flag
    # --restart unless-stopped ; pas besoin de garder le daemon en foreground.
    if "--ensure-engines-api" in sys.argv:
        r = ensure_engines_api()
        _log("moteurs a API dans general : %s" % r)
        return 0 if r.get("ok") else 1
    if "--rotate-secret" in sys.argv:
        r = rotate_secret()
        _log("rotation secret_key : %s" % r)
        return 0 if r.get("ok") else 1
    recover_once = "--recover" in sys.argv or "--once" in sys.argv

    def _code_prothese_retiree() -> int:
        try:
            contrat = Path(__file__).resolve().parents[1] / "config" / "codes_sortie_organes.json"
            return int(json.loads(contrat.read_text(encoding="utf-8"))["PROTHESE_RETIREE"])
        except Exception:  # noqa: BLE001 -- contrat illisible : repli sur la valeur du contrat
            return 69

    if not _docker_daemon_up():
        if recover_once:
            _log("Docker daemon DOWN (npipe inaccessible) en mode ponctuel : rien fait, code non nul.")
            _heartbeat({"health": "crit", "reason": "docker_daemon_down"})
            return 2
        # 19/11 : sortir en erreur ici faisait relancer le gardien en boucle (rafales toute la nuit, puis quarantaine a
        # 10 redemarrages) alors que Docker etait eteint PAR POLITIQUE (a la demande). Meme regle qu'en cours de route
        # (16/11) : arret propre et DIT ; le reveil appartient a la demande (`ensure_service searxng`, qui reclame Docker).
        # 19/11 bis : rendre 0 ne suffisait pas (43 relances, quarantaine) : le superviseur compte toute sortie rapide
        # en echec. Le contrat config/codes_sortie_organes.json porte le code PROTHESE_RETIREE qu'il distingue.
        _log("Docker eteint au demarrage -> arret propre du keeper (reveil a la demande)")
        _heartbeat({"health": "stopped", "reason": "docker_endormi", "au_demarrage": True})
        return _code_prothese_retiree()

    try:
        _ensure_running()
    except Exception as e:
        _log(f"ensure_running failed: {e}")
        _heartbeat({"health": "crit", "reason": str(e)[:200]})
        return 3

    if recover_once:
        ok, info = _probe_http()
        state = _container_state()
        _log(f"--recover one-shot: container={state} http={'ok' if ok else 'pending'} ({info[:60]})")
        _heartbeat({"mode": "recover", "container": state, "http": "ok" if ok else "pending"})
        return 0

    _log(f"keeper UP — probe interval {INTERVAL_S}s")
    iter_ = 0
    consecutive_fails = 0
    while not _STOP:
        iter_ += 1
        ok, info = _probe_http()
        if ok:
            consecutive_fails = 0
            _heartbeat(
                {
                    "iter": iter_,
                    "container": _container_state(),
                    "http": "ok",
                    "preview": info[:100],
                }
            )
        else:
            # 16/11 : Docker endormi par regulation EN COURS DE ROUTE -> le keeper bouclait « revendique mais sourd »
            # (pouls frais, port muet). Arret propre et DIT ; le prochain reveil a la demande le relance.
            # NR test_searxng_keeper_docker_endormi_nr.
            if not _docker_daemon_up():
                _log("Docker endormi en cours de route -> arret propre du keeper (reveil a la demande)")
                _heartbeat({"health": "stopped", "reason": "docker_endormi", "iter": iter_})
                return 0
            consecutive_fails += 1
            _log(f"probe FAIL #{consecutive_fails}: {info}")
            _heartbeat(
                {
                    "iter": iter_,
                    "container": _container_state(),
                    "http": "fail",
                    "consecutive_fails": consecutive_fails,
                }
            )
            # 3 fails consécutifs → tente restart container
            if consecutive_fails >= 3:
                _log("3 fails → docker restart")
                try:
                    r = redemarrer_sans_orphelin()
                    if not r.get("ok"):
                        _log(f"restart refuse : {r}")
                    consecutive_fails = 0
                except Exception as e:
                    _log(f"restart failed: {e}")
        # sleep interruptible
        for _ in range(INTERVAL_S):
            if _STOP:
                break
            time.sleep(1)

    # Cleanup propre
    _log("stop signal → docker stop")
    try:
        _docker("stop", CONTAINER, timeout=30)
    except Exception as e:
        _log(f"docker stop failed: {e}")
    _heartbeat({"health": "stopped"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
