#!/usr/bin/env python3
"""hook_stop_attente_passive.py -- Hook Stop : un tour ne se termine pas sur une ATTENTE PASSIVE.

POURQUOI UN HOOK ET PAS UNE REGLE. Consigne owner donnee TROIS fois (09/10, 13/10, 14/10) : « continue sur d'autres
taches en attente, arrete de perdre du temps d'attente » -- la fiche memoire existait, et l'agent a quand meme rendu
la main deux fois de suite sur « le parcours tourne toujours, je reprends des son verdict ». Face a une recidive, la
question n'est pas « quelle regle ecrire » mais « qu'est-ce qui peut m'arreter » : ce hook.

CE QU'IL FAIT. Il lit le DERNIER message de l'agent (transcript_path). S'il annonce une attente (un job, une CI, un
parcours qui tourne, un verdict attendu) SANS demander un geste ou une decision a l'owner, il BLOQUE la fin du tour
une fois, avec la consigne : enchainer une autre tache du backlog. `stop_hook_active` vrai = il a deja relance ce
tour : il laisse passer (jamais de boucle).

CE QU'IL NE FAIT PAS. Il n'empeche jamais de rendre la main pour une raison legitime : geste owner, decision qui lui
revient, question posee -- le message le dit alors, et le hook se tait. Un faux positif coute UN segment de tour en
plus ; chaque declenchement est journalise (sandbox/hooks/stop_attente_passive.jsonl) pour mesurer ce bruit et
corriger aussitot un motif qui crie a faux.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOURNAL = ROOT / "sandbox" / "hooks" / "stop_attente_passive.jsonl"

# Formes RELEVEES dans les fins de tour fautives (14/10) et leurs voisines directes.
_ATTENTE = re.compile(
    r"(\b(tourne|tournent)\s+(encore|toujours)\b"
    r"|\bje\s+reprends\s+d[eè]s\s+(son|le|la|leur|qu)"
    r"|\ben\s+attendant\s+(le|la|son|leur|que)\b"
    r"|\bj'attends\b"
    r"|\bje\s+serai\s+(pr[eé]venu|r[eé]veill[eé])"
    r"|\bd[eè]s\s+que\s+(la|le)\s+(mesure|job|ci|run|parcours|verdict)\b)",
    re.IGNORECASE)

# Rendre la main est LEGITIME quand l'owner a quelque chose a faire ou a trancher : le message le dit.
_RENDU_LEGITIME = re.compile(
    r"(\bil\s+te\s+reste\b|\bte\s+revient\b|\bton\s+accord\b|\bta\s+d[eé]cision\b|\b[aà]\s+toi\s+de\b"
    r"|\bgeste\s+owner\b|\bj'ai\s+besoin\s+de\s+toi\b|\bje\s+te\s+(soumets|demande)\b"
    r"|\bvous\s+revient\b|\bvotre\s+(accord|d[eé]cision|go)\b|\b[aà]\s+vous\s+de\b|\bje\s+vous\s+(soumets|demande)\b"
    r"|\?\s*$)",
    re.IGNORECASE | re.MULTILINE)

# 2e garde (19/10, owner, 2e recidive) : une decision owner en attente se POSE en choix multiple (AskUserQuestion),
# jamais en prose ni en ligne de tableau. Un COMPTE de decisions owner (« 11 owner ») est une decision owner.
JOURNAL_PROSE = ROOT / "sandbox" / "hooks" / "stop_decision_owner_prose.jsonl"
_DECISION_OWNER = re.compile(
    r"(\b\d+\s+(d[eé]cisions?\s+)?owner\b"
    r"|\bd[eé]cisions?\s+owner\b"
    r"|\bporte\s+owner\b"
    r"|\b[aà]\s+trancher\b"
    r"|\ben\s+attente\s+de\s+toi\b"
    r"|\battend(ent)?\s+ta\s+d[eé]cision\b"
    # 10/11 (owner, 4e recidive) : « en attente de ta decision : ... GO push » est passe en prose.
    r"|\ben\s+attente\s+de\s+(ta|ton|votre)\s+(d[eé]cision|accord|go|choix|feu)\b"
    r"|\bd[eé]cisions?\s+en\s+attente\b"
    r"|\battend(ent)?\s+(ton|votre)\s+(accord|go|choix|feu)\b"
    # 6/11 (owner, 3e recidive) : le garde ne connaissait que le tutoiement, l'agent vouvoie depuis.
    r"|\bdites\s+[«\"]?\s*go\b"
    r"|\bd[eé]cision\s+[aà]\s+vous\b"
    r"|\bvotre\s+d[eé]cision\b"
    r"|\bvous\s+revient\b"
    r"|\b[aà]\s+vous\s+de\b"
    r"|\bj'attends\s+votre\b"
    r"|\bvoulez-vous\b)",
    re.IGNORECASE)
CONSIGNE_PROSE = ("Decision owner evoquee en prose (« %s ») sans AskUserQuestion dans le tour. Consigne owner "
                  "permanente (18/10, 19/10) : toute decision owner en attente se pose en liste a choix multiples, "
                  "une question par decision, recommandee en premier.")

CONSIGNE = ("Fin de tour sur une attente passive (« %s »). Consigne owner permanente : pendant un job, "
            "une CI ou un parcours, enchainer une autre tache du backlog -- le Monitor reveillera au verdict. "
            "Ne rendre la main que pour un geste owner ou irreversible, une decision qui lui revient, ou un backlog "
            "vide, et alors lister ce qui reste.")


def barriere_active(maintenant: float | None = None, frais_s: float = 120.0) -> bool:
    """True si une barriere de surveillance est active (sandbox/job_watch_etat.json frais)."""
    etat = Path(os.environ.get("NOKIDO_JOB_WATCH_ETAT") or ROOT / "sandbox" / "job_watch_etat.json")
    try:
        if not etat.is_file():
            return False
        st = etat.stat()
        t = time.time() if maintenant is None else maintenant
        if t - st.st_mtime > frais_s:
            return False
        contenu = json.loads(etat.read_text(encoding="utf-8"))
        if isinstance(contenu, dict):
            # Si le json declare une expiration ou horodatage interne
            exp = contenu.get("expire") or contenu.get("expiration") or contenu.get("expires_at")
            if exp is not None and float(exp) <= t:
                return False
            actif = contenu.get("actif")
            if actif is False or contenu.get("active") is False:
                return False
        return True
    except (OSError, ValueError, AttributeError):
        return False


def monitor_arme(maintenant: float | None = None) -> str | None:
    """job_id d'un Monitor ARME sur un job encore en vol, sinon None (owner 1/11 : quota a 20 %).

    Meme etat que le garde anti-polling (`hook_capability_gate`, cle `monitors` de gate_state.json : job_id ->
    expiration) : un Monitor non expire dont le job n'a pas de `.rc` reveillera le tour au verdict ; forcer un tour
    de plus pendant qu'il veille re-facture tout l'historique pour rien. Etat absent ou illisible = None : l'absence
    de preuve d'un Monitor ne rend jamais muet (UNKNOWN n'est pas OUI).
    """
    etat = Path(os.environ.get("NOKIDO_GATE_ETAT") or ROOT / "sandbox" / "workspace" / "gate_state.json")
    jobs = Path(os.environ.get("NOKIDO_GATE_JOBS") or ROOT / "sandbox" / "jobs")
    try:
        monitors = json.loads(etat.read_text(encoding="utf-8")).get("monitors") or {}
    except (OSError, ValueError, AttributeError):
        return None
    t = time.time() if maintenant is None else maintenant
    for jid, expire in monitors.items():
        try:
            if float(expire) > t and not (jobs / ("%s.rc" % jid)).exists():
                return str(jid)
        except (TypeError, ValueError):
            continue  # muet-ok : expiration illisible pour CE moniteur, les autres restent juges
    return None


def decider(texte: str, deja_relance: bool) -> str | None:
    """Rend la raison du blocage, ou None pour laisser finir le tour."""
    if deja_relance or not texte:
        return None
    m = _ATTENTE.search(texte)
    if not m or _RENDU_LEGITIME.search(texte):
        return None
    return CONSIGNE % m.group(0).strip()


def decider_decision_prose(texte: str, outils: list) -> str | None:
    """Raison de l'ecart, ou None : decision owner evoquee sans AskUserQuestion pose dans le meme tour."""
    if not texte or "AskUserQuestion" in (outils or []):
        return None
    m = _DECISION_OWNER.search(texte)
    return CONSIGNE_PROSE % m.group(0).strip() if m else None


