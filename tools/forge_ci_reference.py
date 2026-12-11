"""tools/forge_ci_reference.py - CI de REFERENCE d'un sha, en UN etage par defaut.

POURQUOI (owner 2026-10-15 : « les accelerations CI oui bien sur »). Jusqu'ici chaque CI de
reference etait un script recopie par sha (32 copies `C:/tmp/corrections/ci_reference_<sha>.py`
le 15/10) qui jouait DEUX etages : `ci_local --reference SHA --no-tests --no-mutation` (les
gates), puis `--turbo` complet -- qui REJOUAIT toutes les gates, ui-acceptance compris
(5,5 min). Mesure du 15/10 : ~27 min, dont ~8 min de gates en double.
`ci_local` n'arrete rien sur une gate rouge (gates, mutation, pytest et UI s'enchainent, le
resume final juge) : l'etage 1 n'evitait que le cout des tests quand une gate est rouge. Un
seul etage rend le meme verdict ~8 min plus tot quand tout est vert ; `--deux-etages` garde
l'ancienne forme pour un lot a risque.

⚠️ AUCUNE CI de reference sans GO explicite de l'owner (regle du 14/10) : cet outil ne se
lance jamais de lui-meme.

Usage :
    run_job script=tools/forge_ci_reference.py script_args="--sha <SHA>"
    run_job script=tools/forge_ci_reference.py script_args="--sha <SHA> --deux-etages"
Journaux entiers : <dossier>/ci_<etage>_<sha>.txt ; lignes de verdict sur stdout.
"""
# nokido-compte: hors_ligne  -- cree un worktree git ; online = REFUS `.git/worktrees: Permission denied` (15/10)
from __future__ import annotations

__FORGE_COLOR__ = "qualite/ci-de-reference : certifie un sha en un etage"

import argparse
import contextlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOSSIER_DEFAUT = r"C:/tmp/corrections"
CLES = ("[preuve]", "Tous les gates", "FAIL (", "SUITE_", " failed", "CONFORME", "CAPTURED", "[turbo]",
        "[repris")


def plan(sha: str, deux_etages: bool = False) -> list:
    """[(etage, arguments de ci_local, delai_s)] -- la forme est testee sans rien lancer."""
    complete = ("complete", ["--reference", sha, "--turbo"], 7200)
    if not deux_etages:
        return [complete]
    return [("gates", ["--reference", sha, "--no-tests", "--no-mutation"], 3000), complete]


WORKFLOW = ROOT / ".github" / "workflows" / "ci-selfhosted.yml"
VERDICTS_CERTIFIABLES = ("REPRISE_POSSIBLE", "REJEU_CERTIFIABLE", "REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME")
VERDICTS_REFUSES = ("REJEU_NON_CERTIFIABLE", "ILLISIBLE")


def racine_preuves_workflow(workflow: Path = WORKFLOW) -> str:
    """Racine des preuves partagees LUE dans le workflow (jamais inventee). Levee ValueError si absente ou ambigue."""
    import re
    try:
        texte = workflow.read_text(encoding="utf-8")
    except OSError as e:
        raise ValueError("workflow illisible (%s)" % type(e).__name__) from e
    valeurs = set(re.findall(r"NOKIDO_PREUVES_PARTAGEES:\s*'([^']+)'", texte))
    if len(valeurs) != 1:
        raise ValueError("NOKIDO_PREUVES_PARTAGEES du workflow absente ou ambigue : %s" % sorted(valeurs))
    return valeurs.pop()


def _env_voie(racine: str) -> dict:
    """Environnement de la voie officielle : racine du workflow ; le turbo xdist reste interdit."""
    env = dict(os.environ, NOKIDO_PREUVES_PARTAGEES=racine)
    env.pop("NOKIDO_CI_TURBO_XDIST", None)
    return env


def lire_verdict_preflight(lignes: list, rc: int) -> tuple:
    """(verdict, motif) lu sur la DERNIERE ligne machine `PREFLIGHT_VERDICT=` ; ILLISIBLE si absente, inconnue
    ou contredite par le rc (0 certifiable, 2 non certifiable, 3 illisible)."""
    verdict = None
    for ligne in lignes:
        if ligne.startswith("PREFLIGHT_VERDICT="):
            verdict = ligne.split("=", 1)[1].strip()
    if verdict is None:
        return "ILLISIBLE", "ligne PREFLIGHT_VERDICT= absente (rc=%s)" % rc
    attendu = 0 if verdict in VERDICTS_CERTIFIABLES else 2 if verdict == "REJEU_NON_CERTIFIABLE" else 3 \
        if verdict == "ILLISIBLE" else None
    if attendu is None:
        return "ILLISIBLE", "verdict inconnu %r" % verdict
    if attendu != rc:
        return "ILLISIBLE", "rc=%s contredit le verdict %s (attendu %s)" % (rc, verdict, attendu)
    return verdict, ""


