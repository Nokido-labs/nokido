# -*- coding: utf-8 -*-
"""Banc de redemarrage REEL du superviseur : le blocage d'un service survit a la disparition du processus.

Decision owner 18/12 (revue de 13ec3ef7d) : une fonction pure ne prouve pas qu'un etat traverse la frontiere entre
deux processus. Ce banc lance de VRAIS superviseurs Deno, isoles du superviseur vivant :
  - racine = copie FRAICHE (faite au lancement, depuis le depot) de proxy_deno + contrat des codes de sortie +
    marqueur de banc, sous sandbox/banc_superviseur/ (jamais hors depot : regle ad771ec2b) ;
  - registre minimal : un seul faux service qui sort avec le code 72 (RESSOURCE_ABSENTE) ;
  - port de controle 18765, jeton ephemere, LAFORGE_SUPERVISOR_TEST_MODE=1 ;
  - permissions Deno restreintes : lecture/ecriture dans la copie, reseau limite a 127.0.0.1:18765.
Jamais lus ni ecrits : le vrai journal sandbox/supervisor_ordres.jsonl, le coffre, le hub :8766, le superviseur :8765.

Cycle verifie : (1) sortie 72 -> blocked + SERVICE_BLOCKED durable ; (2) arret reel ; (3) second processus : blocage
restaure avant les vagues ; (4) demarrage automatique refuse et journalise ; (5) rearmement par route authentifiee ->
SERVICE_REARMED ; (6) le binaire manque toujours -> nouveau blocage. Plus : wake sans jeton refuse ; second
superviseur sur le meme port -> sortie propre ; mode banc sur la vraie racine -> refus ; port absent (8765) -> refus ;
port invalide -> arret ; aucun acces au hub.

Pourquoi un module neuf : l'existant ne couvre pas ce contrat. tools/forge_deno_check.py type-check et lance des
tests Deno dans UN processus (il ne redemarre rien) ; tools/forge_install_acceptance.py juge une installation reelle
(le superviseur vivant, interdit ici). Aucun outil ne lancait un superviseur isole (introspect 18/12 : rien trouve).
Ce banc reutilise forge_deno_check (meme deno, meme cache) au lieu de le dupliquer.

Lance en trusted_script (le bac n'atteint pas deno) : `run action=trusted_script path=tools/forge_banc_superviseur_cycle_vie.py`.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

__FORGE_COLOR__ = "qualite/banc"

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "tools"))
from forge_deno_check import _env_deno, _find_deno  # noqa: E402  (meme deno, meme cache que le type-check)

PORT = 18765
SERVICE = "FauxServiceBanc"
URL = "http://127.0.0.1:%d" % PORT
JETON = secrets.token_hex(16)
resultats: list = []


def verifier(nom: str, ok: bool, detail: str = "") -> None:
    resultats.append((nom, bool(ok), detail))
    print("%s %s %s" % ("OK  " if ok else "ECHEC", nom, detail[:300]), flush=True)


MUTANTS = {
    # le defaut releve par l'owner sur 13ec3ef7d : le blocage ne vit qu'en memoire (aucun rejeu au boot)
    "sans_rejeu": ("  await restaurerBlocages();\n", "  // MUTANT sans_rejeu : rejeu retire\n"),
}


def preparer(mutant: str | None = None) -> Path:
    """Copie fraiche de l'arbre de travail. `mutant` : defaut injecte DANS LA COPIE (RED reel, rien d'autre touche).
    Pas de revision git ancienne : un superviseur d'avant le mode banc charge le coffre et vise :8765 (non isolable)."""
    parent = RACINE / "sandbox" / "banc_superviseur"
    parent.mkdir(parents=True, exist_ok=True)
    racine = Path(tempfile.mkdtemp(prefix="banc_", dir=str(parent)))
    shutil.copytree(RACINE / "proxy_deno", racine / "proxy_deno", ignore=shutil.ignore_patterns("node_modules", "*.log"))
    (racine / "config").mkdir()
    shutil.copy2(RACINE / "config" / "codes_sortie_organes.json", racine / "config" / "codes_sortie_organes.json")
    if mutant:
        avant, apres = MUTANTS[mutant]
        sup = racine / "proxy_deno" / "core" / "supervisor.ts"
        texte = sup.read_text(encoding="utf-8")
        if texte.count(avant) != 1:
            raise SystemExit("ILLISIBLE : mutant %s non applicable (motif present %d fois)" % (mutant, texte.count(avant)))
        sup.write_text(texte.replace(avant, apres), encoding="utf-8")
    print("source du banc : arbre de travail%s" % (" + MUTANT %s" % mutant if mutant else ""), flush=True)
    (racine / "sandbox").mkdir()
    (racine / "logs").mkdir()
    (racine / ".nokido_banc_superviseur").write_text("banc\n", encoding="utf-8")
    (racine / "faux_service.py").write_text("import sys\nprint('binaire introuvable (banc)')\nsys.exit(72)\n", encoding="utf-8")
    py = sys.executable.replace("\\", "/")
    toml = (
        "[vars]\nPYTHON = \"%s\"\n\n[[service]]\nname = \"%s\"\nwave = 1\ncmd = \"${PYTHON}\"\n"
        # intention declaree : sans elle, le budget de repos le fait naitre sleeping (supervisor_repos.planDeBoot)
        "args = [\"faux_service.py\"]\ncwd = \"${ROOT}\"\nessential = false\nintention = \"banc:ressource_absente\"\n"
        % (py, SERVICE)
    )
    for nom in ("services.toml", "services.light.toml"):
        (racine / "proxy_deno" / "core" / nom).write_text(toml, encoding="utf-8")
    return racine