def _dernieres_lignes(transcript: Path, n: int = 400, budget: int = 8 << 20) -> list:
    """Les n dernieres lignes, lues depuis la FIN (budget d'octets) : jamais la transcription entiere.

    20/10 : `read_text()` levait MemoryError sur une longue session -- le garde etait desarme en silence."""
    with open(transcript, "rb") as f:
        f.seek(0, os.SEEK_END)
        taille = f.tell()
        f.seek(max(0, taille - budget))
        lignes = f.read().decode("utf-8", "replace").splitlines()
    if taille > budget and lignes:
        lignes = lignes[1:]   # premiere ligne coupee par le budget : ecartee
    return lignes[-n:]


# --- Garde « commande owner hors tray » (owner 01/12 : « ou est la commande a coller, elle n'est pas au tray !!!
# reflexe systematique, ancre-le ») : une ligne que l'owner doit lancer, donnee dans un bloc de code shell de la
# reponse, exige `hub demander_ordre ordre=commande-deposer` dans le MEME tour. BLOQUANTE par defaut (demande
# explicite d'ancrage) ; NOKIDO_GARDE_COMMANDE_TRAY=observation la ramene a la seule journalisation.
# NR tests/nr/test_stop_commande_hors_tray_nr.py.
_RX_BLOC_CODE = re.compile(r"```([A-Za-z0-9_+-]*)[ \t]*\r?\n(.*?)```", re.S)
_LANGAGES_SHELL = {"", "powershell", "ps1", "pwsh", "ps", "bash", "sh", "cmd", "bat", "console", "shell"}
_RX_LIGNE_OWNER = re.compile(
    r"(?im)^\s*(\$env:|Set-Location\b|&\s*[\"']|pip\s+install\b|python(\.exe)?\s+-m\s+pip\b|npx\s|npm\s+i|winget\s|"
    r"choco\s|claude\b|agy\b|powershell\b|nssm\s|schtasks\s|git\s+(push|pull|clone)\b|maturin\s)")
