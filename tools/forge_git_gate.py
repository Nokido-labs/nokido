#!/usr/bin/env python3
"""forge_git_gate.py — Filtre git CENTRAL de Nokido (routé par .githooks/).

Tout ce qui s'enregistre en local passe par CE filtre unique : les hooks shell ne
sont que des shims minces (zéro logique dupliquée). Composé des modules EXISTANTS
(anti-dup) :
  - secrets : scripts/precommit_secret_scan.py          -> BLOCK (fail-closed)
  - désync  : forge_swarm_blackboard (zone tree_locks)  -> WARN + auto-claim
  - qualité : forge_quality_gate                         -> WARN (fail-open)
  - egress  : app/forge_git_egress.py (pre-push)         -> son propre hook = filtre
              CENTRAL avant push (secrets/manifest/entropy/host-leak, profils par remote)

ANTI-PERTE (règle user) : au COMMIT on ne BLOQUE que les secrets. Désync + qualité
= warn. Jamais empêcher de SAUVER en local (= ne jamais perdre le travail). Le block
strict vit au PUSH (forge_git_egress), filtre central avant GitHub/Codeberg.

Sous-commandes (appelées par les hooks) :
  precommit            scan staged : secrets(block) + désync(warn+claim) + qualité(warn)
  prepare-msg <file>   injecte trailer X-Agent / X-Agent-Channel (auteur git = user)
"""
from __future__ import annotations

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

__FORGE_COLOR__ = "immunitaire/guard : filtre git central (routes .githooks)"  # organe declare le 2026-09-06 (audit de raccordement)

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable

# nom agent -> canal (réutilise la nomenclature network de nokido_hub)
#
# ⚠️ N'INSCRIRE ICI QUE DES AGENTS AU TRANSPORT UNIVOQUE. Cette table est le REPLI
# consulté quand `LAFORGE_AGENT_CHANNEL` n'est pas posé : elle DÉDUIT, elle ne mesure
# pas. `CLAUDE` en a été RETIRÉ le 2026-09-06 (owner : « comment stdio ? claude code
# est mcp http ! ») : le même nom couvre Claude Desktop, qui passe bien par le pont
# stdio, ET Claude Code, qui parle au hub en HTTP. La table tranchait pour
# `STDIO_CLAUDE`, donc elle étiquetait FAUX tout commit Claude Code dont le chemin ne
# posait pas le canal — mesuré sur `5e8b34884`. Le hook rend `UNKNOWN` pour un agent
# absent d'ici, et c'est le comportement voulu : un repli qui INVENTE une valeur
# précise se lit ensuite comme une mesure, alors qu'un `UNKNOWN` se voit et se corrige.
# `BRIDGE` reste : le pont stdio EST stdio, son transport ne dépend pas de l'appel.
_CHANNEL = {
    "BRIDGE": "STDIO_CLAUDE", "COWORK": "COWORK",
    "GEMINI": "GEMINI_OAUTH", "CLINE": "CLINE_MCP", "CODEX": "CODEX", "COPILOT": "COPILOT",
    "ANTIGRAVITY": "GEMINI_OAUTH", "AGY": "GEMINI_OAUTH",
}
AGY_ALIAS = {"AGY": "ANTIGRAVITY"}



# Ecriture manuelle dans rag_fts (contenu externe depuis le 18/11) : meme motif que la regle d'or.
_RE_RECIDIVE_RAG_FTS = re.compile(r"(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|DELETE\s+FROM|UPDATE)\s+\"?rag_fts"
                                  r"(?![_a-zA-Z0-9])(?!\s*\(\s*rag_fts\s*\))", re.I)

def _git(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True,
                          cwd=str(ROOT), errors="replace")


def _staged_files() -> list[str]:
    r = _git(["diff", "--cached", "--name-only", "--diff-filter=ACM"])
    return [f.strip() for f in r.stdout.splitlines() if f.strip()]


def _agent() -> str:
    """Identité de l'agent courant : env LAFORGE_AGENT / ANTIGRAVITY_AGENT, sinon marqueur .nokido.agent du worktree,
    sinon UNKNOWN."""
    for _var in ("LAFORGE_AGENT", "FORGE_AGENT_NAME", "LAFORGE_AGENT_NAME"):
        if os.environ.get(_var, "").strip():
            _val = os.environ[_var].strip().upper()
            return AGY_ALIAS.get(_val, _val)
    if os.environ.get("ANTIGRAVITY_AGENT") == "1" or os.environ.get("GEMINI_CLI") == "1":
        return "ANTIGRAVITY"
    m = ROOT / ".nokido.agent"
    if m.exists():
        for line in m.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.lower().startswith("agent="):
                _val = line.split("=", 1)[1].strip()
                if not _val:
                    return "UNKNOWN"
                return AGY_ALIAS.get(_val.upper(), _val)
    # Repli mesure 2026-07-30 : sous le compte sandbox (commits via le hub) aucune
    # des sources ci-dessus n'est definie et le claim sortait anonyme — un verrou
    # qui ne nomme pas son porteur ne coordonne rien. On NE codifie PAS un agent en
    # dur (le depot est partage : ce serait mentir pour les autres surfaces) ; on
    # rend l'identite GIT reelle, prefixee pour ne pas la confondre avec un agent
    # declare du registre.
    try:
        _who = subprocess.run(["git", "config", "user.name"], capture_output=True,
                              text=True, timeout=10, errors="replace").stdout.strip()
        if _who:
            return f"GIT:{_who}".upper()
    except Exception as e:  # noqa: BLE001
        print(f"[gate] identite git illisible ({type(e).__name__})")
    return "UNKNOWN"


# ── pre-commit : secrets(block) + désync(warn+claim) + qualité(warn) ────────────


def _scan_secrets() -> int:
    scan = ROOT / "scripts" / "precommit_secret_scan.py"
    if not scan.exists():
        return 0
    return subprocess.run([PY, str(scan)], cwd=str(ROOT)).returncode


def _desync_warn_and_claim(files: list[str]) -> None:
    """Best-effort, JAMAIS bloquant. Lit la zone tree_locks du blackboard, signale les
    fichiers déjà claim par un AUTRE agent (collision = désync), puis auto-republie le
    claim de l'agent courant. C'est la 2e couche anti-désync (enforced au choke-point,
    quel que soit le canal), complément du protocole coopératif de RULES_SHARED."""
    if str(ROOT / "app") not in sys.path:
        sys.path.insert(0, str(ROOT))
    from nokido_agent.app.forge_swarm_blackboard import apply_fact, read_zone  # type: ignore

    agent = _agent().upper()
    try:
        z = read_zone("tree_locks")
        facts = z.get("facts", []) if isinstance(z, dict) else []
    except Exception:
        facts = []
    for fact in facts:
        owner = str(fact.get("worker_id", "")).upper()
        if owner and owner != agent:
            val = str(fact.get("value", ""))
            hit = [f for f in files if f in val]
            if hit:
                print(f"[gate][DESYNC] {', '.join(hit[:5])} déjà claim par {owner} "
                      f"-> collision possible (warn, NON bloquant). Coordonner/rebase.")
    try:
        import asyncio

        asyncio.run(apply_fact(
            "tree_locks",
            f"{agent} commit: {', '.join(files[:20])}",
            # `source=` et non `worker_id=` (parametre inexistant : l'appel levait
            # un TypeError avale par le except, donc AUCUN claim n'a jamais ete
            # publie). `ring=2` obligatoire : tree_locks n'est pas dans la table
            # des zones, donc le defaut trusted-only (2) s'applique et le defaut
            # du parametre (4) serait refuse par l'ACL. Revele le 2026-07-30 par
            # la journalisation de ce meme chemin d'erreur.
            key=agent.lower(), category="edit_claim", source=agent, ring=2,
        ))
    except Exception as e:
        print(f"[gate] claim tree_locks NON publie: {str(e)[:80]}")


