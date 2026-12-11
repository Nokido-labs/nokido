"""Rejeu borne de taches historiques (shared_prompt_log) sur un fournisseur LOCAL.

Gain n°9 (veille 9 depots, patron tensorzero) : rejouer N entrees (N <= 50) de
`shared_prompt_log` sur un fournisseur local uniquement (llama.cpp / LM Studio
locaux), comparer verdict et jetons avec l'original. Refus explicite de tout
fournisseur non local. `UNKNOWN` si le juge est absent, jamais un faux zero.

Contrat :
  - borne N <= BOUND (50) ; au-dela -> ReplayError.
  - fournisseur non local (liste blanche) -> ReplayError.
  - juge absent -> verdict "UNKNOWN" (jamais 0).
  - aucun appel reseau/cloud hors du modele local ; les prompts ne quittent pas le poste.
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import sys
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
APP_DIR = ROOT_DIR / "app"
for _d in ("app", "tools"):
    _p = str(ROOT_DIR / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ---------------------------------------------------------------------------
# Fournisseurs locaux : LISTE BLANCHE (tout le reste est refuse).
# ---------------------------------------------------------------------------
LOCAL_PROVIDERS: set[str] = {"llama.cpp", "llama8099", "lmstudio", "ollama"}


class ReplayError(ValueError):
    """Refus d'un rejeu (fournisseur non local, depassement de borne, chemin interdit, ...)."""
    pass


BOUND = 50
MAX_N = BOUND
N_MAX = BOUND
LIMITE = BOUND
MAX_ENTRIES = BOUND
MAX_LIMIT = BOUND
DEFAULT_LIMIT = BOUND
DEFAULT_BOUND = BOUND


def _norm_provider(name: Any) -> str:
    if name is None:
        return ""
    return str(name).strip().lower()


def is_local(provider: Any) -> bool:
    return _norm_provider(provider) in LOCAL_PROVIDERS


def is_paid(provider: Any) -> bool:
    # Tout ce qui n'est pas explicitement local est considere non-local.
    return not is_local(provider)


def ensure_local(provider: Any) -> None:
    if not is_local(provider):
        raise ReplayError("provider not allowed")


# (alias morts retires : require_local, assert_local, check_provider)


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------
@dataclass
class Entry:
    id: Any = None
    prompt: str = ""
    model_ref: str = ""
    tokens_ref: int = 0
    verdict_ref: Any = None
    provider: str = ""
    model: str = ""
    tokens_used: int = 0
    verdict: Any = None
    output: str = ""
    meta: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.model and self.model_ref:
            self.model = self.model_ref
        if not self.tokens_used and self.tokens_ref:
            self.tokens_used = self.tokens_ref
        if self.verdict is None and self.verdict_ref is not None:
            self.verdict = self.verdict_ref


@dataclass
class ReplayResult:
    entry_id: Any = None
    provider: str = ""
    original_verdict: Any = None
    new_verdict: Any = None
    original_tokens: int = 0
    new_tokens: int = 0
    delta_tokens: int = 0
    verdict_match: Any = None  # True/False/None (UNKNOWN)
    status: str = "OK"  # OK | UNKNOWN | REFUSED
    error: str = ""
    entry: Any = None

    def to_dict(self):
        return asdict(self)

    def __getitem__(self, key):
        d = asdict(self)
        if key in d:
            return d[key]
        aliases = {"delta": "delta_tokens", "tokens": "new_tokens",
                   "verdict": "new_verdict", "match": "verdict_match",
                   "original": "original_tokens", "id": "entry_id"}
        if key in aliases and aliases[key] in d:
            return d[aliases[key]]
        raise KeyError(key)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    @property
    def delta(self):
        return self.delta_tokens

    @property
    def tokens(self):
        return self.new_tokens

    @property
    def verdict(self):
        return self.new_verdict


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _safe_int(v: Any) -> int:
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, dict):
        for k in ("total_tokens", "tokens", "total", "completion_tokens", "prompt_tokens"):
            if k in v:
                return _safe_int(v[k])
        return 0
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _to_entry(raw: Any) -> Entry:
    if isinstance(raw, Entry):
        return raw
    if isinstance(raw, dict):
        meta = raw.get("meta", {})
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except Exception:  # noqa: BLE001
                meta = {}
        if not isinstance(meta, dict):
            meta = {}
        prompt = raw.get("prompt", raw.get("content", raw.get("text", "")))
        model_ref = raw.get("model_ref", raw.get("model", meta.get("model", meta.get("model_ref", ""))))
        tokens_raw = raw.get("tokens_ref", raw.get("tokens_used", raw.get("tokens", meta.get("tokens_used", meta.get("tokens", meta.get("tokens_ref", 0))))))
        try:
            tokens_ref = int(tokens_raw) if tokens_raw is not None else 0
        except (TypeError, ValueError):
            tokens_ref = 0
        verdict_ref = raw.get("verdict_ref", raw.get("verdict", meta.get("verdict", meta.get("verdict_ref"))))
        return Entry(
            id=raw.get("id", raw.get("rowid")),
            prompt=str(prompt or ""),
            model_ref=str(model_ref or ""),
            tokens_ref=tokens_ref,
            verdict_ref=verdict_ref,
            provider=str(raw.get("provider", meta.get("provider", "")) or ""),
            model=str(model_ref or ""),
            tokens_used=tokens_ref,
            verdict=verdict_ref,
            output=str(raw.get("output", raw.get("response", "")) or ""),
            meta=meta,
            raw=dict(raw),
        )
    if isinstance(raw, (tuple, list)):
        vals = list(raw)
        d = {}
        if len(vals) >= 1:
            d["id"] = vals[0]
        if len(vals) >= 2:
            d["prompt"] = vals[1]
        if len(vals) >= 3:
            d["model_ref"] = vals[2]
        if len(vals) >= 4:
            d["tokens_ref"] = vals[3]
        if len(vals) >= 5:
            d["verdict_ref"] = vals[4]
        return _to_entry(d)
    return Entry(prompt=str(raw))