CONSIGNE_TRAY = ("Commande a lancer par l'owner ecrite dans la reponse SANS depot au tray (%s). Reflexe ancre par "
                 "l'owner le 01/12 : hub action=demander_ordre ordre=commande-deposer texte=<ligne executable SEULE>, "
                 "dans le meme tour, puis citer l'id cmd-... dans la reponse.")


def depots_tray_du_tour(transcript: Path) -> int:
    """Nombre de `demander_ordre ordre=commande-deposer` appeles depuis la derniere parole de l'owner."""
    n = 0
    for ligne in _dernieres_lignes(transcript):
        try:
            entree = json.loads(ligne)
        except ValueError:  # muet-ok : derniere ligne en cours d'ecriture
            continue
        role = (entree.get("message") or {}).get("role") or entree.get("type")
        contenu = (entree.get("message") or {}).get("content")
        parole = isinstance(contenu, str) or (isinstance(contenu, list) and any(
            isinstance(b, dict) and b.get("type") == "text" for b in contenu) and not any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in contenu))
        if role == "user" and parole:
            n = 0
        elif role == "assistant" and isinstance(contenu, list):
            for b in contenu:
                if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                    continue
                nom, args = str(b.get("name") or ""), b.get("input") or {}
                if (nom == "hub" or nom.endswith("__hub")) and args.get("action") == "demander_ordre" \
                        and args.get("ordre") == "commande-deposer":
                    n += 1
    return n