def _quality_warn(files: list[str]) -> None:
    pys = [f for f in files if f.endswith(".py")]
    if not pys:
        return
    if str(ROOT / "app") not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        from nokido_agent.app.forge_quality_gate import block_if_failing  # type: ignore
    except Exception:
        return
    for f in pys:
        try:
            block_if_failing(str(ROOT / f))
        except Exception as e:
            # Le MOTIF avant le chemin : un chemin de depot consomme ~90 des
            # 100 caracteres et coupait la cause, si bien que l'avertissement
            # semblait designer le fichier commite. Mesure du 2026-09-12 : la
            # cause reelle etait `WORKSPACE_GUARD: subprocess.Popen interdit`,
            # levee pour TOUS les fichiers -- le gate n'avait donc rien
            # verifie, et le disait d'une facon qui accusait le code.
            print(f"[gate][quality][warn] {type(e).__name__}: "
                  f"{str(e)[:200]} (fichier: {f})")


# Jeton de caviardage du pare-feu ([IP_INTERNAL_n], [PATH_WIN_n], [SECRET_n]...) : JAMAIS une valeur.
# Copie de app/forge_ordres_bureau.py::RE_JETON_CAVIARDAGE (pas d'import : le gate ne casse jamais sur un
# module tiers) ; l'egalite des deux est verrouillee par tests/nr/test_gate_jetons_caviardage_nr.py.
_RE_JETON = re.compile(r"\[[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*_\d+\]")
# Fichiers dont c'est le VOCABULAIRE : un instrument ne lit pas sa propre doctrine.
_JETONS_EXCLUS = ("tools/forge_git_gate.py", "app/forge_ordres_bureau.py", "app/forge_semantic_firewall.py",
                  "tests/nr/test_gate_jetons_caviardage_nr.py")


def jetons_ajoutes(diff: str) -> dict:
    """{fichier: [jetons]} AJOUTES par un diff unifie : un jeton aussi present dans une ligne retiree du meme
    fichier (ligne deplacee ou reformulee) n'est pas compte."""
    from collections import Counter

    plus, moins, fichier = {}, {}, None
    for ligne in diff.splitlines():
        if ligne.startswith("+++ "):
            fichier = ligne[4:].strip()
            fichier = fichier[2:] if fichier.startswith("b/") else fichier
            continue
        if ligne.startswith("--- ") or fichier is None or fichier in _JETONS_EXCLUS:
            continue
        if ligne.startswith("+"):
            plus.setdefault(fichier, Counter()).update(_RE_JETON.findall(ligne))
        elif ligne.startswith("-"):
            moins.setdefault(fichier, Counter()).update(_RE_JETON.findall(ligne))
    out = {}
    for f, c in plus.items():
        net = c - moins.get(f, Counter())
        if net:
            out[f] = sorted(net.elements())
    return out


#: Code et donnees : un jeton ajoute y est une valeur PERDUE (le programme, le test ou le jeu de reference porte le
#: jeton au lieu de l'adresse). La doc peut citer un jeton (revue, journal) : elle avertit seulement.
_CAVIARDAGE_BLOQUANT = (".py", ".ts", ".js", ".mjs", ".toml", ".json", ".jsonl", ".ps1", ".yml", ".yaml")
_CAVIARDAGE_EXEMPTION = "caviardage-ok"


def _sans_lignes_exemptees(diff: str) -> str:
    """Retire du diff les lignes ajoutees qui portent `caviardage-ok` (test qui manipule VOLONTAIREMENT un texte
    caviarde : test_tray_commandes_presse_papier_nr, seul cas legitime de la mesure du 17/12)."""
    return "\n".join(l for l in diff.splitlines() if not (l.startswith("+") and _CAVIARDAGE_EXEMPTION in l))


def _jetons_caviardage_gate(files: list[str]) -> int:
    """P1_gate_jetons_de_caviardage : un executeur avait recopie [IP_INTERNAL_1] dans SECURITY.md (2584d3d70), puis
    un lot AGY dans un test (33e203e60, 17/12). Observation du 26/10 au 17/12, PROMU apres mesure du bruit (6
    declenchements / 4423 commits rejoues, job_c9a0f528c143) : 1 = bloque (code/donnees), 0 sinon ; la doc avertit.
    Outil en panne : DIT « NON verifie », ne bloque pas (le gate ne casse jamais sur son propre outil)."""
    try:
        r = _git(["diff", "--cached", "-U0", "--"] + list(files))
        trouves = jetons_ajoutes(_sans_lignes_exemptees(r.stdout or ""))
    except Exception as e:  # noqa: BLE001
        print(f"[gate][caviardage] NON verifie ({type(e).__name__}: {str(e)[:60]})")
        return 0
    bloquants = {f: js for f, js in trouves.items() if f.lower().endswith(_CAVIARDAGE_BLOQUANT)}
    for f, js in trouves.items():
        niveau = "BLOQUE" if f in bloquants else "warn"
        print(f"[gate][caviardage][{niveau}] jeton(s) AJOUTE(S) a la place d'une valeur -- {f} : "
              f"{', '.join(js[:5])}{' ...' if len(js) > 5 else ''}")
    if bloquants:
        print(f"  restaurer la valeur reelle ; test qui manipule volontairement un texte caviarde : "
              f"`# {_CAVIARDAGE_EXEMPTION}` sur la ligne")
    return 1 if bloquants else 0


def _jetons_caviardage_warn(files: list[str]) -> None:
    """Compatibilite (appelants historiques) : le controle vit dans _jetons_caviardage_gate."""
    _jetons_caviardage_gate(files)


def _firehose_warn(files: list[str]) -> None:
    """Garde anti-régression (incident 47GB/OOM 2026-06-11) : subprocess sans errors=,
    readTextFile-whole en .ts, CREATE TABLE sans purge. WARN, jamais bloquant."""
    try:
        if str(ROOT / "tools") not in sys.path:
            sys.path.insert(0, str(ROOT))
        from nokido_agent.tools.forge_firehose_guard import scan  # type: ignore

        warns = scan(files)
        if warns:
            print("[gate][firehose][warn] anti-régression incident 47GB :")
            for w in warns:
                print(f"  ! {w}")
    except Exception as e:
        print(f"[gate][firehose] skip: {str(e)[:80]}")


def _syntax_warn(files: list[str]) -> None:
    """AST-parse les .py stagés. Un .py cassé qui atteint HEAD fait fail-close le hub
    au reboot SANS message (incident 2026-06-16 : firewall + forge_mcp_registry commités
    cassés). WARN LOUD, jamais bloquant (anti-perte) ; le hard-gate est au boot
    (forge_boot_syntax_check.py)."""
    import ast

    bad: list[str] = []
    for f in files:
        if not f.endswith(".py"):
            continue
        try:
            ast.parse((ROOT / f).read_text(encoding="utf-8", errors="replace"), filename=f)
        except SyntaxError as e:
            bad.append(f"{f}:{e.lineno}: {e.msg}")
        except Exception as e:  # illisible n'est PAS sain : on le dit au lieu de passer
            print(f"[gate][syntax] {f}: NON verifie ({type(e).__name__})")
            continue
    if bad:
        print("[gate][syntax][warn] *** .py CASSE commite -> hub fail-close au reboot ***")
        for b in bad:
            print(f"  BROKEN {b}")
        print("  (non bloquant - anti-perte - mais CORRIGE avant reboot/reload)")


