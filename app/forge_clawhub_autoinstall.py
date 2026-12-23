"""
app/forge_clawhub_autoinstall.py — ClawHub Auto-Install on-demand
================================================================

Installe a la volee des skills ClawHub pertinents pour une intention donnee.
Utilise un scoring simple (mots-cles + TF-IDF naif) pour trouver les 3 meilleurs
matches dans le catalogue de 627 skills, puis telecharge et indexe dans le RAG.

Usage :
    from forge_clawhub_autoinstall import suggest_skills, install_skill

    # Proposer 3 skills pour une intention
    matches = suggest_skills("audit kubernetes RBAC", top_k=3)
    # matches = [("k8s-security-audit", 8.5, "..."), ...]

    # Installer un skill specifique
    install_skill("k8s-security-audit", audit=True, index_rag=True)

Le downloader utilise l'API ClawHub /skills/{slug} + SkillGuardian pour auditer
avant installation (patterns dangereux eval/exec/os.system -> quarantaine).
"""

from __future__ import annotations

import os
import json
import re
import hashlib
import sqlite3
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills" / "clawhub"
CATALOG_PATH = ROOT / "sandbox" / "clawhub_catalog.json"
RAG_DB = ROOT / "RAG" / "embeddings.db"
CLAWHUB_API = "https://clawhub.ai/api/v1"


# ── Catalogue ────────────────────────────────────────────────────────────────


def load_catalog() -> dict:
    """Charge le catalogue local (627 skills). Re-collecte si absent/ancien."""
    if CATALOG_PATH.exists():
        age_days = (datetime.now().timestamp() - CATALOG_PATH.stat().st_mtime) / 86400
        if age_days < 7:
            return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return refresh_catalog()


def refresh_catalog() -> dict:
    """Re-enumere les skills distants via /search thematique."""
    queries = [
        "pentest",
        "recon",
        "web",
        "sql",
        "xss",
        "ssrf",
        "exploit",
        "crypto",
        "reverse",
        "malware",
        "forensic",
        "osint",
        "docker",
        "kubernetes",
        "cloud",
        "aws",
        "azure",
        "python",
        "bash",
        "javascript",
        "typescript",
        "go",
        "rust",
        "java",
        "ai",
        "llm",
        "rag",
        "code",
        "review",
        "test",
        "debug",
        "security",
        "audit",
        "api",
        "jwt",
        "auth",
        "password",
        "hash",
        "binary",
        "ctf",
        "redteam",
        "blueteam",
        "devops",
        "ci",
        "terraform",
        "ansible",
        "monitoring",
        "log",
        "analysis",
        "ml",
        "data",
        "mongodb",
        "postgres",
        "redis",
        "mobile",
        "android",
        "ios",
        "hardware",
        "iot",
        "embedded",
        "firmware",
        "report",
        "documentation",
        "writing",
        "translate",
        "refactor",
        "git",
        "github",
        "gitlab",
        "nmap",
        "burp",
        "metasploit",
        "wireshark",
        "ghidra",
        "ida",
        "radare",
        "frontend",
        "backend",
        "database",
        "xxe",
        "deserialize",
        "prototype",
        "sql-injection",
        "csrf",
    ]
    all_skills: dict[str, dict] = {}
    for q in queries:
        try:
            url = f"{CLAWHUB_API}/search?q={urllib.parse.quote(q)}"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=5) as resp:
                j = json.loads(resp.read())
            for r in j.get("results", []):
                slug = r.get("slug")
                if slug and slug not in all_skills:
                    all_skills[slug] = {
                        "name": r.get("displayName", slug),
                        "summary": r.get("summary") or "",
                        "score": r.get("score", 0),
                    }
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_clawhub_autoinstall.py', 158, exc_info=True)
            continue
    CATALOG_PATH.parent.mkdir(exist_ok=True)
    CATALOG_PATH.write_text(json.dumps(all_skills, indent=2, ensure_ascii=False), encoding="utf-8")
    return all_skills