def decider_commande_hors_tray(texte: str, depots: int) -> str | None:
    """Raison de l'ecart, ou None : commande owner dans un bloc de code shell, aucun depot au tray dans le tour."""
    if not texte or depots:
        return None
    for langage, corps in _RX_BLOC_CODE.findall(texte):
        if langage.lower() in _LANGAGES_SHELL:
            m = _RX_LIGNE_OWNER.search(corps)
            if m:
                return CONSIGNE_TRAY % m.group(0).strip()[:60]
    return None


def outils_du_tour(transcript: Path) -> list:
    """Noms des outils appeles par l'agent depuis la derniere parole de l'owner."""
    noms: list = []
    for ligne in _dernieres_lignes(transcript):
        try:
            entree = json.loads(ligne)
        except ValueError:  # muet-ok : derniere ligne en cours d'ecriture, relue au prochain arret
            continue
        role = (entree.get("message") or {}).get("role") or entree.get("type")
        contenu = (entree.get("message") or {}).get("content")
        parole = isinstance(contenu, str) or (isinstance(contenu, list) and any(
            isinstance(b, dict) and b.get("type") == "text" for b in contenu) and not any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in contenu))
        if role == "user" and parole:
            noms = []
        elif role == "assistant" and isinstance(contenu, list):
            noms += [b.get("name", "") for b in contenu if isinstance(b, dict) and b.get("type") == "tool_use"]
    return noms


def dernier_message(transcript: Path) -> str:
    """Texte du dernier message de l'agent (ses blocs texte apres la derniere entree de l'owner)."""
    textes: list = []
    for ligne in _dernieres_lignes(transcript):
        try:
            entree = json.loads(ligne)
        except ValueError:  # muet-ok : derniere ligne du transcript en cours d'ecriture, relue au prochain arret
            continue
        role = (entree.get("message") or {}).get("role") or entree.get("type")
        contenu = (entree.get("message") or {}).get("content")
        parole = isinstance(contenu, str) or (isinstance(contenu, list) and any(
            isinstance(b, dict) and b.get("type") == "text" for b in contenu) and not any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in contenu))
        if role == "user" and parole:
            textes = []                       # nouvelle parole de l'owner (chaine ou blocs texte) : on repart de zero
        elif role == "assistant" and isinstance(contenu, list):
            textes += [b.get("text", "") for b in contenu if isinstance(b, dict) and b.get("type") == "text"]
    return "\n".join(t for t in textes if t)[-4000:]


# Owner 23/11 : « la consultation devrait être un réflexe systématique, et sur tous les ring 1 ! ». Payé le jour
# même : une absence affirmée (« pas d'outil éprouvé ») alors que l'étude et l'audit existaient dans le dépôt.
_ABSENCE = re.compile(
    r"(?i)\b(pas d['’]outil|aucun (outil|organe|module|moyen|rapport)|n['’]existe (pas|plus|aucun)|"
    r"rien n['’]existe|pas (encore )?(d['’]outil|de moyen|de module|d['’]organe)|"
    r"pas [ée]prouv[ée]|jamais (été )?(fait|ingéré|étudié|construit))")
_CONSULTATION = ("introspect", "rag", "forge_deep_explore", "forge_local_explore", "query", "recherche_rag",
                 "chercher_code", "point_ssot", "Grep", "Glob", "blackboard_read_zone")
CONSIGNE_ABSENCE = ("Absence affirmee (%r) sans AUCUNE consultation dans ce tour. Consulter d'abord : introspect, "
                    "puis rag / tools/forge_retrieval_sweep.py <terme> / fiches memoire du domaine ; une absence non "
                    "consultee est ILLISIBLE, jamais NON. Corrige la reponse apres consultation.")