def preflight(sha: str, env: dict, dossier: Path, executer=subprocess.run) -> tuple:
    """Premier etage : `ci_local --preflight --reference SHA --env-lock` (lecture seule, borne courte)."""
    try:
        r = executer([sys.executable, "tools/ci_local.py", "--preflight", "--reference", sha, "--env-lock"],
                     cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=600, env=env)
    except Exception as e:  # noqa: BLE001
        return "ILLISIBLE", "preflight non execute (%s)" % type(e).__name__
    sortie = (r.stdout or "") + "\n" + (r.stderr or "")
    try:
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / ("ci_preflight_%s.txt" % sha)).write_text(sortie, encoding="utf-8")
    except OSError:
        pass  # muet-ok : le journal est un confort, le verdict est lu en memoire
    return lire_verdict_preflight(sortie.splitlines(), r.returncode)


def jouer(etage: str, args: list, delai: int, sha: str, dossier: Path, executer=subprocess.run,
          env_extra: dict = None, sortie: list = None) -> int:
    # La CI de reference juge HEAD (baseline) : ses echecs nourrissent le self-patcher en REL, ecrits HORS du worktree
    # de preuve, dans le bac a sable du depot principal (owner 26/10 ; un candidat juge ne pose jamais ce role).
    env = dict(env_extra if env_extra is not None else os.environ,
               LAFORGE_PREUVE_ROLE="baseline", LAFORGE_REL_OUTBOX=str(ROOT / "sandbox"))
    r = executer([sys.executable, "tools/ci_local.py", *args], cwd=ROOT,
                 capture_output=True, text=True, errors="replace", timeout=delai, env=env)
    lignes = ((r.stdout or "") + "\n" + (r.stderr or "")).splitlines()
    if sortie is not None:
        sortie.extend(lignes)
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / ("ci_%s_%s.txt" % (etage, sha))).write_text("\n".join(lignes), encoding="utf-8")
    cles = [l for l in lignes if "[preuve]" in l or (any(k in l for k in CLES) and "ci_proof.json" not in l)]
    print("===== %s rc=%s (%d lignes)" % (etage, r.returncode, len(lignes)), flush=True)
    print("\n".join(x[:260] for x in cles[-40:]) or "(aucune ligne de verdict)", flush=True)
    return r.returncode


# Temoin « CI de reference EN COURS » (15/10) : la regle owner « aucune charge de ma part pendant une CI » (payee
# 2x le 29/09) n'etait qu'ecrite -- le 15/10, trois sessions pytest de l'agent ont tourne pendant la suite pure, et un
# worker xdist s'est ecrase (cause non etablie, chevauchement etabli). Le gate de capacites lit ce temoin et refuse
# la charge tant que le processus qui l'a pose VIT (pid + heure de creation : un pid reutilise ne compte pas).
TEMOIN_CI = ROOT / "sandbox" / "ci_reference_en_cours.json"


def poser_temoin(sha: str, chemin: Path = TEMOIN_CI) -> bool:
    import json
    import os
    import time
    try:
        import psutil
        cree = psutil.Process(os.getpid()).create_time()
    except Exception:  # noqa: BLE001  # muet-ok : sans heure de creation, le gate retombe sur l'age du temoin
        cree = None
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps({"pid": os.getpid(), "cree": cree, "sha": sha, "debut": time.time()}),
                          encoding="utf-8")
        return True
    except OSError as exc:
        print("[temoin] NON pose (%s) : le gate ne saura pas qu'une CI tourne" % type(exc).__name__, flush=True)
        return False


def retirer_temoin(chemin: Path = TEMOIN_CI) -> None:
    try:
        chemin.unlink(missing_ok=True)
    except OSError as exc:
        print("[temoin] NON retire (%s) : le gate le jugera perime par le pid" % type(exc).__name__, flush=True)


IDENTITE = "CI_REFERENCE"