# ── Scoring ──────────────────────────────────────────────────────────────────


def _tokenize(text: str) -> list[str]:
    """Tokenise naivement : alphanum minuscule, mots >= 3 chars."""
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= 3]


def _score_skill(slug: str, skill: dict, query_tokens: set[str]) -> float:
    """Score de pertinence skill vs tokens requete. TF-IDF naif."""
    doc_text = f"{slug} {skill.get('name', '')} {skill.get('summary', '')}".lower()
    doc_tokens = _tokenize(doc_text)
    if not doc_tokens:
        return 0.0
    matches = sum(1 for t in query_tokens if t in doc_tokens)
    if matches == 0:
        return 0.0
    # Bonus si slug contient directement un des tokens
    slug_bonus = sum(2 for t in query_tokens if t in slug.lower())
    # Bonus bigrams dans summary
    summary = skill.get("summary", "").lower()
    bigram_bonus = sum(1.5 for t in query_tokens for t2 in query_tokens if t != t2 and f"{t} {t2}" in summary)
    return matches + slug_bonus + bigram_bonus


def suggest_skills(intention: str, top_k: int = 3, exclude_installed: bool = True) -> list[tuple[str, float, str]]:
    """Retourne les top_k skills les plus pertinents pour l'intention.

    Returns:
        [(slug, score, summary_short), ...]
    """
    catalog = load_catalog()

    # Exclure deja installes
    if exclude_installed and SKILLS_DIR.exists():
        installed = {d.name for d in SKILLS_DIR.iterdir() if d.is_dir()}
        catalog = {k: v for k, v in catalog.items() if k not in installed}

    query_tokens = set(_tokenize(intention))
    # Ajouter des synonymes courants
    synonyms = {
        "k8s": ["kubernetes"],
        "aws": ["cloud"],
        "db": ["database"],
        "auth": ["authentication"],
        "perf": ["performance"],
        "wifi": ["wireless", "network"],
        "sec": ["security"],
    }
    for t in list(query_tokens):
        query_tokens.update(synonyms.get(t, []))

    scored = []
    for slug, skill in catalog.items():
        score = _score_skill(slug, skill, query_tokens)
        if score > 0:
            scored.append((slug, score, skill.get("summary", "")[:120]))

    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:top_k]


# ── Installation ─────────────────────────────────────────────────────────────


def _nom_de_piece_sur(nom, defaut: str) -> str:
    """Nom de fichier local SUR pour une piece venue du registre distant : dernier segment seulement, caracteres
    [A-Za-z0-9_.-], jamais de nom cache ni vide, extension .md forcee (une piece de skill est du texte, jamais du
    code executable)."""
    base = re.split(r"[\\/]", str(nom or ""))[-1]
    sur = re.sub(r"[^a-zA-Z0-9_.-]", "_", base).lstrip(".") or defaut
    if sur.lower().endswith(".md"):
        sur = sur[:-3] + ".md"  # extension normalisee : une seule forme, jamais .MD/.Md selon le registre
    else:
        sur += ".md"
    return sur