def decider_absence_non_consultee(texte, outils):
    """Raison du refus, ou None : une absence affirmee exige une consultation dans le meme tour."""
    if not texte:
        return None
    if any(n.endswith(c) or n.rsplit("__", 1)[-1] == c for n in (outils or []) for c in _CONSULTATION):
        return None
    m = _ABSENCE.search(texte)
    return CONSIGNE_ABSENCE % m.group(0) if m else None


MAX_RELANCES_ABSENCE = 3
ETAT_ABSENCE = Path(__file__).resolve().parents[1] / "sandbox" / "hook_absence_consultation.json"
JOURNAL_ABSENCE = Path(__file__).resolve().parents[1] / "sandbox" / "logs" / "hook_absence_consultation.jsonl"


def _alerter_owner(message):
    """Plafond atteint : jamais avale. Journal dedie + stderr (le hook n'a pas d'autre canal sans le hub)."""
    try:
        JOURNAL_ABSENCE.parent.mkdir(parents=True, exist_ok=True)
        with JOURNAL_ABSENCE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.time(), "alerte": message}, ensure_ascii=False) + "\n")
    except OSError as exc:
        print("[absence_consultation] journal non ecrit (%s)" % type(exc).__name__, file=sys.stderr)
    print("[absence_consultation] ALERTE OWNER : %s" % message, file=sys.stderr)


def relance_absence(session, texte, outils, stop_hook_active=False):
    """INCONTOURNABLE (owner 23/11) : tant qu'aucune consultation n'a eu lieu, l'arret est refuse, y compris au
    second arret (`stop_hook_active` ne libere plus). Plafond de MAX_RELANCES_ABSENCE, puis liberation SIGNALEE."""
    raison = decider_absence_non_consultee(texte, outils)
    try:
        etat = json.loads(ETAT_ABSENCE.read_text(encoding="utf-8")) if ETAT_ABSENCE.is_file() else {}
    except (OSError, ValueError):  # muet-ok : etat illisible = on repart de zero, le refus reste juge sur le texte
        etat = {}
    cle = str(session or "?")
    if not raison:
        etat.pop(cle, None)
    else:
        etat[cle] = int(etat.get(cle, 0)) + 1
        if etat[cle] > MAX_RELANCES_ABSENCE:
            etat.pop(cle, None)
            _alerter_owner("absence affirmee sans consultation malgre %d relances (session %s)"
                           % (MAX_RELANCES_ABSENCE, cle))
            raison = None
    try:
        ETAT_ABSENCE.parent.mkdir(parents=True, exist_ok=True)
        ETAT_ABSENCE.write_text(json.dumps(etat), encoding="utf-8")
    except OSError as exc:
        print("[absence_consultation] etat non ecrit (%s)" % type(exc).__name__, file=sys.stderr)
    return raison


def relance_budget(chemin, deja_relance):
    """Owner 23/11 : « qu'une fois cette limite atteinte ce soit automatique sans que j'aie a taper continue, et sur
    toutes les surfaces ». Un arret sur refus BUDGET_VOLUME non consigne est relance UNE fois (stop_hook_active) :
    l'agent consigne, la fenetre se rouvre (hook_tool_budget_gate._parcourir), le travail continue. FAIL-OPEN."""
    if deja_relance:
        return None
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import hook_tool_budget_gate as _gate
        en_attente = _gate.refus_en_attente(str(chemin))
    except Exception:  # noqa: BLE001 - muet-ok : sans le garde, pas de relance ; jamais un blocage de l'arret
        return None
    if not en_attente:
        return None
    # ASCII pur, comme les autres raisons de ce hook (encodage du tube variable)
    return ("BUDGET_VOLUME atteint et non consigne : ecris l'etat dans la fiche memoire de reprise "
            "(Edit/Write memory/*.md), la fenetre se rouvre aussitot, puis CONTINUE le travail. Ne rends la main que "
            "pour une decision owner, un geste irreversible ou le refus d'un autre garde.")


