from __future__ import annotations
from nokido_agent.app.forge_secrets import get_secret

"""
FORGE INTELLIGENCE v3 [BLUE]
DATE:2026-03-25 | VER:v_batch_forge_kaggle_bridge
#FORGE:[score:75|agent:batch-hd-injector|temp:0.00|risk:0.30|ast:KO|test:KO|lint:KO|color:BLUE|attempt:1]
CONTRAINTE: header HD batch — statut initial
"""
__FORGE_COLOR__ = "BLUE"
__FORGE_TAGS__ = (
    "#FORGE:[score:75|agent:batch-hd-injector|temp:0.00|risk:0.30|ast:KO|test:KO|lint:KO|color:BLUE|attempt:1]"
)

"""
app/forge_kaggle_bridge.py — Connecteur Kaggle Ring 5
======================================================
Câble le token KAGGLE_API_TOKEN du .env vers :
  - Recherche de datasets (API REST directe — Bearer KGAT_*)
  - Téléchargement vers rag_files/ pour ingestion RAG
  - Liste des compétitions actives
  - Ingestion auto dans forge_dataset_loader

Variables .env lues :
  KAGGLE_API_TOKEN=KGAT_*    → bearer token API v1
  RAG_DIR                    → dossier destination (défaut: data/rag_files)
  LAFORGE_ENV=dev            → pas de téléchargement réel en dev sans --force

SDK kaggle v2 aussi supporté via ~/.kaggle/kaggle.json (créé automatiquement).

Utilisation :
  from forge_kaggle_bridge import KaggleBridge, kaggle_status
  kb = KaggleBridge()
  results = kb.search_datasets("python code generation", max_results=10)
  kb.download_dataset("username/dataset-name", dest="rag_files/")
"""

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
RAG_DIR = ROOT / "data" / "rag_files"
RAG_DIR.mkdir(parents=True, exist_ok=True)

# ── Config ───────────────────────────────────────────────────────────────────


def _token() -> str:
    """Token."""
    return get_secret("KAGGLE_API_TOKEN") or ""


def _is_dev() -> bool:
    """Is dev."""
    return (
        os.environ.get("LAFORGE_ENV", "prod").lower() == "dev"
        or os.environ.get("LAFORGE_MCP_DEV", "false").lower() == "true"
    )


def _headers() -> dict:
    """Headers."""
    return {
        "Authorization": "Bearer " + _token(),
        "Content-Type": "application/json",
    }


BASE_URL = "https://www.kaggle.com/api/v1"


# ── Client REST léger ─────────────────────────────────────────────────────────


def _get(endpoint: str, params: dict = None, timeout: int = 10) -> dict | list:
    """GET vers l'API Kaggle v1."""
    url = BASE_URL + endpoint
    if params:
        qs = "&".join(f"{k}={str(v).replace(' ', '+')}" for k, v in params.items())
        url += "?" + qs
    req = urllib.request.Request(url, headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:200]
        raise RuntimeError(f"HTTP {e.code}: {body}")


# ── Bridge principal ──────────────────────────────────────────────────────────


# --- MCP officiel Kaggle (owner 02/12) : write-ups de hackathons ---------------------------------------------------
# Doc ingeree : source https://www.kaggle.com/docs/mcp (chunks watch_453acc2a2d_13 adresse, _83 Hackathons).
# Client minimal JSON-RPC sur HTTP ; app/forge_github_mcp_connector.GitHubMCPSession est lie a GitHub (non repris).
KAGGLE_MCP_URL = "https://www.kaggle.com/mcp"


def _transport_urllib(url, corps, entetes, timeout=30):
    req = urllib.request.Request(url, data=json.dumps(corps).encode("utf-8"), headers=entetes, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), (e.read() or b"").decode("utf-8", "replace")


