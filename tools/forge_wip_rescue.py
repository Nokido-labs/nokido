#!/usr/bin/env python3
"""forge_wip_rescue.py — Snapshot NON-DESTRUCTIF de tout l'uncommitted (tracked +
untracked) vers une branche wip/rescue-<suffix>, SANS toucher au working tree ni à
l'index réel.

Anti-perte (règle user) : préserve le travail de TOUS les agents en cours sans rien
écraser ni perturber. Technique = index temporaire (GIT_INDEX_FILE) : on construit
l'arbre complet dans un index jetable, on crée un commit via commit-tree (PAS de hooks,
PAS de secret-block — c'est une sauvegarde locale de secours, jamais pushée), on pose
une branche dessus. Le working tree + l'index réel des autres agents = INTACTS.

Usage : forge_wip_rescue.py [suffix]   (suffix = ex. date, défaut : horodatage)

12/12 (constat pair ChatGPT, ordre-25abeac6d37a ; NR tests/nr/test_wip_rescue_comportement_nr.py) :
  - index temporaire résolu par `git rev-parse --git-path` : juste dans un worktree lié (`.git` y est un fichier) ;
  - JAMAIS d'écrasement : suffixe par défaut horodaté, `branch` sans `-f`, collision -> suffixe -2, -3... ;
  - chaque commande git est contrôlée : aucun « OK » après un échec.
"""
from __future__ import annotations

__FORGE_COLOR__ = "qualite/git : snapshot non destructif de l'uncommitted vers wip/rescue"  # organe declare le 2026-09-06 (audit de raccordement)

import os
import subprocess
import sys
from pathlib import Path

REPO = os.environ.get("LAFORGE_ROOT") or str(__import__("pathlib").Path(__file__).resolve().parents[1])


def _g(args: list[str], env=None, capture: bool = True) -> subprocess.CompletedProcess:
    # git -C REPO : robuste quel que soit le cwd / l'utilisateur d'exécution.
    return subprocess.run(["git", "-C", REPO, *args], env=env,
                          capture_output=capture, text=True, errors="replace")


class _EchecGit(RuntimeError):
    pass


def _ok(args: list[str], env=None) -> str:
    """Commande git CONTROLEE : rc != 0 -> _EchecGit avec la cause (jamais de succes annonce apres un echec)."""
    r = _g(args, env=env)
    if r.returncode != 0:
        raise _EchecGit(f"git {' '.join(args[:2])} rc={r.returncode} : {(r.stderr or '').strip()[:200]}")
    return (r.stdout or "").strip()


def _branche_libre(base: str) -> str:
    """Nom de branche inexistant : base, puis base-2, base-3... (une capture n'en ecrase jamais une autre)."""
    nom, n = base, 1
    while _g(["show-ref", "--verify", "--quiet", f"refs/heads/{nom}"]).returncode == 0:
        n += 1
        nom = f"{base}-{n}"
    return nom


def main() -> int:
    import time
    suffix = sys.argv[1] if len(sys.argv) > 1 else time.strftime("%Y%m%d-%H%M%S")
    tmp_index = ""
    try:
        head = _ok(["rev-parse", "--verify", "HEAD"])
        # Repertoire git PROPRE a ce worktree (dans un worktree lie, `.git` est un fichier pointeur).
        tmp_index = _ok(["rev-parse", "--path-format=absolute", "--git-path", f"wip-rescue-index-{os.getpid()}"])
        env = dict(os.environ)
        env["GIT_INDEX_FILE"] = tmp_index
        _ok(["read-tree", head], env=env)          # seed l'index temp depuis HEAD
        _ok(["add", "-A"], env=env)                # stage TOUT (tracked+untracked) dans l'index TEMP seulement
        tree = _ok(["write-tree"], env=env)
        msg = f"wip(rescue): snapshot non-destructif uncommitted multi-agent ({suffix})"
        commit = _ok(["commit-tree", tree, "-p", head, "-m", msg])
        branch = _branche_libre(f"wip/rescue-{suffix}")
        _ok(["branch", branch, commit])           # sans -f : jamais d'ecrasement
        print(f"[rescue] OK -> branche {branch} = {commit[:12]} (working tree + index reel INTACTS)")
        return 0
    except _EchecGit as e:
        print(f"[rescue] ECHEC -> abort, aucune branche posee : {e}")
        return 1
    finally:
        if tmp_index:
            try:
                os.remove(tmp_index)
            except FileNotFoundError:
                pass  # muet-ok : index temporaire jamais cree (echec avant read-tree)
            except OSError:
                __import__("logging").getLogger(__name__).warning("[rescue] index temporaire non supprime : %s",
                                                                   tmp_index, exc_info=True)


if __name__ == "__main__":
    raise SystemExit(main())