def _recidive_warn(files: list[str]) -> None:
    """Garde anti-RECIDIVE (mandat owner 2026-07-29, mesure forge_recurrence_audit).

    Deux motifs d'echec sont re-consignes depuis mai sans jamais cesser, parce que
    leur seul garde-fou etait une note a se rappeler. Ce qui a effectivement tenu
    cette annee, ce sont les regles CABLEES (bash_guard, hook_recon_first,
    forge_tool_gate) : on ne les viole pas, on s'y adapte. D'ou ce check.

      1. `chemin_erreur_muet` (74 memoires, mai -> juillet) : un handler dont le
         corps est un `pass`/`continue` nu rend le defaut INDIAGNOSTICABLE. Paye
         encore le 29-07 : la branche NotFound de readOneHeartbeat etait muette,
         ce qui a coute plusieurs tours juste pour ELIMINER une piste.
      2. `mauvaise_cible_ecriture` (25 memoires, mai -> juillet) : ecrire dans
         `rag_fts` n'indexe RIEN pour le moteur, qui lit `rag_chunks_fts` (FTS a
         contenu externe, sans trigger). Paye le 29-07 : une these ingeree,
         embeddee, et pourtant invisible a la recherche.

    WARN, jamais bloquant : la doctrine du gate est anti-perte, et ce fichier
    lui-meme contient des `except: pass` legitimes. Echappatoire explicite :
    `# muet-ok` sur la ligne du handler quand le silence est voulu.
    """
    import ast

    muets: list[str] = []
    cibles: list[str] = []
    for f in files:
        if not f.endswith(".py") or f.startswith("tests/") or "/tests/" in f:
            continue
        try:
            src = (ROOT / f).read_text(encoding="utf-8", errors="replace")
            arbre = ast.parse(src, filename=f)
        except Exception as e:
            print(f"[gate][recidive] {f} illisible/non parsable: {str(e)[:60]}")
            continue
        lignes = src.splitlines()
        for noeud in ast.walk(arbre):
            if not isinstance(noeud, ast.ExceptHandler):
                continue
            corps = noeud.body
            if len(corps) == 1 and isinstance(corps[0], (ast.Pass, ast.Continue)):
                # Le marqueur se lit sur la ligne du HANDLER **ou** sur celle de
                # son corps. C'est le `pass` qui est muet, et c'est la que
                # l'auteur l'ecrit spontanement : sept marqueurs poses de bonne
                # foi n'avaient RIEN marque (mesure 2026-09-21), et leurs sites
                # restaient signales commit apres commit.
                #
                # On elargit ou le gate LIT, jamais ce qu'il EXIGE : `muet-ok`
                # reste une declaration explicite, et un marqueur eloigne
                # n'absout rien (verifie par un test symetrique).
                a_lire = {noeud.lineno, corps[0].lineno}
                if any("muet-ok" in lignes[n - 1]
                       for n in a_lire if 0 < n <= len(lignes)):
                    continue
                muets.append(f"{f}:{noeud.lineno}")
        # rag_fts est a contenu externe, tenu par les triggers rag_fts_* : toute ecriture manuelle
        # est une recidive. Meme motif que la regle d'or laforge-ecriture-manuelle-rag-fts
        # (forge_golden_rules_ast._RE_ECRIT_RAG_FTS) : insensible a la casse et aux espaces -- avant le
        # 18/11, une cible en minuscules contre src.upper() rendait ce detecteur muet. Les commandes
        # rag_fts(rag_fts) ('rebuild', 'integrity-check') restent valides.
        if _RE_RECIDIVE_RAG_FTS.search(src):
            if "rag_chunks_fts" not in src:
                cibles.append(f)

    if muets:
        print(f"[gate][recidive][warn] chemin d'erreur MUET (motif re-consigne 74x "
              f"depuis mai) — {len(muets)} site(s) :")
        for m in muets[:12]:
            print(f"  ! {m} — avale sans trace ; journalise, ou marque `# muet-ok`")
        if len(muets) > 12:
            # UNE BORNE DIT COMBIEN, PAS SEULEMENT TROP.
            #
            # Mesure du 2026-09-21 : `tools/nokido_hub.py` portait 22 sites, le
            # gate en montrait 12 et se taisait sur les 10 autres. Huit sites
            # corriges -> le gate reaffiche 12, dont neuf jamais vus. Un compte
            # identique d'un commit a l'autre se lit « rien n'a bouge », alors
            # que le travail avait porte : une borne muette transforme un
            # PROGRES en SURPLACE.
            #
            # Meme motif que le `text[:3000]` qui avait detruit le corps de 377
            # documents de veille. Borner est legitime ; taire la coupure, non.
            print(f"  ... et {len(muets) - 12} autre(s) NON affiche(s) — "
                  f"la liste est bornee, le defaut ne l'est pas")
    if cibles:
        print("[gate][recidive][warn] MAUVAISE cible d'indexation (motif re-consigne 25x) :")
        for c in cibles:
            print(f"  ! {c} — ecrit dans rag_fts sans toucher rag_chunks_fts,")
            print("      or c'est rag_chunks_fts que forge_rag_engine._lexical() lit.")


def _alignment_warn(files) -> None:
    """P6 non-regression d'alignement : surface le verdict alignment_health au commit.
    WARN seulement (coherent avec l'anti-perte du gate : seul un secret bloque ; bloquer
    la derive empecherait de commit le fix de la derive). Best-effort, ne leve jamais."""
    try:
        try:
            from nokido_agent.tools.forge_alignment_invariants import alignment_health
        except Exception:
            import importlib.util as _u
            _p = Path(__file__).resolve().parent / "forge_alignment_invariants.py"
            _s = _u.spec_from_file_location("forge_alignment_invariants", _p)
            _m = _u.module_from_spec(_s)
            _s.loader.exec_module(_m)
            alignment_health = _m.alignment_health
        h = alignment_health()
        v = h.get("verdict")
        if v != "ALIGNED":
            print(f"[gate][ALIGNEMENT] DERIVE: {v} ({h.get('enforced')}/{h.get('total')} enforced) -> verifier avant push")
        else:
            print(f"[gate][ALIGNEMENT] OK {h.get('enforced')}/{h.get('total')} ENFORCED")
    except Exception as e:
        print(f"[gate][ALIGNEMENT] NON verifie ({type(e).__name__}: {str(e)[:60]})")