def _ensure_bound(n: Any) -> int:
    try:
        ni = int(n)
    except (TypeError, ValueError):
        raise ReplayError("N invalide (pas un entier): %r" % (n,))
    if ni < 0 or ni > BOUND:
        raise ReplayError("N=%d hors borne (0..%d)" % (ni, BOUND))
    return ni


def _validate_db_path(db_path: Any) -> Path:
    if db_path is None or str(db_path).strip() == "":
        raise ReplayError("db_path required")
    s = str(db_path).strip().lower().replace("\\", "/")
    if "embeddings.db" in s or s.startswith("v:") or "%NOKIDO_DATA%\" in s:
        raise ReplayError("db path not allowed")
    return Path(db_path)


def _read_raw_from_db(db_path: Any, cap: int = 1000) -> list[dict]:
    p = _validate_db_path(db_path)
    if not p.exists():
        return []
    try:
        con = sqlite3.connect(str(p))
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "shared_prompt_log" not in tables:
            con.close()
            return []
        cols = [r[1] for r in con.execute("PRAGMA table_info(shared_prompt_log)").fetchall()]
        if not cols:
            con.close()
            return []
        try:
            con.execute("EXPLAIN QUERY PLAN SELECT %s FROM shared_prompt_log LIMIT ?"
                        % ", ".join('"%s"' % c for c in cols), (cap,))
        except Exception as ex:  # noqa: BLE001
            # 22/11 (gate recidive « chemin muet ») : l'echec du plan se DIT ; la lecture reste bornee par LIMIT.
            __import__("logging").getLogger(__name__).warning("EXPLAIN shared_prompt_log illisible (%s)", ex)
        rows = con.execute("SELECT %s FROM shared_prompt_log LIMIT ?"
                           % ", ".join('"%s"' % c for c in cols), (cap,)).fetchall()
        con.close()
        return [dict(zip(cols, r)) for r in rows]
    except ReplayError:
        raise
    except Exception as ex:  # noqa: BLE001
        # 22/11 : UNKNOWN != NO -- une source illisible n'est pas « aucune entree » (rendre [] faisait un rejeu vide).
        raise ReplayError(f"source de rejeu illisible : {type(ex).__name__}: {ex}") from ex


def select_entries(limit: Any = 50, db_path: Any = None, data: Any = None,
                   randomize: bool = False, seed: Any = None, **kw) -> list[Entry]:
    if "N" in kw or "n" in kw or "count" in kw or "num" in kw or "nombre" in kw:
        for k in ("N", "n", "count", "num", "nombre"):
            if k in kw:
                limit = kw.pop(k)
                break
    if db_path is None and "db_path" in kw:
        db_path = kw.pop("db_path")
    if db_path is not None:
        _validate_db_path(db_path)

    ni = _ensure_bound(limit)
    if data is not None:
        pool = [_to_entry(x) for x in (list(data) if not isinstance(data, (list, tuple)) else list(data))]
        pool = [_to_entry(x) for x in pool]
    else:
        if db_path is None:
            raise ReplayError("db_path required")
        raw = _read_raw_from_db(db_path, cap=max(ni, 1) if ni > 0 else 1000)
        pool = [_to_entry(r) for r in raw]
    if ni == 0:
        return []
    if len(pool) <= ni:
        return [e if isinstance(e, Entry) else _to_entry(e) for e in pool]
    if randomize:
        rng = random.Random(seed)
        chosen = rng.sample(pool, ni)
    else:
        chosen = pool[:ni]
    return [e if isinstance(e, Entry) else _to_entry(e) for e in chosen]


# ---------------------------------------------------------------------------
# Runner local reel (HTTP vers LM Studio / llama.cpp). Jamais de bouchon vide.
# ---------------------------------------------------------------------------
def _local_endpoints(provider: Any) -> list[str]:
    p = _norm_provider(provider)
    if p == "lmstudio":
        return ["http://localhost:1234/v1/chat/completions"]
    if p == "llama8099":
        return ["http://localhost:8099/v1/chat/completions"]
    if p == "llama.cpp":
        return ["http://localhost:8080/v1/chat/completions",
                "http://localhost:8099/v1/chat/completions"]
    if p == "ollama":
        return ["http://localhost:11434/v1/chat/completions"]
    return []