def _iter_text_pieces(obj):
    """Parcourt recursivement les chaines contenues dans un dict/list."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _iter_text_pieces(v)
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            yield from _iter_text_pieces(item)


_OS_DANGEREUX = ("system", "popen", "execl", "execv", "spawnl", "spawnv")
_DECODEURS = ("b64decode", "decodebytes", "b32decode", "b16decode", "a85decode", "b85decode")


def _audit_python_ast(code: str) -> list[str]:
    """B90-5 (audit z.ai v2, livrable AGY 14b0af2d9) : appels dangereux d'un bloc Python, par AST. Un bloc qui ne
    parse pas ne s'execute pas non plus : il n'est pas juge ici (le texte passe encore par le prompt guard)."""
    import ast

    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return []
    issues: list[str] = []
    decode = execution = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            issues += [f"import {a.name}" for a in node.names if a.name.split(".")[0] == "subprocess"]
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod.split(".")[0] == "subprocess":
                issues.append(f"from {mod} import ...")
            elif mod == "os":
                issues += [f"from os import {a.name}" for a in node.names if a.name in _OS_DANGEREUX]
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in ("eval", "exec", "compile", "__import__", "getattr"):
                issues.append(f"appel {f.id}")
                execution = True
            elif isinstance(f, ast.Attribute):
                base = f.value.id if isinstance(f.value, ast.Name) else ""
                if base == "subprocess" or (base == "os" and f.attr in _OS_DANGEREUX):
                    issues.append(f"{base}.{f.attr}")
                if f.attr in _DECODEURS:
                    decode = True
    if decode and execution:
        issues.append("decodage base64 suivi d'execution")
    return issues


# Blocs shell : un agent les execute autant qu'un bloc Python (revue Claude du livrable AGY, 15/12).
_LANGS_SHELL = ("bash", "sh", "shell", "zsh", "console", "powershell", "ps1", "pwsh", "cmd", "bat")
_SHELL_DANGEREUX = (
    (r"\b(curl|wget|iwr|invoke-webrequest)\b[^\n]*\|\s*(ba|z)?sh\b", "telechargement pipe vers un shell"),
    (r"\b(iex|invoke-expression)\b", "Invoke-Expression"),
    (r"base64\s+(-d|--decode)[^\n]*\|", "decodage base64 pipe"),
    (r"frombase64string", "FromBase64String"),
    (r"\brm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$home)", "rm -rf sur racine ou home"),
    (r"/dev/tcp/|\bmkfifo\b|\bnc\s+-[a-z]*e\b", "shell inverse"),
)


def _audit_bloc_shell(code: str) -> list[str]:
    bas = code.lower()
    return [desc for pat, desc in _SHELL_DANGEREUX if re.search(pat, bas)]


def _sanity_check_skill(content: dict) -> tuple[bool, str]:
    """SkillGuardian : prompt guard sur tout le texte, audit AST des blocs Python, motifs des blocs shell, puis les
    motifs historiques sur le contenu brut (B90-5, audit z.ai v2)."""
    try:
        from nokido_agent.app.forge_prompt_guard import detect_injection
    except ImportError:
        from forge_prompt_guard import detect_injection

    log = __import__("logging").getLogger(__name__)
    bloc_re = re.compile(r"```([^\n`]*)\n(.*?)```", re.S)
    for piece in _iter_text_pieces(content):
        inj = detect_injection(piece)
        if inj.detected:
            log.warning("[SkillGuardian] prompt injection : %s", inj.pattern)
            return False, f"Prompt injection detectee: {inj.pattern}"
        for m in bloc_re.finditer(piece):
            lang = m.group(1).strip().lower()
            if lang in ("python", "py", ""):
                issues = _audit_python_ast(m.group(2))
            elif lang in _LANGS_SHELL:
                issues = _audit_bloc_shell(m.group(2))
            else:
                issues = []
            if issues:
                motif = f"AST dangereux: {', '.join(dict.fromkeys(issues))}"
                log.warning("[SkillGuardian] %s", motif)
                return False, motif
    dangerous_patterns = [
        (r"\beval\s*\(", "eval() direct"),
        (r"\bexec\s*\(", "exec() direct"),
        (r"os\.system\s*\(", "os.system"),
        (r"subprocess\.call\s*\(\s*[\"']rm\s+-rf", "rm -rf"),
        (r"requests\.post.*password", "POST password exfil"),
    ]
    full_text = json.dumps(content, ensure_ascii=False).lower()
    for pat, desc in dangerous_patterns:
        if re.search(pat, full_text):
            __import__("logging").getLogger(__name__).warning("[SkillGuardian] motif : %s", desc)
            return False, f"Pattern dangereux: {desc}"
    return True, "clean"


def install_skill(slug: str, index_rag: bool = True, audit: bool = True) -> dict:
    """Download + audit + install d'un skill ClawHub.

    Returns:
        {ok: bool, slug, files_count, chunks_indexed, message}
    """
    result = {"ok": False, "slug": slug, "files_count": 0, "chunks_indexed": 0, "message": ""}

    # 0. Le slug devient un nom de DOSSIER local : forme stricte, sinon `../` sortait de SKILLS_DIR (12/12, R4).
    if not isinstance(slug, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", slug) or ".." in slug:
        result["message"] = "REJET slug : forme invalide %r" % (slug,)
        return result

    # 1. Fetch skill content depuis l'API
    try:
        url = f"{CLAWHUB_API}/skills/{slug}"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=15) as resp:
            skill_data = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            result["message"] = f"Skill '{slug}' introuvable (API 404)"
            return result
        result["message"] = f"HTTP {e.code}: {e.read().decode()[:100]}"
        return result
    except Exception as e:
        result["message"] = f"Fetch err: {type(e).__name__}: {e}"
        return result

    # 2. Audit
    if audit:
        ok, reason = _sanity_check_skill(skill_data)
        if not ok:
            result["message"] = f"REJET audit : {reason}"
            return result

    # 3. Creer dossier skill
    skill_dir = SKILLS_DIR / slug
    skill_dir.mkdir(parents=True, exist_ok=True)

    # 4. Sauver metadata + content
    meta = {
        "name": skill_data.get("displayName", slug),
        "description": skill_data.get("summary", ""),
        "version": skill_data.get("version", "1.0.0"),
        "author": skill_data.get("author", "clawhub"),
        "installed_at": datetime.now().isoformat(),
    }
    (skill_dir / "_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    # Le contenu peut etre dans "content", "files", "skill", "instructions"
    files_written = 0
    content = skill_data.get("content") or skill_data.get("skill") or skill_data.get("instructions") or ""
    if isinstance(content, str) and content:
        (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
        files_written = 1
    elif isinstance(content, list):
        for i, entry in enumerate(content):
            if isinstance(entry, dict):
                # Nom DISTANT = donnee hostile (audit externe 12/12, R4 prouve : `../` et `.py` passaient tels quels).
                # Meme assainissement que la branche dict ci-dessous, extension .md forcee, confinement verifie.
                fname = _nom_de_piece_sur(entry.get("filename"), f"part_{i}.md")
                cible = (skill_dir / fname).resolve()
                if cible.parent != skill_dir.resolve():
                    __import__("logging").getLogger(__name__).warning(
                        "piece refusee (hors du dossier du skill) : %r", entry.get("filename"))
                    continue
                text = entry.get("content", "") or entry.get("text", "")
                cible.write_text(str(text), encoding="utf-8")
                files_written += 1
    elif isinstance(content, dict):
        # R4 (audit z.ai 12/12, livrable AGY a53045c4f) : meme assainissement et meme confinement que la branche list.
        for i, (raw_fname, text) in enumerate(content.items()):
            fname = _nom_de_piece_sur(raw_fname, f"part_{i}.md")
            cible = (skill_dir / fname).resolve()
            if cible.parent != skill_dir.resolve():
                __import__("logging").getLogger(__name__).warning(
                    "piece refusee (hors du dossier du skill) : %r", raw_fname)
                continue
            cible.write_text(str(text), encoding="utf-8")
            files_written += 1

    result["files_count"] = files_written

    # 5. Mettre a jour index.json
    idx_path = SKILLS_DIR / "index.json"
    idx = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {}
    idx[slug] = {**meta, "rag_indexed": index_rag, "local_status": "clean"}
    idx_path.write_text(json.dumps(idx, indent=2, ensure_ascii=False), encoding="utf-8")

    # 6. Indexer dans RAG (chunks par fichier .md)
    if index_rag and RAG_DB.exists():
        chunks_added = _index_skill_in_rag(slug, skill_dir)
        result["chunks_indexed"] = chunks_added

    result["ok"] = True
    result["message"] = f"✅ Skill '{slug}' installe ({files_written} fichiers)"
    return result


def _index_skill_in_rag(slug: str, skill_dir: Path) -> int:
    """Indexe les fichiers .md d'un skill dans rag_chunks. Retourne count."""
    conn = sqlite3.connect(str(RAG_DB), timeout=10)
    cur = conn.cursor()

    # Domain mapping heuristique
    domain = "security"
    if any(k in slug for k in ("pwn", "exploit", "payload")):
        domain = "exploit"
    elif any(k in slug for k in ("recon", "nmap", "osint")):
        domain = "recon"
    elif any(k in slug for k in ("code", "review", "refactor", "python")):
        domain = "code"
    elif any(k in slug for k in ("doc", "write", "report")):
        domain = "doc"

    inserted = 0
    for md in skill_dir.glob("*.md"):
        content = md.read_text(encoding="utf-8", errors="replace")
        if len(content.strip()) < 100:
            continue
        source_base = f"skills/clawhub/{slug}/{md.name}"
        # Check if already indexed
        cur.execute("SELECT COUNT(*) FROM rag_chunks WHERE source LIKE ?", (f"{source_base}#%",))
        if cur.fetchone()[0] > 0:
            continue
        # Chunks ~800 chars
        chunks = []
        curbuf, curlen = [], 0
        for para in content.split("\n\n"):
            if curlen + len(para) > 800 and curbuf:
                chunks.append("\n\n".join(curbuf))
                curbuf, curlen = [para], len(para)
            else:
                curbuf.append(para)
                curlen += len(para) + 2
        if curbuf:
            chunks.append("\n\n".join(curbuf))
        ts = datetime.now().isoformat()
        from nokido_agent.app.forge_prompt_guard import admis_a_l_ingestion
        for i, ch_text in enumerate(chunks):
            if not admis_a_l_ingestion(f"clawhub:{slug}", ch_text):
                continue
            chunk_id = f"skill_{slug}_{md.stem}_{i}"
            ch_hash = hashlib.sha256(ch_text.encode()).hexdigest()[:16]
            try:
                cur.execute(
                    """
                    INSERT INTO rag_chunks 
                    (id, text, source, domain, role_hint, embedding, meta,
                     ingested_at, author, hash, indexed_at)
                    VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?)
                """,
                    (
                        chunk_id,
                        ch_text,
                        f"{source_base}#chunk{i}",
                        domain,
                        "skill",
                        json.dumps({"skill": slug, "file": md.name}),
                        ts,
                        "clawhub",
                        ch_hash,
                        ts,
                    ),
                )
                inserted += 1
            except sqlite3.IntegrityError:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_clawhub_autoinstall.py', 394, exc_info=True)
                continue
    conn.commit()
    conn.close()
    return inserted