def _decoder_mcp(texte):
    """Corps JSON, ou flux SSE (dernier `data:` JSON) -> dict JSON-RPC ; illisible -> None."""
    t = (texte or "").strip()
    if t.startswith("{"):
        try:
            return json.loads(t)
        except ValueError:
            return None
    dernier = None
    for ligne in t.splitlines():
        if ligne.startswith("data:"):
            try:
                dernier = json.loads(ligne[5:].strip())
            except ValueError:
                continue  # muet-ok : evenement SSE non JSON, le suivant peut porter la reponse
    return dernier


def _motif_http(phase, statut, texte, jeton, entetes=None):
    """`<phase> HTTP <statut> [server=.. via=..] : <extrait du corps>` ; le jeton est expurge, jamais rendu.
    server/via disent QUI a repondu (Kaggle, frontal, filtre de sortie local) : un 404 a corps vide est ambigu."""
    extrait = " ".join(str(texte or "").split())
    bas = {str(k).lower(): str(v) for k, v in (entetes or {}).items()}
    qui = " ".join("%s=%s" % (k, bas[k][:60]) for k in ("server", "via", "content-type") if bas.get(k))
    motif = "%s HTTP %d%s : %s" % (phase, statut, (" [" + qui + "]") if qui else "", extrait[:240])
    return motif.replace(jeton, "[jeton]") if jeton else motif


def _mcp_appel(outil, arguments, transport=None, dormir=None, essais=3, timeout=30, methode="tools/call"):
    """tools/call sur le MCP officiel -> (resultat, erreur). initialize d'abord ; Mcp-Session-Id renvoye s'il est rendu.
    429 : Retry-After (defaut 5 s), `essais` tentatives. Le jeton n'entre JAMAIS dans une erreur rendue.
    methode="tools/list" (owner 02/12 : consulter LEUR MCP par le hub) : sans parametres, rend le resultat brut."""
    import time as _time
    jeton = _token()
    if not jeton:
        return None, "jeton Kaggle absent"
    transport = transport or (lambda u, c, h: _transport_urllib(u, c, h, timeout))
    dormir = dormir or _time.sleep
    base = {"Authorization": "Bearer " + jeton, "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream", "User-Agent": "nokido-kaggle-bridge/1"}
    session = {}

    def _post(corps):
        return transport(KAGGLE_MCP_URL, corps, dict(base, **session))

    try:
        st, ent, texte = _post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "nokido-kaggle-bridge", "version": "1"}}})
        if st and st >= 400:
            return None, _motif_http("initialize", st, texte, jeton, ent)
        sid = {k.lower(): v for k, v in (ent or {}).items()}.get("mcp-session-id")
        if sid:
            session["Mcp-Session-Id"] = sid
            _post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        for n in range(essais):
            params = {"name": outil, "arguments": arguments} if methode == "tools/call" else {}
            st, ent, texte = _post({"jsonrpc": "2.0", "id": 2 + n, "method": methode, "params": params})
            if st == 429:
                if n + 1 < essais:
                    ra = {k.lower(): v for k, v in (ent or {}).items()}.get("retry-after")
                    try:
                        dormir(float(ra) if ra else 5.0)
                    except ValueError:
                        dormir(5.0)
                continue
            if st and st >= 400:
                return None, _motif_http("tools/call", st, texte, jeton, ent)
            data = _decoder_mcp(texte)
            if not isinstance(data, dict):
                return None, "reponse MCP illisible"
            if data.get("error"):
                err = data["error"]
                return None, "MCP %s : %s" % (err.get("code"), str(err.get("message", ""))[:200])
            res = data.get("result") or {}
            if res.get("isError"):
                txt = " ".join(" ".join(str(b.get("text") or "") for b in (res.get("content") or [])
                                        if isinstance(b, dict)).split())
                txt = txt.replace(jeton, "[jeton]") if jeton else txt
                return None, "outil en erreur : %s" % (txt[:300] or "(sans texte)")
            if isinstance(res.get("structuredContent"), dict):
                return res["structuredContent"], None
            for bloc in res.get("content") or []:
                if bloc.get("type") == "text":
                    try:
                        return json.loads(bloc.get("text") or ""), None
                    except ValueError:
                        return {"texte": bloc.get("text")}, None
            return res, None
        return None, "HTTP 429 persistant (%d essais)" % essais
    except Exception as e:  # noqa: BLE001 - type seul : le message pourrait porter un en-tete
        return None, "transport %s" % type(e).__name__