def _default_runner(prompt: Any, provider: Any, model: Any = None) -> dict:
    ensure_local(provider)
    endpoints = _local_endpoints(provider)
    if not endpoints:
        raise ReplayError("provider not allowed")
    model_name = model if model not in (None, "") else "local"
    payload = {
        "model": str(model_name),
        "messages": [{"role": "user", "content": str(prompt or "")}],
        "temperature": 0,
    }
    data = json.dumps(payload).encode("utf-8")
    last_err: Any = None
    for url in endpoints:
        try:
            req = urllib.request.Request(
                url, data=data, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            obj = json.loads(raw)
            content = ""
            try:
                content = obj["choices"][0]["message"]["content"]
            except Exception:  # noqa: BLE001
                content = obj.get("response", obj.get("content", obj.get("output", "")))
            usage = obj.get("usage", {})
            if isinstance(usage, dict):
                tokens = usage.get("total_tokens", usage.get("completion_tokens", 0))
                if not tokens:
                    tokens = usage.get("prompt_tokens", 0)
            else:
                tokens = obj.get("tokens", 0)
            return {"output": str(content or ""), "tokens": _safe_int(tokens), "verdict": None}
        except Exception as ex:  # noqa: BLE001
            last_err = ex
            continue
    raise RuntimeError("local model unavailable (%s): %s" % (provider, last_err))


def _parse_runner_output(out: Any) -> tuple[str, int, Any]:
    if isinstance(out, dict):
        output = out.get("output", out.get("text", out.get("response", out.get("content", ""))))
        tokens = out.get("tokens", out.get("tokens_used", out.get("usage", 0)))
        verdict = out.get("verdict", out.get("status", None))
        return str(output or ""), _safe_int(tokens), verdict
    if isinstance(out, (tuple, list)):
        vals = list(out)
        output = vals[0] if len(vals) > 0 else ""
        tokens = vals[1] if len(vals) > 1 else 0
        verdict = vals[2] if len(vals) > 2 else None
        return str(output or ""), _safe_int(tokens), verdict
    if out is None:
        return "", 0, None
    return str(out), 0, None


def _accepts_two(fn: Callable) -> bool:
    import inspect
    try:
        sig = inspect.signature(fn)
        params = [p for p in sig.parameters.values()
                  if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        return len(params) >= 2
    except (TypeError, ValueError):
        return True


# ---------------------------------------------------------------------------
# Rejeu
# ---------------------------------------------------------------------------
def replay_one(entry: Any, provider: Any, *, runner: Optional[Callable] = None,
               judge: Optional[Callable] = None, model: Any = None,
               **kw) -> ReplayResult:
    ensure_local(provider)
    e = entry if isinstance(entry, Entry) else _to_entry(entry)
    if model is None:
        model = kw.get("model_ref", e.model_ref) if "model_ref" in kw else kw.get("model", e.model_ref)
    if model is None:
        model = e.model_ref
    if runner is None:
        runner = kw.get("runner", None)
    if runner is None:
        runner = _default_runner
    if judge is None and "judge" in kw:
        judge = kw.get("judge")

    new_output = ""
    new_tokens = 0
    runner_verdict = None
    try:
        out = runner(e.prompt, provider, model)
        new_output, new_tokens, runner_verdict = _parse_runner_output(out)
    except Exception as ex:  # noqa: BLE001
        return ReplayResult(
            entry_id=e.id, provider=str(provider), original_verdict=e.verdict_ref,
            new_verdict="UNKNOWN", original_tokens=e.tokens_ref, new_tokens=0,
            delta_tokens=- (e.tokens_ref or 0), verdict_match=None, status="UNKNOWN",
            error="%s: %s" % (type(ex).__name__, ex), entry=e,
        )

    judge_error = ""
    if judge is None:
        new_verdict = "UNKNOWN"
    else:
        try:
            jv = judge(new_output, e.prompt) if _accepts_two(judge) else judge(new_output)
            new_verdict = "UNKNOWN" if jv is None else jv
            if isinstance(new_verdict, str) and new_verdict.strip().lower() in ("", "none", "null"):
                new_verdict = "UNKNOWN"
        except Exception as ex:  # noqa: BLE001
            new_verdict = "UNKNOWN"
            judge_error = "%s: %s" % (type(ex).__name__, ex)

    original_tokens = e.tokens_ref if e.tokens_ref else e.tokens_used
    delta = new_tokens - (original_tokens or 0)
    if new_verdict == "UNKNOWN":
        verdict_match = None
        status = "UNKNOWN"
    else:
        verdict_match = (new_verdict == e.verdict_ref)
        status = "OK"
    return ReplayResult(
        entry_id=e.id, provider=str(provider), original_verdict=e.verdict_ref,
        new_verdict=new_verdict, original_tokens=original_tokens or 0,
        new_tokens=new_tokens, delta_tokens=delta, verdict_match=verdict_match,
        status=status, error=judge_error, entry=e,
    )


def replay(entries: Any = None, provider: Any = "llama.cpp", *, N: Any = None,
          n: Any = None, limit: Any = None, db_path: Any = None,
          runner: Optional[Callable] = None, judge: Optional[Callable] = None,
          **kw) -> list:
    if "provider" in kw:
        provider = kw.pop("provider")
    if "fournisseur" in kw:
        provider = kw.pop("fournisseur")
    if db_path is None and "db_path" in kw:
        db_path = kw.pop("db_path")

    # Normalisation souple des appels positionnels (provider/db_path/entries).
    if isinstance(entries, str):
        if _norm_provider(entries) in LOCAL_PROVIDERS:
            provider = entries
            entries = None
        elif db_path is None:
            db_path = entries
            entries = None
        else:
            entries = [entries]
    if entries is None and db_path is None and isinstance(provider, str) and (
            ("/" in provider) or ("\\" in provider) or provider.lower().endswith(".db")):
        db_path = provider
        provider = "llama.cpp"

    ensure_local(provider)
    if db_path is not None:
        _validate_db_path(db_path)

    n_val = N if N is not None else (n if n is not None else limit)
    if isinstance(entries, Entry):
        entries = [entries]
    if isinstance(entries, dict):
        entries = [entries]
    if isinstance(entries, int):
        n_val = entries
        entries = None
    if n_val is not None:
        _ensure_bound(n_val)

    if entries is None:
        data = kw.pop("data", None)
        if db_path is None and data is None:
            raise ReplayError("db_path required")
        lim = n_val if n_val is not None else (limit if limit is not None else 50)
        if lim is None:
            lim = 50
        _ensure_bound(lim)
        entries = select_entries(limit=lim, db_path=db_path, data=data,
                                randomize=kw.get("randomize", False),
                                seed=kw.get("seed"))

    lst = list(entries) if not isinstance(entries, (list, tuple)) else list(entries)
    if len(lst) > BOUND:
        raise ReplayError("N=%d entrees > borne %d" % (len(lst), BOUND))
    if limit is not None and not isinstance(entries, int):
        _ensure_bound(limit)
        lst = lst[:limit]

    r = runner if runner is not None else kw.get("runner")
    j = judge if judge is not None else kw.get("judge")
    extra = {k: v for k, v in kw.items()
             if k not in ("data", "db_path", "randomize", "seed", "runner", "judge")}
    out = [replay_one(e, provider, runner=r, judge=j, **extra) for e in lst]
    return out


# (alias mort replay_entry retire ; point d'entree unique : replay_one / replay)

def _main(argv: Any = None) -> int:
    parser = argparse.ArgumentParser(description="Rejeu borne local")
    parser.add_argument("--provider", default="llama.cpp")
    parser.add_argument("--db-path", required=True, dest="db_path")
    parser.add_argument("--limit", "--n", type=int, default=10, dest="limit")
    parser.add_argument("--randomize", action="store_true")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    results = replay(provider=args.provider, db_path=args.db_path,
                     limit=args.limit, randomize=args.randomize, seed=args.seed)
    return _print_results(results, args.json)


def _print_results(results, as_json):
    if as_json:
        print(json.dumps([r.to_dict() for r in results], ensure_ascii=False))
    else:
        for r in results:
            print("%s | %s | delta=%s" % (r.entry_id, r.status, r.delta_tokens))
    return 0


# ---------------------------------------------------------------------------
# Evalset de trajectoire d'outils (patron Google ADK `adk eval`).
#
# Un `.evalset.json` decrit des cas : une requete, une liste ORDONNEE d'usages
# d'outils attendus (`expected_tool_uses` : nom + arguments cles) et une
# reponse de reference. On compare la trajectoire REELLE (outils + arguments
# cles) a l'attendue et on rend un score par cas. Aucun appel reseau/cloud :
# la trajectoire reelle est fournie par un runner/trajectory local ou lue
# depuis le cas (`actual_tool_uses` / `intermediate_data.tool_uses`).
# ---------------------------------------------------------------------------


def _norm_tool_name(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, dict):
        for k in ("name", "tool_name", "tool", "function", "function_name",
                  "tool_id", "id"):
            if k in v and v[k] not in (None, ""):
                return _norm_tool_name(v[k])
        return ""
    return str(v).strip()


def _norm_tool_args(v: Any) -> dict:
    if v is None:
        return {}
    if isinstance(v, dict):
        # Certains formats imbriquent les args sous une cle.
        for k in ("args", "arguments", "parameters", "inputs", "params",
                  "arguments_json"):
            if k in v and isinstance(v[k], dict):
                return dict(v[k])
        # Si la valeur est un dict mais qu'aucune cle d'args n'est trouvee,
        # on suppose que le dict EST les args (sauf s'il porte un nom d'outil).
        if any(k in v for k in ("name", "tool_name", "tool", "function",
                                 "function_name")):
            for k in ("args", "arguments", "parameters", "inputs", "params"):
                if k in v:
                    val = v[k]
                    if isinstance(val, dict):
                        return dict(val)
                    if isinstance(val, str):
                        try:
                            parsed = json.loads(val)
                            if isinstance(parsed, dict):
                                return parsed
                        except Exception:  # noqa: BLE001
                            return {"value": val}
                    if val is not None:
                        return {"value": val}
            return {}
        return dict(v)
    if isinstance(v, str):
        try:
            parsed = json.loads(v)
            if isinstance(parsed, dict):
                return parsed
        except Exception:  # noqa: BLE001
            pass
        return {"value": v} if v.strip() else {}
    if isinstance(v, (list, tuple)):
        return {"values": [x for x in v]}
    return {}


@dataclass
class ToolUse:
    name: str = ""
    args: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    def to_dict(self):
        return {"name": self.name, "args": dict(self.args)}


def _to_tool_use(x: Any) -> ToolUse:
    if isinstance(x, ToolUse):
        return ToolUse(name=x.name, args=dict(x.args), raw=dict(x.raw) if isinstance(x.raw, dict) else {})
    if isinstance(x, str):
        s = x.strip()
        # Permet "tool_name(arg=val, ...)" minimal.
        if "(" in s and s.endswith(")"):
            name_part, rest = s.split("(", 1)
            rest = rest[:-1].strip()
            args = {}
            if rest:
                try:
                    # tentative JSON
                    parsed = json.loads("{" + rest + "}") if not rest.startswith("{") else json.loads(rest)
                    if isinstance(parsed, dict):
                        args = parsed
                except Exception:  # noqa: BLE001
                    args = {"value": rest}
            return ToolUse(name=name_part.strip(), args=args, raw={"text": x})
        return ToolUse(name=s, args={}, raw={"text": x})
    if isinstance(x, (list, tuple)):
        vals = list(x)
        name = vals[0] if len(vals) > 0 else ""
        args = vals[1] if len(vals) > 1 else {}
        return ToolUse(name=_norm_tool_name(name), args=_norm_tool_args(args),
                       raw={"list": vals})
    if isinstance(x, dict):
        name = _norm_tool_name(x)
        args = _norm_tool_args(x)
        return ToolUse(name=name, args=args, raw=dict(x))
    return ToolUse(name=str(x).strip(), args={}, raw={"value": x})


def _normalize_tool_uses(value: Any) -> list[ToolUse]:
    if value is None:
        return []
    if isinstance(value, ToolUse):
        return [value]
    if isinstance(value, str):
        # Peut etre un chemin de fichier JSON.
        s = value.strip()
        if s.endswith(".json") or s.startswith("{") or s.startswith("["):
            try:
                if s.startswith("{") or s.startswith("["):
                    parsed = json.loads(s)
                else:
                    parsed = json.loads(Path(s).read_text(encoding="utf-8"))
                return _normalize_tool_uses(parsed)
            except Exception:  # noqa: BLE001
                return [ToolUse(name=s, args={})]
        return [ToolUse(name=s, args={})]
    if isinstance(value, dict):
        # Cherche une liste de tool uses dans les cles usuelles.
        for k in ("tool_uses", "tools", "trajectory", "steps", "calls",
                  "expected_tool_uses", "actual_tool_uses", "intermediate_data"):
            if k in value:
                if k == "intermediate_data" and isinstance(value[k], dict):
                    inner = value[k].get("tool_uses") or value[k].get("tools")
                    if inner is not None:
                        return _normalize_tool_uses(inner)
                else:
                    return _normalize_tool_uses(value[k])
        # ADK : intermediate_data.tool_uses
        if "tool_uses" in value:
            return _normalize_tool_uses(value["tool_uses"])
        return [ToolUse(name=_norm_tool_name(value), args=_norm_tool_args(value))]
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            out.append(_to_tool_use(item))
        return out
    return [ToolUse(name=str(value).strip(), args={})]


def _args_subset(actual_args: dict, expected_args: dict) -> bool:
    """Tous les args attendus (cles) doivent etre presents avec meme valeur
    dans les args reels (args reels peuvent en avoir d'autres)."""
    if not expected_args:
        return True
    if not isinstance(actual_args, dict):
        actual_args = _norm_tool_args(actual_args)
    for k, v in (expected_args or {}).items():
        if k not in (actual_args or {}):
            return False
        av = (actual_args or {}).get(k)
        # Comparaison souple : str() pour tolerer types.
        if isinstance(v, dict) and isinstance(av, dict):
            if not _args_subset(av, v):
                return False
        else:
            if str(av).strip() != str(v).strip():
                return False
    return True


def compare_trajectory(actual: Any, expected: Any) -> dict:
    """Compare deux trajectoires d'outils (reelle vs attendue).

    Retourne un dict (aussi accessible par attributs via CompareResult) avec :
      - score : float [0..1]
      - exact_match : bool (sequence identique, nom + args cles)
      - in_order_matches : int (nb d'attendus retrouves dans l'ordre)
      - tool_names_match : bool
      - args_match : bool (tous les args cles presents et egaux)
      - matched : int, total_expected : int, total_actual : int
      - missing : list[str] (attendus non retrouves)
      - details : list[dict] par outil attendu
    """
    a_list = _normalize_tool_uses(actual)
    e_list = _normalize_tool_uses(expected)

    # Exact match position par position.
    exact = (len(a_list) == len(e_list) and len(e_list) > 0) or (len(a_list) == 0 and len(e_list) == 0)
    if len(a_list) != len(e_list):
        exact = False
    if exact:
        for ai, ei in zip(a_list, e_list):
            if ai.name != ei.name or not _args_subset(ai.args, ei.args):
                exact = False
                break
    if len(e_list) == 0 and len(a_list) == 0:
        exact = True
    if len(e_list) == 0 and len(a_list) > 0:
        exact = False

    # In-order greedy matching.
    matched_count = 0
    ai = 0
    ei = 0
    n_a = len(a_list)
    n_e = len(e_list)
    # On parcourt les reels ; pour chaque attendu dans l'ordre, on cherche le
    # prochain reel qui correspond (nom + args cles).
    ei = 0
    for ai in range(n_a):
        if ei >= n_e:
            break
        if a_list[ai].name == e_list[ei].name and _args_subset(a_list[ai].args, e_list[ei].args):
            matched_count += 1
            ei += 1
    # matched_count = nb d'attendus retrouves dans l'ordre.

    # Missing : attendus non apparus (par nom) dans les reels.
    actual_names = [t.name for t in a_list]
    missing = []
    for ei_t in e_list:
        if ei_t.name not in actual_names:
            missing.append(ei_t.name)
    # details par attendu
    details = []
    for idx, ei_t in enumerate(e_list):
        # trouve la position correspondante
        pos = None
        for j, ai_t in enumerate(a_list):
            if ai_t.name == ei_t.name and _args_subset(ai_t.args, ei_t.args):
                pos = j
                break
        details.append({
            "index": idx,
            "expected": ei_t.to_dict(),
            "found_at": pos,
            "matched": pos is not None,
        })

    tool_names_match = ([t.name for t in a_list] == [t.name for t in e_list])
    args_match = True
    if len(a_list) == len(e_list) and len(e_list) > 0:
        for ai_t, ei_t in zip(a_list, e_list):
            if not _args_subset(ai_t.args, ei_t.args):
                args_match = False
                break
    else:
        if len(e_list) > 0:
            args_match = False

    if len(e_list) == 0:
        score = 1.0 if len(a_list) == 0 else 0.0
    else:
        score = matched_count / len(e_list)
        if exact:
            score = 1.0

    result = {
        "score": float(score),
        "exact_match": bool(exact),
        "match": bool(exact),
        "passed": bool(exact),
        "in_order_matches": int(matched_count),
        "matched": int(matched_count),
        "total_expected": int(len(e_list)),
        "total_actual": int(len(a_list)),
        "tool_names_match": bool(tool_names_match),
        "args_match": bool(args_match),
        "missing": missing,
        "details": details,
    }
    return result


@dataclass
class EvalCase:
    eval_id: Any = None
    query: str = ""
    expected_tool_uses: list = field(default_factory=list)
    reference: Any = None
    actual_tool_uses: list = field(default_factory=list)
    conversation: Any = None
    raw: dict = field(default_factory=dict)

    def to_dict(self):
        return {
            "eval_id": self.eval_id,
            "query": self.query,
            "expected_tool_uses": [ (t.to_dict() if isinstance(t, ToolUse) else t) for t in self.expected_tool_uses ],
            "reference": self.reference,
        }


@dataclass
class EvalSet:
    eval_set_id: Any = None
    name: str = ""
    cases: list = field(default_factory=list)
    raw: dict = field(default_factory=dict)


def _extract_text_from_turn(turn: Any) -> str:
    if turn is None:
        return ""
    if isinstance(turn, str):
        return turn.strip()
    if isinstance(turn, dict):
        for k in ("text", "content", "message", "query", "input", "prompt",
                  "user_content", "value"):
            if k in turn:
                t = _extract_text_from_turn(turn[k])
                if t:
                    return t
        # parts (ADK style)
        for k in ("parts",):
            if k in turn and isinstance(turn[k], list):
                for p in turn[k]:
                    t = _extract_text_from_turn(p)
                    if t:
                        return t
        # role/content
        if "content" in turn:
            return _extract_text_from_turn(turn["content"])
        return ""
    if isinstance(turn, (list, tuple)):
        for item in turn:
            t = _extract_text_from_turn(item)
            if t:
                return t
        return ""
    return str(turn).strip()


def _extract_query(case: Any) -> str:
    if not isinstance(case, dict):
        # objet
        for attr in ("query", "request", "question", "prompt", "input", "task"):
            v = getattr(case, attr, None)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return ""
    for k in ("query", "request", "question", "prompt", "input", "task",
              "user_query", "user_input", "instruction"):
        v = case.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    # conversation
    conv = case.get("conversation", case.get("conversations"))
    if isinstance(conv, str) and conv.strip():
        return conv.strip()
    if isinstance(conv, (list, tuple)):
        for turn in conv:
            t = _extract_text_from_turn(turn)
            if t:
                return t
    # messages
    msgs = case.get("messages")
    if isinstance(msgs, (list, tuple)):
        for m in msgs:
            t = _extract_text_from_turn(m)
            if t:
                return t
    return ""


def _extract_expected(case: Any) -> Any:
    if not isinstance(case, dict):
        for attr in ("expected_tool_uses", "expected_tool_use", "expected_tools",
                     "expected_trajectory", "tool_uses", "expected"):
            v = getattr(case, attr, None)
            if v is not None:
                return v
        return []
    for k in ("expected_tool_uses", "expected_tool_use", "expected_tools",
              "expected_trajectory", "expected", "reference_tool_uses",
              "golden_tool_uses"):
        if k in case and case[k] is not None:
            return case[k]
    # ADK : intermediate_data peut contenir expected ? on ne suppose pas.
    return []


def _extract_reference(case: Any) -> Any:
    if not isinstance(case, dict):
        for attr in ("reference", "reference_response", "expected_response",
                     "response", "answer", "output", "final_response",
                     "golden", "expected_output"):
            v = getattr(case, attr, None)
            if v is not None:
                return v
        return None
    for k in ("reference", "reference_response", "expected_response",
              "response", "answer", "output", "final_response", "golden",
              "expected_output", "reference_answer"):
        if k in case and case[k] is not None:
            return case[k]
    return None


def _extract_actual_from_case(case: Any) -> Any:
    if not isinstance(case, dict):
        for attr in ("actual_tool_uses", "actual", "trajectory",
                     "actual_trajectory", "intermediate_data"):
            v = getattr(case, attr, None)
            if v is not None:
                if attr == "intermediate_data" and isinstance(v, dict):
                    inner = v.get("tool_uses") or v.get("tools")
                    if inner is not None:
                        return inner
                return v
        return None
    for k in ("actual_tool_uses", "actual", "trajectory", "actual_trajectory"):
        if k in case and case[k] is not None:
            return case[k]
    if "intermediate_data" in case and isinstance(case["intermediate_data"], dict):
        inner = case["intermediate_data"].get("tool_uses") or case["intermediate_data"].get("tools")
        if inner is not None:
            return inner
    return None


def _to_eval_case(raw: Any) -> EvalCase:
    if isinstance(raw, EvalCase):
        return EvalCase(
            eval_id=raw.eval_id, query=raw.query or _extract_query(raw.__dict__ if hasattr(raw, "__dict__") else {}),
            expected_tool_uses=list(raw.expected_tool_uses or []),
            reference=raw.reference, actual_tool_uses=list(raw.actual_tool_uses or []),
            conversation=raw.conversation, raw=getattr(raw, "raw", {}) or {},
        )
    if not isinstance(raw, dict):
        return EvalCase(eval_id=None, query=str(raw), expected_tool_uses=[], reference=None)
    ec = EvalCase()
    ec.eval_id = raw.get("eval_id", raw.get("id", raw.get("case_id", raw.get("name"))))
    ec.query = _extract_query(raw)
    ec.expected_tool_uses = _extract_expected(raw)
    ec.reference = _extract_reference(raw)
    ec.actual_tool_uses = _extract_actual_from_case(raw) or []
    ec.conversation = raw.get("conversation", raw.get("conversations"))
    ec.raw = dict(raw)
    return ec


def load_evalset(path: Any) -> EvalSet:
    """Lit un fichier `.evalset.json` et renvoie un EvalSet (cas normalises)."""
    p = Path(path)
    if not p.exists():
        raise ReplayError("evalset introuvable : %s" % path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as ex:  # noqa: BLE001
        raise ReplayError("evalset illisible (%s): %s" % (type(ex).__name__, ex)) from ex
    if isinstance(data, list):
        data = {"eval_cases": data}
    if not isinstance(data, dict):
        raise ReplayError("evalset : racine non objet")
    cases_raw = (data.get("eval_cases") or data.get("cases")
                 or data.get("evaluations") or data.get("items")
                 or data.get("test_cases") or [])
    es = EvalSet()
    es.eval_set_id = data.get("eval_set_id", data.get("id", data.get("name")))
    es.name = data.get("name", data.get("title", ""))
    es.raw = dict(data)
    for c in cases_raw:
        es.cases.append(_to_eval_case(c))
    return es


def _extract_runner_output(out: Any) -> tuple[list, Any]:
    """Extrait (tool_uses, response) d'une sortie de runner."""
    tool_uses = None
    response = None
    if isinstance(out, dict):
        # tool uses
        for k in ("tool_uses", "tools", "trajectory", "steps", "calls",
                  "actual_tool_uses", "intermediate_data"):
            if k in out and out[k] is not None:
                if k == "intermediate_data" and isinstance(out[k], dict):
                    inner = out[k].get("tool_uses") or out[k].get("tools")
                    if inner is not None:
                        tool_uses = inner
                        break
                else:
                    tool_uses = out[k]
                    break
        # response
        for k in ("response", "output", "answer", "text", "content",
                  "result", "final_response", "message"):
            if k in out and out[k] is not None:
                response = out[k]
                break
        if tool_uses is None:
            # Peut-etre que out est directement une liste ?
            pass
    elif isinstance(out, (list, tuple)):
        # Heuristique : si le premier element est un dict avec name/tool_name
        if out and isinstance(out[0], (dict, str, ToolUse)):
            if isinstance(out[0], dict) and ("name" in out[0] or "tool_name" in out[0] or "tool" in out[0]):
                tool_uses = list(out)
            else:
                # Peut contenir (tool_uses, response)
                if len(out) >= 2 and isinstance(out[1], (str, dict)):
                    tool_uses = out[0]
                    response = out[1]
                else:
                    tool_uses = list(out)
        else:
            tool_uses = list(out)
    elif out is None:
        tool_uses = []
        response = None
    else:
        response = out
    if tool_uses is None:
        tool_uses = []
    return _normalize_tool_uses(tool_uses), response


@dataclass
class EvalResult:
    eval_id: Any = None
    query: str = ""
    score: float = 0.0
    match: bool = False
    passed: bool = False
    exact_match: bool = False
    in_order_matches: int = 0
    matched: int = 0
    total_expected: int = 0
    total_actual: int = 0
    tool_names_match: bool = False
    args_match: bool = False
    missing: list = field(default_factory=list)
    details: list = field(default_factory=list)
    expected_tool_uses: list = field(default_factory=list)
    actual_tool_uses: list = field(default_factory=list)
    reference: Any = None
    actual_response: Any = None
    response_match: Any = None
    trajectory: Any = None
    raw: dict = field(default_factory=dict)
    error: str = ""

    def to_dict(self):
        return {
            "eval_id": self.eval_id,
            "query": self.query,
            "score": self.score,
            "match": self.match,
            "passed": self.passed,
            "exact_match": self.exact_match,
            "in_order_matches": self.in_order_matches,
            "matched": self.matched,
            "total_expected": self.total_expected,
            "total_actual": self.total_actual,
            "tool_names_match": self.tool_names_match,
            "args_match": self.args_match,
            "missing": list(self.missing),
            "expected_tool_uses": [ (t.to_dict() if isinstance(t, ToolUse) else t) for t in self.expected_tool_uses ],
            "actual_tool_uses": [ (t.to_dict() if isinstance(t, ToolUse) else t) for t in self.actual_tool_uses ],
            "reference": self.reference,
            "actual_response": self.actual_response,
            "response_match": self.response_match,
        }

    def __getitem__(self, key):
        d = self.to_dict()
        if key in d:
            return d[key]
        # alias
        aliases = {"trajectory_score": "score", "result": "score", "ok": "passed",
                   "success": "passed", "tools_match": "tool_names_match"}
        if key in aliases and aliases[key] in d:
            return d[aliases[key]]
        raise KeyError(key)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default


def score_case(case: Any, *, actual_tool_uses: Any = None, actual: Any = None,
               trajectory: Any = None, runner: Any = None,
               trajectory_fn: Any = None, agent: Any = None,
               actuals: Any = None, **kw) -> EvalResult:
    """Evalue un cas d'evalset : compare la trajectoire reelle a l'attendue."""
    ec = case if isinstance(case, EvalCase) else _to_eval_case(case)

    # actual_tool_uses alias depuis kw
    if actual_tool_uses is None:
        for k in ("actual_tool_uses", "actual_tools", "actuals_tools"):
            if k in kw:
                actual_tool_uses = kw.pop(k)
                break
    if actual is None and "actual" in kw:
        actual = kw.pop("actual")
    if trajectory is None and "trajectory" in kw:
        trajectory = kw.pop("trajectory")

    expected_raw = ec.expected_tool_uses if ec.expected_tool_uses else _extract_expected(ec.raw if isinstance(ec.raw, dict) else {})
    expected_norm = _normalize_tool_uses(expected_raw)

    # Resolution de la trajectoire reelle.
    actual_raw = None
    response = None
    if actual_tool_uses is not None:
        actual_raw = actual_tool_uses
    elif actual is not None:
        actual_raw = actual
    elif trajectory is not None:
        actual_raw = trajectory
    elif ec.actual_tool_uses:
        actual_raw = ec.actual_tool_uses
    elif actuals is not None:
        actual_raw = actuals

    fn = runner if runner is not None else (trajectory_fn if trajectory_fn is not None else agent)
    if actual_raw is None and fn is not None:
        try:
            out = fn(ec.query)
        except TypeError:
            try:
                out = fn(ec)
            except Exception as ex:  # noqa: BLE001
                out = None
                err = "%s: %s" % (type(ex).__name__, ex)
            else:
                err = ""
        else:
            err = ""
        if actual_raw is None:
            tu, resp = _extract_runner_output(out)
            actual_raw = tu
            response = resp
    else:
        err = ""

    if actual_raw is None:
        actual_raw = _extract_actual_from_case(ec.raw if isinstance(ec.raw, dict) else {}) or []
    actual_norm = _normalize_tool_uses(actual_raw)

    cmp_res = compare_trajectory(actual_norm, expected_norm)

    # response match
    reference = ec.reference
    if response is None:
        # tente depuis ec.raw
        pass
    response_match = None
    if reference is not None and response is not None:
        response_match = (str(response).strip() == str(reference).strip())

    passed = bool(cmp_res["exact_match"])
    if reference is not None and response is not None:
        passed = passed and bool(response_match)

    res = EvalResult(
        eval_id=ec.eval_id,
        query=ec.query,
        score=cmp_res["score"],
        match=cmp_res["exact_match"],
        passed=passed,
        exact_match=cmp_res["exact_match"],
        in_order_matches=cmp_res["in_order_matches"],
        matched=cmp_res["matched"],
        total_expected=cmp_res["total_expected"],
        total_actual=cmp_res["total_actual"],
        tool_names_match=cmp_res["tool_names_match"],
        args_match=cmp_res["args_match"],
        missing=cmp_res["missing"],
        details=cmp_res["details"],
        expected_tool_uses=list(expected_norm),
        actual_tool_uses=list(actual_norm),
        reference=reference,
        actual_response=response,
        response_match=response_match,
        trajectory=cmp_res,
        error=err if 'err' in locals() else "",
    )
    return res


def run_evalset(evalset: Any, *, runner: Any = None, trajectory_fn: Any = None,
                agent: Any = None, actuals: Any = None, **kw) -> list:
    """Evalue tous les cas d'un evalset (fichier path ou EvalSet)."""
    if isinstance(evalset, EvalSet):
        es = evalset
    else:
        # path ou dict
        if isinstance(evalset, (str, Path)):
            es = load_evalset(evalset)
        elif isinstance(evalset, dict):
            es = EvalSet()
            cases_raw = evalset.get("eval_cases") or evalset.get("cases") or []
            es.cases = [_to_eval_case(c) for c in cases_raw]
            es.raw = dict(evalset)
        else:
            es = load_evalset(evalset)
    results = []
    for idx, case in enumerate(es.cases):
        actual = None
        if isinstance(actuals, dict):
            actual = actuals.get(case.eval_id)
            if actual is None and case.eval_id is not None:
                actual = actuals.get(str(case.eval_id))
        elif isinstance(actuals, (list, tuple)):
            if idx < len(actuals):
                actual = actuals[idx]
        r = score_case(case, runner=runner, trajectory_fn=trajectory_fn,
                       agent=agent, actual_tool_uses=actual, **kw)
        results.append(r)
    return results


def summarize_evalset(results: Any) -> dict:
    lst = list(results) if not isinstance(results, (list, tuple)) else list(results)
    n = len(lst)
    if n == 0:
        return {"count": 0, "passed": 0, "pass_rate": 0.0, "avg_score": 0.0}
    passed = sum(1 for r in lst if getattr(r, "passed", (r.get("passed") if hasattr(r, "get") else False)))
    scores = []
    for r in lst:
        try:
            scores.append(float(r.score if hasattr(r, "score") else r["score"]))
        except Exception:  # noqa: BLE001
            scores.append(0.0)
    return {
        "count": n,
        "passed": passed,
        "pass_rate": passed / n,
        "avg_score": (sum(scores) / n) if n else 0.0,
    }


# Alias et noms alternatifs (compatibilite tests / appelants).
load_evalset_file = load_evalset
read_evalset = load_evalset
parse_evalset = load_evalset
load_eval_set = load_evalset
read_eval_set = load_evalset

compare_tool_trajectory = compare_trajectory
score_trajectory = compare_trajectory
trajectory_score = compare_trajectory
match_trajectory = compare_trajectory
compare_trajectories = compare_trajectory

eval_case = score_case
evaluate_case = score_case
run_case = score_case
score_eval_case = score_case

evaluate_evalset = run_evalset
run_eval = run_evalset
eval_evalset = run_evalset
run_eval_set = run_evalset
evaluate_eval_set = run_evalset
eval_set_run = run_evalset

# expose classes under shorter names
EvalResult.__name__ = "EvalResult"
CaseResult = EvalResult
TrajectoryResult = EvalResult
TrajectoryComparison = dict

# Types exportes
__all__ = [n for n in list(globals().keys()) if not n.startswith("__")]


if __name__ == "__main__":
    raise SystemExit(_main())
