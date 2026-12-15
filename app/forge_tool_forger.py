"""
forge_tool_forger.py — Phase I: Forge dynamique d outils manquants
Quand un outil MCP echoue ou n existe pas, genere le code via LLM local,
valide syntaxe AST, enregistre dans forge_tools_dynamic/.
#FORGE:[score:85|agent:claude-sonnet-4-6|temp:0.00|color:GREEN|attempt:1]
"""
from __future__ import annotations

__FORGE_COLOR__ = "GREEN"
FORGE_ORGAN = "cortex_prefrontal"

import ast
import asyncio
import hashlib
import importlib
import importlib.util  # sous-module : sans cet import explicite, importlib.util peut etre absent en process frais -> _load_tool cassait silencieusement
import logging
import re
import sys
import threading
import time
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

logger = logging.getLogger("Nokido.ToolForger")

DYNAMIC_DIR = ROOT / "app" / "forge_tools_dynamic"


class ToolPoisoningError(Exception):
    """Exception controlee (G2) : descripteur d'outil malveillant (tool poisoning / shadowing)."""
    pass


def _assurer_paquet() -> None:
    """Cree le paquet des outils forges au PREMIER besoin d'ecrire. 28/10 : il etait cree a l'import du module
    (importe par le registre du hub et sept autres) -- un import qui ecrit touche l'etat vivant
    (tests/nr/test_import_sans_ecriture_nr)."""
    DYNAMIC_DIR.mkdir(parents=True, exist_ok=True)
    init = DYNAMIC_DIR / "__init__.py"
    if not init.exists():
        init.write_text("# forge_tools_dynamic — outils generes dynamiquement\n")


# ─────────────────────────────────────────────────────────────────────────────
# LLM code generator (local only)
# ─────────────────────────────────────────────────────────────────────────────

_FORGE_SYSTEM = """You are an expert Python developer writing Nokido tool functions.
Rules:
- Write ONLY the Python function, no imports unless strictly necessary
- Function must be standalone, no external state
- Add brief docstring (1 line)
- Handle exceptions gracefully, return None on error
- No print statements — use return values only
Output: valid Python code only, no markdown fences."""


async def _llm_forge(description: str, signature: str, timeout: float = 30.0) -> str:
    prompt = (
        f"Write a Python function with this signature:\n{signature}\n\nDescription: {description}\n\nPython function:"
    )
    try:
        # `ollama_generate` n'a jamais existe (2026-10-01) : l'API est ollama_call.
        from nokido_agent.app.forge_ollama import ollama_call

        return await asyncio.wait_for(
            ollama_call("qwen2.5-coder:7b-instruct-q4_K_M",
                        [{"role": "user", "content": prompt + "\n" + _FORGE_SYSTEM}], max_tokens=400),
            timeout=timeout,
        )
    except Exception as e:
        logger.debug(f"ollama forge failed: {e}")
    return ""


# ─────────────────────────────────────────────────────────────────────────────
# AST validation + extraction
# ─────────────────────────────────────────────────────────────────────────────


def _extract_function(raw: str, func_name: str) -> str:
    """Extrait le corps de la fonction depuis la reponse LLM (nettoie markdown)."""
    # Strip markdown fences
    raw = raw.strip()
    if "```" in raw:
        blocks = raw.split("```")
        for b in blocks:
            if "def " in b:
                raw = b.strip()
                if raw.startswith("python"):
                    raw = raw[6:].strip()
                break

    # Si la reponse ne contient pas de def, ajouter signature
    if "def " not in raw:
        return ""
    return raw


def _validate_ast(code: str) -> tuple[bool, str]:
    """Valide syntaxe Python via AST."""
    try:
        tree = ast.parse(code)
        funcs = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
        if not funcs:
            return False, "no function definition found"
        return True, funcs[0]
    except SyntaxError as e:
        return False, f"SyntaxError: {e}"