def deno_cmd(deno: str, racine: Path, reseau: bool = True, run: bool = True, ecrire: bool = True) -> list:
    perms = ["--allow-read=%s" % racine, "--allow-env"]
    if ecrire:
        perms.append("--allow-write=%s" % racine)
    if run:
        perms.append("--allow-run")
    if reseau:
        perms.append("--allow-net=127.0.0.1:%d" % PORT)
    return [deno, "run", *perms, "proxy_deno/core/supervisor.ts"]


def env_banc(port: str | None = str(PORT), banc: str | None = "1") -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in ("FORGE_MCP_TOKEN", "LAFORGE_SUPERVISOR_TOKEN", "LAFORGE_SUPERVISOR_CTRL_PORT",
                        "LAFORGE_SUPERVISOR_TEST_MODE", "NOKIDO_PROFILE", "LAFORGE_PROFILE")}
    env.update(_env_deno())
    env["LAFORGE_SUPERVISOR_TOKEN"] = JETON
    if port is not None:
        env["LAFORGE_SUPERVISOR_CTRL_PORT"] = port
    if banc is not None:
        env["LAFORGE_SUPERVISOR_TEST_MODE"] = banc
    return env


def statut() -> dict | None:
    try:
        with urllib.request.urlopen(URL + "/supervisor/status", timeout=3) as r:
            return json.loads(r.read())
    except Exception:  # muet-ok (sondage : None = superviseur pas encore joignable, c'est la mesure)
        return None


def etat_service() -> str | None:
    s = statut()
    if not isinstance(s, dict):
        return None
    svcs = s.get("services") or (s.get("data") or {}).get("services") or {}
    return (svcs.get(SERVICE) or {}).get("status")


def attendre(cond, delai: float) -> bool:
    fin = time.time() + delai
    while time.time() < fin:
        if cond():
            return True
        time.sleep(0.5)
    return False


def demarrer(deno: str, racine: Path, journal: Path) -> subprocess.Popen:
    fh = journal.open("w", encoding="utf-8")
    return subprocess.Popen(deno_cmd(deno, racine), cwd=str(racine), env=env_banc(), stdout=fh, stderr=subprocess.STDOUT)


def arreter(p: subprocess.Popen) -> None:
    p.kill()  # disparition REELLE, sans arret gracieux : aucun etat en memoire ne survit
    p.wait(timeout=30)


def evenements(racine: Path) -> list:
    j = racine / "sandbox" / "supervisor_ordres.jsonl"
    if not j.exists():
        return []
    out = []
    for l in j.read_text(encoding="utf-8").splitlines():
        try:
            o = json.loads(l)
        except ValueError:
            continue
        if o.get("schema") == "supervisor.lifecycle.v1":
            out.append(o)
    return out