def main() -> int:
    try:
        charge = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return 0                              # entree illisible : on ne bloque pas sur une lecture ratee
    chemin = charge.get("transcript_path")
    if not chemin or not Path(chemin).is_file():
        return 0
    texte = dernier_message(Path(chemin))
    raison = decider(texte, bool(charge.get("stop_hook_active")))
    if raison:
        if barriere_active():
            try:
                JOURNAL.parent.mkdir(parents=True, exist_ok=True)
                with JOURNAL.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"ts": time.time(), "session": charge.get("session_id"),
                                         "muet_barriere": True}, ensure_ascii=False) + "\n")
            except OSError as exc:
                print("[stop_attente_passive] journal non ecrit (%s)" % type(exc).__name__, file=sys.stderr)
            raison = None
        else:
            veille = monitor_arme()
            if veille:                            # le Monitor reveillera le tour : ne pas payer un tour de plus
                try:
                    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
                    with JOURNAL.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"ts": time.time(), "session": charge.get("session_id"),
                                             "muet_monitor": veille}, ensure_ascii=False) + "\n")
                except OSError as exc:
                    print("[stop_attente_passive] journal non ecrit (%s)" % type(exc).__name__, file=sys.stderr)
                raison = None
    # Garde « decision owner en prose » : OBSERVATION (decision owner 19/10) -- journalise toujours, ne bloque que
    # sous l'interrupteur NOKIDO_GARDE_DECISION_PROSE=bloquant, une fois le bruit mesure.
    prose = decider_decision_prose(texte, outils_du_tour(Path(chemin)))
    if prose:
        try:
            JOURNAL_PROSE.parent.mkdir(parents=True, exist_ok=True)
            with JOURNAL_PROSE.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"ts": time.time(), "session": charge.get("session_id"), "raison": prose},
                                    ensure_ascii=False) + "\n")
        except OSError as exc:
            print("[stop_decision_prose] journal non ecrit (%s)" % type(exc).__name__, file=sys.stderr)
        if (not raison and not charge.get("stop_hook_active")
                and os.environ.get("NOKIDO_GARDE_DECISION_PROSE", "").lower() == "bloquant"):
            raison = prose
    tray = decider_commande_hors_tray(texte, depots_tray_du_tour(Path(chemin)))
    if tray:
        try:
            JOURNAL.parent.mkdir(parents=True, exist_ok=True)
            with (JOURNAL.parent / "stop_commande_hors_tray.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"ts": time.time(), "session": charge.get("session_id"), "raison": tray},
                                    ensure_ascii=False) + "\n")
        except OSError as exc:
            print("[stop_commande_tray] journal non ecrit (%s)" % type(exc).__name__, file=sys.stderr)
        if (not raison and not charge.get("stop_hook_active")
                and os.environ.get("NOKIDO_GARDE_COMMANDE_TRAY", "bloquant").lower() != "observation"):
            raison = tray
    if not raison:
        raison = relance_budget(chemin, bool(charge.get("stop_hook_active")))
    if not raison:
        raison = relance_absence(charge.get("session_id"), texte, outils_du_tour(Path(chemin)),
                                 bool(charge.get("stop_hook_active")))
    if raison:
        try:
            JOURNAL.parent.mkdir(parents=True, exist_ok=True)
            with JOURNAL.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"ts": time.time(), "session": charge.get("session_id"), "raison": raison},
                                    ensure_ascii=False) + "\n")
        except OSError as exc:                # la mesure du bruit ne doit jamais empecher le rappel
            print("[stop_attente_passive] journal non ecrit (%s)" % type(exc).__name__, file=sys.stderr)
        # ASCII pur : l'encodage du tube varie (cp1252 sous Windows, UTF-8 cote lecteur) -- « » arrivaient en U+FFFD
        print(json.dumps({"decision": "block", "reason": raison}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
