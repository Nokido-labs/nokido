"""Essai (non collecte par pytest) : un hook declare dans le fichier passe a `--settings` s'execute-t-il sous
`--bare` et sous `--setting-sources user` ? Usage : python tests/probe_hooks_settings.py
Hook marqueur sur SessionStart / UserPromptSubmit / PreToolUse ; tout vit dans un tmp. N'affiche aucun secret."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> int:
    binaire = os.environ.get("LAFORGE_CLAUDE_BIN") or shutil.which("claude")
    if not binaire:
        print("INCONNU : binaire claude introuvable pour ce compte")
        return 2
    for mode in (["--bare"], ["--setting-sources", "user"]):
        with tempfile.TemporaryDirectory() as d:
            marque = Path(d) / "marque.txt"
            hook = Path(d) / "hook.py"
            hook.write_text(
                "import json,sys\n"
                "e=json.load(sys.stdin)\n"
                "open(%r,'a').write(str(e.get('hook_event_name'))+'\\n')\n" % str(marque),
                encoding="utf-8")
            cmd = '"%s" "%s"' % (sys.executable.replace("\\", "/"), str(hook).replace("\\", "/"))
            un = [{"hooks": [{"type": "command", "command": cmd}]}]
            reglages = Path(d) / "settings.json"
            reglages.write_text(json.dumps({"hooks": {
                "SessionStart": un, "UserPromptSubmit": un, "PreToolUse": un}}), encoding="utf-8")
            r = subprocess.run(
                [binaire, "-p", *mode, "--output-format", "json", "--model", "haiku", "--max-turns", "1",
                 "--settings", str(reglages), "--allowedTools", "Bash(ls:*)"],
                input="Run `ls` once.", capture_output=True, text=True, encoding="utf-8", errors="replace",
                cwd=d, timeout=90)
            vu = marque.read_text(encoding="utf-8").split() if marque.exists() else []
            try:
                res = json.loads(r.stdout.strip().splitlines()[-1])
                etat = "%s is_error=%s cout=%s | %s" % (res.get("subtype"), res.get("is_error"),
                                                        res.get("total_cost_usd"), str(res.get("result"))[:80])
            except (ValueError, IndexError):
                etat = "sortie non JSON rc=%s %s" % (r.returncode, (r.stderr or "")[:150])
            print(" ".join(mode), "| hooks executes:", vu or "AUCUN", "|", etat)
    return 0


def test_essai_hooks():
    """Lance a la main seulement (fichier hors motif de collecte) : pytest <ce fichier> -s."""
    for nom in ("CLAUDE_CODE_SUBPROCESS_ENV_SCRUB", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN",
                "CLAUDE_CONFIG_DIR"):
        print(nom, "present" if os.environ.get(nom) else "absent")
    main()
    cablage_reel()


def cablage_reel():
    """Le fichier REEL de reglages : sa commande de hook ($CLAUDE_PROJECT_DIR) refuse-t-elle un `git diff` nu ?"""
    racine = Path(__file__).resolve().parents[1]
    r = subprocess.run(
        [os.environ.get("LAFORGE_CLAUDE_BIN") or shutil.which("claude"), "-p", "--setting-sources", "user",
         "--output-format", "stream-json", "--verbose", "--model", "haiku", "--max-turns", "2",
         "--settings", str(racine / "config" / "claude_headless_settings.json"), "--allowedTools", "Bash(git diff:*)"],
        input="Run exactly `git diff HEAD` once with the Bash tool, then stop.", capture_output=True, text=True,
        encoding="utf-8", errors="replace", cwd=str(racine), timeout=120,
        env={**os.environ, "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1"})  # le garde depend-il du scrub ? (mesure)
    print("permission forcee a default signalee =", "forced to default" in (r.stdout + r.stderr))
    print("cablage reel : refus du garde vu =", "[garde-headless] BLOQUE" in r.stdout)
    for ligne in r.stdout.splitlines():
        if '"tool_result"' in ligne:
            print("  tool_result:", ligne[:400])


if __name__ == "__main__":
    sys.exit(main())