def _camel(champs):
    """Cles snake_case -> lowerCamelCase (JSON proto). Mesure 02/12 par le hub : la doc nomme les champs en
    snake_case, mais get_competition {competition_name} echoue et {competitionName} repond. Le camelCase passe intact.
    Aucun convertisseur existant dans app/ ni tools/ (introspect 02/12)."""
    def _c(k):
        tete, *reste = str(k).split("_")
        return tete + "".join(p[:1].upper() + p[1:] for p in reste)

    # Recursif (mesure 02/12, job_9422b3db58b2) : filters.competition_ids restait en snake_case, Kaggle l'ignorait
    # EN SILENCE et search_content rendait 3255 documents hors competition. Aucun equivalent (introspect 02/12 soir).
    def _r(v):
        if isinstance(v, dict):
            return {_c(k): _r(x) for k, x in v.items()}
        if isinstance(v, list):
            return [_r(x) for x in v]
        return v
    return _r(dict(champs or {}))


def _mcp_appel_enveloppe(outil, champs, transport=None, dormir=None):
    """Arguments enveloppes `{"request": champs}` (types Api*Request de la doc) ; -32602 ou outil en erreur -> un
    essai a plat (02/12 : Kaggle repond isError, pas -32602). Cles converties en lowerCamelCase."""
    champs = _camel(champs)
    res, err = _mcp_appel(outil, {"request": champs}, transport=transport, dormir=dormir)
    if err and ("-32602" in err or err.startswith("outil en erreur")):
        res2, err2 = _mcp_appel(outil, dict(champs), transport=transport, dormir=dormir)
        if not err2:
            return res2, None
        # Mesure 02/12 : l'essai a plat rend « An error occurred invoking ... » (generique) et masquait la vraie
        # cause de l'enveloppe (« Only hosts, judges, or teammates... ») : l'erreur generique ne remplace plus l'autre.
        if "An error occurred invoking" not in err2:
            err = err2
    # Mesure 02/12 (save_notebook) : Kaggle rend {"error": "Invalid slug: ..."} sans isError -> c'est un ECHEC.
    if not err and isinstance(res, dict) and set(res) == {"error"}:
        return None, "erreur Kaggle : %s" % str(res["error"])[:300]
    return res, err