def _ps1_parse_gate(files: list[str]) -> int:
    """Parse-check les .ps1 stages via l'analyseur PowerShell. BLOQUE sur erreur.

    Meme raison que _ts_parse_gate, autre organe : un .ts casse tue le SUPERVISEUR,
    un .ps1 casse tue le DEMARRAGE — nokido_start.ps1 amorce les 55 services, et une
    erreur de syntaxe y rend la flotte injoignable sans qu'aucun gate en aval ne le
    voie. Mesure 2026-08-26 : un tiret cadratin et des guillemets typographiques
    ajoutes dans ce fichier ASCII PUR le rendaient non parsable sous PS 5.1 — le
    commit serait passe, le prochain demarrage aurait echoue.

    Discipline identique : preuve POSITIVE seulement (l'analyseur rend des erreurs),
    powershell introuvable = skip ANNONCE, et le denominateur est imprime — « rien
    trouve » ne doit jamais se lire comme « tout verifie ».
    """
    import shutil as _shutil

    ps = [f for f in files if f.lower().endswith((".ps1", ".psm1"))]
    if not ps:
        return 0
    exe = _shutil.which("powershell") or _shutil.which("pwsh") or ""
    if not exe:
        print(f"[gate][ps1] powershell introuvable — {len(ps)} .ps1 NON verifie(s) "
              f"(skip, pas un blocage)")
        return 0

    casses: list[str] = []
    vus = 0
    for f in ps:
        cible = str(ROOT / f).replace("'", "''")
        script = (
            "$e=$null;$t=$null;"
            "[System.Management.Automation.Language.Parser]::ParseFile("
            f"'{cible}',[ref]$t,[ref]$e)|Out-Null;"
            "if($e.Count){$e|Select-Object -First 3|ForEach-Object{"
            "Write-Output ('L'+$_.Extent.StartLineNumber+': '+$_.Message)}}"
            "else{Write-Output 'PARSE_OK'}"
        )
        try:
            pr = subprocess.run(
                [exe, "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=60,
            )
        except Exception as e:  # noqa: BLE001 — outil injouable != code casse
            print(f"[gate][ps1] {f}: analyse injouable ({str(e)[:60]}) — non bloquant")
            continue
        sortie = (pr.stdout or "").strip()
        if "PARSE_OK" in sortie:
            vus += 1
            continue
        if not sortie:
            # Ni OK ni erreur : on n'a PAS PU regarder. Ce n'est pas un feu vert.
            print(f"[gate][ps1] {f}: analyseur muet — NON verifie")
            continue
        vus += 1
        for ligne in sortie.splitlines()[:3]:
            casses.append(f"{f}: {ligne[:130]}")

    if casses:
        print("[gate][ps1] *** .ps1 NON PARSABLE -> le demarrage de la flotte echouerait ***")
        for c in casses:
            print(f"  BROKEN {c}")
        print(_conseil_bloque("ps1"))
        return 1
    if vus < len(ps):
        print(f"[gate][ps1] {vus}/{len(ps)} .ps1 analyses — le reste n'a PAS pu etre verifie")
    else:
        print(f"[gate][ps1] OK — {vus} fichier(s) .ps1 parsent")
    return 0


# ── Garde transitoires / verrous orphelins (demande owner R7 demande_b623ecc7915c) ──────────────────────────────
# Livre par OPENCODE_GPTOSS (job_ff49eb01) ; son commit avait ete REFUSE par la garde syntaxique (insertion au milieu
# du docstring de _ts_parse_gate) -- applique et repare a l'integration.
# 17/12 (L4R-HERM-001) : requirements-build.lock = entrees du build de release epinglees par empreinte.
_VERROUS_LEGITIMES = {"requirements-ci.lock", "vendor.lock", "requirements-build.lock"}


def _fichiers_transitoires(ajoutes: list[str], modifies: list[str]) -> list[str]:
    """Fichiers AJOUTES transitoires ou verrous orphelins a bloquer, plus tout marqueur de worktree.

    - *.tmp, *.swp, *.swo, *~ ajoutes ;
    - *.lock ajoute dont le nom de base n'est pas dans _VERROUS_LEGITIMES ;
    - `.nokido.agent` (nom de base), ajoute OU modifie : marqueur d'identite LOCAL d'un worktree.
    Un verrou deja suivi qui change (dans `modifies`) n'est PAS un orphelin.
    """
    bloques = []
    for f in ajoutes:
        name = Path(f).name
        if name.endswith((".tmp", ".swp", ".swo", "~")) or name == ".nokido.agent" or (
                name.endswith(".lock") and name not in _VERROUS_LEGITIMES):
            bloques.append(f)
    bloques.extend(f for f in modifies if Path(f).name == ".nokido.agent")
    return bloques


def _transitoires_gate(files: list[str]) -> int:
    """Lit l'index (A -> ajoutes ; M/C/R -> modifies, chemin = derniere colonne) et BLOQUE les transitoires."""
    r = _git(["diff", "--cached", "--name-status", "--diff-filter=ACMR"])
    ajoutes: list[str] = []
    modifies: list[str] = []
    for ligne in (l.strip() for l in r.stdout.splitlines()):
        parts = ligne.split("\t") if ligne else []
        if len(parts) < 2:
            continue
        if parts[0].startswith("A"):
            ajoutes.append(parts[-1])
        elif parts[0].startswith(("M", "C", "R")):
            modifies.append(parts[-1])
    bloques = _fichiers_transitoires(ajoutes, modifies)
    if not bloques:
        return 0
    for b in bloques:
        print(f"[gate][transitoires] BLOQUE : {b} (fichier transitoire, verrou orphelin ou marqueur de worktree)")
    print(f"[gate][transitoires] {len(bloques)} fichier(s) bloque(s) : les retirer de l'index (git restore --staged)")
    return 1


def _ts_parse_gate(files: list[str]) -> int:
    """Parse-check les .ts stagés via `deno lint --json`. BLOQUE sur erreur de PARSE.

    Pourquoi BLOQUANT, à la différence de _syntax_warn (.py = warn) : un .py cassé fait
    fail-close le hub, mais un .ts cassé tue LE SUPERVISEUR — et les 52 services avec
    lui — sans qu'aucun hard-gate n'existe en aval (le superviseur n'a pas d'équivalent
    de forge_boot_syntax_check). Mesure 2026-07-29 : ni les hooks ni les 7 workflows CI
    ne validaient le moindre .ts, et les deux patchs de supervisor.ts du jour ont dû
    être lintés À LA MAIN. L'anti-perte reste servi : `git commit --no-verify`.

    On ne bloque QUE sur une preuve POSITIVE d'erreur de parse (champ `errors` du JSON).
    Le style est ignoré : supervisor.ts porte 12 diagnostics préexistants (imports
    `https:`, `catch {}` vides, `tierFor` inutilisée) qui feraient échouer tout commit.
    deno introuvable = skip ANNONCÉ, jamais un blocage : « je ne peux pas voir » n'est
    pas « c'est cassé » (le compte sandbox, lui, ne voit pas le binaire du profil owner).
    """
    import json as _json
    import os as _os
    import re as _re
    import shutil as _shutil

    ts = [f for f in files if f.endswith((".ts", ".tsx"))]
    if not ts:
        return 0
    deno = ""
    try:  # source unique : la déclaration ${DENO} de services.toml
        _toml = (ROOT / "proxy_deno" / "core" / "services.toml").read_text("utf-8", "ignore")
        _m = _re.search(r'^\s*DENO\s*=\s*"([^"]+)"', _toml, _re.M)
        if _m and _os.path.exists(_m.group(1)):
            deno = _m.group(1)
    except Exception:  # noqa: BLE001 — muet-ok : le repli ci-dessous couvre le cas
        pass
    # Repli MACHINE-WIDE. Mesure 2026-07-30 : ${DENO} de services.toml pointe le
    # profil owner (C:/Users/<owner>/.deno), INVISIBLE des comptes de service —
    # donc le gate .ts skippait sur TOUT commit passant par le hub, parse comme
    # types. Une copie sous ProgramData est lisible par tous les comptes. On ne
    # modifie surtout PAS ${DENO} lui-meme : il pilote le superviseur, un chemin
    # faux y couperait les 52 services.
    if not deno:
        for _cand in ("C:/ProgramData/deno/deno.exe", "C:/ProgramData/Nokido/deno.exe"):
            if _os.path.exists(_cand):
                deno = _cand
                break
    deno = deno or _shutil.which("deno") or ""
    if not deno:
        print(f"[gate][ts] deno introuvable — {len(ts)} .ts NON verifie(s) (skip, pas un blocage)")
        return 0

    # DENO_DIR PARTAGE -- sans lui, ce gate n'a jamais rendu de verdict de TYPE
    # sur un commit passant par un compte de service. Chaine mesuree le
    # 2026-09-02, en trois temps :
    #   1. le cache par defaut se resout sous le profil du compte courant ; pour
    #      un compte sandbox (HOME = C:\\Users\\Default) le chemin est INVALIDE
    #      -> `deno check` sort rc=1 avec « La syntaxe du nom de fichier [...]
    #      est incorrecte », SANS code TSxxxx, donc classe « ignore » plus bas ;
    #   2. avec un DENO_DIR valide mais VIDE, le check doit telecharger
    #      deno.land/std -> WinError 10013, l'egress etant ferme a ce compte ;
    #   3. cache peuple UNE FOIS depuis un compte en ligne -> le check passe
    #      hors ligne, en deux secondes.
    # Autrement dit : le gate trouvait bien deno et l'executait, mais son verdict
    # de type etait structurellement inatteignable. Il l'annoncait honnetement
    # (« absence de verdict, pas un feu vert ») -- il ne mentait pas, il ne
    # protegeait simplement personne sur ce chemin-la.
    _env = dict(_os.environ)
    if not _env.get("DENO_DIR"):
        _partage = "C:/ProgramData/deno/cache"
        if _os.path.isdir(_partage):
            _env["DENO_DIR"] = _partage
        else:
            print("[gate][ts] DENO_DIR partage absent (%s) -- le type-check peut "
                  "ne rendre AUCUN verdict sous un compte de service" % _partage)

    broken: list[str] = []
    verifies = 0
    for f in ts:
        try:
            pr = subprocess.run(
                [deno, "lint", "--json", str(ROOT / f)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=90, env=_env,
            )
        except Exception as e:  # noqa: BLE001 — outil injouable != code casse
            print(f"[gate][ts] {f}: lint injouable ({str(e)[:60]}) — non bloquant")
            continue
        if pr.returncode == 0:
            verifies += 1
            continue
        errs = []
        try:
            _j = _json.loads(pr.stdout or "{}") or {}
            errs = _j.get("errors") or []
            if _j.get("checked_files"):
                verifies += 1
        except Exception:  # noqa: BLE001 — JSON illisible : on n'invente pas une panne
            errs = []
        for e in errs[:3]:
            broken.append(f"{e.get('filename') or f}: {str(e.get('message', ''))[:120]}")
        # rc != 0 SANS `errors` = diagnostics de style seulement -> on laisse passer

    if broken:
        print("[gate][ts] *** .ts NON PARSABLE -> le superviseur ne demarrerait plus ***")
        for b in broken:
            print(f"  BROKEN {b}")
        print(_conseil_bloque("ts"))
        return 1

    # TYPE-check (2026-07-30). Le parse ne prouve que la LISIBILITE : un .ts qui parse
    # avec une erreur de type passait, et le superviseur tombe au runtime. Mesure du
    # jour : `deno check` sortait 18 diagnostics sur proxy_deno la ou le lint disait OK
    # (err `unknown` deference, surcharge WebAssembly, worker type comme une fenetre).
    # Stock ramene a 0 par le commit 17dd2327 -> on peut BLOQUER sans refuser tout.
    # Restreint a proxy_deno : le reste du depot porte le corpus SWE-bench (eval_repos),
    # qui n'est pas notre code et n'a pas a passer nos regles.
    vivants = [f for f in ts if f.replace("\\", "/").startswith("proxy_deno/")]
    mal_types: list[str] = []
    types_vus = 0  # compte les fichiers REELLEMENT type-checkes (cf. faux vert ci-dessous)
    for f in vivants:
        try:
            pr = subprocess.run(
                [deno, "check", str(ROOT / f)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=180, env=_env,
            )
        except Exception as e:  # noqa: BLE001 — outil injouable != code casse
            print(f"[gate][ts] {f}: check injouable ({str(e)[:60]}) — non bloquant")
            continue
        if pr.returncode == 0:
            types_vus += 1
            continue
        sortie = (pr.stderr or "") + (pr.stdout or "")
        # preuve POSITIVE seulement : un code TSxxxx. Sinon (reseau, cache, permission)
        # on n'invente pas une panne de typage.
        codes = _re.findall(r"TS\d{4}", sortie)
        if not codes:
            print(f"[gate][ts] {f}: check rc={pr.returncode} sans code TS — ignore")
            continue
        types_vus += 1
        premiere = next((l.strip() for l in sortie.splitlines() if "TS" in l and "ERROR" in l), codes[0])
        mal_types.append(f"{f}: {premiere[:130]}")
    if mal_types:
        print("[gate][ts] *** ERREUR DE TYPE -> le superviseur peut tomber au runtime ***")
        for m in mal_types:
            print(f"  TYPE {m}")
        print(_conseil_bloque("ts"))
        return 1
    # « aucune erreur » n'est PAS « verifie » : un check injouable laisse la liste
    # vide exactement comme un fichier sain. Regression introduite puis mesuree le
    # 2026-07-30 — le gate annoncait « types OK » sur 0 fichier reellement analyse.
    if types_vus:
        print(f"[gate][ts] types OK — {types_vus}/{len(vivants)} fichier(s) proxy_deno")
    if vivants and types_vus < len(vivants):
        print(f"[gate][ts] {len(vivants) - types_vus} fichier(s) NON type-checkes "
              f"— absence de verdict, pas un feu vert")

    if verifies < len(ts):
        # « rien trouve » n'est pas « je ne peux pas voir » : on ne rassure jamais a tort.
        print(f"[gate][ts] {verifies}/{len(ts)} .ts analyses — le reste n'a PAS pu etre verifie")
    else:
        print(f"[gate][ts] OK — {verifies} fichier(s) .ts parsent")
    return 0


# ── Soupape ANTI-PERTE ETROITE (decision owner 2026-09-24) ──────────────────────
# « Ne jamais empecher de SAUVER » (regle user), mais la soupape precedente -- conseiller
# `--no-verify` quand un .ts/.ps1 bloque -- desarmait AUSSI le scan de secrets. La derogation
# vise desormais LE CONTROLE FAUTIF, nommement, et laisse une TRACE : sans trace ecrite, pas de
# derogation (fail-closed). Le scan de secrets n'est JAMAIS derogeable : il tourne avant tout.
_DEROGEABLES = ("ts", "ps1", "caviardage")
_TRACE_DEROGATIONS = ROOT / "sandbox" / "git_gate_derogations.jsonl"


def _derogations() -> set:
    """Controles que `LAFORGE_GATE_DEROGATION` (liste separee par des virgules) autorise a sauter."""
    demande = {x.strip().lower() for x in os.environ.get("LAFORGE_GATE_DEROGATION", "").split(",") if x.strip()}
    refuses = sorted(demande - set(_DEROGEABLES))
    if refuses:
        print(f"[gate] derogation IGNOREE pour {refuses} : seuls {list(_DEROGEABLES)} sont derogeables "
              f"(le scan de secrets ne l'est jamais)")
    return demande & set(_DEROGEABLES)


def _tracer_derogation(controle: str, files: list[str]) -> bool:
    """Ecrit la derogation AVANT de l'accorder. False si la trace ne peut pas s'ecrire."""
    import json
    try:
        _TRACE_DEROGATIONS.parent.mkdir(parents=True, exist_ok=True)
        with open(_TRACE_DEROGATIONS, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": __import__("time").strftime("%Y-%m-%dT%H:%M:%S"), "controle": controle,
                                 "agent": _agent(), "nb_fichiers": len(files), "fichiers": files[:50]},
                                ensure_ascii=False) + "\n")
        return True
    except OSError as e:
        print(f"[gate] trace de derogation IMPOSSIBLE ({type(e).__name__}) -> derogation REFUSEE")
        return False


def _conseil_bloque(controle: str) -> str:
    return (f"  commit BLOQUE par le controle {controle}. Corrige ; pour SAUVER le travail sans CE "
            f"controle seulement : LAFORGE_GATE_DEROGATION={controle} git commit ...\n"
            f"  (scan de secrets toujours actif, derogation tracee dans sandbox/git_gate_derogations.jsonl ;"
            f" pas de --no-verify : il desarme aussi le scan de secrets)")


def _bloquant_ou_derogation(controle: str, rc: int, files: list[str]) -> int:
    if rc == 0:
        return 0
    if controle in _derogations() and _tracer_derogation(controle, files):
        print(f"[gate][{controle}] DEROGATION tracee -> commit AUTORISE sans ce controle "
              f"(scan de secrets deja passe)")
        return 0
    return rc


def _critical_warn(files: list[str]) -> None:
    """7/11 : avertissement NON bloquant (l'owner et l'integrateur committent legitimement ces fichiers) ;
    le bruit se mesure avant tout durcissement. Liste unique : CRITICAL_FILES de forge_mcp_security."""
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import forge_critical_gate as _cg  # type: ignore

        crit = _cg.fichiers_critiques(files)
        if crit:
            print("[gate][critical][warn] commit touchant un CRITICAL_FILE (derogation owner requise hors "
                  "owner/integrateur) :")
            for f in crit:
                print(f"  ! {f}")
    except Exception as e:  # noqa: BLE001 - le gate ne casse jamais sur son propre outil
        print(f"[gate][critical] skip: {str(e)[:80]}")


def _dans_owners_toml(chemin: str) -> bool:
    """Vrai si le chemin EXACT (ou, pour app/<paquet>/..., le paquet) est declare dans OWNERS.toml.

    16/12 (B90-7) : l'ancienne version lisait OWNERS.toml dans le repertoire COURANT et tenait pour couvert tout
    fichier dont le dossier parent (« app », « tools ») apparaissait en sous-chaine : en commit reel, toute creation
    app/ ou tools/ passait -- garde sans effet. Racine du depot, correspondance par jeton entier.
    """
    owners = Path(__file__).resolve().parents[1] / "OWNERS.toml"
    if not owners.exists():
        return False
    try:
        contenu = owners.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    norm = chemin.replace("\\", "/").strip("/")
    parties = norm.split("/")
    jetons = [norm] + (["/".join(parties[:2])] if len(parties) >= 3 else [])
    return any(re.search(r"(?<![\w/.-])" + re.escape(j) + r"/?(?![\w/.-])", contenu) for j in jetons)


def _intention_creation_warn(added_files: list[str], message: str = "") -> int:
    """Refuse les creations sans Intent: ni OWNERS.toml (ARMEE par defaut depuis le 16/12, B90-7 : 400 commits
    rejoues, 0 faux positif, job_551b7b858bb1). Opt-out explicite : NOKIDO_INTENTION_CREATION_ARME=0."""
    from nokido_agent.app.forge_intention_journal import extraire_creations_et_intentions

    info = extraire_creations_et_intentions(added_files, message)
    if not info["creations"] or info["intent"] != "ABSENT":
        return 0
    arme = os.environ.get("NOKIDO_INTENTION_CREATION_ARME", "1").strip().lower() not in ("0", "false", "non", "off")
    manquants = [c for c in info["creations"] if not _dans_owners_toml(c)]
    for chemin in manquants:
        print(f"[intention] creation sans Intent: ni OWNERS.toml : {chemin}")
    if arme and manquants:
        return 1
    return 0


_BIN_EXTS = frozenset({".pkl", ".npz", ".prof", ".wasm", ".webm", ".exe", ".dll"})
_BIN_WHITELIST_PATH = Path("docs/ci/binaires_liste_blanche.json")


def _charger_liste_blanche_binaires() -> dict[str, str]:
    """Charge docs/ci/binaires_liste_blanche.json -> {chemin_normalise: motif}."""
    p = ROOT / _BIN_WHITELIST_PATH
    if not p.is_file():
        return {}
    try:
        import json
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    fichiers = data.get("fichiers") if isinstance(data, dict) else None
    if not isinstance(fichiers, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in fichiers.items():
        cle = str(k).replace("\\", "/").removeprefix("./")
        if isinstance(v, str) and v.strip():
            out[cle] = v.strip()
        elif isinstance(v, dict) and isinstance(v.get("motif"), str) and v["motif"].strip():
            out[cle] = v["motif"].strip()
    return out


def _est_binaire_nouveau(rel: str) -> bool:
    """True si extension binaire connue ou octet NUL dans les 8 premiers Ko."""
    if Path(rel).suffix.lower() in _BIN_EXTS:
        return True
    p = ROOT / rel
    if not p.is_file():
        return False
    try:
        with p.open("rb") as fh:
            return b"\x00" in fh.read(8192)
    except OSError:
        return False


def _binaires_gate(files: list[str]) -> int:
    """Refuse tout NOUVEAU binaire suivi absent de docs/ci/binaires_liste_blanche.json."""
    r = _git(["diff", "--cached", "--name-only", "--diff-filter=A"])
    if r.returncode != 0:
        return 0
    # removeprefix et non lstrip("./") : lstrip retire aussi le point de
    # `.github/`, le fichier n'est plus trouve et le binaire passe (17/12).
    staged_set = {f.replace("\\", "/").removeprefix("./") for f in files}
    ajoutes = [
        p.strip().replace("\\", "/").removeprefix("./")
        for p in (r.stdout or "").splitlines()
        if p.strip()
    ]
    if staged_set:
        ajoutes = [p for p in ajoutes if p in staged_set]
    if not ajoutes:
        return 0
    whitelist = _charger_liste_blanche_binaires()
    refuses = [rel for rel in ajoutes if rel not in whitelist and _est_binaire_nouveau(rel)]
    if not refuses:
        return 0
    print("[gate][binaires] nouveau(x) binaire(s) suivi(s) refuse(s) (OSPS-QA-05) :")
    for rel in refuses:
        print(f"  ! {rel}")
    print("[gate][binaires] -> retirer du staging ou ajouter avec motif dans docs/ci/binaires_liste_blanche.json")
    return 1


def _precommit() -> int:
    files = _staged_files()
    if not files:
        return 0
    rc = _scan_secrets()
    if rc != 0:
        print("[gate] SECRET détecté -> commit BLOQUÉ (corrige puis re-commit).")
        return rc  # block (avec _ts_parse_gate) — tout le reste reste warn (anti-perte)
    try:
        _desync_warn_and_claim(files)
    except Exception as e:
        print(f"[gate] désync skip: {str(e)[:80]}")
    try:
        _quality_warn(files)
    except Exception as e:
        print(f"[gate] quality skip: {str(e)[:80]}")
    try:
        _firehose_warn(files)
    except Exception as e:
        print(f"[gate] firehose skip: {str(e)[:80]}")
    if _jetons_caviardage_gate(files):
        if "caviardage" in _derogations() and _tracer_derogation("caviardage", files):
            print("[gate][caviardage] DEROGATION tracee -- commit autorise sans CE controle")
        else:
            print(_conseil_bloque("caviardage"))
            return 1
    _critical_warn(files)
    try:
        _syntax_warn(files)
    except Exception as e:
        print(f"[gate] syntax skip: {str(e)[:80]}")
    try:
        _alignment_warn(files)
    except Exception:  # muet-ok : le gate ne casse jamais sur son propre outil
        pass
    try:
        _recidive_warn(files)
    except Exception as e:
        print(f"[gate][recidive] skip: {str(e)[:80]}")
    # 15/12 : la regle d'intention sur creation a quitte ce stade -- elle lit le MESSAGE (trailer Intent:), que
    # pre-commit n'a pas ; elle s'execute dans _prepare_msg (prepare-commit-msg).
    # BLOQUANT : transitoires, verrous orphelins, marqueur de worktree (demande owner R7 b623ecc7915c).
    try:
        rc_tr = _transitoires_gate(files)
    except Exception as e:  # noqa: BLE001 — le gate ne casse jamais sur son propre outil
        print(f"[gate][transitoires] skip: {str(e)[:80]}")
        rc_tr = 0
    rc_tr = _bloquant_ou_derogation("transitoires", rc_tr, files)
    if rc_tr != 0:
        return rc_tr
    try:
        rc_bin = _binaires_gate(files)
    except Exception as e:  # noqa: BLE001 — le gate ne casse jamais sur son propre outil
        print(f"[gate][binaires] skip: {str(e)[:80]}")
        rc_bin = 0
    rc_bin = _bloquant_ou_derogation("binaires", rc_bin, files)
    if rc_bin != 0:
        return rc_bin
    # BLOQUANT, en dernier pour que tous les diagnostics soient affiches d'abord.
    try:
        rc_ts = _ts_parse_gate(files)
    except Exception as e:  # noqa: BLE001 — le gate ne casse jamais sur son propre outil
        print(f"[gate][ts] skip: {str(e)[:80]}")
        rc_ts = 0
    rc_ts = _bloquant_ou_derogation("ts", rc_ts, files)
    if rc_ts != 0:
        return rc_ts
    try:
        rc_ps = _ps1_parse_gate(files)
    except Exception as e:  # noqa: BLE001 — le gate ne casse jamais sur son propre outil
        print(f"[gate][ps1] skip: {str(e)[:80]}")
        rc_ps = 0
    rc_ps = _bloquant_ou_derogation("ps1", rc_ps, files)
    if rc_ps != 0:
        return rc_ps
    return 0


# ── prepare-commit-msg : trailer RFC LaForge-Agent-Name (auteur git reste user) ──


def _strip_agent_signatures(txt: str) -> str:
    """Retire toute signature d'agent IA du message de commit (Co-Authored-By Claude/
    Anthropic, ligne 'Generated with Claude Code'). Demande user 2026-06-12 :
    l'attribution voulue est user via le trailer X-Agent, jamais de signature Claude."""
    out = []
    for ln in txt.splitlines():
        low = ln.strip().lower()
        if low.startswith("co-authored-by:") and ("claude" in low or "anthropic" in low):
            continue
        if "generated with" in low and "claude code" in low:
            continue
        out.append(ln)
    while out and out[-1].strip() == "":
        out.pop()
    return "\n".join(out)


_UNTESTED = re.compile(r"\b(wip|untested|not tested|non[ -]?test[eé]{1,2}s?)\b", re.IGNORECASE)


def _untested_gate(txt: str) -> "str | None":
    """AVERTIT d'un commit qui s'annonce LUI-MÊME non testé, sauf aveu explicite (choix owner 9/11).

    Rend la ligne `Untested-Warn: <mot> (avertissement du gate, non assume)` que `_prepare_msg` ajoute au message,
    ou None. 9/11 : il disait « REFUS » mais `prepare-commit-msg` sort toujours en 0 (seuls les secrets bloquent,
    jamais empecher de SAUVER) -- 565458754 est passe ; l'avertissement vit desormais DANS l'historique.

    Mesuré : `wip(docker): pivot Docker Desktop -> dockerd natif WSL (AGY, UNTESTED)` est
    entré sur `alpha` le 01/08. Il a coûté une session entière — searxng injoignable, cinq
    modes réseau essayés, un reboot — avant qu'un `git log` ne montre que la version d'avant
    marchait. Le gate savait détecter un secret, un firehose et une dérive d'alignement,
    mais pas le mot par lequel l'auteur annonçait lui-même le risque.

    Seul le SUJET est examiné : un corps qui explique ce qui n'a pas été testé est
    souhaitable, jamais suspect. Deux échappatoires assumées — une ligne `Untested-Ack:
    <raison>` dans le corps, ou `NOKIDO_ALLOW_UNTESTED=1`. On n'interdit pas de livrer du
    non testé ; on interdit que ça passe SILENCIEUSEMENT.
    """
    lignes = [ln for ln in txt.splitlines() if not ln.lstrip().startswith("#")]
    sujet = next((ln for ln in lignes if ln.strip()), "")
    m = _UNTESTED.search(sujet)
    if not m:
        return None
    if os.environ.get("NOKIDO_ALLOW_UNTESTED") == "1":
        print(f"[gate][untested] « {m.group(0)} » dans le sujet — laisse passer (NOKIDO_ALLOW_UNTESTED=1)")
        return None
    if any(ln.strip().lower().startswith("untested-ack:") for ln in lignes):
        print(f"[gate][untested] « {m.group(0)} » assume par Untested-Ack — OK")
        return None
    print(
        f"[gate][untested] AVERTISSEMENT (non bloquant) — le sujet annonce « {m.group(0)} » ;"
        f" une ligne Untested-Warn est ajoutee au message.\n"
        f"  Sujet : {sujet[:100]}\n"
        f"  Mesure : un commit tague UNTESTED a coute une session entiere le 01-02/08\n"
        f"  (pivot Docker -> WSL, searxng injoignable, revert final 3aec1500).\n"
        f"  Trois issues, dans l'ordre de preference :\n"
        f"    1. TESTER, puis committer sans le mot ;\n"
        f"    2. assumer par ecrit — ligne « Untested-Ack: <ce qui n'a pas ete verifie> »\n"
        f"       dans le corps du message (elle reste dans l'historique, donc visible) ;\n"
        f"    3. NOKIDO_ALLOW_UNTESTED=1 pour cette commande (echappatoire de derniere main).",
        file=sys.stderr,
    )
    return f"Untested-Warn: {m.group(0).lower()} (avertissement du gate, non assume)"


# ── GRC-004 commit -> session (docs/specs_grille/SPEC_GRILLE_COGNITIVE_2026-12-15.md §4) ──
# Source PROUVEE : `session_id` de l'entree du hook PreToolUse (bash_guard la recoit deja). Aucune variable
# d'environnement de session n'est demontree. Destination : la note LOCALE refs/notes/laforge-agent (post-commit),
# jamais le message : un trailer partirait en clair au push (decision owner 29/08).
_DEPOT_SESSION = Path(__file__).resolve().parents[1] / "sandbox" / "provenance" / "commit_en_cours"
_FRAICHEUR_SESSION_S = 120.0


def _est_git_commit(cmd: str) -> bool:
    import re as _re
    # ReDoS (CodeQL py/redos, 19/12) : `\S+` recouvrait les formes citees ; premiere lettre hors guillemet = disjoint.
    motif = _re.compile(r"^\s*git(?:\s+(?:-c\s+\S+|-C\s+(?:\"[^\"]*\"|'[^']*'|[^\s\"']\S*)))*\s+commit\b")
    return any(motif.match(seg) for seg in _re.split(r"&&|\|\||;", cmd or ""))


def noter_session_commit(payload, depot=None, maintenant=None) -> bool:
    """Hook PreToolUse : si la commande est un `git commit`, depose la session qui le lance. Jamais d'exception."""
    import json as _json, re as _re, time as _time
    try:
        p = payload or {}
        sid = str(p.get("session_id") or "").strip()
        cmd = str((p.get("tool_input") or {}).get("command") or "")
        if not sid or not _re.fullmatch(r"[\w.-]{1,128}", sid) or not _est_git_commit(cmd):
            return False
        d = Path(depot) if depot else _DEPOT_SESSION
        d.mkdir(parents=True, exist_ok=True)
        ts = _time.time() if maintenant is None else float(maintenant)
        (d / ("%s.json" % sid)).write_text(
            _json.dumps({"session_id": sid, "ts": ts, "cwd": str(p.get("cwd") or "")}), encoding="utf-8")
        return True
    except Exception as e:  # noqa: BLE001 -- un depot rate n'empeche jamais la commande, mais se dit
        print("[gate][session] depot non ecrit: %s" % str(e)[:80], file=sys.stderr)
        return False


def session_du_commit(depot=None, maintenant=None, fraicheur_s=_FRAICHEUR_SESSION_S) -> str:
    """Post-commit : la session du commit. "" = UNKNOWN (jamais un id invente) ; plusieurs sessions fraiches =
    "INCERTAIN a,b" (jamais un choix arbitraire). Les depots lus ou perimes sont retires."""
    import json as _json, time as _time
    d = Path(depot) if depot else _DEPOT_SESSION
    now = _time.time() if maintenant is None else float(maintenant)
    frais = set()
    try:
        fichiers = sorted(d.glob("*.json"))
    except Exception as e:  # noqa: BLE001 -- depot ILLISIBLE : session inconnue, et cela se dit
        print("[gate][session] depot illisible: %s" % str(e)[:80], file=sys.stderr)
        return ""
    for f in fichiers:
        try:
            e = _json.loads(f.read_text(encoding="utf-8"))
            age = now - float(e.get("ts") or 0)
            if 0 <= age <= fraicheur_s and e.get("session_id"):
                frais.add(str(e["session_id"]))
            if age >= 0:
                f.unlink(missing_ok=True)
        except Exception as e:  # noqa: BLE001 -- un depot casse ne vaut pas session, mais se dit
            print("[gate][session] depot %s illisible: %s" % (f.name, str(e)[:80]), file=sys.stderr)
            continue
    if not frais:
        return ""
    return min(frais) if len(frais) == 1 else "INCERTAIN " + ",".join(sorted(frais))


# Owner 16/12 (« avant, traite ça ») : un correctif qui ferme une exigence doit remettre sa ligne de matrice a jour
# (REL-ORDER-001 restait « sans statut » apres 92460bf49, B90-7 « chez AGY » apres c95a460a0). Identifiant
# d'exigence = PREFIXE(S)-NNN (ou -T03 au bus), ou action de registre A30/B90/C180-n ; seule compte la PREMIERE
# cellule d'une ligne de tableau (la colonne ID) : un « SHA-256 » cite plus loin dans la ligne n'est pas une exigence.
_RE_EXIGENCE = re.compile(r"\b(?:[A-Z][A-Z0-9]*-)+[A-Z]?\d{2,3}\b|\b(?:A30|B90|C180)-\d+\b")
_GLOBS_MATRICES = ("docs/**/MATRICE_*.md", "docs/audits/*REGISTRE*.md")


def index_exigences(racine: Path | None = None) -> dict[str, set[str]]:
    """{identifiant: {matrices qui le portent dans une ligne de tableau}}, chemins relatifs POSIX."""
    racine = Path(racine) if racine is not None else Path(__file__).resolve().parents[1]
    index: dict[str, set[str]] = {}
    for motif in _GLOBS_MATRICES:
        for f in sorted(racine.glob(motif)):
            rel = f.relative_to(racine).as_posix()
            try:
                lignes = f.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:  # muet-ok : une matrice illisible ne fabrique aucun identifiant
                continue
            for ligne in lignes:
                if not ligne.lstrip().startswith("|"):
                    continue
                cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
                for rid in _RE_EXIGENCE.findall(cellules[0] if cellules else ""):
                    index.setdefault(rid, set()).add(rel)
    return index


def exigences_sans_matrice(message: str, indexees: list[str], index: dict[str, set[str]]) -> list[tuple[str, list[str]]]:
    """Exigences citees dans le message, connues d'une matrice, sans qu'AUCUNE de leurs matrices soit indexee."""
    indexees_posix = {f.replace("\\", "/") for f in indexees}
    sortie = []
    for rid in dict.fromkeys(_RE_EXIGENCE.findall(message or "")):
        matrices = index.get(rid)
        if matrices and not (matrices & indexees_posix):
            sortie.append((rid, sorted(matrices)))
    return sortie


def _matrice_sync_warn(indexees: list[str], message: str) -> int:
    """Observe les exigences citees sans mise a jour de leur matrice. Refuse seulement si NOKIDO_MATRICE_SYNC_ARME."""
    manques = exigences_sans_matrice(message, indexees, index_exigences())
    for rid, matrices in manques:
        print(f"[matrice] {rid} cite par le commit, mais sa ligne n'est pas mise a jour : {', '.join(matrices)}")
    arme = os.environ.get("NOKIDO_MATRICE_SYNC_ARME", "").strip().lower() in ("1", "true", "oui", "on")
    return 1 if (arme and manques) else 0


def _prepare_msg(msg_path: str) -> int:
    try:
        p = Path(msg_path)
        txt = p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return 0
    avert = _untested_gate(txt)
    # Strip signatures Claude/IA AVANT tout (s'applique même si X-Agent déjà présent). 9/11 : n'est plus saute
    # quand le sujet annonce « wip » (le retour anticipe sur le faux refus le contournait).
    stripped = _strip_agent_signatures(txt)
    if avert:
        stripped = stripped.rstrip("\n") + "\n\n" + avert
    if stripped != txt:
        txt = stripped
        try:
            p.write_text(txt + "\n", encoding="utf-8")
        except Exception as e:
            print(f"[gate] strip signatures NON ecrit: {str(e)[:80]}")
    # L'identité de l'agent n'est PLUS écrite dans le message (décision owner
    # 2026-08-29). Elle est posée en NOTE git par `.githooks/post-commit`
    # (refs/notes/laforge-agent), qui réutilise `_agent()` / `_CHANNEL` ci-dessus.
    #
    # Pourquoi le trailer a été retiré : le contrat « identité locale, anonyme au
    # push » n'était pas tenu — les sha distants étaient IDENTIQUES aux locaux,
    # donc les trailers partaient en clair sur GitHub. Le tenir par réécriture au
    # push (`forge_anon_push`) produit des sha différents du local, or le superrepo
    # bumpe un gitlink qui doit exister au distant : il pointerait un commit absent
    # et le submodule serait irrécupérable au clone. Une note n'entre pas dans le
    # hash — elle identifie sans déplacer le commit — et `refs/notes/*` n'est pas
    # dans le refspec de push par défaut, donc elle reste locale.
    #
    # Provenance par acteur : `git log --notes=laforge-agent` (plus `--grep`).
    #
    # 15/12 (B90-7, owner « une creation doit porter une intention au moment de la creation ») : la regle lit
    # le message (trailer Intent:) -- seul ce stade l'a. Observation par defaut, refus si NOKIDO_INTENTION_CREATION_ARME.
    try:
        ajouts = [
            f.strip()
            for f in (_git(["diff", "--cached", "--name-only", "--diff-filter=A"]).stdout or "").splitlines()
            if f.strip()
        ]
        if _intention_creation_warn(ajouts, txt) != 0:
            return 1
    except Exception as e:  # noqa: BLE001 — le gate ne casse jamais sur son propre outil
        print(f"[gate][intention] skip: {str(e)[:80]}")
    try:  # owner 16/12 : exigence citee => sa matrice mise a jour dans le meme commit (observation, refus si arme)
        if _matrice_sync_warn(_staged_files(), txt) != 0:
            return 1
    except Exception as e:  # noqa: BLE001 — le gate ne casse jamais sur son propre outil
        print(f"[gate][matrice] skip: {str(e)[:80]}")
    return 0


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: forge_git_gate.py precommit | prepare-msg <file>")
        return 0
    cmd = argv[0]
    if cmd == "precommit":
        return _precommit()
    if cmd == "prepare-msg":
        return _prepare_msg(argv[1]) if len(argv) > 1 else 0
    print(f"[gate] sous-commande inconnue: {cmd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