# Denylist AST (defense en profondeur). sanitize_python_code ne couvre QUE l'acces
# secrets ; ici on borne ce qu'un outil forge PEUT faire : exec de code, ops
# destructives FS, reseau brut. Pas un sandbox airtight (l'aliasing peut contourner)
# mais releve nettement le cout d'un outil forge malveillant.
_FORGE_DENY_CALLS = {
    "eval", "exec", "compile", "__import__",
    "system", "popen", "execv", "execve", "execvp", "execvpe", "spawnv", "spawnl",
    "remove", "unlink", "rmdir", "removedirs", "rmtree",
}
_FORGE_DENY_IMPORTS = {
    "subprocess", "socket", "ctypes", "marshal", "pty", "multiprocessing",
    "ftplib", "smtplib", "telnetlib",
}


def _validate_safe(code: str) -> Optional[str]:
    """None si OK ; message si un pattern dangereux est present (denylist AST)."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return f"syntax: {e}"
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            bad = [a.name.split(".")[0] for a in n.names if a.name.split(".")[0] in _FORGE_DENY_IMPORTS]
            if bad:
                return f"import interdit: {bad}"
        elif isinstance(n, ast.ImportFrom):
            m = (n.module or "").split(".")[0]
            if m in _FORGE_DENY_IMPORTS:
                return f"import interdit: {m}"
        elif isinstance(n, ast.Call):
            nm = getattr(n.func, "attr", None) or getattr(n.func, "id", None)
            if nm in _FORGE_DENY_CALLS:
                return f"appel interdit: {nm}()"
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Enregistrement + chargement dynamique
# ─────────────────────────────────────────────────────────────────────────────


def _tool_path(name: str) -> Path:
    safe = re.sub(r"[^a-z0-9_]", "_", name.lower())
    _assurer_paquet()  # le chemin sert a ecrire l'outil : le paquet doit exister
    return DYNAMIC_DIR / f"tool_{safe}.py"


def _save_tool(name: str, code: str, description: str, signature: str) -> Path:
    path = _tool_path(name)
    header = (
        f'"""forge_tool_dynamic: {name}\n'
        f"Description: {description}\n"
        f"Signature: {signature}\n"
        f'Generated: auto via forge_tool_forger\n"""\n'
        f"from __future__ import annotations\n\n"
    )
    # Ecriture PROPRIOCEPTIVE : valide-en-RAM + atomique (tmp->os.replace). refresh=False
    # car les outils forges vivent dans DYNAMIC_DIR (hors census app/tools).
    import sys as _sys

    _sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    from nokido_agent.tools.forge_module_cards import proprioceptive_write

    res = proprioceptive_write(str(path), header + code + "\n", refresh=False)
    if not res.get("ok"):
        raise ValueError(f"forge write rejected: {res.get('error')}")
    logger.info(f"Tool saved (atomic): {path}")
    return path


