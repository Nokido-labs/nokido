"""forge_install_prerequis.py — registre des prerequis EXTERNES de Nokido, et sonde de presence.

POURQUOI (mesure 2026-09-19). La chaine de publication prouve qu'un paquet
`nokido-agent` s'INSTALLE et s'IMPORTE sur linux/windows/macos (job
`verify-testpypi`). Elle ne dit rien de ce dont Nokido a besoin AUTOUR de lui :
92 services declares dans `proxy_deno/core/services.toml` s'appuient sur des
binaires tiers (deno, ollama, llama-server, docker, caddy, veracrypt...) que la
wheel ne peut pas embarquer — licences, poids, builds par plateforme. Un
contributeur qui installe le dist ne lisait donc NULLE PART ce qui lui manque.

CE QUE CE MODULE FAIT, ET CE QU'IL NE FAIT PAS.

    INSTALLE  !=  DEMARRE  !=  CAPABLE

Il repond a la PREMIERE question seulement : le binaire est-il sur cette
machine ? Il ne demarre rien, n'ouvre aucun port, ne charge aucun modele. Un
`ollama.exe` present ne prouve pas qu'un runner tourne (mesure 2026-09-07 :
`/api/tags` listait 16 modeles pour zero runner). La vivacite est le travail de
`nokido_ensure_service` et de `forge_organ_agents.probe()` ; les confondre
fabriquerait un faux vert de plus.

TROIS ETATS, JAMAIS UN BOOLEEN. `PRESENT` / `ABSENT` / `ILLISIBLE`. Un capteur
qui rend `False` pour « pas la » ET pour « je n'ai pas pu regarder » fabrique des
faux negatifs indetectables (constitution semantique : `UNKNOWN != NO`). Quand
la sonde elle-meme echoue — PATH inaccessible, `shutil.which` qui leve — l'etat
est `ILLISIBLE` et porte son motif.

ANTI-PEREMPTION. Le registre ci-dessous est ecrit a la main, donc il se perimera
des qu'un service neuf arrivera avec un binaire neuf. C'est pour cela que
`exes_declares_dans_services()` re-DERIVE la surface depuis le TOML : le NR
`test_prerequis_surface_complete_nr` compare les deux et echoue si un executable
declare n'a aucune entree ici. Le registre ne se maintient pas par discipline,
il se maintient par cliquet.

CHIFFREMENT AT-REST, OBLIGATOIRE PAR DEFAUT (decision owner du 2026-10-20).
VeraCrypt (windows/macos) ou cryptsetup/LUKS (linux) n'est plus une option :
`chiffrement_at_rest` est au niveau REQUIS. Sans lui, le bilan `complet` bloque
— sauf refus EXPLICITE et consigne : `consigner_refus_chiffrement()` ecrit la
fiche `FICHIER_REFUS_CHIFFREMENT` (date, compte, motif), le blocage est leve et
la presence du refus reste DITE (`refus_consignes` dans le bilan), jamais il ne
disparait. Le profil `dev` n'est pas touche : sa cle n'est pas dans son
ensemble — le profil change ce qui BLOQUE, pas ce qui se voit.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

__FORGE_COLOR__ = "infra/bootstrap : registre des prerequis externes et sonde de presence a trois etats"

ROOT = Path(__file__).resolve().parents[1]
SERVICES_TOML = ROOT / "proxy_deno" / "core" / "services.toml"


def _racine_donnees_prerequis() -> Path:
    """Racine des DONNEES, ou une fiche doit vivre pour survivre a `pip uninstall`.

    Sous un paquet installe, `racine_donnees()` rend le dossier de l'utilisateur
    (jamais site-packages) ; dans un clone, la racine du depot. Chargement
    autonome (NR qui charge ce fichier par son chemin) : repli sur ROOT/data,
    `forge_db_path` n'etant alors pas sous la main.
    """
    try:
        try:
            from nokido_agent.app.forge_db_path import racine_donnees
        except ImportError:
            from forge_db_path import racine_donnees
        return Path(racine_donnees())
    except Exception:  # noqa: BLE001 -- module charge hors paquet : la racine du depot suffit
        return ROOT / "data"


# Fiche du refus EXPLICITE du chiffrement at-rest (decision owner 20/10) : sous la racine de donnees, pour qu'elle
# se lise autant apres une mise a jour que le jour ou le refus a ete prononce.
FICHIER_REFUS_CHIFFREMENT = _racine_donnees_prerequis() / "refus_chiffrement.json"

# --- vocabulaire ------------------------------------------------------------
PRESENT = "PRESENT"
ABSENT = "ABSENT"
ILLISIBLE = "ILLISIBLE"
# Valeur par defaut d'un programme (dossier qu'il cree a la demande) : ni PRESENT (rien n'est prouve), ni ABSENT.
DEFAUT = "DEFAUT"

REQUIS = "REQUIS"          # sans lui, rien ne tourne
ESSENTIEL = "ESSENTIEL"    # porte un service marque `essential` dans le TOML
OPTIONNEL = "OPTIONNEL"    # une capacite s'eteint, le reste vit

# --- registre ---------------------------------------------------------------
# `binaires` : noms cherches dans le PATH, dans l'ordre (le premier trouve gagne).
# `absent_alors` : ce qui s'eteint EXACTEMENT. Jamais « ca ne marchera pas ».
PREREQUIS: tuple[dict, ...] = (
    {
        "cle": "python",
        "binaires": (),  # sonde dediee : c'est l'interpreteur courant
        "niveau": REQUIS,
        "capacite": "76 des 92 services declares, et le paquet lui-meme",
        "absent_alors": "rien ne demarre",
        "install": {"*": "python.org, pyenv, ou conda/miniforge — 3.12 minimum"},
    },
    {
        "cle": "git",
        "binaires": ("git",),
        "niveau": REQUIS,
        "capacite": "versionnement, gate d'egress, publication, 268 appels dans le code",
        "absent_alors": "toute la chaine de publication et les gates de commit",
        "install": {"windows": "winget install Git.Git", "linux": "apt install git",
                    "macos": "brew install git"},
    },
    {
        # Decision owner 15/10 : Nokido porte Lean, DANS son arborescence (runtime/elan, version epinglee par
        # formel/lean-toolchain), jamais dans un profil utilisateur -- illisible par le hub et absent du public.
        "cle": "lean",
        "binaires": ("lake", "lean"),
        "niveau": OPTIONNEL,
        "capacite": "preuve formelle : juge forge_lean_verify (gate) et boucle forge_lean_prove",
        "absent_alors": "le juge rend INCONNU (jamais un vert) et la boucle de preuve ne tourne pas",
        "install": {"*": "python tools/forge_lean_provision.py  (elan v4.2.4 epingle, chaine de formel/lean-toolchain, "
                         "ELAN_HOME=runtime/elan, sans toucher au PATH)"},
        "chemins_usuels": (str(ROOT / "runtime" / "elan" / "bin" / "lake.exe"),
                           str(ROOT / "runtime" / "elan" / "bin" / "lake")),
    },
    {
        # Decision owner 15/10 « les deux » (matrice puis Promptfoo) : Promptfoo DANS l'arborescence (runtime/promptfoo,
        # version epinglee), jamais en npm global d'un profil -- celui de mai etait invisible des comptes du hub.
        "cle": "promptfoo",
        "binaires": ("promptfoo",),
        "niveau": OPTIONNEL,
        "capacite": "comparaison des voies de la matrice (forge_promptfoo_pont : cles au coffre, correcteurs fixes)",
        "absent_alors": "--eval rend INCONNU ; la matrice et son axe competence restent la mesure",
        "install": {"*": "python tools/forge_promptfoo_pont.py --provisionner  (npm local, promptfoo epingle, "
                         "prefixe runtime/promptfoo, jamais -g)"},
        "chemins_usuels": (str(ROOT / "runtime" / "promptfoo" / "node_modules" / ".bin" / "promptfoo.cmd"),
                           str(ROOT / "runtime" / "promptfoo" / "node_modules" / ".bin" / "promptfoo")),
    },
    {
        "cle": "deno",
        "binaires": ("deno",),
        "niveau": ESSENTIEL,
        "capacite": "systeme nerveux TypeScript : webhub :7401, proxy :8000, netcfg :8767",
        "absent_alors": "le webhub et les proxies ne demarrent pas (3 services essentiels)",
        "install": {"windows": "irm https://deno.land/install.ps1 | iex",
                    "*": "curl -fsSL https://deno.land/install.sh | sh"},
        # L'installeur officiel pose Deno dans ~/.deno/bin, mais n'ajoute ce dossier au PATH qu'aux NOUVEAUX
        # terminaux : sur runner Windows, doctor le declarait absent juste apres l'installation (07/10).
        "chemins_usuels": (str(Path.home() / ".deno" / "bin" / "deno.exe"),
                           str(Path.home() / ".deno" / "bin" / "deno")),
    },
    {
        "cle": "ollama",
        "binaires": ("ollama",),
        "niveau": ESSENTIEL,
        "capacite": "inference LLM locale :11434 (service NokidoOllama, marque essential)",
        "absent_alors": "plus d'inference locale par defaut ; la cascade retombe sur "
                        "llama-server ou sur un provider distant s'il est configure",
        "install": {"*": "https://ollama.com/download, ou la build epinglee (Ollama 0.32.14, local-llm.toml) extraite "
                         "dans runtime/ollama/ — puis un modele adapte a la machine : `nokido-doctor --modeles`"},
        "chemins_usuels": (str(ROOT / "runtime" / "ollama" / "ollama.exe"), str(ROOT / "runtime" / "ollama" / "ollama"),
                           str(ROOT / "runtime" / "ollama" / "bin" / "ollama")),
    },
    {
        "cle": "llama_server",
        "binaires": ("llama-server", "llama-server.exe"),
        "niveau": OPTIONNEL,
        "capacite": "backends llama.cpp : natif :8091, embeddings :8099, reranker, bitnet, router",
        "absent_alors": "embeddings et reranking locaux ; l'ingestion RAG retombe sur "
                        "un embedder distant ou reste en attente",
        "install": {"*": "build CPU epinglee (llama.cpp b11461, sha256 dans distribution/packs/local-llm.toml) a "
                         "extraire dans runtime/llama/ ; une build GPU se prend sur "
                         "https://github.com/ggml-org/llama.cpp/releases selon la carte"},
        # Emplacement STANDARD d'une installation Nokido (2026-10-07) : le test d'installation y extrait la build
        # epinglee, doctor l'y cherche. Avant, un llama-server installe hors PATH etait annonce absent.
        "chemins_usuels": (str(ROOT / "runtime" / "llama" / "llama-server.exe"),
                           str(ROOT / "runtime" / "llama" / "llama-server"),
                           str(ROOT / "runtime" / "llama" / "build" / "bin" / "llama-server")),
    },
    {
        "cle": "qdrant",
        "binaires": ("qdrant", "qdrant.exe"),
        "niveau": OPTIONNEL,
        "capacite": "serveur vectoriel natif :6333 du RAG dense (NokidoQdrantServer, puis le sidecar :8098)",
        "absent_alors": "la recherche dense par Qdrant ; le RAG garde le plein texte et l'embedder",
        "install": {"*": "build epinglee (Qdrant 1.18.2, sha256 dans distribution/packs/local-llm.toml) a extraire "
                         "dans runtime/qdrant/, puis `nokido-doctor --ecrire-vars`"},
        "chemins_usuels": (str(ROOT / "runtime" / "qdrant" / "qdrant.exe"),
                           str(ROOT / "runtime" / "qdrant" / "qdrant")),
    },
    {
        # 08/12 : NokidoOpenObserve (services.toml, decision owner 24/11) lancait openobserve.exe sans entree ici --
        # trou attrape par tests/nr/test_prerequis_surface_complete_nr.py.
        "cle": "openobserve",
        "binaires": ("openobserve", "openobserve.exe"),
        "niveau": OPTIONNEL,
        "capacite": "stockage OTLP local :5080 des metriques et traces de forge_otel_export (NokidoOpenObserve, "
                    "a la demande, confine LaForgeSbxOffline)",
        "absent_alors": "l'export OTLP vers un stockage local ; les journaux et le diagnostic du corps restent",
        "install": {"*": "edition libre AGPL-3.0 v1.1.2 (binaire non signe : reference TOFU sha256 dans le bloc "
                         "NokidoOpenObserve de services.toml) a extraire dans D:/Nokido/openobserve/bin/"},
        "chemins_usuels": ("D:/Nokido/openobserve/bin/openobserve.exe",),
    },
    {
        "cle": "lmstudio",
        "binaires": ("lms", "lms.cmd", "lms.exe"),
        "niveau": OPTIONNEL,
        "capacite": "LM Studio en serveur local :1234",
        "absent_alors": "un backend d'inference alternatif, rien d'autre",
        "install": {"*": "https://lmstudio.ai/ — le CLI `lms` est fourni avec l'application"},
    },
    {
        "cle": "docker",
        "binaires": ("docker",),
        "niveau": OPTIONNEL,
        "capacite": "prothese de conteneurs : SearXNG, Qdrant, bacs d'execution isoles",
        "absent_alors": "la recherche web locale et le vecteur Qdrant ; "
                        "Docker est une prothese, pas un organe — eteint n'est pas en panne",
        "install": {"*": "https://docs.docker.com/get-docker/ — 24+ "},
    },
    {
        "cle": "caddy",
        "binaires": ("caddy",),
        "niveau": OPTIONNEL,
        "capacite": "terminaison TLS :8443 (service NokidoCaddyTLS)",
        "absent_alors": "l'acces HTTPS ; le loopback en clair continue de fonctionner",
        "install": {"*": "build epinglee (Caddy 2.11.3, sha256 dans distribution/packs/local-llm.toml) a poser dans "
                         "sandbox/, puis tools/forge_gen_tls_cert.py et tools/forge_tls_caddy.py --write-config"},
        # sandbox/caddy[.exe] : emplacement que services.toml et tools/forge_tls_caddy.py attendent (2026-10-09).
        "chemins_usuels": (str(ROOT / "sandbox" / "caddy.exe"), str(ROOT / "sandbox" / "caddy")),
    },
    {
        # Decision owner 2026-10-20 : obligatoire par defaut a l'installation, jamais une option. Le test NR
        # `test_chiffrement_obligatoire_par_defaut_nr` verifie le niveau : il ne doit pas retomber en OPTIONNEL.
        "cle": "chiffrement_at_rest",
        "binaires": ("veracrypt", "cryptsetup"),
        "niveau": REQUIS,
        "capacite": "chiffrement at-rest du volume de donnees, cross-OS "
                    "(VeraCrypt sur windows/macos, LUKS via cryptsetup sur linux) — "
                    "cf. tools/forge_at_rest_veracrypt.py",
        "absent_alors": "les bases restent EN CLAIR sur le disque ; "
                        "le montage au demarrage et l'agrandissement de conteneur",
        "chemins_usuels": (r"C:\Program Files\VeraCrypt\VeraCrypt.exe",
                           "/usr/bin/veracrypt", "/usr/sbin/cryptsetup",
                           "/Applications/VeraCrypt.app/Contents/MacOS/VeraCrypt"),
        "install": {"windows": "winget install IDRIX.VeraCrypt",
                    "linux": "apt install cryptsetup  (ou veracrypt)",
                    "macos": "brew install --cask veracrypt"},
    },
    {
        "cle": "netcfg_agent",
        "binaires": (),  # sonde dediee : ce sont des PAQUETS Python (netcfg_mcp, netcfg), pas un binaire
        "niveau": ESSENTIEL,
        "capacite": "NokidoNetcfgMCP :8768 (essential) et NokidoNetcfgUI :7500 -- paquets PyPI "
                    "netcfg-agent-mcp et netcfg-agent depuis le 2026-10-11, plus de depot voisin",
        "absent_alors": "le MCP netcfg et son UI ne demarrent pas",
        "install": {"*": "pip install -r requirements-organisme.txt  "
                         "(netcfg-agent[complet], netcfg-agent-mcp)"},
    },
    {
        "cle": "toolchain_rust",
        "binaires": ("cargo",),
        "niveau": OPTIONNEL,
        "capacite": "compilation de forge_brain_worker.exe (service NokidoBrainWorkerRust)",
        "absent_alors": "ce binaire ne peut pas etre reconstruit ; s'il est deja "
                        "compile et present, rien ne change",
        "install": {"*": "https://rustup.rs/"},
    },
    {
        "cle": "toolchain_go",
        "binaires": ("go",),
        "niveau": OPTIONNEL,
        "capacite": "compilation de forge_dispatcher.exe (service NokidoGoDispatcher, :8779)",
        "absent_alors": "ce binaire ne peut pas etre reconstruit ; s'il est deja "
                        "compile et present, rien ne change",
        "install": {"*": "https://go.dev/dl/"},
    },
    {
        "cle": "node",
        "binaires": ("node",),
        "niveau": OPTIONNEL,
        "capacite": "serveurs MCP tiers lances par npx (browser-control, etc.)",
        "absent_alors": "les MCP tiers en JavaScript",
        "install": {"*": "https://nodejs.org/ — LTS"},
    },
    {
        "cle": "npx",
        "binaires": ("npx",),
        "niveau": OPTIONNEL,
        "capacite": "lancement des serveurs MCP publies sur npm",
        "absent_alors": "idem node : les MCP tiers JavaScript",
        "install": {"*": "fourni avec Node.js"},
    },
    {
        "cle": "uv",
        "binaires": ("uv", "uvx"),
        "niveau": OPTIONNEL,
        "capacite": "resolution rapide d'environnements Python, build des artefacts de release",
        "absent_alors": "le build local de la wheel ; pip reste utilisable",
        "install": {"*": "https://docs.astral.sh/uv/"},
    },
    {
        "cle": "ripgrep",
        "binaires": ("rg",),
        "niveau": OPTIONNEL,
        "capacite": "recherche plein texte rapide dans le depot",
        "absent_alors": "un repli plus lent en Python",
        "install": {"*": "https://github.com/BurntSushi/ripgrep#installation"},
    },
    {
        "cle": "ffmpeg",
        "binaires": ("ffmpeg",),
        "niveau": OPTIONNEL,
        "capacite": "transcodage audio/video a l'ingestion",
        "absent_alors": "l'ingestion des medias ; le texte n'est pas concerne",
        "install": {"*": "https://ffmpeg.org/download.html"},
    },
    {
        "cle": "audit_securite",
        "binaires": ("semgrep", "gitleaks", "opa"),
        "niveau": OPTIONNEL,
        "capacite": "gates d'audit : analyse statique, detection de secrets, politiques",
        "absent_alors": "ces gates rendent ILLISIBLE et NON 'aucun probleme' — "
                        "un outil introuvable qui sort une chaine vide se lit a tort "
                        "comme « 0 erreur » (mesure 2026-07-30 sur deno lint)",
        "install": {"*": "semgrep : pip install semgrep — gitleaks/opa : binaires GitHub"},
    },
    {
        "cle": "profilage",
        "binaires": ("py-spy",),
        "niveau": OPTIONNEL,
        "capacite": "profilage d'un process Python vivant",
        "absent_alors": "le diagnostic de contention CPU",
        "install": {"*": "pip install py-spy"},
    },
    {
        "cle": "gpu_nvidia",
        "binaires": ("nvidia-smi",),
        "niveau": OPTIONNEL,
        "capacite": "detection GPU NVIDIA (VRAM, charge) pour le placement des modeles",
        "absent_alors": "le placement retombe sur le CPU ; sur machine AMD, voir `gpu_amd`",
        "install": {"*": "fourni avec le pilote NVIDIA"},
    },
    {
        "cle": "gpu_amd",
        "binaires": ("amduprofcli",),
        "niveau": OPTIONNEL,
        "capacite": "compteurs AMD uProf (APU/iGPU)",
        "absent_alors": "les compteurs AMD fins ; la detection generique subsiste",
        "install": {"*": "AMD uProf"},
    },
    {
        "cle": "superviseur_windows",
        "binaires": ("nssm",),
        "niveau": OPTIONNEL,
        "plateformes": ("win32",),
        "capacite": "declaration des services Windows (les 92 services du TOML)",
        "absent_alors": "les services ne s'installent pas en services Windows ; "
                        "le lancement manuel reste possible",
        "install": {"windows": "https://nssm.cc/download"},
    },
    {
        "cle": "superviseur_linux",
        "binaires": ("systemctl",),
        "niveau": OPTIONNEL,
        "plateformes": ("linux",),
        "capacite": "equivalent systemd des services",
        "absent_alors": "idem : lancement manuel",
        "install": {"linux": "fourni par systemd"},
    },
    {
        "cle": "superviseur_macos",
        "binaires": ("launchctl",),
        "niveau": OPTIONNEL,
        "plateformes": ("darwin",),
        "capacite": "equivalent launchd des services",
        "absent_alors": "idem : lancement manuel",
        "install": {"macos": "fourni avec macOS"},
    },
)

# Images de conteneurs declarees par les fichiers compose. Une capacite peut
# arriver par une IMAGE plutot que par un binaire du PATH — c'est le cas de
# SearXNG et de crawl4ai, qui n'existent nulle part comme executable et qu'une
# sonde `which` declarerait donc absents a tort. Elles sont DECLAREES ici, pas
# sondees : interroger le demon Docker demanderait de lancer un process, et
# `INSTALLE != DEMARRE` vaut aussi pour lui.
COMPOSE_FICHIERS = (
    "docker/nokido/docker-compose.yml",
    "docker-compose.yml",
    "docker-compose.crawl4ai.yml",
)

# (image, origine, capacite) — origine : "tierce" (tiree d'un registre public)
# ou "construite" (batie depuis ce depot ou un depot voisin).
IMAGES_DOCKER_ATTENDUES: tuple[tuple[str, str, str], ...] = (
    ("ollama/ollama:0.40.22@sha256:d7edb5650ebf7affccf385e66c64dd65c73bb4d49b8d56f9d1250f5873ffcc06",
     "tierce", "inference locale en conteneur"),
    ("searxng/searxng:2026.12.12-24d2ed53d@sha256:2c7656ab9a5f6d50783c9345174d126c070de859ac784045b603b90db7effcd0",
     "tierce", "recherche web locale — aucun binaire equivalent"),
    ("unclecode/crawl4ai:0.9.4", "tierce", "crawl web — conteneurise, jamais un binaire (jeton obligatoire >= 0.9)"),
    ("denoland/deno:alpine-2.9.9@sha256:745ae2e79e43783b1847e2ab2af42d1ce86ae16ac8c48957ced7c227483b4ff4",
     "tierce", "runtime TypeScript en conteneur"),
    ("adminer:6@sha256:ca19a3992ca910769482874ddea3420da330232d29b36586ee3a78e0766dbfa5",
     "tierce", "inspection de base, profil dev"),
    ("nokido:latest", "construite", "image principale, batie depuis ce depot"),
    ("nokido:${BUILD_VARIANT:-hub}", "construite", "variante d'image selectionnee au build"),
    ("laforge-ml:latest", "construite", "variante ML (torch/faiss), batie localement"),
    ("netcfg-agent-mcp:latest", "construite", "batie depuis le depot VOISIN netcfg-agent-mcp"),
)


# Modeles de poids attendus par les services llama-server. Ils ne sont dans
# aucun paquet : ils se telechargent. Chemins relatifs a ROOT.
MODELES_ATTENDUS: tuple[tuple[str, str], ...] = (
    ("data/llm_models/bge-m3-Q8_0.gguf", "embeddings :8099"),
    ("data/llm_models/bge-reranker-v2-m3-Q8_0.gguf", "reranking"),
    ("data/llm_models/bitnet_b1_58.gguf", "backend bitnet"),
)


def _plateforme_concernee(entree: dict) -> bool:
    """Une entree limitee a d'autres OS n'est ni presente ni absente : hors sujet."""
    plats = entree.get("plateformes")
    return True if not plats else sys.platform in plats


_CACHE_VARS: dict | None = None
_ETAT_TOML: str = ILLISIBLE


def _vars_du_toml() -> dict:
    """Chemins ABSOLUS que le TOML des services declare pour les binaires tiers.

    Necessaire, et mesure le 2026-09-19 : `deno` et `ollama` TOURNAIENT sur la
    machine de reference pendant que la sonde les rendait `ABSENT`, parce que le
    TOML les lance par chemin absolu (`C:/.../deno.exe`) et qu'ils ne sont pas
    dans le PATH. Chercher dans le seul PATH revient a mesurer « present dans
    MON environnement » en affirmant « installe sur la machine » — deux objets
    differents. Un doctor qui crie a faux se fait desarmer.
    """
    global _CACHE_VARS, _ETAT_TOML
    if _CACHE_VARS is None:
        try:
            import tomllib
            with open(SERVICES_TOML, "rb") as f:
                _CACHE_VARS = tomllib.load(f).get("vars", {})
            _ETAT_TOML = PRESENT
        except FileNotFoundError:
            # Cas NORMAL depuis une installation par paquet : `proxy_deno/` n'est
            # pas dans la wheel. Ce n'est pas une panne, mais ca doit se DIRE :
            # sans le TOML, la sonde perd la voie « chemin declare » et ne voit
            # plus que le PATH. Un rapport muet la-dessus ferait passer des
            # binaires installes hors PATH pour absents.
            _CACHE_VARS, _ETAT_TOML = {}, ABSENT
        except Exception as e:
            _CACHE_VARS, _ETAT_TOML = {}, "%s: %s" % (ILLISIBLE, type(e).__name__)
    return _CACHE_VARS


def etat_toml_services() -> str:
    """PRESENT / ABSENT / ILLISIBLE pour la declaration des services elle-meme."""
    _vars_du_toml()
    return _ETAT_TOML


def _verdict_chemin(p: Path) -> str:
    """PRESENT / ABSENT / ILLISIBLE pour un chemin, sans jamais confondre les deux derniers.

    Mesure 2026-09-19 : sous le compte de service (`LaForgeSbxOffline`),
    `Path.is_file()` rend `False` pour `deno.exe` et `ollama.exe` — deux binaires
    qui TOURNENT — parce que leur dossier vit dans le profil de l'owner, hors
    ACL. Rendre `ABSENT` la aurait invente deux pannes et envoye reinstaller ce
    qui est deja installe.

    Ce qui discrimine, c'est la LISTABILITE du parent (patron du 2026-09-05,
    `forge_log_surface`) : parent listable et fichier absent = `ABSENT` ; parent
    illisible = `ILLISIBLE`, on n'a pas pu regarder. `FileNotFoundError` sur le
    parent est bien une absence, pas un refus.
    """
    try:
        if p.is_file():
            return PRESENT
    except OSError:
        return ILLISIBLE
    try:
        next(p.parent.iterdir(), None)
        return ABSENT
    except (FileNotFoundError, NotADirectoryError):
        return ABSENT
    except OSError:
        return ILLISIBLE


def _sonde_binaire(noms: tuple[str, ...], usuels: tuple[str, ...] = ()) -> tuple[str, str]:
    """Cherche le binaire par trois voies, et DIT par laquelle il l'a trouve.

    1. le PATH ; 2. les chemins absolus declares dans `[vars]` du TOML ;
    3. les emplacements d'installation usuels de l'entree.

    La voie compte : « trouve hors PATH » signifie qu'un lancement a la main
    echouera la ou le superviseur reussit. Rend `(etat, detail)` ; `ILLISIBLE`
    quand la sonde n'a pas pu regarder — ce n'est PAS une absence.
    """
    if not noms:
        return ILLISIBLE, "aucun binaire a chercher"
    cibles = {n.lower() for n in noms} | {n.lower() + ".exe" for n in noms}
    try:
        for n in noms:
            trouve = shutil.which(n)
            if trouve:
                return PRESENT, "PATH: " + trouve
        vus_illisibles = []
        for val in _vars_du_toml().values():
            s = str(val)
            if os.path.basename(s).lower() not in cibles:
                continue
            v = _verdict_chemin(Path(s))
            if v == PRESENT:
                return PRESENT, "hors PATH, chemin declare au TOML: " + s
            if v == ILLISIBLE:
                vus_illisibles.append(s)
        for cand in usuels:
            v = _verdict_chemin(Path(cand))
            if v == PRESENT:
                return PRESENT, "hors PATH, emplacement usuel: " + cand
            if v == ILLISIBLE:
                vus_illisibles.append(cand)
    except Exception as e:  # PATH illisible, ACL, encodage
        return ILLISIBLE, "sonde en echec: %s: %s" % (type(e).__name__, e)
    if not os.environ.get("PATH"):
        return ILLISIBLE, "PATH vide ou absent — impossible de conclure"
    if vus_illisibles:
        return ILLISIBLE, ("chemin declare mais NON VERIFIABLE sous le compte %s "
                           "(dossier hors ACL) : %s" % (_compte(), vus_illisibles[0]))
    return ABSENT, "ni PATH, ni chemin declare, ni emplacement usuel: " + ", ".join(noms)


# --- Chemins MACHINE des [vars] du superviseur (2026-10-08) ----------------------------------------------------------
# Mesure sur VM neuve (Windows, Linux, macOS ; run 37816375828) : 0 des 60 services actifs ne tournait. Le dist publie
# `[vars]` avec des chemins generises (`%USERPROFILE%/miniforge3/envs/laforge_py314/python.exe`) que personne ne
# developpait, sans variante Linux/macOS : le hub ne demarrait pas et 33 services l'attendaient. Le poste de reference
# marche parce que SES chemins existent. On DECOUVRE donc a l'installation ce que ce poste a en dur, avec la sonde a
# trois voies -- et on ne remplace JAMAIS une variable dont le chemin existe, ni une qu'on n'a pas pu regarder
# (ILLISIBLE n'autorise pas a ecraser : seul un ABSENT prouve ouvre la place).
VARS_LOCAL = ROOT / "config" / "vars.local.toml"
_VARS_INTERPRETEUR = ("PYTHON", "PY314", "PY314T", "PY312_RYZEN")
_EXE = ".exe" if os.name == "nt" else ""


def _developpe(v) -> str:
    """`%NOM%` (forme generisee du dist) -> valeur de l'environnement ; USERPROFILE retombe sur le dossier personnel
    hors Windows. Une variable inconnue reste VISIBLE telle quelle, jamais remplacee par du vide."""
    import re

    # Memes defauts que le chargeur Deno : la racine et le dossier de travail se deduisent du depot.
    defauts = {"USERPROFILE": str(Path.home()), "NOKIDO_ROOT": ROOT.as_posix(), "NOKIDO_WORKSPACE": ROOT.parent.as_posix()}

    def _rep(m):
        return os.environ.get(m.group(1)) or defauts.get(m.group(1)) or m.group(0)
    return re.sub(r"%([A-Za-z_][A-Za-z0-9_]*)%", _rep, str(v))


def _chemin_tient(s: str) -> bool:
    """Le chemin declare existe (fichier ou dossier), ou n'a pas pu etre regarde : dans les deux cas on n'y touche pas."""
    p = Path(s)
    if "%" in s or "${" in s or not p.is_absolute():
        return False
    try:
        if p.is_dir():
            return True
    except OSError:
        return True
    return _verdict_chemin(p) != ABSENT


def _depuis_sonde(noms, usuels) -> dict:
    etat, detail = _sonde_binaire(tuple(noms), tuple(str(u) for u in usuels))
    valeur = detail.rsplit(": ", 1)[1].replace("\\", "/") if etat == PRESENT and ": " in detail else None
    return {"valeur": valeur, "etat": etat if (valeur or etat != PRESENT) else ILLISIBLE, "detail": detail}


def vars_machine() -> dict:
    """Pour chaque variable de `[vars]` dont le chemin declare n'existe pas sur CETTE machine : la valeur decouverte
    (`etat` PRESENT) ou l'aveu qu'elle est introuvable (ABSENT / ILLISIBLE, `valeur` None)."""
    home = Path.home()
    sondes = {
        "DENO": (("deno",), [home / ".deno" / "bin" / ("deno" + _EXE)]),
        "LLAMA": (("llama-server",), [ROOT / "runtime" / "llama" / ("llama-server" + _EXE)]),
        # runtime/ollama : build epinglee (local-llm.toml) ; l'archive Linux range le binaire sous bin/.
        "OLLAMA_EXE": (("ollama",), [ROOT / "runtime" / "ollama" / ("ollama" + _EXE),
                                     ROOT / "runtime" / "ollama" / "bin" / "ollama"]),
        "LMS_EXE": (("lms",), [home / ".lmstudio" / "bin" / ("lms" + _EXE)]),
    }
    # Dossiers de binaires tiers : retenus seulement s'ils CONTIENNENT le binaire (2026-10-09, Qdrant extrait dans
    # runtime/qdrant depuis la build epinglee de local-llm.toml).
    dossiers = {"QDRANT_BIN": ROOT / "runtime" / "qdrant" / ("qdrant" + _EXE)}
    # Dossiers de DONNEES que leur programme cree a la demande : sa valeur par defaut, DITE comme telle.
    defauts = {"OLLAMA_MODELS": home / ".ollama" / "models"}
    out = {}
    for cle, val in _vars_du_toml().items():
        if cle in ("ROOT", "PROXY_DIR"):
            continue
        developpe = _developpe(val)
        if _chemin_tient(developpe):
            # Un chemin qui ne tient que par une variable de l'UTILISATEUR (%USERPROFILE%...) se fige en ABSOLU : sur
            # machine cliente le superviseur tourne en SYSTEM (owner 09/10) et developperait SON profil -- mesure 4,
            # deno et ollama cherches sous config\systemprofile. Une valeur litterale (poste de reference) : intouchee.
            if "%" in str(val):
                out[cle] = {"valeur": Path(developpe).as_posix(), "etat": PRESENT,
                            "detail": "fige en absolu pour le superviseur SYSTEM"}
            continue
        if cle in _VARS_INTERPRETEUR:
            out[cle] = {"valeur": sys.executable.replace("\\", "/"), "etat": PRESENT,
                        "detail": "interpreteur ou Nokido est installe"}
        elif cle in sondes:
            out[cle] = _depuis_sonde(*sondes[cle])
        elif cle in defauts:
            p = defauts[cle]
            out[cle] = {"valeur": p.as_posix(), "etat": PRESENT if p.is_dir() else DEFAUT,
                        "detail": "emplacement par defaut du programme (cree a la demande)"}
        elif cle in dossiers:
            exe = dossiers[cle]
            out[cle] = ({"valeur": exe.parent.as_posix(), "etat": PRESENT, "detail": "build epinglee extraite"}
                        if exe.is_file() else
                        {"valeur": None, "etat": ABSENT, "detail": "binaire absent : %s" % exe.as_posix()})
        else:
            out[cle] = {"valeur": None, "etat": ABSENT, "detail": "aucune sonde pour cette variable : chemin a fournir"}
    # Les dossiers se deduisent de LEUR binaire trouve, jamais au juge.
    for dossier, exe, niveau in (("OLLAMA_DIR", "OLLAMA_EXE", 0), ("LMS_DIR", "LMS_EXE", 1)):
        if dossier in out and (out.get(exe) or {}).get("valeur"):
            out[dossier] = {"valeur": Path(out[exe]["valeur"]).parents[niveau].as_posix(), "etat": PRESENT,
                            "detail": "deduit de %s" % exe}
    return out


def ecrire_vars_local(chemin=None) -> dict:
    """Ecrit `config/vars.local.toml` : les chemins de CETTE machine, lus par le chargeur du superviseur par-dessus
    `[vars]`. N'ecrit RIEN quand il n'y a rien a ecrire (poste dont les chemins existent). Les introuvables sont DITS
    en commentaire. Rend le bilan : ecrit, chemin, ecrites, absentes."""
    import datetime
    import json

    cible = Path(chemin) if chemin else VARS_LOCAL
    vm = vars_machine()
    ecrites = {k: v["valeur"] for k, v in vm.items() if v.get("valeur")}
    absentes = sorted(k for k, v in vm.items() if not v.get("valeur"))
    bilan = {"ecrit": False, "chemin": str(cible), "ecrites": sorted(ecrites), "absentes": absentes}
    if not ecrites:
        return bilan
    lignes = ["# Ecrit par `nokido-doctor --ecrire-vars` le %s : chemins de CETTE machine pour les [vars]"
              % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
              "# du superviseur. Propre a la machine : jamais versionne. Une variable absente d'ici garde la valeur",
              "# de proxy_deno/core/services.toml.", "", "[vars]"]
    lignes += ["%s = %s" % (k, json.dumps(ecrites[k], ensure_ascii=False)) for k in sorted(ecrites)]
    if absentes:
        lignes += ["", "# INTROUVABLES sur cette machine (les services qui en dependent ne demarreront pas) :"]
        lignes += ["#   %s -- %s" % (k, vm[k]["detail"]) for k in absentes]
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    bilan["ecrit"] = True
    return bilan


def _sonde_python() -> tuple[str, str]:
    v = sys.version_info
    detail = "%d.%d.%d (%s)" % (v.major, v.minor, v.micro, sys.executable)
    if (v.major, v.minor) < (3, 12):
        return ABSENT, "3.12 minimum requis, trouve " + detail
    return PRESENT, detail


def verifier(inclure_optionnels: bool = True) -> list[dict]:
    """Etat de chaque prerequis. Aucun process lance, aucun port ouvert."""
    out = []
    for e in PREREQUIS:
        if not inclure_optionnels and e["niveau"] == OPTIONNEL:
            continue
        if not _plateforme_concernee(e):
            continue
        if e["cle"] == "python":
            etat, detail = _sonde_python()
        elif e["cle"] == "netcfg_agent":
            etat, detail = _sonde_paquet_netcfg()
        else:
            etat, detail = _sonde_binaire(e["binaires"], e.get("chemins_usuels", ()))
        out.append({
            "cle": e["cle"], "niveau": e["niveau"], "etat": etat, "detail": detail,
            "capacite": e["capacite"], "absent_alors": e["absent_alors"],
            "install": e["install"].get(_cle_os(), e["install"].get("*", "")),
        })
    return out


def _compte() -> str:
    """Un constat NOMME son environnement : sans le compte, un verdict local se
    lit comme un verdict systeme — et c'est le compte le plus faible qui parle."""
    return os.environ.get("USERNAME") or os.environ.get("USER") or "inconnu"


