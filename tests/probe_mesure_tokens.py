"""Mesure (lecture seule, non collectee) : cout/tokens des 20 dernieres taches et volume rendu par les outils par
session. Methode APRES : relancer `python -m pytest tests/probe_mesure_tokens.py -s` et comparer les medianes."""
import glob
import json
import os
import statistics
from pathlib import Path

_ICI = Path(__file__).resolve().parents[1]
DEPOT = Path(os.environ.get("MESURE_DEPOT")
             or (_ICI if (_ICI / "sandbox" / "tasks.db").exists() else _ICI.parents[2] / "Nokido"))


def _tokens_sessions(n=20):
    """Tokens (entree avec cache, sortie) des n dernieres transcriptions de taches ; une ligne par message API."""
    conf = os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")
    fichiers = sorted(glob.glob(os.path.join(conf, "projects", "*nokido-worktrees-taches*", "*.jsonl")),
                      key=os.path.getmtime, reverse=True)[:n]
    entrees, sorties = [], []
    for f in fichiers:
        par_message = {}
        for ligne in open(f, encoding="utf-8", errors="replace"):
            try:
                m = json.loads(ligne).get("message") or {}
            except ValueError:
                continue
            if isinstance(m, dict) and m.get("usage"):
                par_message[m.get("id")] = m["usage"]
        entrees.append(sum((u.get(k) or 0) for u in par_message.values() for k in (
            "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")))
        sorties.append(sum(u.get("output_tokens") or 0 for u in par_message.values()))
    if entrees:
        print("BASE tokens medians sur %d sessions : entree=%d sortie=%d (executeur seul)" % (
            len(entrees), statistics.median(entrees), statistics.median(sorties)))


def _resultats():
    for motif in ("sandbox/jobs/job_*.log", "sandbox/job_logs/*.log"):
        for f in glob.glob(str(DEPOT / motif)):
            try:
                texte = Path(f).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            dernier = None
            for ligne in texte.splitlines():
                i = ligne.find('{"type":"result"')
                if i >= 0:
                    try:
                        dernier = json.JSONDecoder().raw_decode(ligne[i:])[0]
                    except ValueError:
                        pass
            if dernier:
                yield os.path.getmtime(f), Path(f).name, dernier


def _volumes():
    conf = os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")
    for f in glob.glob(os.path.join(conf, "projects", "*nokido-worktrees*", "*.jsonl")):
        total = 0
        try:
            for ligne in open(f, encoding="utf-8", errors="replace"):
                if '"tool_result"' not in ligne:
                    continue
                contenu = (json.loads(ligne).get("message") or {}).get("content")
                for b in contenu if isinstance(contenu, list) else []:
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        total += len(json.dumps(b.get("content"), ensure_ascii=False))
        except (OSError, ValueError):
            continue
        if total:
            yield total


def _base():
    import sqlite3
    try:
        c = sqlite3.connect((DEPOT / "sandbox" / "tasks.db").as_uri() + "?mode=ro", uri=True, timeout=10)
        lignes = c.execute(
            "SELECT id, modele, taille, cout_usd, cout_etat FROM tasks WHERE agent LIKE 'CLAUDE_HEADLESS%' "
            "AND cout_etat IS NOT NULL ORDER BY rowid DESC LIMIT 20").fetchall()
        for ligne in lignes:
            print("BASE", str(ligne[0])[:22], *ligne[1:])
        mes = [x[3] for x in lignes if x[4] in ("MESURE", "abonnement") and x[3] is not None]
        if mes:
            print("BASE mediane usd=%.4f sur %d mesures/%d" % (statistics.median(mes), len(mes), len(lignes)))
    except sqlite3.Error as e:
        print("BASE illisible:", e, "| colonnes:", end=" ")
        try:
            print([x[1] for x in c.execute("PRAGMA table_info(tasks)")])
        except Exception as e2:  # noqa: BLE001
            print(type(e2).__name__)
    try:
        etat = json.loads((DEPOT / "sandbox" / "claude_headless_budget.json").read_text(encoding="utf-8"))
        print("derniere_execution:", json.dumps(etat.get("derniere_execution"))[:900])
        print("jours:", {k: v for k, v in sorted(etat.items())[-8:] if k[:2] == "20"})
    except (OSError, ValueError) as e:
        print("budget illisible:", e)


def test_mesure():
    _base()
    _tokens_sessions()
    r =sorted(_resultats(), key=lambda x: x[0], reverse=True)[:20]
    print("resultats:", len(r))
    couts, entrees, sorties = [], [], []
    for _t, nom, d in r:
        u = d.get("usage") or {}
        e = sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        couts.append(float(d.get("total_cost_usd") or 0))
        entrees.append(e)
        sorties.append(u.get("output_tokens") or 0)
        print(nom[:30], d.get("subtype"), "usd=%.3f in=%d out=%d tours=%s modeles=%s iter=%s" % (
            couts[-1], e, sorties[-1], d.get("num_turns"), ",".join((d.get("modelUsage") or {}).keys()),
            sorted({i.get("type") for i in u.get("iterations") or []})))
    if couts:
        print("MEDIANE usd=%.3f in=%d out=%d | TOTAL usd=%.2f" % (
            statistics.median(couts), statistics.median(entrees), statistics.median(sorties), sum(couts)))
    v = sorted(_volumes())
    print("sessions mesurees:", len(v))
    if v:
        print("volume outils p50=%d p75=%d p90=%d p95=%d max=%d" % tuple(
            v[min(len(v) - 1, int(len(v) * q))] for q in (0.5, 0.75, 0.9, 0.95, 1.0)))