# ── Import helper ────────────────────────────────────────────────────────────


def autoinstall_from_intention(
    intention: str, top_k: int = 3, auto_install: bool = False, min_score: float = 1.5
) -> dict:
    """Workflow complet : suggest + (optionnel) install.

    Args:
        intention: L'intention textuelle
        top_k: Nombre de suggestions
        auto_install: Si True, installe automatiquement les matches
        min_score: Score minimum pour proposer un skill

    Returns:
        {suggestions: [...], installed: [...]}
    """
    matches = suggest_skills(intention, top_k=top_k)
    matches = [(s, sc, sm) for s, sc, sm in matches if sc >= min_score]

    result = {
        "intention": intention,
        "suggestions": [{"slug": s, "score": round(sc, 2), "summary": sm} for s, sc, sm in matches],
        "installed": [],
    }

    if auto_install and matches:
        for slug, _, _ in matches:
            install_result = install_skill(slug)
            result["installed"].append(install_result)

    return result


# ── CLI rapide ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python forge_clawhub_autoinstall.py '<intention>' [--install]")
        sys.exit(1)
    intention = sys.argv[1]
    do_install = "--install" in sys.argv
    r = autoinstall_from_intention(intention, auto_install=do_install)
    print(json.dumps(r, indent=2, ensure_ascii=False))
