"""hook_search_guard.py -- PreToolUse guard (Read | Grep | Glob).

Forces search/read deport so raw results don't pile into the client context.
Fail-open: any unexpected error -> exit 0 (never block by accident).

- Read of a file > SIZE_LIMIT bytes with no `limit`/`offset` -> BLOCKED.
  Deport: hub `read_function_body` (one function), hub `read` windowed, or
  Read with limit/offset. Broad multi-file search -> Agent(Explore): its
  matches stay in the sub-agent context, not the client's.
- Grep with `head_limit: 0` (explicit unbounded content dump) -> BLOCKED.
- Glob -> allowed (paths only, cheap).

Safe for sub-agents (Explore): the blocked patterns are wasteful everywhere,
and Explore is designed to read excerpts, so it adapts rather than breaks.

Exit 2 = block (stderr fed back to the caller). Exit 0 = allow.
Wired: .claude/settings.local.json -> hooks.PreToolUse, matcher Read|Grep|Glob.
"""

import json
import os
import sys

SIZE_LIMIT = 14000  # bytes (~200 lines): above this an unbounded Read is waste
PLAGE_MAX = 150  # lignes : plage Read maximale sur le depot Nokido (CLAUDE.md, mesure 9/11)


def _racine_depot() -> str:
    """Racine du depot = parent de tools/ ou vit ce garde. Le NOM du dossier ne prouve rien :
    le checkout du runner est .../nokido-private/nokido-private/ (rouge CI du 11/11)."""
    try:
        racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return racine.replace("\\", "/").lower().rstrip("/") + "/"
    except Exception:
        return ""


def _dans_le_depot(chemin: str) -> bool:
    racine = _racine_depot()
    return "/nokido/" in chemin or bool(racine and chemin.startswith(racine))


LIGNES_MAX_HEADLESS = 400  # consigne 09/12 : au-dela, un Read sans `limit` est refuse
_NON_TEXTE = (".png", ".jpg", ".jpeg", ".gif", ".pdf", ".ipynb")  # Read les rend autrement qu'en lignes


def _headless(tool: str, ti: dict) -> int:
    """Jeu MINIMAL de CLAUDE_HEADLESS (--headless, config/claude_headless_settings.json). Fail-open (appelant).
    La regle git diff/show est CELLE de bash_guard (app/forge_git_shell_guard), jamais une copie. NR
    tests/nr/test_gardes_tokens_headless_nr.py."""
    if tool == "Bash":
        sys.path.insert(0, _racine_physique())
        from app.forge_git_shell_guard import _REFUS_DIFF_NU, refus_git_gh, split_segments

        for seg in split_segments(str(ti.get("command") or "")):
            if refus_git_gh(seg) == _REFUS_DIFF_NU:
                print("[garde-headless] BLOQUE -- %s" % _REFUS_DIFF_NU, file=sys.stderr)
                return 2
    elif tool == "Read" and not ti.get("limit"):
        chemin = str(ti.get("file_path") or "")
        if chemin.lower().endswith(_NON_TEXTE) or not os.path.isfile(chemin):
            return 0
        with open(chemin, "rb") as f:
            trop = any(n > LIGNES_MAX_HEADLESS for n, _ in enumerate(f, 1))
        if trop:
            print("[garde-headless] BLOQUE -- Read entier d'un fichier de plus de %d lignes. Forme permise : Read "
                  "avec offset + limit (reperer la plage avec Grep -n)." % LIGNES_MAX_HEADLESS, file=sys.stderr)
            return 2
    return 0


def _racine_physique() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    try:
        data = json.load(sys.stdin)
        tool = data.get("tool_name", "")
        ti = data.get("tool_input") or {}

        if "--headless" in sys.argv[1:]:
            return _headless(tool, ti)

        if tool == "Read":
            chemin = str(ti.get("file_path", "")).replace("\\", "/").lower()
            if _dans_le_depot(chemin):
                # Mesure 9/11 : 33 Read « bornes » du depot = 71 % du volume des Read.
                # Une plage n'est bornee que si limit <= PLAGE_MAX ; offset seul = non borne.
                limit = ti.get("limit")
                if limit and int(limit) > PLAGE_MAX:
                    print(
                        f"[search-guard] BLOQUE -- plage Read de {limit} lignes sur le depot "
                        f"(max {PLAGE_MAX}). Forme permise : offset + limit <= {PLAGE_MAX}, "
                        "hub read_function_body (une fonction), get_file_skeleton (la structure).",
                        file=sys.stderr,
                    )
                    return 2
                if limit:
                    return 0
            elif ti.get("limit") or ti.get("offset"):
                return 0  # bounded read outside the repo -- unchanged
            try:
                size = os.path.getsize(ti.get("file_path", ""))
            except OSError:
                return 0  # missing file -- let Read surface its own error
            if size > SIZE_LIMIT:
                print(
                    f"[search-guard] BLOQUE -- Read non borne sur "
                    f"{ti.get('file_path', '')} ({size} o, ~{size // 70} L). "
                    "Deporte: hub read_function_body (une fonction), get_file_skeleton "
                    "(la structure), ou Read avec limit/offset (une plage ; le hub "
                    "`read` rend le fichier entier). Recherche large multi-fichiers : "
                    "introspect puis forge_deep_explore.",
                    file=sys.stderr,
                )
                return 2
            return 0

        if tool == "Grep":
            if ti.get("head_limit") == 0:
                print(
                    "[search-guard] BLOQUE -- Grep head_limit:0 = dump contenu "
                    "non borne. Mets un head_limit, ou delegue a Agent(Explore).",
                    file=sys.stderr,
                )
                return 2
            return 0

        return 0  # Glob and anything else: allowed
    except Exception:
        return 0  # fail-open -- never block on a guard bug


if __name__ == "__main__":
    sys.exit(main())