def lire(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def post(chemin: str, jeton: bool) -> int:
    h = {"laforge-agent-name": "BANC"}
    if jeton:
        h["Authorization"] = "Bearer " + JETON
    req = urllib.request.Request(URL + chemin, method="POST", data=b"", headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def lancer_refus(deno: str, racine: Path, port: str | None) -> subprocess.CompletedProcess:
    # sans --allow-run ni ecriture ni reseau : meme en cas de defaut du garde, rien ne peut partir
    return subprocess.run(deno_cmd(deno, racine, reseau=False, run=False, ecrire=False), cwd=str(racine),
                          env=env_banc(port=port), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120)


def main() -> int:
    deno = _find_deno()
    if not deno:
        print("ILLISIBLE : deno introuvable")
        return 2
    vrai_journal = RACINE / "sandbox" / "supervisor_ordres.jsonl"
    mutant = sys.argv[sys.argv.index("--mutant") + 1] if "--mutant" in sys.argv else None
    racine = preparer(mutant)
    print("racine du banc :", racine, flush=True)
    j1, j2 = racine / "sup1.log", racine / "sup2.log"
    p1 = p2 = None
    try:
        verifier("port de test libre avant le banc", statut() is None)
        # (1) premier processus : sortie 72 -> blocked, evenement durable
        p1 = demarrer(deno, racine, j1)
        verifier("1. superviseur 1 repond sur :%d" % PORT, attendre(lambda: statut() is not None, 90), lire(j1)[-400:])
        verifier("1. faux service bloque", attendre(lambda: etat_service() == "blocked", 60), str(etat_service()))
        ev = evenements(racine)
        verifier("1. SERVICE_BLOCKED persiste (sequence 1)",
                 len(ev) == 1 and ev[0]["event"] == "SERVICE_BLOCKED" and ev[0]["sequence"] == 1
                 and ev[0]["service"] == SERVICE and ev[0]["source"] == "exit:72", json.dumps(ev)[:300])
        # (2) arret reel
        arreter(p1)
        p1 = None
        verifier("2. superviseur 1 disparu", attendre(lambda: statut() is None, 20))
        # (3)(4) second processus : restauration avant les vagues, demarrage automatique refuse
        p2 = demarrer(deno, racine, j2)
        verifier("3. superviseur 2 repond", attendre(lambda: statut() is not None, 90), lire(j2)[-400:])
        verifier("3. blocage restaure", attendre(lambda: etat_service() == "blocked", 30), str(etat_service()))
        attendre(lambda: "Vague 1 stabilis" in lire(j2), 30)
        log2 = lire(j2)
        i_rest = log2.find("Blocages restaures : OK (1 service(s) : %s)" % SERVICE)
        i_vague = log2.find("Vague Physiologique 1")
        verifier("3. restauration journalisee AVANT la vague 1", 0 <= i_rest < i_vague, "rest=%d vague=%d" % (i_rest, i_vague))
        verifier("4. demarrage automatique refuse et journalise", "%s: demarrage REFUSE -- bloque" % SERVICE in log2)
        verifier("4. aucun lancement du faux service au boot 2", "exited code=72" not in log2)
        verifier("4. aucun nouvel evenement sans rearmement", len(evenements(racine)) == 1)
        # requete NON authentifiee : refusee, ne leve rien
        code = post("/supervisor/wake/" + SERVICE, jeton=False)
        verifier("5a. wake SANS jeton refuse, rien leve", code in (401, 403) and len(evenements(racine)) == 1, str(code))
        # (5) rearmement par route authentifiee
        code = post("/supervisor/wake/" + SERVICE, jeton=True)
        verifier("5. route wake authentifiee acceptee", code == 200, str(code))
        attendre(lambda: len(evenements(racine)) >= 3, 30)
        ev = evenements(racine)
        rearme = [e for e in ev if e["event"] == "SERVICE_REARMED"]
        verifier("5. SERVICE_REARMED persiste (route, agent, leve 1, sequence 2)",
                 len(rearme) == 1 and rearme[0].get("route") == "POST /supervisor/wake"
                 and rearme[0].get("agent_declare") == "BANC" and rearme[0].get("leve_sequence") == 1
                 and rearme[0].get("sequence") == 2, json.dumps(rearme)[:300])
        verifier("5. rearmement journalise", "REARMEMENT EXPLICITE par POST /supervisor/wake" in lire(j2))
        # (6) le binaire manque toujours -> nouveau blocage
        verifier("6. nouveau SERVICE_BLOCKED (sequence 3)",
                 len(ev) == 3 and ev[2]["event"] == "SERVICE_BLOCKED" and ev[2]["sequence"] == 3, json.dumps(ev[-1:])[:200])
        verifier("6. service de nouveau blocked", attendre(lambda: etat_service() == "blocked", 30), str(etat_service()))
        # second superviseur sur le meme port : sortie propre
        r3 = subprocess.run(deno_cmd(deno, racine), cwd=str(racine), env=env_banc(), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=120)
        verifier("doublon sur le meme port : sortie propre", r3.returncode == 0 and "instance doublon" in (r3.stdout + r3.stderr),
                 "rc=%s %s" % (r3.returncode, (r3.stdout + r3.stderr)[-200:]))
        log_tout = lire(j1) + lire(j2)
        verifier("isolation : aucun acces au hub :8766", ":8766" not in log_tout and "should_spawn" not in log_tout)
        verifier("isolation : mode banc annonce (coffre, hub, GC, boucles coupes)", "MODE BANC" in lire(j1))
    finally:
        for p in (p1, p2):
            if p is not None:
                arreter(p)
    r = lancer_refus(deno, RACINE, "18766")
    verifier("mode banc sur la vraie racine REFUSE", r.returncode != 0 and "mode banc REFUSE" in (r.stdout + r.stderr),
             "rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-200:]))
    r = lancer_refus(deno, racine, None)
    verifier("port absent = 8765 : mode banc refuse", r.returncode != 0 and "port de production 8765" in (r.stdout + r.stderr),
             "rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-200:]))
    r = lancer_refus(deno, racine, "abc")
    verifier("port invalide : arret explicite", r.returncode != 0 and "LAFORGE_SUPERVISOR_CTRL_PORT invalide" in (r.stdout + r.stderr),
             "rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-200:]))
    if vrai_journal.exists():
        lignes = vrai_journal.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]
        verifier("vrai journal : aucun evenement du banc", not any(SERVICE in l for l in lignes))
    ko = [n for n, ok, _ in resultats if not ok]
    print("BILAN banc superviseur : %d/%d verifications OK%s" % (len(resultats) - len(ko), len(resultats),
                                                                 "" if not ko else " ; ECHECS : " + " | ".join(ko)))
    if not ko:
        shutil.rmtree(racine, ignore_errors=True)
    else:
        print("racine conservee pour autopsie :", racine)
    return 0 if not ko else 1


if __name__ == "__main__":
    sys.exit(main())