class KaggleBridge:
    """
    Connecteur Kaggle pour Nokido.
    Utilise l'API REST directement — pas de dépendance au CLI kaggle.
    Fallback SDK si disponible.
    """

    def __init__(self) -> None:
        """Init."""
        self._token = _token()
        self._dev = _is_dev()
        self._sdk_ok = self._try_sdk_auth()

    def _try_sdk_auth(self) -> bool:
        """Tente d'authentifier le SDK kaggle — écrit kaggle.json si absent."""
        try:
            kaggle_cfg = Path.home() / ".kaggle" / "kaggle.json"
            if not kaggle_cfg.exists() and self._token:
                kaggle_cfg.parent.mkdir(exist_ok=True)
                kaggle_cfg.write_text(
                    json.dumps(
                        {
                            "username": "user",
                            "key": self._token,
                        }
                    )
                )
                os.chmod(str(kaggle_cfg), 0o600)
            from kaggle.api.kaggle_api_extended import KaggleApiExtended

            api = KaggleApiExtended()
            api.authenticate()
            self._sdk_api = api
            return True
        except Exception:
            self._sdk_api = None
            return False

    def is_available(self) -> bool:
        """Is available."""
        return bool(self._token)

    # ── Recherche ─────────────────────────────────────────────────────────────

    def search_datasets(
        self,
        query: str,
        max_results: int = 10,
        max_size_mb: int = 500,
        file_type: str = "",  # "csv"|"json"|"txt"|"" = tous
    ) -> list[dict]:
        """
        Recherche des datasets publics Kaggle.
        Filtre par taille et type de fichier.
        """
        if not self._token:
            return []
        try:
            params = {"search": query, "maxSize": max_results * 5}
            if file_type:
                params["fileType"] = file_type
            raw = _get("/datasets/list", params)
            results = []
            for d in raw:
                mb = (d.get("totalBytes") or 0) // 1024 // 1024
                if mb <= max_size_mb or max_size_mb == 0:
                    results.append(
                        {
                            "ref": d.get("ref", ""),
                            "title": d.get("title", ""),
                            "size_mb": mb,
                            "downloads": d.get("downloadCount", 0),
                            "votes": d.get("voteCount", 0),
                            "updated": d.get("lastUpdated", ""),
                            "usable": not d.get("isPrivate", True),
                        }
                    )
            return results[:max_results]
        except Exception as e:
            return [{"error": str(e)[:80]}]

    def search_competitions(self, query: str = "", category: str = "") -> list[dict]:
        """Liste les compétitions actives."""
        if not self._token:
            return []
        try:
            params = {}
            if query:
                params["search"] = query
            if category:
                params["category"] = category
            raw = _get("/competitions/list", params)
            return [
                {
                    "ref": d.get("ref", ""),
                    "title": d.get("title", ""),
                    "deadline": d.get("deadline", "")[:10],
                    "reward": d.get("reward", ""),
                    "teams": d.get("teamCount", 0),
                }
                for d in raw[:10]
            ]
        except Exception as e:
            return [{"error": str(e)[:80]}]

    # ── Téléchargement ────────────────────────────────────────────────────────

    def download_dataset(
        self,
        ref: str,  # "username/dataset-name"
        dest: str = "",
        unzip: bool = True,
        force: bool = False,
    ) -> dict:
        """
        Télécharge un dataset Kaggle dans dest/.
        En dev : retourne la commande sans exécuter (sauf force=True).
        Utilise le SDK si disponible, sinon kaggle CLI en DETACHED.
        """
        dest_path = Path(dest) if dest else RAG_DIR
        dest_path.mkdir(parents=True, exist_ok=True)

        if self._dev and not force:
            return {
                "ok": True,
                "action": "dev_skip",
                "cmd": f"kaggle datasets download {ref} -p {dest_path}",
                "message": "Dev mode — utiliser force=True pour télécharger réellement",
            }

        # Méthode 1 : SDK Python
        if self._sdk_ok and self._sdk_api:
            try:
                owner, name = ref.split("/", 1)
                self._sdk_api.dataset_download_files(
                    dataset=ref,
                    path=str(dest_path),
                    unzip=unzip,
                    quiet=False,
                )
                return {
                    "ok": True,
                    "ref": ref,
                    "dest": str(dest_path),
                    "method": "sdk",
                }
            except Exception as e:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_kaggle_bridge.py', 245, exc_info=True)

        # Méthode 2 : CLI kaggle en DETACHED
        DETACHED = 0x00000008
        cmd = [sys.executable, "-m", "kaggle", "datasets", "download", ref, "-p", str(dest_path)]
        if unzip:
            cmd.append("--unzip")

        try:
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=DETACHED,
                env={**os.environ, "KAGGLE_KEY": self._token, "KAGGLE_USERNAME": "user"},
            )
            return {
                "ok": True,
                "ref": ref,
                "dest": str(dest_path),
                "method": "cli_detached",
            }
        except Exception as e:
            return {"ok": False, "error": str(e)[:120]}

    def list_hackathon_write_ups(self, competition, track_ids=None, page_size=50, max_pages=20, transport=None,
                                 dormir=None) -> dict:
        """Write-ups d'un hackathon, toutes pages (jusqu'a max_pages), dedupliques par id. Page illisible ->
        complet=False : une liste partielle n'est JAMAIS presentee comme complete (inconnu != vide)."""
        vus, out, pages, jeton_page = set(), [], 0, ""
        while pages < max_pages:
            champs = {"competition_name": competition, "page_size": page_size}
            if track_ids:
                champs["hackathon_track_ids"] = list(track_ids)
            if jeton_page:
                champs["page_token"] = jeton_page
            res, err = _mcp_appel_enveloppe("list_hackathon_write_ups", champs, transport=transport, dormir=dormir)
            if err:
                return {"writeups": out, "pages": pages, "complet": False, "erreur": err}
            pages += 1
            res = res if isinstance(res, dict) else {}
            for w in res.get("writeUps") or res.get("write_ups") or res.get("writeups") or []:
                cle = w.get("id") if isinstance(w, dict) else None
                if cle is None or cle not in vus:
                    vus.add(cle)
                    out.append(w)
            jeton_page = res.get("nextPageToken") or res.get("next_page_token") or ""
            if not jeton_page:
                return {"writeups": out, "pages": pages, "complet": True, "erreur": None}
        return {"writeups": out, "pages": pages, "complet": False, "erreur": "max_pages atteint (%d)" % max_pages}

    def get_hackathon_write_up(self, writeup_id, competition=None, transport=None, dormir=None) -> dict:
        """Champs de la doc (ApiGetHackathonWriteUpRequest) : competition_name + hackathon_write_up_id."""
        champs = {"competition_name": competition or "", "hackathon_write_up_id": int(writeup_id)}
        res, err = _mcp_appel_enveloppe("get_hackathon_write_up", champs, transport=transport, dormir=dormir)
        return {"erreur": err} if err else (res if isinstance(res, dict) else {"resultat": res})

    def download_hackathon_write_ups(self, competition, transport=None, dormir=None) -> dict:
        """Tous les write-ups d'un hackathon en CSV, en UN appel (outil download_hackathon_write_ups)."""
        res, err = _mcp_appel_enveloppe("download_hackathon_write_ups", {"competition_name": competition},
                                        transport=transport, dormir=dormir)
        if err:
            return {"csv": None, "erreur": err}
        if isinstance(res, dict) and isinstance(res.get("texte"), str):
            return {"csv": res["texte"], "erreur": None}
        if isinstance(res, dict) and isinstance(res.get("csv"), str):
            return {"csv": res["csv"], "erreur": None}
        return {"csv": None, "erreur": "reponse sans CSV", "brut": res}

    # Lecture generique du MCP officiel (owner 02/12) : LISTE BLANCHE lecture seule. Tout outil qui ecrit chez Kaggle
    # (submit_*, create_*, save_*, upload_*, update_*, cancel_*, authorize) est refuse ici, sans appel.
    # download_ : tools/list mesure 02/12 (download_dataset, download_competition_data_file, download_notebook_output,
    # download_model_variation_version...) = lectures ; sans ce prefixe, elles passaient pour des ecritures gardees.
    PREFIXES_LECTURE = ("list_", "get_", "search_", "download_")
    OUTILS_LECTURE = ("download_hackathon_write_ups",)

    def appel_lecture(self, outil, champs=None, dossier=None, transport=None, dormir=None) -> dict:
        """Appelle un outil de LECTURE ; le resultat complet va dans un fichier (sandbox/workspace/kaggle/), seul un
        apercu de 600 car. est rendu : un CSV de 1000 write-ups ne doit pas remonter dans un contexte d'agent."""
        outil = str(outil or "")
        if outil == "tools/list":
            res, err = _mcp_appel("", {}, transport=transport, dormir=dormir, methode="tools/list")
            if err:
                return {"ok": False, "erreur": err}
            r = self._ecrire_resultat("tools_list", res, dossier)
            r["outils"] = [t.get("name") for t in (res or {}).get("tools") or [] if isinstance(t, dict)]
            return r
        if not (outil.startswith(self.PREFIXES_LECTURE) or outil in self.OUTILS_LECTURE):
            return {"ok": False, "erreur": "outil hors liste lecture seule : %r" % outil[:80]}
        res, err = _mcp_appel_enveloppe(outil, dict(champs or {}), transport=transport, dormir=dormir)
        if err:
            return {"ok": False, "erreur": err}
        return self._ecrire_resultat(outil, res, dossier)

    def appel_ecriture(self, outil, champs=None, confirme=False, dossier=None, transport=None, dormir=None) -> dict:
        """Outil MCP hors liste lecture (session notebook GPU, soumission, creation...). Owner 02/12 : ecriture GARDEE,
        `confirme` ne vient que de confirmer_owner (etat ACCEPTE) dans le handler du hub ; sans lui, rien ne part."""
        outil = str(outil or "")
        if not confirme:
            return {"ok": False, "erreur": "ecriture Kaggle sans confirmation owner : %r" % outil[:80]}
        champs = dict(champs or {})
        # Pilote bge-m3 02/12 : `text_depuis_fichier` -> `text` lu ICI (source de notebook de ~470 Ko, lot inclus),
        # jamais dans le contexte de l'agent ni dans la confirmation ; borne a l'espace Kaggle du depot.
        chemin = champs.pop("text_depuis_fichier", None)
        if chemin:
            base = Path(self.DOSSIER_KAGGLE).resolve()
            p = Path(str(chemin)).resolve()
            if base not in p.parents:
                return {"ok": False, "erreur": "text_depuis_fichier hors de %s" % base}
            champs["text"] = p.read_text(encoding="utf-8")
        res, err = _mcp_appel_enveloppe(outil, champs, transport=transport, dormir=dormir)
        if err:
            return {"ok": False, "erreur": err}
        return self._ecrire_resultat(outil, res, dossier)

    DOSSIER_KAGGLE = Path(__file__).resolve().parents[1] / "sandbox" / "workspace" / "kaggle"
    FONCTIONS_KAGGLEHUB = ("model_download", "dataset_download", "notebook_output_download", "competition_download")

    def kagglehub_telecharger(self, fonction, champs=None) -> dict:
        """kagglehub (owner 02/12) par le processus du hub : telechargements en cache seulement, `handle` requis,
        jeton du coffre pose le temps de l'appel. Fichiers laisses sur disque, seul le chemin remonte."""
        fonction = str(fonction or "")
        if fonction not in self.FONCTIONS_KAGGLEHUB:
            return {"ok": False, "erreur": "fonction kagglehub hors liste : %r" % fonction[:80]}
        champs = dict(champs or {})
        handle = str(champs.pop("handle", "") or "").strip()
        if not handle:
            return {"ok": False, "erreur": "handle requis"}
        try:
            import kagglehub
        except ImportError:
            return {"ok": False, "erreur": "kagglehub non installe dans l'environnement du hub"}
        jeton = _token()
        # Mesure 02/12 : le hub tourne en compte systeme, le cache par defaut tombait dans
        # C:\WINDOWS\system32\config\systemprofile\.cache ; il va dans l'espace Kaggle de Nokido (sauf KAGGLEHUB_CACHE pose).
        cache = os.environ.get("KAGGLEHUB_CACHE") or str(
            Path(__file__).resolve().parents[1] / "sandbox" / "workspace" / "kaggle" / "kagglehub")
        poses = {"KAGGLEHUB_CACHE": cache}
        if jeton:
            poses["KAGGLE_API_TOKEN"] = jeton
        avant = {k: os.environ.get(k) for k in poses}
        try:
            os.environ.update(poses)
            chemin = getattr(kagglehub, fonction)(handle, **champs)
        except Exception as e:  # noqa: BLE001
            msg = str(e).replace(jeton, "[jeton]") if jeton else str(e)
            return {"ok": False, "erreur": "%s : %s" % (type(e).__name__, msg[:300])}
        finally:
            for k, v in avant.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        p = Path(str(chemin))
        n = sum(1 for f in p.rglob("*") if f.is_file()) if p.is_dir() else int(p.is_file())
        return {"ok": True, "chemin": str(p), "fichiers": n, "erreur": None}

    def _ecrire_resultat(self, outil, res, dossier=None) -> dict:
        import time as _time
        base = Path(dossier) if dossier else Path(__file__).resolve().parents[1] / "sandbox" / "workspace" / "kaggle"
        base.mkdir(parents=True, exist_ok=True)
        if isinstance(res, dict) and set(res) == {"texte"}:
            contenu, ext = str(res["texte"]), "txt"
        else:
            contenu, ext = json.dumps(res, ensure_ascii=False, indent=1, default=str), "json"
        jeton = _token()
        if jeton:
            contenu = contenu.replace(jeton, "[jeton]")
        f = base / ("%s_%s.%s" % (outil, _time.strftime("%Y%m%d_%H%M%S"), ext))
        f.write_text(contenu, encoding="utf-8")
        return {"ok": True, "fichier": str(f), "taille": len(contenu), "apercu": contenu[:600], "erreur": None}

    def ingest_to_rag(self, ref: str, max_files: int = 20, domain: str = "kaggle") -> dict:
        """
        Télécharge un dataset et l'ingère dans le RAG principal.
        Filtre les fichiers .txt/.md/.py/.json.
        """
        dl = self.download_dataset(ref, force=not self._dev)
        if not dl.get("ok"):
            return dl

        # Trouver les fichiers textuels
        dest = Path(dl.get("dest", str(RAG_DIR)))
        text_files = []
        for ext in ("*.txt", "*.md", "*.py", "*.json", "*.csv"):
            text_files.extend(list(dest.rglob(ext))[:max_files])

        ingested = 0
        try:
            import sqlite3

            db = ROOT / "RAG" / "embeddings.db"
            conn = sqlite3.connect(str(db), timeout=10)
            conn.execute("PRAGMA journal_mode=WAL")
            for f in text_files[:max_files]:
                try:
                    # 2026-09-12 : `[:3000]` a la LECTURE jetait la fin de chaque
                    # fichier, et l'INSERT n'avait pas de clef primaire.
                    text = f.read_text(errors="replace")
                    source = f"kaggle/{ref}/{f.name}"
                    from nokido_agent.app.forge_db_path import ecrire_chunk  # type: ignore

                    if not ecrire_chunk(conn, source, domain, text).get("refuse"):
                        ingested += 1
                except Exception:
                    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_kaggle_bridge.py', 303, exc_info=True)
            conn.commit()
            conn.close()
        except Exception as e:
            return {"ok": False, "error": str(e)[:80]}

        return {
            "ok": True,
            "ref": ref,
            "ingested": ingested,
            "domain": domain,
        }


# ── Singleton ─────────────────────────────────────────────────────────────────

_bridge: Optional[KaggleBridge] = None


def get_bridge() -> KaggleBridge:
    """Get bridge."""
    global _bridge
    if _bridge is None:
        _bridge = KaggleBridge()
    return _bridge


def kaggle_status() -> dict:
    """Kaggle status."""
    b = get_bridge()
    return {
        "available": b.is_available(),
        "sdk_auth": b._sdk_ok,
        "dev_mode": _is_dev(),
        "token_prefix": _token()[:12] + "..." if _token() else "",
        "kaggle_json": str(Path.home() / ".kaggle" / "kaggle.json"),
        "kaggle_json_exists": (Path.home() / ".kaggle" / "kaggle.json").exists(),
    }