def consigner_refus_chiffrement(motif: str) -> Path:
    """Ecrit le refus EXPLICITE du chiffrement at-rest (decision owner 20/10).

    Un refus n'est ni un oubli ni une panne : c'est une DECISION, elle porte une
    date, le compte qui l'a prise et son motif. Ecriture seule : rien n'est
    installe, rien n'est desinstalle. Rend la fiche ecrite.
    """
    import datetime

    fiche = {"date": datetime.datetime.now().isoformat(timespec="seconds"),
             "compte": _compte(), "motif": str(motif)}
    cible = FICHIER_REFUS_CHIFFREMENT
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text(json.dumps(fiche, ensure_ascii=False, indent=2), encoding="utf-8")
    return cible


DUREE_REFUS_JOURS = 30  # decision owner 22/10 : un refus `--sans-chiffrement` expire, l'installation redemande


def _maintenant():
    import datetime

    return datetime.datetime.now()


def _lire_refus() -> dict | None:
    try:
        fiche = json.loads(FICHIER_REFUS_CHIFFREMENT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return fiche if isinstance(fiche, dict) and fiche.get("motif") else None


def _echeance(fiche: dict):
    """Echeance du refus, ou None si la date est illisible (=> perime, jamais valable par defaut)."""
    import datetime

    try:
        return datetime.datetime.fromisoformat(fiche["date"]) + datetime.timedelta(days=DUREE_REFUS_JOURS)
    except (KeyError, TypeError, ValueError):
        return None


def refus_perime() -> dict | None:
    """Fiche d'un refus consigne mais PERIME (> 30 j ou date illisible), avec `echeance`; sinon None."""
    fiche = _lire_refus()
    if fiche is None:
        return None
    ech = _echeance(fiche)
    if ech is not None and _maintenant() <= ech:
        return None
    return dict(fiche, echeance=ech.isoformat(timespec="seconds") if ech else "illisible")


def refus_chiffrement() -> dict | None:
    """La fiche de refus consigne et ENCORE VALABLE, ou None.

    None = rien n'a ete consigne, fiche illisible, refus SANS MOTIF (un aveu
    sans raison n'est pas une decision), ou refus PERIME (30 jours, date illisible).
    """
    fiche = _lire_refus()
    if fiche is None or refus_perime() is not None:
        return None
    return fiche


def _cle_os() -> str:
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


def _sonde_paquet_netcfg() -> tuple[str, str]:
    """Les paquets netcfg-agent-mcp (`netcfg_mcp`) et netcfg-agent (`netcfg`), lances en `-m` par NokidoNetcfgMCP et
    NokidoNetcfgUI. Depuis le 2026-10-11 ce sont des paquets PyPI : plus de depot voisin ni de ${NETCFG_DIR}, donc la
    sonde ne depend plus du TOML. Cherche sans importer (find_spec) ; une erreur de recherche rend ILLISIBLE."""
    import importlib.util
    trouves, manquants = [], []
    for mod in ("netcfg_mcp", "netcfg"):
        try:
            spec = importlib.util.find_spec(mod)
        except (ImportError, ValueError) as e:
            return ILLISIBLE, "%s : %s" % (mod, type(e).__name__)
        (trouves if spec is not None else manquants).append(mod if spec is None else "%s (%s)" % (mod, spec.origin))
    if manquants:
        return ABSENT, "paquet(s) non installe(s) : " + ", ".join(manquants)
    return PRESENT, " ; ".join(trouves)


def epinglages_modeles() -> dict:
    """{nom de fichier: {url, sha256, taille, licence}} des modeles EPINGLES dans distribution/packs/local-llm.toml.

    Source unique des liens de telechargement (2026-10-07) : doctor ne recopie aucune URL, il lit le manifeste que
    le test d'installation sur runners vierges utilise aussi. Manifeste illisible (installation par paquet sans
    `distribution/`) : dict vide, et la ligne du modele le DIT au lieu d'inventer un lien.
    """
    import tomllib
    try:
        with open(ROOT / "distribution" / "packs" / "local-llm.toml", "rb") as fh:
            composants = tomllib.load(fh).get("composant", [])
    except (OSError, tomllib.TOMLDecodeError):  # muet-ok : vide = « epinglage illisible », dit par verifier_modeles
        return {}
    return {c["id"]: {k: c.get(k) for k in ("url", "sha256", "taille", "licence")}
            for c in composants if c.get("source") == "url" and str(c.get("id", "")).endswith(".gguf")}


def verifier_modeles() -> list[dict]:
    """Presence des poids GGUF. Absents = a telecharger, jamais une panne : chaque ligne dit OU les prendre."""
    out = []
    pins = epinglages_modeles()
    for rel, usage in MODELES_ATTENDUS:
        p = ROOT / rel
        etat = _verdict_chemin(p)
        try:
            detail = ("%.1f Go" % (p.stat().st_size / 1e9)) if etat == PRESENT else str(p)
        except OSError as e:
            detail = "%s: %s" % (type(e).__name__, e)
        pin = pins.get(Path(rel).name)
        telecharger = ("%s (sha256 %s, %s)" % (pin["url"], pin["sha256"], pin["licence"]) if pin
                       else "NON EPINGLE dans distribution/packs/local-llm.toml : source et somme a etablir")
        out.append({"cle": rel, "usage": usage, "etat": etat, "detail": detail, "telecharger": telecharger})
    return out


def commande_image(image: str, origine: str, par_image: dict | None = None) -> str:
    """Comment OBTENIR une image : une image tierce se tire, une image construite se batit depuis le compose qui la
    declare (sinon on le DIT : elle vient d'ailleurs, p. ex. du depot voisin netcfg-agent-mcp)."""
    if origine == "tierce":
        return "docker pull %s" % image
    fichiers = (par_image or {}).get(image) or []
    if fichiers:
        return "docker compose -f %s build" % fichiers[0]
    return "construite hors des fichiers compose de ce depot : voir sa capacite"


def exes_declares_dans_services() -> dict[str, list[str]]:
    """Re-DERIVE la surface d'executables depuis le TOML des services.

    C'est la source qui fait autorite, pas le registre ci-dessus. Le NR compare
    les deux : un service neuf apportant un binaire neuf casse le test tant que
    `PREREQUIS` ne le couvre pas. Leve si le TOML est illisible — un inventaire
    qui se tait n'est pas un inventaire vide.
    """
    import tomllib
    with open(SERVICES_TOML, "rb") as f:
        d = tomllib.load(f)
    variables = d.get("vars", {})
    par_exe: dict[str, list[str]] = {}
    for s in d.get("service", []):
        brut = s.get("cmd") or s.get("startCmd") or ""
        if isinstance(brut, list):
            brut = " ".join(str(x) for x in brut)
        brut = str(brut)
        for k, val in variables.items():
            brut = brut.replace("${%s}" % k, str(val))
        brut = brut.strip().strip('"')
        if not brut:
            continue
        exe = os.path.basename(brut.split()[0] if " " in brut else brut).lower()
        par_exe.setdefault(exe, []).append(s.get("name", "?"))
    return par_exe


# Executables du TOML qui n'ont PAS a figurer au registre des prerequis tiers :
# l'interpreteur et le shell de l'hote d'une part, les binaires que le depot
# PRODUIT lui-meme d'autre part (leurs toolchains, elles, sont au registre).
EXES_NON_TIERS = frozenset({
    "python.exe", "python", "cmd.exe",
    "forge_brain_worker.exe", "forge_dispatcher.exe",
})


def exes_non_couverts() -> dict[str, list[str]]:
    """Executables declares au TOML qu'aucune entree de `PREREQUIS` ne couvre.

    C'est le CLIQUET du registre. Il est ecrit a la main, donc il se perimerait
    au premier service neuf apportant un binaire neuf ; le NR appelle cette
    fonction et echoue tant que le trou n'est pas comble. Le registre ne tient
    pas par la discipline de celui qui edite le TOML, il tient par ce test.
    """
    couvert = set(EXES_NON_TIERS)
    for e in PREREQUIS:
        for n in e["binaires"]:
            couvert.add(n.lower())
            couvert.add(n.lower() + ".exe")
    return {k: v for k, v in exes_declares_dans_services().items() if k not in couvert}


def images_declarees_dans_compose() -> dict[str, list[str]]:
    """Re-DERIVE les images depuis les fichiers compose. Autorite, comme le TOML.

    Leve si AUCUN fichier compose n'est lisible : sans eux, l'inventaire est
    inconnu, pas vide.
    """
    import re as _re
    par_image: dict[str, list[str]] = {}
    lus: list[str] = []
    illisibles: list[str] = []
    for rel in COMPOSE_FICHIERS:
        p = ROOT / rel
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:  # muet-ok : un compose optionnel absent est normal
            continue
        except OSError as e:
            # ACL, verrou, encodage : le fichier EXISTE et on ne l'a pas lu. Le
            # taire ferait passer un inventaire partiel pour un inventaire
            # complet — un filtre qui ecarte des donnees le DIT.
            illisibles.append("%s (%s)" % (rel, type(e).__name__))
            continue
        lus.append(rel)
        for m in _re.findall(r"^\s*image:\s*([^\s#]+)", txt, _re.M):
            par_image.setdefault(m.strip("\"'"), []).append(rel)
    if not lus:
        raise FileNotFoundError(
            "aucun fichier compose lisible parmi %s — inventaire INCONNU, pas vide"
            " (illisibles: %s)" % (COMPOSE_FICHIERS, illisibles or "aucun"))
    if illisibles:
        raise OSError(
            "inventaire d'images PARTIEL : %d/%d compose lus, non lus = %s. "
            "Conclure sur cette base surestimerait la couverture."
            % (len(lus), len(COMPOSE_FICHIERS), illisibles))
    return par_image


def images_non_couvertes() -> dict[str, list[str]]:
    """Images declarees par un compose qu'aucune entree ne documente. Cliquet."""
    connues = {i for i, _, _ in IMAGES_DOCKER_ATTENDUES}
    return {k: v for k, v in images_declarees_dans_compose().items() if k not in connues}


# Profils d'installation (decision owner du 2026-10-07). Ce qu'une installation EXIGE depend de l'offre servie :
#   dev     : l'offre « hub d'agents pour devs » -- Python, Git, Deno, llama-server et le modele bge-m3 (vecteurs du
#             Knowledge Pack). Ollama et netcfg-agent sont SIGNALES, jamais bloquants.
#   complet : l'organisme du poste de reference -- REQUIS + ESSENTIEL (services `essential` du TOML), comme avant.
# Une cle absente d'un profil reste listee et signalee : le profil change ce qui BLOQUE, pas ce qui se voit.
PROFILS = {
    "dev": {"prerequis": {"python", "git", "deno", "llama_server"},
            "modeles": {"data/llm_models/bge-m3-Q8_0.gguf"}},
    "complet": {"prerequis": None, "modeles": set()},
}


def bilan(inclure_optionnels: bool = True, profil: str = "complet") -> dict:
    """Agregat. Classe par liste BLANCHE : n'est sain que ce qui est PROUVE present."""
    if profil not in PROFILS:
        raise ValueError("profil inconnu %r (connus : %s)" % (profil, sorted(PROFILS)))
    lignes = verifier(inclure_optionnels)
    critique = (REQUIS, ESSENTIEL)
    exiges = PROFILS[profil]["prerequis"]

    def _bloque(l):
        return l["cle"] in exiges if exiges is not None else l["niveau"] in critique

    # Un refus consigne leve le blocage, mais ne se cache JAMAIS : `refus_consignes` le dit a chaque passage.
    # Seules les cles qui ont un mecanisme de refus peuvent en porter un (aujourd'hui : chiffrement_at_rest).
    refus_consignes = ["chiffrement_at_rest"] if refus_chiffrement() else []

    # Deux listes, jamais une. Classer un ILLISIBLE parmi les manquants
    # inventerait une panne ; le classer parmi les sains masquerait un trou.
    # La liste BLANCHE reste la regle (n'est sain que ce qui est PROUVE present),
    # mais un doute se nomme « indetermine », pas « bloquant ».
    manquants = [l for l in lignes if l["etat"] == ABSENT and _bloque(l)
                 and l["cle"] not in refus_consignes]
    indetermines = [l for l in lignes if l["etat"] == ILLISIBLE]
    modeles = verifier_modeles()
    try:
        par_image = images_declarees_dans_compose()
    except OSError:  # muet-ok : inventaire compose illisible -> commande_image le dit ligne par ligne
        par_image = {}
    modeles_manquants = ["modele:" + Path(m["cle"]).name for m in modeles
                         if m["cle"] in PROFILS[profil]["modeles"] and m["etat"] == ABSENT]
    return {
        "profil": profil,
        "os": _cle_os(),
        "compte": _compte(),
        "toml_services": etat_toml_services(),
        "toml_chemin": str(SERVICES_TOML),
        "total": len(lignes),
        "present": sum(1 for l in lignes if l["etat"] == PRESENT),
        "absent": sum(1 for l in lignes if l["etat"] == ABSENT),
        "illisible": len(indetermines),
        "bloquants": [l["cle"] for l in manquants] + modeles_manquants,
        "refus_consignes": refus_consignes,
        "indetermines_critiques": [l["cle"] for l in indetermines if _bloque(l)],
        "lignes": lignes,
        "modeles": modeles,
        "images": [{"image": i, "origine": o, "capacite": c, "obtenir": commande_image(i, o, par_image)}
                   for i, o, c in IMAGES_DOCKER_ATTENDUES],
        "fichier_env": _etat_fichier_env(),
    }


def _etat_fichier_env() -> dict:
    """`Nokido.env` se copie depuis `Nokido.env.example` : son absence est une
    etape d'installation oubliee, pas une panne — et elle se DIT."""
    reel, gabarit = ROOT / "Nokido.env", ROOT / "Nokido.env.example"
    return {"fichier": "Nokido.env", "etat": _verdict_chemin(reel),
            "gabarit": _verdict_chemin(gabarit)}