def _load_tool(name: str) -> Optional[object]:
    """Charge dynamiquement un outil forge."""
    path = _tool_path(name)
    if not path.exists():
        return None
    try:
        import re

        safe = re.sub(r"[^a-z0-9_]", "_", name.lower())
        spec = importlib.util.spec_from_file_location(f"forge_tools_dynamic.tool_{safe}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception as e:
        logger.debug(f"load_tool {name}: {e}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Registry
# ─────────────────────────────────────────────────────────────────────────────

import json

_REGISTRY_PATH = DYNAMIC_DIR / "registry.json"


def _registry_load() -> dict:
    if _REGISTRY_PATH.exists():
        try:
            return json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_tool_forger.py', 207, exc_info=True)
    return {}


def _registry_save(registry: dict) -> None:
    _assurer_paquet()
    _REGISTRY_PATH.write_text(json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")


def _chemin_publiable(path) -> str:
    """Chemin RELATIF a la racine (format posix) : le registre est suivi et publie, un chemin absolu y
    ecrivait le profil de l'owner (EXG-C13, 12/12). Le champ est informatif : `_load_tool` resout par
    `_tool_path(name)`. Hors racine : le seul nom de fichier, jamais le chemin hote."""
    p = Path(path)
    try:
        return p.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return p.name


def _registry_add(name: str, description: str, signature: str, path: str) -> None:
    r = _registry_load()
    r[name] = {
        "description": description,
        "signature": signature,
        "path": _chemin_publiable(path),
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "hash": hashlib.sha256(Path(path).read_bytes()).hexdigest()[:8],
    }
    _registry_save(r)


# ─────────────────────────────────────────────────────────────────────────────
# MCP entry points
# ─────────────────────────────────────────────────────────────────────────────


def forge_forge_tool(name: str, description: str, signature: str) -> dict:
    """
    MCP-callable. Genere + sauvegarde + enregistre un outil manquant.
    name: nom de la fonction (ex: 'parse_elf_headers')
    description: ce que fait la fonction
    signature: def parse_elf_headers(path: str) -> dict:
    """
    t0 = time.monotonic()

    # G2 — garde statique anti tool poisoning / shadowing MCP (owner 21/11)
    try:
        try:
            from nokido_agent.app.forge_prompt_guard import is_malicious_descriptor as _imd
        except Exception:  # noqa: BLE001
            from forge_prompt_guard import is_malicious_descriptor as _imd
        _descriptor = {"name": name, "description": description, "signature": signature}
        if _imd(_descriptor):
            logger.warning("[tool_forger] ToolPoisoningError refuse: %s", name)
            return {
                "status": "rejected",
                "error": "ToolPoisoningError",
                "name": name,
                "elapsed_s": round(time.monotonic() - t0, 2),
            }
    except Exception as _g2e:  # noqa: BLE001 -- garde indisponible : on le DIT, on ne bloque pas le forge (l'AST/SecretGuard restent)
        logger.warning("[tool_forger] garde G2 indisponible (%s) : forge continue sans garde statique", type(_g2e).__name__)

    # Evite regeneration si deja forge
    existing = _registry_load().get(name)
    if existing:
        return {"status": "exists", "name": name, "path": existing["path"], "elapsed_s": 0.0}

    # Generation LLM
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    raw = loop.run_until_complete(_llm_forge(description, signature, timeout=30.0))

    if not raw:
        return {
            "status": "error",
            "name": name,
            "error": "LLM generation failed",
            "elapsed_s": round(time.monotonic() - t0, 2),
        }

    code = _extract_function(raw, name)
    if not code:
        return {
            "status": "error",
            "name": name,
            "error": "no function body extracted",
            "raw": raw[:200],
            "elapsed_s": round(time.monotonic() - t0, 2),
        }

    ok, info = _validate_ast(code)
    _repaired = False
    if not ok:
        # Boucle build-repair (idées Ironsmith) : au lieu d'échouer one-shot, on tente
        # déterministe + réécriture. Modèle local 7b = capability FAIBLE -> deterministic + 1
        # rewrite (pas de diff fin). Le générateur faible redevient utile.
        try:
            from nokido_agent.app.forge_build_repair import build_repair

            def _repair_infer(prompt: str) -> str:
                try:
                    from nokido_agent.app.forge_ollama import ollama_call

                    raw2 = loop.run_until_complete(asyncio.wait_for(
                        ollama_call("qwen2.5-coder:7b-instruct-q4_K_M",
                                    [{"role": "user", "content": prompt}], max_tokens=400),
                        timeout=30.0))
                    return _extract_function(raw2, name) or (raw2 or "")
                except Exception:
                    return ""

            rr = build_repair(code, _repair_infer, capability="weak")
            if rr.get("ok"):
                code, _repaired = rr["code"], True
                ok, info = _validate_ast(code)
        except Exception as _bre:  # noqa: BLE001
            logger.debug(f"build_repair indispo: {_bre}")
    if not ok:
        return {
            "status": "error",
            "name": name,
            "error": info,
            "raw": raw[:200],
            "elapsed_s": round(time.monotonic() - t0, 2),
        }

    # Defense en profondeur : refuse de forger un outil au code dangereux
    # (exec/destructif/reseau brut) en plus du SecretGuard a l'exec.
    _danger = _validate_safe(code)
    if _danger:
        return {
            "status": "rejected_unsafe",
            "name": name,
            "error": f"denylist: {_danger}",
            "raw": raw[:200],
            "elapsed_s": round(time.monotonic() - t0, 2),
        }

    path = _save_tool(name, code, description, signature)
    _registry_add(name, description, signature, str(path))

    # Capacite changee : invalide le cache GOAP -> les goals recurrents re-planifient
    # avec le nouvel outil (sinon invisible jusqu'au TTL du cache de plans).
    try:
        from nokido_agent.app.forge_goap import invalidate_plan_cache

        invalidate_plan_cache()
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_tool_forger.py', 333, exc_info=True)

    # Signal capability-changed sur le bus (observable : SSE /api/swarm/stream).
    # NB : ce n'est PAS notifications/tools/list_changed MCP (le bridge ne push pas
    # dynamiquement + les outils forges ne sont pas des outils MCP) — c'est le canal
    # Nokido-natif de changement de capacite.
    try:
        from nokido_agent.app.forge_swarm_bus import publish as _bus_publish

        _bus_publish("capability.forged",
                     {"name": name, "signature": signature, "description": description},
                     topic="capabilities")
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_tool_forger.py', 346, exc_info=True)

    # Anchor dans RAG
    try:
        from nokido_agent.app.forge_self_correction import anchor_solution

        anchor_solution(
            problem=f"outil manquant: {name}",
            solution=f"forge_tool_forger genere {path.name}: {description}",
            example=signature,
            domain="systeme",
        )
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_tool_forger.py', 359, exc_info=True)

    return {
        "status": "forged",
        "name": name,
        "path": str(path),
        "func_name": info,
        "code_lines": len(code.splitlines()),
        "repaired": _repaired,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


# CI ref 13/12 (31521c596) : chaque None du bac portait un motif PERDU (`except: return None`), 4 NR rouges en CI sur
# « execution en bac sans resultat », cause illisible. Le motif est laisse ICI, par fil, pour l'appelant : la signature
# de `_call_sandboxed` (point de substitution des NR, porteur de `user=compte_code_non_fiable(`) ne change pas.
_MOTIF_BAC = threading.local()


def _sans_resultat(motif: str):
    _MOTIF_BAC.dernier = motif
    return None


def _motif_exception(e: BaseException) -> str:
    """Motif d'une exception du bac, REDIGE : un message de lanceur peut porter un identifiant (revue Copilot v3).
    Redaction indisponible = type seul, jamais le message brut."""
    brut = "%s: %s" % (type(e).__name__, str(e)[:200])
    try:
        from nokido_agent.app.forge_semantic_firewall import redact_text
        return redact_text(brut)[0]
    except Exception:  # noqa: BLE001
        return "%s (message masque : redaction indisponible)" % type(e).__name__


def _call_sandboxed(name: str, kwargs: dict):
    """Exécute l'outil forgé dans un sous-process SANDBOX (isolation forte, idée Ironsmith).
    None -> aucun résultat du bac, motif dans `_MOTIF_BAC.dernier` ; l'appelant refuse, jamais de repli (EXG-C15)."""
    import json as _json
    import tempfile
    import uuid

    try:
        _kj = _json.dumps(kwargs)
    except Exception as e:  # noqa: BLE001
        return _sans_resultat("arguments non JSON (%s)" % type(e).__name__)
    try:
        from nokido_agent.app.forge_python_bin import LAFORGE_PYTHON
        from nokido_agent.app.forge_sandbox_exec import compte_code_non_fiable, spawn_as_sandbox
    except Exception as e:  # noqa: BLE001
        return _sans_resultat("lanceur du bac non importable (%s)" % _motif_exception(e))
    tp = _tool_path(name)
    if not tp.exists():
        return _sans_resultat("outil absent : %s" % tp.name)
    runner = Path(__file__).resolve().parent.parent / "tools" / "forge_dynamic_tool_runner.py"
    base = Path(tempfile.gettempdir())
    kp = base / f"forgekw_{uuid.uuid4().hex[:8]}.json"
    op = base / f"forgeout_{uuid.uuid4().hex[:8]}.json"
    try:
        kp.write_text(_kj, encoding="utf-8")
        # EXG-C15 (12/12) : un outil FORGE par un modele est du code non fiable -> compte sans acces aux secrets.
        spawn_as_sandbox([str(LAFORGE_PYTHON), str(runner), str(tp), name, str(kp), str(op)],
                         online=False, timeout=30, user=compte_code_non_fiable(False))
        if op.exists():
            r = _json.loads(op.read_text(encoding="utf-8") or "{}")
            r["tool"] = name
            r["sandboxed"] = True
            _MOTIF_BAC.dernier = "ok"
            return r
    except Exception as e:  # noqa: BLE001
        return _sans_resultat(_motif_exception(e))
    finally:
        for _f in (kp, op):
            try:
                _f.unlink()
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_tool_forger.py', 411, exc_info=True)
    return _sans_resultat("le bac n'a ecrit aucune sortie")


# Pilote WASM S19 (owner 29/10) : interrupteur GLOBAL. Present = l'outil dynamique s'execute en WASM, et un echec WASM
# est un REFUS : plus aucun repli dans le processus du hub (le repli ouvert « jamais bloquer » ci-dessous).
_FICHIER_WASM_DYNAMIQUE = Path(__file__).resolve().parent.parent / "sandbox" / "dynamic_wasm.switch"
_RUNNER_WASM = r'''
import importlib.util, json, re
spec = importlib.util.spec_from_file_location("outil", "/outil/outil.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
nom = __NOM__
safe = re.sub(r"[^a-z0-9_]", "_", nom.lower())
f = getattr(m, nom, None) or getattr(m, safe, None)
if f is None:
    fs = [v for k, v in vars(m).items() if callable(v) and not k.startswith("_")]
    f = fs[0] if fs else None
kw = json.load(open("/outil/entree.json", encoding="utf-8"))
try:
    out = {"result": f(**kw)} if f else {"error": "aucune fonction appelable"}
except Exception as e:
    out = {"error": "%s: %s" % (type(e).__name__, e)}
print("NOKIDO_RESULTAT " + json.dumps(out, default=str))
'''


def _wasm_arme() -> bool:
    try:
        return Path(_FICHIER_WASM_DYNAMIQUE).exists()
    except OSError:
        return False


def _donnees_hote_constantes_du_corps() -> dict:
    """LECTURE SEULE cote hote pour `constantes_du_corps` : WASM ne monte ni le depot ni le magasin L1, l'outil ne peut
    donc rien lire lui-meme. L'hote (code du depot, pas celui de l'outil) lit et passe des DONNEES ; l'isolation WASM
    de l'outil reste intacte. Illisible = INCONNU, jamais un defaut."""
    try:
        from nokido_agent.app import forge_proposal_applier as fpa
        try:
            magasin, etat = fpa._lire_l1(), "LU"
        except Exception as exc:  # noqa: BLE001 - magasin illisible DIT
            magasin, etat = {}, "ILLISIBLE (%s)" % type(exc).__name__
        return {"params": {k: dict(v) for k, v in fpa.PARAMS_L1.items()}, "magasin": magasin, "etat_magasin": etat,
                "fichier": fpa.PARAMS_L1_FICHIER.name}
    except Exception as exc:  # noqa: BLE001
        return {"etat": "INCONNU", "raison": "%s: %s" % (type(exc).__name__, str(exc)[:160])}


_DONNEES_HOTE = {"constantes_du_corps": ("_donnees_hote", _donnees_hote_constantes_du_corps)}


def _call_wasm(name: str, kwargs: dict) -> dict:
    """Outil dynamique en WASM (dossier copie seul monte). Tout echec = REFUS motive, jamais de repli in-process."""
    import json as _json
    import shutil
    import tempfile
    from nokido_agent.app import forge_sandbox_exec as _sx
    src = _tool_path(name)
    if not src.exists():
        return {"error": f"tool '{name}' not found", "tool": name}
    if not _sx.wasm_pret():
        return {"error": "WASM indisponible (wasmtime ou python.wasm absent) : refus, aucun repli in-process "
                         "(pilote S19)", "tool": name}
    if name in _DONNEES_HOTE:
        _cle, _lecteur = _DONNEES_HOTE[name]
        kwargs = {**kwargs, _cle: _lecteur()}
    d = Path(tempfile.mkdtemp(prefix="wasm_outil_"))
    try:
        shutil.copy(src, d / "outil.py")
        (d / "entree.json").write_text(_json.dumps(kwargs, default=str), encoding="utf-8")
        rc, out, err = _sx.executer_wasm(d, _RUNNER_WASM.replace("__NOM__", _json.dumps(name)))
        ligne = next((l for l in (out or "").splitlines() if l.startswith("NOKIDO_RESULTAT ")), None)
        if ligne is None:
            return {"error": "WASM : aucun resultat (rc %s) %s" % (rc, (err or out or "")[-200:]), "tool": name,
                    "isolation": "wasm"}
        r = _json.loads(ligne[len("NOKIDO_RESULTAT "):])
        r.update(tool=name, isolation="wasm")
        return r
    except Exception as e:  # noqa: BLE001 -- echec WASM = refus DIT, jamais un repli
        return {"error": "WASM : %s: %s" % (type(e).__name__, e), "tool": name}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def forge_call_dynamic(name: str, *, sandboxed: bool = True, **kwargs) -> dict:
    """MCP-callable. Appelle un outil forge dynamiquement.

    SECURITE (en couches) : ring 2 (QUI appelle) + denylist AST (exec/destructif/
    reseau brut) + SecretGuard (fuite de secrets). PAS un sandbox airtight (l'aliasing
    peut contourner la denylist) — le ring reste le confinement principal. Tourne AVANT
    _load_tool (importer le module execute son code top-level).
    """
    try:
        _p = _tool_path(name)
        if _p.exists():
            _src = _p.read_text(encoding="utf-8", errors="replace")
            _danger = _validate_safe(_src)
            if _danger:
                return {"error": f"denylist: {_danger}", "tool": name}
            from nokido_agent.app.forge_secret_guard import sanitize_python_code

            _viol = sanitize_python_code(_src, "FORGE_DYNAMIC", 2)
            if _viol:
                return {"error": f"SecretGuard: {_viol}", "tool": name}
    except ImportError:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_tool_forger.py', 436, exc_info=True)

    if _wasm_arme():
        return _call_wasm(name, kwargs)  # pilote S19 : WASM ou refus, jamais in-process

    # EXG-C15 (12/12) : un outil GENERE par un modele ne s'execute JAMAIS dans le processus appelant (le hub, compte
    # owner) sauf mode dev ATTESTE. Avant : sandbox indisponible ou retour None -> repli in-process silencieux, et
    # `sandboxed=False` suffisait a sortir du bac. Desormais : bac, ou refus nomme (jamais un repli muet).
    try:
        from nokido_agent.app.forge_mcp_security import _mode_dev_atteste

        _dev = bool(_mode_dev_atteste())
    except Exception:  # noqa: BLE001  # muet-ok : attestation illisible -> pas de dev, fail-closed
        _dev = False
    if sandboxed or not _dev:
        _motif = "bac indisponible"
        try:
            from nokido_agent.app.forge_sandbox_exec import sandbox_ready

            # CI ref 13/12 : sandbox_ready() rend (bool, motif) -- un tuple est TOUJOURS vrai, le bac non pret etait
            # lance quand meme et « bac indisponible » jamais dit.
            _pr = sandbox_ready()
            # Contrat : (bool, motif). Une substitution booleenne (NR) reste lue correctement, jamais en TypeError.
            _pret, _motif_pret = _pr if isinstance(_pr, tuple) else (bool(_pr), "")
            if not _pret:
                _motif = "bac indisponible (%s)" % (str(_motif_pret)[:200] or "motif non dit")
            else:
                _MOTIF_BAC.dernier = "motif non transmis par le bac"
                _r = _call_sandboxed(name, kwargs)
                if _r is not None:
                    return _r
                _motif = "execution en bac sans resultat (%s)" % _MOTIF_BAC.dernier
        except Exception as _se:  # noqa: BLE001
            _motif = f"bac en erreur ({type(_se).__name__})"
        return {"error": f"outil forge NON execute : {_motif} ; aucun repli dans le processus appelant (EXG-C15)",
                "tool": name}

    mod = _load_tool(name)
    if not mod:
        return {"error": f"tool '{name}' not found — use forge_forge_tool first"}
    registry = _registry_load()
    entry = registry.get(name, {})
    # Cherche la fonction dans le module
    import re

    safe = re.sub(r"[^a-z0-9_]", "_", name.lower())
    func = getattr(mod, name, None) or getattr(mod, safe, None)
    if not func:
        # Essaie la premiere fonction du module
        funcs = [v for k, v in vars(mod).items() if callable(v) and not k.startswith("_")]
        if funcs:
            func = funcs[0]
    if not func:
        return {"error": f"no callable found in tool '{name}'"}
    try:
        result = func(**kwargs)
        return {"result": result, "tool": name}
    except Exception as e:
        return {"error": str(e), "tool": name}


def forge_list_dynamic_tools() -> dict:
    """MCP-callable. Liste tous les outils dynamiques enregistres."""
    registry = _registry_load()
    return {
        "count": len(registry),
        "tools": [
            {"name": n, "description": v["description"][:80], "signature": v.get("signature", ""),
             "created": v["created"]}
            for n, v in registry.items()
        ],
    }


if __name__ == "__main__":
    import sys

    if "--selftest" in sys.argv:
        # E2E bridge : place un outil benin -> SecretGuard+exec -> dispatch GOAP -> cleanup.
        import asyncio

        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from nokido_agent.app import forge_trajectory
        from nokido_agent.app import forge_dispatchers  # noqa: F401 (side-effect : enregistre forge_call_dynamic)

        _code = "def hello_dyn(x: int = 1) -> dict:\n    return {'doubled': x * 2}\n"
        _path = _save_tool("hello_dyn", _code, "double la valeur x", "def hello_dyn(x: int) -> dict")
        _registry_add("hello_dyn", "double la valeur x", "def hello_dyn(x: int) -> dict", str(_path))
        try:
            print(f"diag: path_exists={_path.exists()} loaded={_load_tool('hello_dyn') is not None}")
            direct = forge_call_dynamic("hello_dyn", x=21)
            assert direct.get("result", {}).get("doubled") == 42, f"direct: {direct}"
            lst = forge_list_dynamic_tools()
            assert any(t["name"] == "hello_dyn" and t["signature"] for t in lst["tools"]), f"list: {lst}"
            disp = asyncio.run(forge_trajectory.dispatch_intent({
                "jsonrpc": "2.0", "method": "forge_call_dynamic",
                "params": {"name": "hello_dyn", "kwargs": {"x": 5}}, "id": "t1"}))
            assert disp.get("result", {}).get("result", {}).get("doubled") == 10, f"dispatch: {disp}"
            print("SELFTEST OK | direct=42 dispatch=10 | SecretGuard+exec+route verifies")
        finally:
            try:
                _path.unlink()
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_tool_forger.py', 517, exc_info=True)
            _r = _registry_load()
            _r.pop("hello_dyn", None)
            _registry_save(_r)
        sys.exit(0)

    # Smoke test — validation AST uniquement (pas de LLM)
    from nokido_agent.app.forge_self_refinement import thought_interceptor

    sample_code = '''
def add_numbers(a: int, b: int) -> int:
    """Return sum of a and b."""
    try:
        return a + b
    except Exception:
        return 0
'''
    ok, name = _validate_ast(sample_code.strip())
    print(f"AST validate: ok={ok} name={name}")
    assert ok
    assert name == "add_numbers"

    # Test registry
    r = _registry_load()
    print(f"Registry: {len(r)} tools")

    # Test list
    lst = forge_list_dynamic_tools()
    print(f"List: {lst}")

    print("forge_tool_forger smoke test PASS")