def _bail(sha: str):
    """Bail de priorite au hub sous l'identite PROPRE de la CI (decision owner 16/10, forme a).

    Mesure 16/10 : bail ARME depuis le 14/10, jamais pris -- la CI, son client prevu, ne le demandait pas.
    Arme, il exige ring <= 3 : CI_REFERENCE est ring 2, jeton FORGE_TOKEN_CI_REFERENCE au coffre. Ne leve
    jamais : une regulation injoignable se DIT et la CI continue sans priorite."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        from nokido_agent.app.forge_resource_manager import bail_priorite
    except Exception as e:  # noqa: BLE001
        return contextlib.nullcontext({"ok": False, "error": "REGULATION_INDISPONIBLE(%s)" % type(e).__name__})
    return bail_priorite("CI de reference %s" % sha, classe="court", ttl_s=3600.0, agent=IDENTITE)


def _dire_bail(res) -> str:
    res = res or {}
    b = res.get("bail") or {}
    if b.get("id"):
        # Le bail porte `mode` (ARME | OBSERVATION) ; absent = INCONNU, jamais range d'un cote par defaut.
        return "PRIS %s (%s)" % (b["id"], b.get("mode") or "mode INCONNU")
    return "NON PRIS (%s) -- la CI continue sans priorite" % (res.get("error") or res.get("detail") or "?")


def _audit_manifestes(sha: str) -> tuple:
    """Pre-controle : reutilise la lecture de fraicheur de dist_promotion (aucun second lecteur)."""
    try:
        if str(ROOT / "tools") not in sys.path:
            sys.path.insert(0, str(ROOT / "tools"))
        import dist_promotion
        return dist_promotion.audit_manifestes_frais(sha)
    except Exception as e:  # noqa: BLE001
        return False, "lecture de l'audit des manifestes IMPOSSIBLE (%s) -- refus" % type(e).__name__


def _garde_pure(sha: str) -> dict:
    """Garde du push (import, jamais recopiee). Toute exception = ILLISIBLE, jamais un feu vert."""
    try:
        if str(ROOT / "tools") not in sys.path:
            sys.path.insert(0, str(ROOT / "tools"))
        import forge_push_sovereign
        return forge_push_sovereign.verifier_pure_tests_ajoutes("alpha", sha)
    except Exception as e:  # noqa: BLE001
        return {"etat": "ILLISIBLE", "ajoutes": [], "manquants": [],
                "motif": "lecture de la garde-pure IMPOSSIBLE (%s: %s)" % (type(e).__name__, str(e)[:100])}


def main(argv=None, executer=subprocess.run, bail=None, audit=None, preflight_actif=None, garde_pure=None) -> int:
    ap = argparse.ArgumentParser(description="CI de reference d'un sha (un etage par defaut)")
    ap.add_argument("--sha", required=True, help="sha a certifier (celui qu'on poussera)")
    ap.add_argument("--deux-etages", action="store_true",
                    help="gates seules d'abord ; la suite complete seulement si elles sont vertes")
    ap.add_argument("--dossier", default=DOSSIER_DEFAUT, help="ou ecrire les journaux entiers")
    a = ap.parse_args(argv)
    sha = (a.sha or "").strip()
    if not sha:
        print("REFUS : --sha vide -- une reference certifie un sha NOMME, jamais l'arbre courant", flush=True)
        return 2
    dossier = Path(a.dossier)
    # Un test qui simule l'executeur ne lit pas l'audit reel du depot (comme le temoin et le bail).
    if audit is None and executer is subprocess.run:
        audit = _audit_manifestes
    if audit is not None:
        ok_audit, motif = audit(sha)
        if not ok_audit:
            print("REFUS : audit pip-audit des manifestes livres absent/perime -- CI de reference NON lancee "
                  "(la porte du tag la refuserait apres ~3 h) : %s" % motif, flush=True)
            return 3
        print("audit manifestes : %s" % motif, flush=True)
    # Garde-pure du push, jouee AVANT toute certification (rejeu 7 : 0b0398f09 certifie 45 min puis refuse au push,
    # 56 NR absents de PURE_TESTS). Meme patron d'injection que `audit` : un executeur simule ne lit pas le depot reel.
    if garde_pure is None and executer is subprocess.run:
        garde_pure = _garde_pure
    if garde_pure is not None:
        v_pure = garde_pure(sha)
        etat = (v_pure or {}).get("etat")
        if etat == "ILLISIBLE" or etat not in ("OK", "RED"):
            print("REFUS : garde-pure ILLISIBLE -- CI de reference NON lancee, le push ne pourrait pas la juger : %s"
                  % ((v_pure or {}).get("motif") or "etat %r" % etat), flush=True)
            return 6
        if etat == "RED":
            print("REFUS : garde-pure RED -- le push refuserait ce sha (rc=7), CI de reference NON lancee. "
                  "NR absents de PURE_TESTS : %s" % ", ".join(v_pure.get("manquants") or []), flush=True)
            return 7
        print("garde-pure : OK (%d NR ajoutes)" % len(v_pure.get("ajoutes") or []), flush=True)
    ch = executer([sys.executable, "tools/forge_changelog.py", "--check", "--jusqua", sha], cwd=ROOT,
                  capture_output=True, text=True, errors="replace", timeout=120)
    dit = ((ch.stdout or ch.stderr) or "").strip()
    if ch.returncode != 0:
        # 11/12 : le rc etait affiche sans refuser ; le push exige pourtant un CHANGELOG a jour. Non mesure = refus.
        print("REFUS : CHANGELOG %s -- CI de reference NON lancee (rc=%s).\n%s" % (
            "INCOMPLET" if ch.returncode == 1 else "NON MESURE", ch.returncode, dit), flush=True)
        return 8
    print("changelog --check rc=0 : %s" % dit[:200], flush=True)
    reelle = executer is subprocess.run   # un test qui simule l'executeur ne pose pas de temoin dans le depot
    try:
        env_voie = _env_voie(racine_preuves_workflow())
    except ValueError as e:
        print("REFUS : %s -- CI de reference NON lancee" % e, flush=True)
        return 4
    # Un executeur simule n'a pas de ci_local : le preflight n'y est joue que sur demande explicite.
    verdict = None
    if preflight_actif if preflight_actif is not None else reelle:
        verdict, motif = preflight(sha, env_voie, dossier, executer)
        print("preflight : %s %s" % (verdict, motif), flush=True)
        if verdict not in VERDICTS_CERTIFIABLES:
            print("REFUS : preflight %s -- CI de reference NON lancee, aucun etage joue. %s" % (verdict, motif),
                  flush=True)
            return 5
    etapes = plan(sha, a.deux_etages)
    # --env-lock AVANT --reference : la forme `... --reference SHA --turbo` de l'etage complet est inchangee.
    etapes = [(e, (["--env-lock"] + ar) if e == "complete" else ar, d) for e, ar, d in etapes]
    if verdict == "REPRISE_POSSIBLE":
        # Forme que la garde de ci_local exige : gates seuls (--no-tests, sans --only/--fast) + --reprendre-preuve.
        etapes.insert(0, ("reprise", ["--env-lock", "--reference", sha, "--no-tests", "--reprendre-preuve"], 3000))
        etapes = [x for x in etapes if x[0] != "gates"]
    print("forme : %s" % (" puis ".join(e for e, _a, _d in etapes)), flush=True)
    rc = 0
    if reelle:
        poser_temoin(sha)
    if bail is None:
        # Seule une execution REELLE demande le bail : un test qui simule l'executeur n'endort jamais
        # un service du poste.
        bail = _bail if reelle else (lambda _sha: contextlib.nullcontext({"ok": False, "error": "SIMULE"}))
    try:
        with bail(sha) as pris:
            print("bail de priorite : %s" % _dire_bail(pris), flush=True)
            for etage, args, delai in etapes:
                sortie: list = []
                rc = jouer(etage, args, delai, sha, dossier, executer, env_extra=env_voie, sortie=sortie)
                if etage == "reprise":
                    # Preuve reprise = « CERTIFIES » ET `[preuve-reprise] sha=<12>` du sha DEMANDE (jamais un autre).
                    nomme = any("[preuve-reprise] sha=" in l and l.split("sha=", 1)[1].split()[0] == sha[:12]
                                for l in sortie)
                    if rc == 0 and nomme and any("[reprise] gates CERTIFIES" in l for l in sortie):
                        if reelle:
                            _vitalite_ci_reference(0)
                        return 0
                    if rc != 0:
                        print("GATES ROUGES (reprise) : suite complete NON lancee", flush=True)
                        if reelle:
                            _vitalite_ci_reference(rc)
                        return rc
                    # Reprise refusee a l'execution : un vert sans « CERTIFIES » n'est pas une certification.
                    print("reprise NON certifiee a l'execution : rejeu complet", flush=True)
                    continue
                if rc != 0 and etage != "complete":
                    print("GATES ROUGES : suite complete NON lancee", flush=True)
                    if reelle:
                        _vitalite_ci_reference(rc)
                    return rc
            if reelle:
                _vitalite_ci_reference(rc)
            return rc
    finally:
        if reelle:
            retirer_temoin()


def _vitalite_ci_reference(rc: int) -> None:
    """Vitalite du pipeline officiel `ci_reference` (config/pipelines_officiels.json, owner 23/11). Jamais bloquant."""
    try:
        try:
            from nokido_agent.app.forge_pipelines_gate import enregistrer_invocation_si_reel as _enreg_pipe
        except ImportError:
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            from app.forge_pipelines_gate import enregistrer_invocation_si_reel as _enreg_pipe
        _enreg_pipe("ci_reference", rc == 0, erreur="" if rc == 0 else f"rc={rc}")
    except Exception:  # noqa: BLE001 - muet-ok : la vitalite ne change jamais le verdict de la CI
        pass


if __name__ == "__main__":
    for _flux in (sys.stdout, sys.stderr):
        if hasattr(_flux, "reconfigure"):
            _flux.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
