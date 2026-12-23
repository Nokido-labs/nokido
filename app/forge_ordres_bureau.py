"""forge_ordres_bureau — ordres que le hub confie a la session de l'OWNER, apres son accord.

POURQUOI (demande owner 2026-09-26 : « le panneau appele par elicitation pour les taches de
redemarrage fullstack »). Redemarrer la stack complete, c'est `nokido_stop.ps1` puis
`nokido_start.ps1` : ils s'AUTO-ELEVENT (UAC) et relancent des composants dans la session
interactive. Le hub tourne sous un compte de service, sans bureau : il ne peut pas le faire
lui-meme, et `nokido_launcher._cli` le REFUSE depuis un tel compte (rc 3). Le tray, lui,
vit dans la session de l'owner.

LE CHEMIN
  1. un agent appelle `hub action=redemarrer_stack message=<raison>` ;
  2. le hub pose la question a l'owner par elicitation MCP (`forge_mcp_elicitation`) :
     le dialogue s'affiche chez l'owner, le modele ne le remplit pas ;
  3. SEULEMENT si l'etat est ACCEPTE, un ordre a usage UNIQUE est depose EN MEMOIRE du hub,
     avec une echeance courte ;
  4. le tray, authentifie par SON jeton (`TRAY`, ring 2), le prend (`hub action=ordre_bureau`)
     et lance `nokido_launcher.py --action restart` dans une console visible. L'UAC reste
     a valider : la confirmation par elicitation ne la remplace pas.

POURQUOI EN MEMOIRE ET PAS UN FICHIER (anti-doublon, 2026-09-26). `sandbox/hub_restart.trigger`
existe : un watcher SYSTEM relance le HUB SEUL, et tout processus qui ecrit dans `sandbox/`
le declenche. Ici l'ordre ne doit avoir qu'un auteur possible, la reponse ACCEPTE de
l'owner : un fichier se forge, un etat du processus hub ne s'atteint que par son code.

ETATS rendus a l'agent : ceux de `confirmer_owner` passent tels quels (REFUSE, ANNULE,
EXPIRE, INDISPONIBLE) et ne deposent RIEN ; ACCEPTE devient DEPOSE. REQUESTED != ACHIEVED :
l'ordre est depose, pas execute -- et le redemarrage coupe le hub qui l'a depose.
Cote tray : ORDRE (un ordre pris) · RIEN (aucun en attente) · REFUSE (consommateur non admis).

UNE SEULE INSTANCE : l'etat vit au niveau du module. Le registre importe
`nokido_agent.app.forge_ordres_bureau`, les tests `forge_ordres_bureau` : le module
s'enregistre sous les deux noms (meme motif que `forge_mcp_elicitation`).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

__FORGE_COLOR__ = "moteur/ordres confirmes par l'owner, executes dans sa session par le tray"

for _nom in ("forge_ordres_bureau", "app.forge_ordres_bureau", "nokido_agent.app.forge_ordres_bureau"):
    sys.modules.setdefault(_nom, sys.modules[__name__])

ROOT = Path(__file__).resolve().parents[1]
JOURNAL = ROOT / "logs" / "ordres_bureau.jsonl"

#: Actions que l'owner peut confirmer, avec ce que le dialogue lui en dit. Chaque cle est
#: une action de `tools/nokido_launcher.py` (ACTIONS) : le tray n'invente rien.
ACTIONS = {
    # 31/10 (owner : « pourquoi un reboot full stack alors que tu parles du hub ? ») : le tray sait deja `restart-hub`
    # (menu « Restart HUB seul ») ; un correctif du seul hub ne redemarre plus toute la stack.
    "restart-hub": ("Redemarrer le HUB seul (:8766)",
                    "Le superviseur relance le seul hub ; les autres services et les executeurs restent en place."),
    "restart": ("Redemarrer la stack Nokido complete",
                "Stop puis start (~4 min, deux fenetres UAC a valider). Tous les services "
                "s'arretent et les clients MCP sont deconnectes le temps du redemarrage."),
    # Tailscale (owner 2026-09-29 : « tailscale par le tray »). Mesure : l'API locale de
    # Tailscale Windows ne repond qu'a l'utilisateur de la session (un compte de service recoit
    # 401 « already in use by DESKTOP-...\user ») -- seul le tray, dans cette session, le pilote.
    "tailscale-statut": ("Lire l'etat du Funnel Tailscale",
                         "Lecture seule : ecrit logs/tailscale_etat.json. Rien n'est ouvert ni ferme."),
    "funnel-ouvrir": ("OUVRIR le Funnel Tailscale vers le connecteur des pairs (:8793)",
                      "Expose le connecteur des pairs sur Internet (https://<machine>.ts.net) : "
                      "claude.ai et ChatGPT pourront s'y connecter (OAuth + quarantaine restent en place)."),
    "funnel-fermer": ("FERMER le Funnel Tailscale",
                      "Coupe l'acces de claude.ai et ChatGPT au connecteur des pairs."),
    # 6/11 (owner) : l'audit des processus, gouverne par Nokido. Oui ici, puis UAC : tools/forge_audit_processus.py.
    "audit-processus": ("ACTIVER l'audit des processus Windows (4688 et 4689)",
                        "Politique systeme : creations et fins de processus au journal Security, lignes de commande "
                        "comprises, journal porte a 200 Mo, votre compte ajoute aux lecteurs des journaux. Reversible. "
                        "Une fenetre UAC suit ce Oui ; l'etat atteint est relu et affiche."),
    # 31/10 (choix owner) : « audio-relancer » RETIRE des ordres deposables -- la fuite d'audiodg venait de l'APO Razer
    # 7.1 (desinstalle ; pente +1,1 handles/min) et le tray ne le porte plus (4ffc52ed2) : un ordre deposable que le
    # tray ignorerait expirerait sans effet. Recours manuel : action du panneau (nokido_launcher, UAC).
}
#: 3/11 E4 du plan OAuth MCP (docs/PLAN_OAUTH_MCP_HUB_20261102.md) : DECISIONS de l'owner, pas des actions du panneau.
#: Deposees par le HUB (a_valider), affichees par le tray, la reponse Oui/Non revient au hub par `decider`, reserve
#: au consommateur prouve qui a pris l'ordre. Table A PART : `ACTIONS` ne liste que ce que le panneau execute.
DECISIONS = {
    # PUB-INTERIM-003 (owner 20/12) : DEUX fenetres Oui au tray ; le tray lance l'envoi, GO_PUBLIC dans l'enfant seul.
    "promo-next": ("Promouvoir alpha vers la branche PUBLIQUE next (Nokido-labs/nokido)",
                   "Oui puis Oui : le tray lance forge_dist_publish --interim --push sur la revision affichee ; "
                   "les deux confirmations GO_PUBLIC n'existent que dans ce processus. Non : rien n'est publie."),
    "oauth-consentement": ("Autoriser un client OAuth a se connecter au hub Nokido",
                           "Oui : le client recoit un jeton court (ring 3, portee mcp:hub), revocable. "
                           "Non : la demande est refusee (access_denied)."),
    # 3/11 (owner « fais revoquer_client ») : un agent DEMANDE (ordre oauth-revoquer), l'owner DECIDE ici.
    "oauth-revocation": ("Revoquer un client OAuth du hub Nokido",
                         "Oui : tous ses jetons sont revoques, son inscription et son entree au registre retirees. "
                         "Non : rien ne change."),
    # 6/11 (owner) : route gouvernee de lancement CI -- un agent DEMANDE, l'owner valide au tray, le hub declenche.
    "ci-lancement": ("Lancer un workflow de CI GitHub",
                     "Oui : le hub declenche le workflow specifie sur la ref demandee (consomme du quota GitHub Actions). "
                     "Non : rien n'est lance."),
    # 11/11 (owner, choix multiple) : ECRITURES de la chaine de release -- un agent DEMANDE, l'owner valide au tray,
    # le hub execute (tools/forge_release_chaine.py). Liste fermee ; aucune suppression, aucun forcage.
    "release-chaine-execution": ("Ecrire sur le depot public (chaine de release)",
                                 "Oui : le hub execute l'operation nommee (push du dist, release, pieces ou wiki) "
                                 "sur le depot PUBLIC. Non : rien n'est ecrit."),
    # 20/11 R0-b (owner : « toi seul, via le tray ») : GO de l'owner sur un item en attente ; un agent DEMANDE,
    # l'owner decide, le decideur ecrit go_owner/<cle>. Aucun agent ne forge un GO.
    # 15/12 (owner, choix « Ordre au tray ») : ouvrir un CHANTIER de l'owner = worktree nokido_worktrees/<nom> sur
    # chantier/<nom> ; un agent DEMANDE (ordre chantier-ouvrir), l'owner decide, forge_worktree.ouvrir_chantier cree.
    "chantier-ouverture": ("Ouvrir un chantier (worktree de l'owner)",
                           "Oui : le worktree nokido_worktrees/<nom> est cree sur la branche chantier/<nom> depuis "
                           "alpha ; governed_edit y ecrit, alpha reste la reconciliation. Non : rien n'est cree."),
    "go-accord": ("Accorder un GO owner a un item en attente",
                  "Oui : la cle est inscrite a la zone go_owner (le PUCT debloque l'item). Non : rien ne change."),
    # 25/11 (choix owner, option 1) : repli tray Oui/Non pour `run action=integrer allow_critical` quand l'elicitation
    # MCP est INDISPONIBLE. Parametres stockes EN MEMOIRE du hub au depot ; sur Oui, le hub reconcilie lui-meme.
    "integrer-critique": ("Integrer un lot touchant des fichiers CRITIQUES",
                          "Oui : le hub reconcilie les fichiers nommes dans alpha avec derogation CRITICAL_FILE "
                          "(apply=True). Non : rien n'est applique."),
    # 03/12 (owner : « pourquoi j'ai ENCORE ete oblige de lancer cette commande manuellement et en admin ? ») :
    # repli tray Oui/Non des ORDRES_HUB (pair-repondre, pair-approuver) quand l'elicitation est INDISPONIBLE
    # (client OAuth sans Mcp-Session-Id) ou EXPIRE. Avant : une commande brute a coller (cmd-36b6c3d6e908).
    "pair-ordre": ("Communiquer avec un pair (claude.ai, ChatGPT)",
                   "Oui : le hub execute l'ordre du pair affiche (une reponse SORT vers le cloud). "
                   "Non : rien n'est envoye ni approuve."),
    # 07/12 (choix owner « Ligne maintenant, tray apres ») : repli tray Oui/Non de `run action=moltbook operation=publier`
    # quand l'elicitation est INDISPONIBLE (pont nokido-oauth sans Mcp-Session-Id). NR test_moltbook_publier_tray_nr.
    "moltbook-publier": ("Publier sur Moltbook (compte Nokido)",
                         "Oui : le hub envoie UNE fois le texte affiche, defi resolu par un grand modele. "
                         "Non : rien n'est envoye."),
    # 07/12 (owner « Oui, repli tray + restart-hub » ; NR test_gordon_repli_tray_nr) : Gordon sans elicitation
    "gordon-consulter": ("Consulter Gordon (lecture seule, session owner)",
                         "Oui : le hub pose UNE fois la question affichee a Gordon, en lecture seule. "
                         "Non : rien n'est lance."),
    # 13/12 (IDN-PAGE-002) : administration locale des clients OAuth depuis la page owner -> tray obligatoire
    "oauth-client-admin": ("Administrer un client OAuth local (page Clients OAuth)",
                           "Oui : applique l'operation OAuth affichee (inscription, perimetre ou revocation). "
                           "Non : aucun fichier n'est modifie."),
    # 13/12 (owner « les deux ») : repli tray d'une negociation du pare-feu d'intention quand l'elicitation est
    # INDISPONIBLE (Claude Code 2.1.346 ne rend pas la reponse MRTR). NR test_negociation_par_elicitation_nr.
    "negociation-pare-feu": ("Autoriser UNE fois un geste bloque par le pare-feu d'intention",
                             "Oui : l'appel affiche (outil et arguments exacts) passe UNE fois, pour cet agent "
                             "et cette session, dans les 15 min. Non : il reste bloque."),
}
#: Ordres deposes SANS question : lecture seule, rien n'est expose ni coupe.
SANS_CONFIRMATION = frozenset({"tailscale-statut"})
#: Ordres executes DANS le hub apres ACCEPTE, jamais deposes (owner 2026-09-29 : « je ne vais pas
#: taper des commandes admin a chaque fois pour les communications »). Le dialogue d'elicitation,
#: dans le client de l'owner, remplace la console administrateur ; un agent ne peut pas y repondre.
ORDRES_HUB = {
    "pair-approuver": ("Approuver une tache ou un fait depose par un pair (claude.ai, ChatGPT)",
                       "Livre au destinataire local. Genre 'deliberer' : debat local, capsule renvoyee au pair."),
    "pair-repondre": ("Envoyer une reponse a un pair",
                      "Le texte ci-dessous SORT vers le cloud (claude.ai / ChatGPT)."),
}
PREUVE_S = 30.0                    # l'execution suit l'ACCEPTE dans le meme appel : 30 s suffisent
#: Qui peut PRENDRE un ordre : le tray (jeton propre, sujet prouve) et le panneau (MASTER).
CONSOMMATEURS = frozenset({"TRAY", "MASTER"})
ECHEANCE_S = 120.0                 # le tray interroge toutes les 10 s ; au-dela, il est absent

DEPOSE, ORDRE, RIEN, REFUSE = "DEPOSE", "ORDRE", "RIEN", "REFUSE"

#: Commandes a TAPER par l'owner (owner 2026-10-16, option a) : deposees par un agent AUTHENTIFIE via demander_ordre,
#: copiees par le tray, jamais executees. A la difference des ordres (en memoire : eux s'executent), elles PERSISTENT
#: jusqu'a traitement, dans logs/ que les comptes sandbox ne peuvent pas ecrire (mesure : PermissionError sur
#: logs/mcp_service.log) -- un fichier de sandbox/ se forgerait.
COMMANDES = ROOT / "logs" / "commandes_owner.jsonl"

_ORDRES: list = []
_PREUVES: dict = {}                # preuve -> (ordre, cible, echeance) ; en MEMOIRE du hub seulement
_VERROU = threading.Lock()
#: Ordres qui, une fois PRIS, attendent une DECISION du consommateur (et non une action du panneau).
ORDRES_A_DECISION = frozenset(DECISIONS)
DUREE_DECISION_S = 600.0           # la fenetre du tray reste ouverte le temps que l'owner lise
_A_DECIDER: dict = {}              # ordre_id -> (ordre, consommateur, echeance)
_DECIDEURS: dict = {}              # action -> callable(cible, oui) enregistre par le hub
_CLE_INTEGRITE: bytes = os.urandom(32)
_EMPREINTES_ORDRES: dict = {}      # ordre_id -> HMAC-SHA256 des parametres stockes au depot (en MEMOIRE du hub)


def _empreinte_parametres(parametres: dict) -> str:
    """Empreinte HMAC-SHA256 canonique des parametres stockes au depot (detecte toute alteration avant decision)."""
    canon = json.dumps(parametres, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hmac.new(_CLE_INTEGRITE, canon, hashlib.sha256).hexdigest()


def _consigner(evenement: str, **champs) -> None:
    """Trace d'audit, une ligne JSON par evenement. Un journal illisible ne change pas la
    decision : il le DIT sur stderr au lieu de se taire."""
    ligne = dict(champs, ts=round(time.time(), 3), evenement=evenement)
    try:
        JOURNAL.parent.mkdir(parents=True, exist_ok=True)
        with open(JOURNAL, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except OSError as exc:
        print("[ordres_bureau] journal non ecrit (%s) : %s" % (type(exc).__name__, ligne),
              file=sys.stderr)


def _purger(maintenant: float) -> None:
    """Retire les ordres echus (appele sous verrou). Un ordre echu est TRACE : il n'a pas
    ete execute, et personne ne doit le croire en cours."""
    for o in [o for o in _ORDRES if o["echeance"] <= maintenant]:
        _ORDRES.remove(o)
        _EMPREINTES_ORDRES.pop(o["id"], None)
        _consigner("echu", id=o["id"], action=o["action"], demandeur=o["demandeur"])


# SOLDE AU BOOT (31/10, choix owner « le hub notifie »). Mesure : ordre-a30d00a73512 (restart-hub, demande par CLAUDE)
# valide ~12:27, hub reparti 12:28:14 -- aucun compte rendu, le demandeur a du verifier seul (REQUESTED != ACHIEVED).
FENETRE_SOLDE_S = 3600.0
_REDEMARRAGES = ("restart", "restart-hub")


def _boite_du_demandeur(nom: str) -> str:
    """Boite que le demandeur RELEVE (agt_<boite> du registre, forge_videur.mailbox_de). Mesure 31/10 : le compte rendu
    d'ordre-39ab7300011c partait vers « CLAUDE » quand la boite relevee est « agt_claude » -- livre, jamais lu."""
    n = str(nom or "").strip()
    if n.lower().startswith("agt_"):
        return n.lower()
    try:
        try:
            from nokido_agent.app.forge_videur import mailbox_de
        except ImportError:  # repli checkout
            from forge_videur import mailbox_de
        boite = mailbox_de(n)
    except Exception:  # noqa: BLE001 - muet-ok : registre illisible, convention agt_<nom> ci-dessous
        boite = ""
    return boite or ("agt_" + n.lower())


def _notifier_demandeur(destinataire: str, message: str) -> bool:
    """Depose le compte rendu dans la boite que le demandeur releve (agent_messages : meme primitive que hub
    action=send ; boite resolue par le registre, _boite_du_demandeur).
    03/12 (owner « corrige ») : agent_messages n'est releve par PERSONNE pour un client OAuth (`hub poll` lit
    pending_notifications + le postal) -> 3 comptes rendus `pending` jamais lus. Le compte rendu part AUSSI par le
    postal, comme handle_notify (post + facteur du canal) : la ou poll le releve. L'archive agent_messages reste."""
    demandeur = str(destinataire)
    destinataire = _boite_du_demandeur(destinataire)
    try:
        try:
            from nokido_agent.app import forge_postal as _postal
        except ImportError:  # repli checkout
            import forge_postal as _postal
        _pm = _postal.post("HUB", demandeur, message)
        _postal.facteur(_pm.get("recipient_channel", ""))
    except Exception as exc:  # noqa: BLE001 - l'archive ci-dessous reste ; l'echec est DIT
        print("[ordres_bureau] compte rendu non poste au postal pour %s (%s) | consequence: invisible a hub poll"
              % (demandeur, type(exc).__name__), file=sys.stderr)
    try:
        import hashlib
        try:
            from nokido_agent.app.forge_db_path import open_m2m
            from nokido_agent.app import forge_m2m_protocol
        except ImportError:  # repli checkout
            from forge_db_path import open_m2m
            import forge_m2m_protocol
        mid = hashlib.sha256(("HUB%s%s" % (destinataire, time.time())).encode()).hexdigest()[:16]
        conn = open_m2m(timeout=3)
        try:
            forge_m2m_protocol.ecrire_message(conn, id=mid, from_agent="HUB", to_agent=destinataire, correlation_id=mid,
                                              method="ordre.atteint", payload=message, status="pending")
        finally:
            conn.close()
        return True
    except Exception as exc:  # noqa: BLE001 - l'echec est DIT par l'appelant (notifie=False au journal)
        print("[ordres_bureau] compte rendu non depose pour %s (%s)" % (destinataire, type(exc).__name__),
              file=sys.stderr)
        return False


def solder_redemarrages(boot_ts: float, notifier=None, journal: Path | None = None) -> list:
    """Au boot du hub : les ordres restart / restart-hub PRIS par le tray dans l'heure avant ce boot, ni soldes ni
    refuses, sont ATTEINTS -- « atteint » consigne avec la preuve (heure de boot, pid), demandeur prevenu (M2M
    OK_DONE, pointer_ref ordre:<id>). Idempotent ; un echec de notification est consigne (notifie=False) et dit."""
    import os
    j = journal or JOURNAL
    try:
        lignes = j.read_text(encoding="utf-8").splitlines()[-2000:]
    except FileNotFoundError:
        return []  # aucun journal = aucun ordre jamais consigne : un vrai NON
    except OSError as exc:
        print("[ordres_bureau] journal ILLISIBLE (%s) : solde des redemarrages impossible" % type(exc).__name__,
              file=sys.stderr)
        return []
    par_id: dict = {}
    for ligne in lignes:
        try:
            e = json.loads(ligne)
        except ValueError:  # muet-ok : ligne illisible ignoree ici, recents() la compte et l'affiche au tray
            continue
        if isinstance(e, dict) and e.get("id"):
            par_id.setdefault(e["id"], []).append(e)
    notifier = notifier or _notifier_demandeur
    soldes = []
    for ident, evts in par_id.items():
        noms = [str(e.get("evenement") or "").lower() for e in evts]
        pris = [e for e in evts if e.get("evenement") == "pris" and e.get("action") in _REDEMARRAGES]
        if not pris or "atteint" in noms or any(("refus" in n) or ("annul" in n) or n in ("non", "decline")
                                                for n in noms):
            continue
        t_pris = float(pris[-1].get("ts") or 0.0)
        if not boot_ts - FENETRE_SOLDE_S <= t_pris <= boot_ts:
            continue
        action = pris[-1].get("action")
        demandeur = str(next((e.get("demandeur") for e in evts if e.get("evenement") == "depose"), "") or "")
        preuve = {"boot_hub_ts": boot_ts, "pid": os.getpid()}
        message = json.dumps({"intent": "OK_DONE", "pointer_ref": "ordre:%s" % ident, "action": action,
                              "preuve": preuve}, ensure_ascii=False)
        notifie = bool(notifier(demandeur, message)) if demandeur and demandeur != "?" else False
        _consigner("atteint", id=ident, action=action, demandeur=demandeur, preuve=preuve, notifie=notifie)
        if not notifie:
            print("[ordres_bureau] %s atteint, demandeur %s NON prevenu" % (ident, demandeur or "?"), file=sys.stderr)
        soldes.append({"id": ident, "action": action, "demandeur": demandeur, "notifie": notifie})
    return soldes


def deposer(action: str, demandeur: str, raison: str = "", maintenant: float | None = None,
            a_valider: bool = False, cible: str = "", parametres: dict | None = None) -> dict:
    """Depose un ordre a usage unique. N'est appele qu'apres un ACCEPTE de l'owner, OU marque `a_valider` : le tray
    fait alors monter une fenetre de validation et n'execute que sur le Oui de l'owner (owner 30/10).
    `cible` (3/11) : objet de la decision (ex. identifiant de demande OAuth), rendu au decideur.
    `parametres` (25/11) : dictionnaire stocke EN MEMOIRE du hub avec l'ordre (ex. integrer-critique), scelle par
    HMAC au depot pour detecter toute alteration avant decision."""
    if action not in ACTIONS and action not in DECISIONS:
        raise ValueError("action non confirmable : %r (connues : %s)" % (action, ", ".join(list(ACTIONS) + list(DECISIONS))))
    if action in DECISIONS and not a_valider:
        raise ValueError("une decision (%s) se depose a_valider : rien sans le Oui de l'owner" % action)
    t = time.time() if maintenant is None else maintenant
    ordre = {"id": "ordre-" + uuid.uuid4().hex[:12], "action": action,
             "demandeur": str(demandeur or "?"), "raison": str(raison or "")[:500],
             "depose_a": t, "echeance": t + ECHEANCE_S}
    if a_valider:
        ordre["a_valider"] = True
    if cible:
        ordre["cible"] = str(cible)[:200]
    if parametres is not None:
        ordre["parametres"] = json.loads(json.dumps(parametres, ensure_ascii=False))
    with _VERROU:
        _purger(t)
        _ORDRES.append(ordre)
        if "parametres" in ordre:
            _EMPREINTES_ORDRES[ordre["id"]] = _empreinte_parametres(ordre["parametres"])
    _consigner("depose", id=ordre["id"], action=action, demandeur=ordre["demandeur"],
               raison=ordre["raison"])
    retour = dict(ordre)
    if "parametres" in ordre:
        retour["parametres"] = json.loads(json.dumps(ordre["parametres"], ensure_ascii=False))
    return retour


def consommer_empreinte(ordre_id: str, parametres: dict | None) -> str | None:
    """Verifie et consomme le sceau HMAC d'un ordre a decision. Rend None si integre, sinon le motif du refus."""
    with _VERROU:
        attendue = _EMPREINTES_ORDRES.pop(ordre_id, None) if ordre_id else None
    if not isinstance(parametres, dict):
        return "REFUS : parametres absents"
    if attendue is None:
        return "REFUS : empreinte du depot absente (hub redemarre ou ordre inconnu)"
    if not hmac.compare_digest(_empreinte_parametres(parametres), attendue):
        return "REFUS : parametres alteres apres depot"
    return None


def deposer_oauth_client_admin(demandeur: str, op: str, cible: str, parametres: dict,
                               motif: str = "") -> dict:
    """13/12 (IDN-PAGE-002) : depose une decision `oauth-client-admin` a valider au tray. Parametres scelles
    en memoire du hub par HMAC ; aucun fichier n'est modifie sans le Oui de l'owner."""
    params = dict(parametres or {})
    params["op"] = str(op or "")
    params["cible"] = str(cible or "")
    return deposer("oauth-client-admin", demandeur, motif or ("%s %s" % (op, cible))[:300],
                   a_valider=True, cible=str(cible or op), parametres=params)


def recents(n: int = 8, journal: Path | None = None) -> list:
    """Lecture SEULE des n derniers evenements du journal (depose, pris, execute_hub, refuse...) : ce que le tray
    affiche (demande owner 15/10 : « les ordres ne s'affichent pas »). La file en attente vit en memoire du hub,
    illisible hors de lui ; le journal, lui, est le temoin partage. Ligne illisible : comptee, jamais inventee."""
    j = journal or JOURNAL
    try:
        lignes = j.read_text(encoding="utf-8").splitlines()[-max(1, n) * 3:]
    except FileNotFoundError:
        return []                      # aucun journal = aucun ordre jamais consigne : un vrai NON
    except OSError as exc:
        # Revue AGY 15/10 : `except OSError: return []` faisait afficher « aucun ordre » au tray pour un journal
        # verrouille ou refuse -- un INCONNU deguise en NON.
        return [{"evenement": "JOURNAL ILLISIBLE (%s)" % type(exc).__name__}]
    out = []
    for ligne in lignes:
        try:
            e = json.loads(ligne)
        except ValueError:
            out.append({"evenement": "ILLISIBLE"})
            continue
        out.append({k: e.get(k) for k in ("ts", "evenement", "id", "action", "ordre", "demandeur", "consommateur",
                                          "cible", "ok") if e.get(k) is not None})
    return out[-n:]


def en_attente(maintenant: float | None = None) -> list:
    """Lecture seule : les ordres non echus, sans les prendre."""
    t = time.time() if maintenant is None else maintenant
    with _VERROU:
        _purger(t)
        return [dict(o) for o in _ORDRES]


def _evenements_commandes() -> list:
    try:
        lignes = COMMANDES.read_text(encoding="utf-8").splitlines()
    except OSError:  # muet-ok : aucun journal = aucune commande en attente
        return []
    evts = []
    for ligne in lignes:
        try:
            evts.append(json.loads(ligne))
        except ValueError:  # muet-ok : ligne tronquee (ecriture interrompue) = evenement absent, les autres valent
            continue
    return evts


def commandes_en_attente() -> list:
    evts = _evenements_commandes()
    traitees = {e.get("id") for e in evts if e.get("evt") in ("faite", "annulee")}
    return [e for e in evts if e.get("evt") == "depose" and e.get("id") not in traitees]


def texte_caviarde(texte: str) -> bool:
    """Le texte porte-t-il un marqueur de caviardage ([BASE64_SUSPECT_1], [PATH_WIN_1]...) ? Vecu 16/10 : relevee par
    le hub, dont la sortie est caviardee pour les clients cloud, une commande arrivait alteree au presse-papier de
    l'owner. Un texte ainsi altere ne se copie JAMAIS."""
    return bool(RE_JETON_CAVIARDAGE.search(str(texte or "")))


# Jeton de caviardage du pare-feu semantique. Partage avec le pre-commit (tools/forge_git_gate.py::_RE_JETON,
# copie verrouillee par tests/nr/test_gate_jetons_caviardage_nr.py) : un seul vocabulaire.
RE_JETON_CAVIARDAGE = __import__("re").compile(r"\[[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*_\d+\]")


def _prete_pour_powershell(texte: str) -> str:
    """Le terminal de l'owner est PowerShell : un chemin CITE en tete suivi d'arguments y est une ParserError sans
    l'operateur d'appel `&` (vecu 16/10)."""
    t = str(texte or "").strip()
    return "& " + t if t.startswith('"') else t


_RX_PROSE_EN_TETE = re.compile(r'^(?P<prose>[^"&\n]*\s[^"&\n]*?)\s*:\s+(?P<cmd>["&].*)$', re.S)


_RX_ID_EN_TETE = re.compile(r"^\s*cmd-[0-9a-f]{6,}\s*:\s*")


def sans_identifiant(texte: str) -> str:
    """L'id d'une commande reste interne : jamais devant le texte colle (vecu 08/12, `cmd-293622980c2a : cd /d`)."""
    return _RX_ID_EN_TETE.sub("", str(texte or "")).strip()


# Formes cmd.exe qui echouent (ou font autre chose) dans PowerShell 7. `&&` y est valide : non refuse.
# `%VAR%` : 3 caracteres au moins, pour laisser passer les formats git (`%an%x09`).
_FORMES_CMD = (
    (re.compile(r"(?:^|[;&|\n])\s*(?:cd|chdir)\s+/d\b", re.I), "`cd /d` : ecrire Set-Location \"<dossier>\""),
    (re.compile(r"(?:^|[;&|\n])\s*set\s+(?:/[ap]\s+)?\"?\w+=", re.I), "`set X=` : ecrire $env:X = \"valeur\""),
    (re.compile(r"%(?!x[0-9A-Fa-f]{2}%)[A-Za-z_][A-Za-z0-9_()]{2,}%"), "`%VAR%` : ecrire $env:VAR"),
)


def motif_syntaxe_cmd(texte: str) -> str | None:
    """Le motif du refus si `texte` porte une forme cmd.exe, sinon None."""
    return next((motif for rx, motif in _FORMES_CMD if rx.search(str(texte or ""))), None)


def _separer_commande(texte: str, raison: str = "") -> tuple:
    """La COMMANDE seule dans `texte`, copiable telle quelle ; le reste dans `raison` (owner 03/12 : « tu avais
    encore mis des commentaires dans la commande !!! », cmd-7975506192b5 commencait par « AVANT 22 h (...) : »).
    Prose en tete (`<mots> : "<exe>" ...`) et commentaire final (`  # ...` hors guillemets) partent dans la raison."""
    t = sans_identifiant(texte)
    notes = []
    m = _RX_PROSE_EN_TETE.match(t)
    if m:
        notes.append(m.group("prose").strip())
        t = m.group("cmd").strip()
    guillemet = None
    for i, ch in enumerate(t):
        if ch in "\"'":
            guillemet = None if guillemet == ch else (ch if guillemet is None else guillemet)
        elif ch == "#" and guillemet is None and i > 0 and t[i - 1].isspace():
            notes.append(t[i + 1:].strip())
            t = t[:i].rstrip()
            break
    if not notes:
        return t, str(raison or "")
    return t, " ; ".join(x for x in [str(raison or "").strip(), *notes] if x)


def deposer_commande(demandeur: str, texte: str, raison: str = "") -> dict:
    texte, raison = _separer_commande(texte, raison)
    c = {"evt": "depose", "id": "cmd-" + uuid.uuid4().hex[:12], "texte": _prete_pour_powershell(texte),
         "raison": str(raison or "")[:500], "demandeur": str(demandeur or "?"), "depose_a": time.time()}
    with _VERROU:
        COMMANDES.parent.mkdir(parents=True, exist_ok=True)
        with open(COMMANDES, "a", encoding="utf-8") as f:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    return c


def marquer_commande(consommateur: str, cid: str, extrait_retour: str = "") -> dict:
    """Le tray (ou le panneau) marque une commande TRAITEE ; un agent ne la fait pas disparaitre a la place de l'owner,
    SAUF sur le retour que l'owner lui a colle (consigne owner 19/10, ancree) : l'extrait est la preuve, et la trace dit
    « faite par l'owner, rapportee par <agent> »."""
    qui = str(consommateur or "").upper().strip()
    extrait = str(extrait_retour or "").strip()
    if qui not in CONSOMMATEURS and not extrait:
        return {"etat": REFUSE, "raison": "%s ne peut pas marquer une commande sans le retour colle par l'owner "
                "(admis sans preuve : %s)" % (qui or "identite vide", ", ".join(sorted(CONSOMMATEURS)))}
    if cid not in {c.get("id") for c in commandes_en_attente()}:
        return {"etat": REFUSE, "raison": "commande %r inconnue ou deja traitee" % cid}
    evt = {"evt": "faite", "id": cid, "par": qui, "ts": time.time()}
    if qui not in CONSOMMATEURS:
        # L'extrait vient du terminal de l'owner : meme scanner de secrets que le depot, FAIL-CLOSED (rien conserve
        # si secret detecte ou scanner indisponible -- seule la longueur reste).
        try:
            from nokido_agent.tools.forge_governed_edit import _scan_secrets
            garde = "" if _scan_secrets(extrait) else extrait[:300]
        except Exception:  # noqa: BLE001 - muet-ok : scanner indisponible = extrait non conserve, longueur dite
            garde = ""
        evt.update(par="OWNER", rapporte_par=qui, extrait_retour=garde or "[non conserve, %d car.]" % len(extrait))
    with _VERROU:
        with open(COMMANDES, "a", encoding="utf-8") as f:
            f.write(json.dumps(evt, ensure_ascii=False) + "\n")
    return {"etat": "FAITE", "commande": cid}


def prendre(consommateur: str, maintenant: float | None = None) -> dict:
    """Le tray prend le plus ancien ordre non echu. Usage UNIQUE : pris = retire."""
    qui = str(consommateur or "").upper().strip()
    if qui not in CONSOMMATEURS:
        _consigner("refus", consommateur=qui or "?")
        return {"etat": REFUSE,
                "raison": "%s ne peut pas prendre d'ordre (admis : %s)"
                          % (qui or "identite vide", ", ".join(sorted(CONSOMMATEURS)))}
    t = time.time() if maintenant is None else maintenant
    with _VERROU:
        _purger(t)
        if not _ORDRES:
            return {"etat": RIEN}
        ordre = _ORDRES.pop(0)
        if ordre["action"] in ORDRES_A_DECISION:
            _A_DECIDER[ordre["id"]] = (ordre, qui, t + DUREE_DECISION_S)
    _consigner("pris", id=ordre["id"], action=ordre["action"], consommateur=qui)
    return {"etat": ORDRE, "ordre": ordre}


def enregistrer_decideur(action: str, fonction) -> None:
    """Le hub enregistre QUI execute la decision d'une action (evite un import circulaire vers les routes OAuth)."""
    if action not in ORDRES_A_DECISION:
        raise ValueError("action sans decision : %r" % action)
    _DECIDEURS[action] = fonction


def decideur_go_accorder(cible: str, oui: bool, ordre_id: str = "") -> dict | str:
    """Decideur de `go-accord` : SEUL ecrivain de la zone go_owner, et seulement sur le Oui de l'owner."""
    if not oui:
        return "GO refuse par l'owner : rien ecrit"
    try:
        from nokido_agent.app.forge_swarm_blackboard import ecrire_go_owner
    except ImportError:
        from app.forge_swarm_blackboard import ecrire_go_owner
    return ecrire_go_owner(cible, ordre_id)


def _decideur_chantier_ouverture(cible: str, oui: bool, ring: int | None = None) -> dict | str:
    """15/12 : decideur de `chantier-ouverture`, arme ICI a l'import (le hub, CRITICAL_FILE, n'a rien a cabler) ;
    l'unique createur reste forge_worktree.ouvrir_chantier."""
    try:
        from nokido_agent.tools.forge_worktree import decideur_chantier_ouverture as _d
    except ImportError:
        from forge_worktree import decideur_chantier_ouverture as _d
    return _d(cible, oui, ring=ring)


_DECIDEURS.setdefault("chantier-ouverture", _decideur_chantier_ouverture)


_RE_SHA_INTEGRER = re.compile(r"^[0-9a-f]{7,40}$")
_RE_REL_INTEGRER = re.compile(r"^[A-Za-z0-9_./+@-]+$")
_RE_TEST_INTEGRER = re.compile(
    r"^tests/(?:[A-Za-z0-9_][A-Za-z0-9_.-]*/)*(?:test_[A-Za-z0-9_.-]+|[A-Za-z0-9_.-]+_test)\.py(?:::[A-Za-z0-9_.-]+)*$"
)
_RE_AGENT_INTEGRER = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_MODES_INTEGRER_CRITIQUE = frozenset({"reconcilier", "reconcilier_sauvegarde"})
REFUS_INTEGRER_CRITIQUE = "integration critique refusee par l'owner"


def _valider_parametres_integrer_critique(params: dict | None, depot: Path | None = None) -> tuple[dict | None, str | None]:
    """Validation stricte des parametres d'un ordre `integrer-critique` (au depot ET re-validee par le decideur)."""
    if not isinstance(params, dict):
        return None, "REFUS : parametres d'integration absents ou invalides"
    racine = Path(depot).resolve() if depot is not None else ROOT.resolve()
    mode = params.get("mode", "reconcilier")
    if mode not in _MODES_INTEGRER_CRITIQUE:
        return None, "REFUS : mode interdit pour integrer-critique (%r)" % (mode,)

    tests_raw = params.get("tests")
    if not isinstance(tests_raw, list) or not tests_raw:
        return None, "REFUS : tests obligatoire et non vide"
    tests_dir = (racine / "tests").resolve()
    tests_valides: list[str] = []
    for item in tests_raw:
        if not isinstance(item, str) or not item or len(item) > 240:
            return None, "REFUS : test invalide (%r)" % (item,)
        norm = item.replace("\\", "/")
        while norm.startswith("./"):
            norm = norm[2:]
        if not _RE_TEST_INTEGRER.match(norm):
            return None, "REFUS : test hors liste blanche (%r)" % (item,)
        test_file = norm.split("::", 1)[0]
        if any(not seg or seg in (".", "..") or seg.startswith((".", "-")) for seg in test_file.split("/")):
            return None, "REFUS : chemin de test interdit (%r)" % (item,)
        try:
            resolved = (racine / test_file).resolve()
            if resolved == tests_dir or not resolved.is_relative_to(tests_dir):
                return None, "REFUS : test hors repertoire tests/ (%r)" % (item,)
        except OSError:
            return None, "REFUS : chemin de test non resolu (%r)" % (item,)
        tests_valides.append(norm)

    fichiers_raw = params.get("fichiers")
    if not isinstance(fichiers_raw, list) or not fichiers_raw:
        return None, "REFUS : fichiers obligatoire et non vide"
    fichiers_valides: list[str] = []
    for item in fichiers_raw:
        if not isinstance(item, str) or not item or len(item) > 240:
            return None, "REFUS : chemin de fichier invalide (%r)" % (item,)
        norm = item.replace("\\", "/")
        while norm.startswith("./"):
            norm = norm[2:]
        if (not norm or norm.startswith(("/", "-")) or ":" in norm
                or any(not seg or seg in (".", "..") or seg.startswith("-") for seg in norm.split("/"))
                or not _RE_REL_INTEGRER.match(norm)):
            return None, "REFUS : fichier hors liste blanche (%r)" % (item,)
        try:
            if not (racine / norm).resolve().is_relative_to(racine):
                return None, "REFUS : fichier hors depot (%r)" % (item,)
        except OSError:
            return None, "REFUS : chemin de fichier non resolu (%r)" % (item,)
        fichiers_valides.append(norm)

    sha = params.get("sha")
    sauvegarde = params.get("sauvegarde")
    sauv_norm = None
    if mode == "reconcilier":
        if not isinstance(sha, str) or not _RE_SHA_INTEGRER.match(sha):
            return None, "REFUS : sha invalide (%r)" % (sha,)
        if sauvegarde not in (None, ""):
            return None, "REFUS : sauvegarde interdite en mode reconcilier"
        sauv_norm = None
    else:
        if sha not in (None, ""):
            return None, "REFUS : sha interdit en mode reconcilier_sauvegarde"
        if not isinstance(sauvegarde, str) or not sauvegarde:
            return None, "REFUS : sauvegarde obligatoire en mode reconcilier_sauvegarde"
        sauv_norm = sauvegarde.replace("\\", "/")
        while sauv_norm.startswith("./"):
            sauv_norm = sauv_norm[2:]
        if (not sauv_norm.startswith("sandbox/sauvegardes_executeurs/")
                or ".." in sauv_norm.split("/") or not _RE_REL_INTEGRER.match(sauv_norm)):
            return None, "REFUS : dossier sauvegarde hors liste blanche (%r)" % (sauvegarde,)
        sauv_root = (racine / "sandbox" / "sauvegardes_executeurs").resolve()
        try:
            if not (racine / sauv_norm).resolve().is_relative_to(sauv_root):
                return None, "REFUS : sauvegarde hors sandbox/sauvegardes_executeurs (%r)" % (sauvegarde,)
        except OSError:
            return None, "REFUS : chemin sauvegarde non resolu (%r)" % (sauvegarde,)
        sha = None

    sujet = params.get("sujet", "")
    if sujet is None:
        sujet = ""
    if not isinstance(sujet, str) or len(sujet) > 120:
        return None, "REFUS : sujet doit etre une chaine <= 120 caracteres"
    if sujet.startswith("-") or any(ord(ch) < 32 for ch in sujet) or any(ch in "&|;<>^%!`$" for ch in sujet):
        return None, "REFUS : sujet contient un caractere interdit"

    agent_val = str(params.get("agent") or "").strip()
    if not _RE_AGENT_INTEGRER.match(agent_val) or agent_val.startswith("-"):
        return None, "REFUS : identifiant agent invalide (%r)" % (agent_val,)

    return {
        "mode": mode,
        "sha": sha,
        "sauvegarde": sauv_norm,
        "fichiers": fichiers_valides,
        "tests": tests_valides,
        "sujet": sujet,
        "agent": agent_val,
    }, None


def _fichiers_critiques_pour_affichage(fichiers: list[str]) -> list[str]:
    """Identifie les fichiers critiques pour affichage en clair dans la fenetre du tray (fail-closed)."""
    try:
        try:
            from nokido_agent.tools import forge_critical_gate as _cg
        except ImportError:
            from tools import forge_critical_gate as _cg  # type: ignore[no-redef]
        return list(_cg.fichiers_critiques(fichiers))
    except Exception:  # noqa: BLE001 - fail-closed : ne rien masquer a l'owner
        return list(fichiers)


def deposer_integrer_critique(
    demandeur: str,
    *,
    sha: str | None = None,
    fichiers: list[str] | None = None,
    tests: list[str] | None = None,
    sujet: str = "",
    agent: str = "",
    mode: str = "reconcilier",
    sauvegarde: str | None = None,
    raison: str = "",
    depot: Path | None = None,
) -> dict:
    """25/11 (choix owner, option 1) : depose une decision `integrer-critique` a_valider au tray quand
    l'elicitation MCP est INDISPONIBLE (patron `release-chaine-execution`). Les parametres sont stockes
    AVEC l'ordre EN MEMOIRE du hub ; rien n'est applique avant le Oui de l'owner."""
    val, err = _valider_parametres_integrer_critique(
        {
            "mode": mode,
            "sha": sha,
            "sauvegarde": sauvegarde,
            "fichiers": fichiers,
            "tests": tests,
            "sujet": sujet,
            "agent": agent or demandeur,
        },
        depot=depot,
    )
    if err or val is None:
        return {"etat": REFUSE, "raison": err or "parametres invalides"}
    critiques = _fichiers_critiques_pour_affichage(val["fichiers"])
    params_stockes = dict(val, critiques=critiques)
    cible = val["sha"] if val["mode"] == "reconcilier" else str(val["sauvegarde"])
    motif = raison or ("Integrer %s (%d fichier(s), %d critique(s)) pour %s"
                       % (cible, len(val["fichiers"]), len(critiques), val["agent"]))
    o = deposer("integrer-critique", demandeur, motif, a_valider=True, cible=cible, parametres=params_stockes)
    return {
        "etat": DEPOSE,
        "depose": True,
        "a_valider": True,
        "ordre": o["id"],
        "echeance_s": ECHEANCE_S,
        "note": "fenetre de validation au tray : rien n'est integre sans le Oui de l'owner",
    }


def _git_integrer(argv: list[str], cwd: Path) -> tuple[int, str, str]:
    p = subprocess.run(
        ["git", "-c", "safe.directory=*", *argv],
        cwd=str(cwd), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=30,
    )
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def decideur_integrer_critique(
    cible: str,
    oui: bool,
    parametres: dict | None = None,
    ordre_id: str = "",
    *,
    root: Path | None = None,
    reconcilier_fn=None,
    reconcilier_sauvegarde_fn=None,
    git_fn=None,
) -> dict | str:
    """Decision owner au tray (action `integrer-critique`).

    Securite non negociable :
    - n'execute QUE des parametres STOCKES par le hub au depot (empreinte HMAC verifiee), jamais un texte du tray ;
    - RE-VALIDE la cible avant execution (sha existant, fichiers inclus dans le commit/manifeste, tests non vide) ;
    - appelle `forge_merge_gate.reconcilier(..., allow_critical=True, apply=True)` (ou `reconcilier_sauvegarde`) ;
    - `ok=False` se dit : un Oui n'est pas un succes.
    """
    if not oui:
        if ordre_id:
            with _VERROU:
                _EMPREINTES_ORDRES.pop(ordre_id, None)
        return REFUS_INTEGRER_CRITIQUE

    if not isinstance(parametres, dict):
        msg = "REFUS : parametres d'integration absents"
        return {"ok": False, "applique": False, "decision": msg, "error": msg}

    with _VERROU:
        attendue = _EMPREINTES_ORDRES.pop(ordre_id, None) if ordre_id else None
    if attendue is not None and not hmac.compare_digest(_empreinte_parametres(parametres), attendue):
        msg = "REFUS : parametres alteres apres depot"
        return {"ok": False, "applique": False, "decision": msg, "error": msg}
    # 25/11 nuit (revue Claude de 339b7bb80, NR test_integrer_critique_repli_tray_nr::test_empreinte_absente_refuse) :
    # l'empreinte vit en MEMOIRE du hub ; absente (hub redemarre, ordre inconnu, appel sans ordre_id) = integrite NON
    # prouvee = rien n'est execute (fail-closed). Le refus tombe juste avant l'execution : les validations disent
    # d'abord leur motif.
    refus_empreinte = None if attendue is not None else (
        "REFUS : empreinte du depot absente (hub redemarre ou ordre inconnu) : redeposer la demande")

    depot = Path(root).resolve() if root is not None else ROOT.resolve()
    val, err = _valider_parametres_integrer_critique(parametres, depot=depot)
    if err or val is None:
        return {"ok": False, "applique": False, "decision": err or "REFUS : parametres invalides",
                "error": err or "parametres invalides"}

    cible_attendue = val["sha"] if val["mode"] == "reconcilier" else val["sauvegarde"]
    if str(cible or "") != str(cible_attendue or ""):
        msg = "REFUS : cible incoherente avec les parametres deposes"
        return {"ok": False, "applique": False, "decision": msg, "error": msg}

    if val["mode"] == "reconcilier":
        lancer_git = git_fn or _git_integrer
        sha = str(val["sha"])
        rc_sha, _, _ = lancer_git(["rev-parse", "--verify", "--quiet", "%s^{commit}" % sha], depot)
        if rc_sha != 0:
            msg = "REFUS : sha inexistant (%s)" % sha
            return {"ok": False, "applique": False, "sha": sha, "decision": msg, "error": msg}
        rc_f, out_f, _ = lancer_git(["diff", "--name-only", "alpha..." + sha], depot)
        if rc_f != 0 or not (out_f or "").strip():
            rc_f, out_f, _ = lancer_git(["show", "--name-only", "--format=", sha], depot)
        if rc_f != 0:
            msg = "REFUS : fichiers du commit illisibles (%s)" % sha
            return {"ok": False, "applique": False, "sha": sha, "decision": msg, "error": msg}
        fichiers_commit = {ligne.strip().replace("\\", "/") for ligne in out_f.splitlines() if ligne.strip()}
        hors_commit = [f for f in val["fichiers"] if f not in fichiers_commit]
        if hors_commit:
            msg = "REFUS : fichier(s) hors du commit %s : %s" % (sha, ", ".join(hors_commit))
            return {"ok": False, "applique": False, "sha": sha, "decision": msg, "error": msg}

        if refus_empreinte:
            return {"ok": False, "applique": False, "sha": sha, "decision": refus_empreinte, "error": refus_empreinte}
        if reconcilier_fn is None:
            try:
                from nokido_agent.tools.forge_merge_gate import reconcilier as reconcilier_fn
            except ImportError:
                from tools.forge_merge_gate import reconcilier as reconcilier_fn  # type: ignore[no-redef]
        try:
            res = reconcilier_fn(
                sha,
                list(val["fichiers"]),
                apply=True,
                agent=val["agent"],
                sujet=val["sujet"],
                tests=list(val["tests"]),
                root=depot,
                allow_critical=True,
            )
        except Exception as exc:  # noqa: BLE001 - l'echec est DIT a l'owner, jamais avale
            return {"ok": False, "applique": False, "sha": sha,
                    "error": "%s: %s" % (type(exc).__name__, str(exc)[:200]),
                    "decision": "ECHEC : %s" % type(exc).__name__}
    else:
        sauv = str(val["sauvegarde"])
        d_sauv = (depot / sauv).resolve()
        sauv_root = (depot / "sandbox" / "sauvegardes_executeurs").resolve()
        if not d_sauv.is_relative_to(sauv_root) or not (d_sauv / "manifeste.json").is_file():
            msg = "REFUS : sauvegarde introuvable (%s)" % sauv
            return {"ok": False, "applique": False, "sauvegarde": sauv, "decision": msg, "error": msg}
        try:
            man = json.loads((d_sauv / "manifeste.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            msg = "REFUS : manifeste de sauvegarde illisible (%s)" % sauv
            return {"ok": False, "applique": False, "sauvegarde": sauv, "decision": msg, "error": msg}
        fichiers_sauv = {str(x).replace("\\", "/").lstrip("./")
                         for x in (man.get("fichiers") or []) if isinstance(x, str)}
        hors_sauv = [f for f in val["fichiers"] if f not in fichiers_sauv]
        if hors_sauv:
            msg = "REFUS : fichier(s) hors de la sauvegarde : %s" % ", ".join(hors_sauv)
            return {"ok": False, "applique": False, "sauvegarde": sauv, "decision": msg, "error": msg}

        if refus_empreinte:
            return {"ok": False, "applique": False, "sauvegarde": sauv, "decision": refus_empreinte,
                    "error": refus_empreinte}
        if reconcilier_sauvegarde_fn is None:
            try:
                from nokido_agent.tools.forge_merge_gate import (
                    reconcilier_sauvegarde as reconcilier_sauvegarde_fn,
                )
            except ImportError:
                from tools.forge_merge_gate import (  # type: ignore[no-redef]
                    reconcilier_sauvegarde as reconcilier_sauvegarde_fn,
                )
        try:
            res = reconcilier_sauvegarde_fn(
                sauv,
                list(val["fichiers"]),
                apply=True,
                agent=val["agent"],
                sujet=val["sujet"],
                tests=list(val["tests"]),
                root=depot,
                allow_critical=True,
            )
        except Exception as exc:  # noqa: BLE001 - l'echec est DIT a l'owner, jamais avale
            return {"ok": False, "applique": False, "sauvegarde": sauv,
                    "error": "%s: %s" % (type(exc).__name__, str(exc)[:200]),
                    "decision": "ECHEC : %s" % type(exc).__name__}

    if isinstance(res, dict):
        out = dict(res)
        out.setdefault("ok", bool(out.get("applique") is True))
        return out
    return {"ok": False, "applique": False, "resultat": res}


def decider(consommateur: str, ordre_id: str, oui: bool, maintenant: float | None = None,
            ring: int | None = None, expire: bool = False) -> dict:
    """3/11 E4 : decision de l'owner, rapportee par le consommateur PROUVE qui a pris l'ordre -- et lui seul.

    Un agent ne peut pas approuver son propre client OAuth : sans cette restriction le consentement ne protegerait
    rien. Decision a usage unique, bornee (DUREE_DECISION_S) ; sans decideur enregistre, refus DIT.
    """
    qui = str(consommateur or "").upper().strip()
    t = time.time() if maintenant is None else maintenant
    # 14/12 (choix owner) : fenetre du tray EXPIREE sans reponse = NON pour le decideur (rien n'est accorde), mais
    # jamais attribue a l'owner : ordre-68dec972432c etait consigne « refuse par l'owner » alors qu'il n'avait rien
    # decide. NR tests/nr/test_ordre_expire_n_est_pas_refus_nr.py
    if expire:
        oui = False
    # 3/11 (decision owner « ring choisi au tray ») : ring CHOISI par l'owner a la fenetre ; 1..3 seulement, jamais 0
    if ring is not None and (not isinstance(ring, int) or ring < 1 or ring > 3):
        _consigner("decision_refusee", id=ordre_id, consommateur=qui or "?", motif="ring hors borne %r" % (ring,))
        return {"etat": REFUSE, "raison": "ring hors borne [1..3] : %r" % (ring,)}
    if qui not in CONSOMMATEURS:
        _consigner("decision_refusee", id=ordre_id, consommateur=qui or "?", motif="consommateur non admis")
        return {"etat": REFUSE, "raison": "%s ne peut pas decider (admis : %s)"
                                          % (qui or "identite vide", ", ".join(sorted(CONSOMMATEURS)))}
    with _VERROU:
        entree = _A_DECIDER.get(ordre_id)
        if entree is None or entree[1] != qui or entree[2] < t:
            motif = ("ordre inconnu, deja decide ou sans decision" if entree is None
                     else "pris par un autre consommateur" if entree[1] != qui else "decision echue")
            if entree is not None and entree[2] < t:
                _A_DECIDER.pop(ordre_id, None)
                _EMPREINTES_ORDRES.pop(ordre_id, None)
            _consigner("decision_refusee", id=ordre_id, consommateur=qui, motif=motif)
            return {"etat": REFUSE, "raison": motif}
        _A_DECIDER.pop(ordre_id, None)
    ordre = entree[0]
    fonction = _DECIDEURS.get(ordre["action"])
    if fonction is None:
        with _VERROU:
            _EMPREINTES_ORDRES.pop(ordre_id, None)
        _consigner("decision_refusee", id=ordre_id, consommateur=qui, motif="aucun decideur enregistre")
        return {"etat": REFUSE, "raison": "aucun decideur enregistre pour %s (hub non arme ?)" % ordre["action"]}
    try:
        if ordre["action"] == "go-accord":
            retour = fonction(ordre.get("cible", ""), bool(oui), ordre_id=ordre_id)  # provenance du GO
        elif ordre["action"] in ("integrer-critique", "pair-ordre", "moltbook-publier", "gordon-consulter",
                                 "oauth-client-admin", "negociation-pare-feu", "promo-next"):
            retour = fonction(ordre.get("cible", ""), bool(oui),
                              parametres=ordre.get("parametres"), ordre_id=ordre_id)
        elif ring is None:
            retour = fonction(ordre.get("cible", ""), bool(oui))               # appel historique, inchange
        else:
            retour = fonction(ordre.get("cible", ""), bool(oui), ring=ring)
    except Exception as exc:  # noqa: BLE001 - dit : la decision n'a pas abouti
        _consigner("decision_echouee", id=ordre_id, consommateur=qui, erreur=type(exc).__name__)
        return {"etat": REFUSE, "raison": "decision non appliquee (%s)" % type(exc).__name__}
    finally:
        with _VERROU:
            _EMPREINTES_ORDRES.pop(ordre_id, None)
    # Owner 02/12 (« j'ai dit oui au tray, il serait bien que tu le voies ») : l'issue d'une decision ne vivait que
    # dans la fenetre du tray ; le journal disait « decide » sans resultat et le demandeur n'apprenait rien
    # (ordre-03c6dd8579ea : Oui owner, rien integre, cause illisible). L'issue est consignee ET notifiee.
    if isinstance(retour, dict):
        bilan = {k: (str(retour[k])[:300] if isinstance(retour[k], str) else retour[k])
                 for k in ("ok", "applique", "decision", "error", "motif", "etat") if k in retour}
    elif isinstance(retour, str):
        bilan = {"decision": retour[:300]}
    else:
        bilan = None
    if expire:
        bilan = dict(bilan or {}, decision="EXPIRE sans reponse de l'owner : NON par defaut, rien n'est fait")
    _consigner("decide", id=ordre_id, action=ordre["action"], consommateur=qui, oui=bool(oui), ring=ring,
               resultat=bilan, **({"expire": True} if expire else {}))
    if ordre.get("demandeur"):
        echec = isinstance(retour, dict) and retour.get("ok") is False
        _notifier_demandeur(ordre["demandeur"], json.dumps({
            "intent": "ERR_TIMEOUT" if expire else "ERR_INTERNAL" if echec else "OK_DONE",
            "pointer_ref": "ordre:%s" % ordre_id,
            "action": ordre["action"], "oui": bool(oui), "resultat": bilan}, ensure_ascii=False, default=str))
    rendu = {"etat": "DECIDE", "oui": bool(oui), "retour": retour if isinstance(retour, (str, dict)) else None}
    if expire:
        rendu["expire"] = True
    return rendu


async def redemarrer_stack(demandeur: str, raison: str = "", confirmer=None, demandeur_prouve: bool = False,
                           action: str = "restart") -> dict:
    """Demande a l'owner, par elicitation, de redemarrer la stack (ou le hub seul : action=restart-hub) ; depose
    l'ordre s'il accepte.

    `confirmer` : coroutine (action, detail) -> {"etat": ...} ; par defaut
    `forge_mcp_elicitation.confirmer_owner`. Injectable pour les tests."""
    if action not in ("restart", "restart-hub"):
        return {"etat": REFUSE, "raison": "action de redemarrage inconnue %r" % action}
    titre, effet = ACTIONS[action]
    detail = "%s\nDemande par %s%s\nLe tray execute l'ordre ; sans tray actif, il expire en %d s." % (
        effet, demandeur or "?", (" : %s" % raison) if raison else "", int(ECHEANCE_S))
    if demandeur_prouve and _surface_de(demandeur) == "interactive":
        # Owner 30/10 : « tu fais juste monter une fenetre de validation pour valider l'ordre ». Avant : A_DEMANDER
        # (question + commande a coller ; l'elicitation MCP, elle, expirait sans s'afficher le 19/10). L'ordre est
        # DEPOSE marque a_valider : le tray ouvre une fenetre Oui/Non au premier plan, rien ne s'execute sans le Oui.
        ordre = deposer(action, demandeur, raison, a_valider=True)
        return {"etat": DEPOSE, "depose": True, "a_valider": True, "ordre": ordre["id"], "echeance_s": ECHEANCE_S,
                "note": "fenetre de validation au tray : l'ordre ne s'execute que sur le Oui de l'owner ; "
                        "REQUESTED != ACHIEVED (puis UAC)"}
    if confirmer is None:
        from nokido_agent.app.forge_mcp_elicitation import confirmer_owner as confirmer
    r = await confirmer(titre, detail)
    etat = (r or {}).get("etat")
    if etat != "ACCEPTE":
        _consigner("non_depose", action=action, demandeur=demandeur, etat=etat)
        return dict(r or {}, depose=False)
    ordre = deposer(action, demandeur, raison)
    return {"etat": DEPOSE, "depose": True, "ordre": ordre["id"], "echeance_s": ECHEANCE_S,
            "note": "REQUESTED != ACHIEVED : le tray doit prendre l'ordre, puis l'UAC etre validee"}


# ---------------------------------------------------------------------------
# demander_ordre (2026-09-29) : une porte GENERIQUE, pour ne plus toucher le registre critique
# ---------------------------------------------------------------------------

def emettre_preuve(ordre: str, cible: str, maintenant: float | None = None) -> str:
    """Preuve d'accord owner a usage UNIQUE, emise APRES un ACCEPTE. Elle ne vit qu'en memoire
    de ce processus : un autre processus qui importe ce module n'y voit qu'un registre vide."""
    t = time.time() if maintenant is None else maintenant
    preuve = "accord-" + uuid.uuid4().hex
    with _VERROU:
        for p in [p for p, v in _PREUVES.items() if v[2] <= t]:
            del _PREUVES[p]
        _PREUVES[preuve] = (ordre, str(cible), t + PREUVE_S)
    return preuve


def consommer_preuve(preuve: str, ordre: str, cible: str, maintenant: float | None = None) -> bool:
    """Vrai UNE fois, pour l'ordre ET la cible exacts, avant echeance. Retiree dans tous les cas."""
    t = time.time() if maintenant is None else maintenant
    with _VERROU:
        v = _PREUVES.pop(str(preuve or ""), None)
    ok = bool(v) and v[0] == ordre and v[1] == str(cible) and v[2] > t
    _consigner("preuve_consommee" if ok else "preuve_refusee", ordre=ordre, cible=str(cible)[:80])
    return ok


def _quarantaine():
    """tools/forge_pair_quarantaine.py (hors app/ : charge par chemin, meme motif que ses NR)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("forge_pair_quarantaine_hub",
                                                  ROOT / "tools" / "forge_pair_quarantaine.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _resume_depot(ident: str) -> str:
    """Ce que l'owner lit AVANT d'accepter : provenance, genre, intent, debut du texte EXTERNE."""
    try:
        depot = next((d for d in _quarantaine().lister() if d.get("id") == ident), None)
    except Exception as exc:  # noqa: BLE001 -- le resume manque : le DIRE, ne pas accepter a l'aveugle
        return "Resume ILLISIBLE (%s) : refuser sauf certitude." % type(exc).__name__
    if not depot:
        return "AUCUN depot en quarantaine sous %s." % ident
    return "De %s -- %s, genre %s, intent %s, pour %s.\nTexte (donnee externe) : %s" % (
        depot.get("de"), depot.get("methode"), depot.get("genre") or "-", depot.get("intent"),
        depot.get("destinataire") or "-", str(depot.get("texte_externe") or "")[:400])


def _executer_hub(ordre: str, demandeur: str, cible: str, texte: str, pointeur: str) -> dict:
    q = _quarantaine()
    preuve = emettre_preuve(ordre, cible)
    if ordre == "pair-approuver":
        res = q.approuver(cible, preuve=preuve)
    else:
        res = q.repondre(cible, pointeur, "OK_DONE", texte, preuve=preuve)
    _consigner("execute_hub", ordre=ordre, cible=str(cible)[:80], demandeur=demandeur,
               ok=bool((res or {}).get("ok")))
    return {"etat": "EXECUTE" if (res or {}).get("ok") else "ECHEC", "ordre": ordre, "resultat": res}


def deposer_pair_ordre(ordre: str, demandeur: str, cible: str, texte: str = "", pointeur: str = "",
                       motif: str = "") -> dict:
    """03/12 : depose un ORDRE_HUB du pair a valider au tray (patron `integrer-critique`). Les parametres sont
    stockes EN MEMOIRE du hub, scelles par empreinte ; rien ne sort avant le Oui de l'owner."""
    params = {"ordre": ordre, "cible": str(cible), "texte": str(texte or "")[:1000], "pointeur": str(pointeur or ""),
              "demandeur": str(demandeur or "?")}
    return deposer("pair-ordre", demandeur, motif or "%s -> %s" % (ordre, str(cible)[:80]), a_valider=True,
                   cible=str(cible), parametres=params)


def decideur_pair_ordre(cible: str, oui: bool, parametres: dict | None = None, ordre_id: str = "") -> dict | str:
    """Decision owner au tray (action `pair-ordre`). N'execute QUE les parametres stockes au depot (empreinte
    verifiee, fail-closed si absente) ; `ok=False` se dit : un Oui n'est pas un succes."""
    with _VERROU:
        attendue = _EMPREINTES_ORDRES.pop(ordre_id, None) if ordre_id else None
    if not oui:
        return "REFUS : ordre du pair refuse par l'owner, rien n'est envoye"

    def _refus(msg: str) -> dict:
        _consigner("pair_ordre_refuse", id=ordre_id, motif=msg)
        return {"ok": False, "decision": msg, "error": msg}

    if not isinstance(parametres, dict):
        return _refus("REFUS : parametres absents")
    if attendue is None:
        return _refus("REFUS : empreinte du depot absente (hub redemarre ou ordre inconnu) : redeposer la demande")
    if not hmac.compare_digest(_empreinte_parametres(parametres), attendue):
        return _refus("REFUS : parametres alteres apres depot")
    ordre = parametres.get("ordre")
    if ordre not in ORDRES_HUB:
        return _refus("REFUS : ordre du pair inconnu %r" % (ordre,))
    if str(cible or "") != str(parametres.get("cible") or ""):
        return _refus("REFUS : cible incoherente avec les parametres deposes")
    if ordre == "pair-repondre" and not parametres.get("pointeur"):
        return _refus("REFUS : pair-repondre exige un pointeur")
    res = _executer_hub(ordre, str(parametres.get("demandeur") or "?"), str(parametres["cible"]),
                        str(parametres.get("texte") or ""), str(parametres.get("pointeur") or ""))
    return dict(res, ok=res.get("etat") == "EXECUTE")


# Auto-enregistrement (03/12) : le decideur vit dans CE module, aucun import circulaire a eviter -- le hub
# (CRITICAL_FILE) n'a pas a le cabler. Sans lui, le Oui du tray rendrait « aucun decideur enregistre ».
enregistrer_decideur("pair-ordre", decideur_pair_ordre)


def deposer_moltbook_publier(brouillon: str, sha12: str, demandeur: str, cible: str = "", texte: str = "",
                             motif: str = "") -> dict:
    """07/12 : depose la decision `moltbook-publier` a valider au tray (patron pair-ordre). Parametres scelles par
    empreinte, EN MEMOIRE du hub ; le texte exact y figure pour que la fenetre le montre. Rien ne sort avant le Oui."""
    params = {"brouillon": str(brouillon), "sha12": str(sha12), "texte": str(texte or "")[:6000],
              "cible": str(cible or "")[:200], "demandeur": str(demandeur or "?")}
    return deposer("moltbook-publier", demandeur, motif or "publier %s (empreinte %s)" % (brouillon, sha12),
                   a_valider=True, cible=str(cible or brouillon), parametres=params)


def _publier_moltbook_owner(brouillon: str, sha12: str, timeout: float = 240.0) -> dict:
    """Lance `tools/forge_moltbook.py --publier <id> <sha12> --defi-auto` sous session OWNER (seule a tenir la cle) ;
    rend le JSON de la CLI. Delai depasse = INCERTAIN (lire le statut du brouillon, jamais renvoyer)."""
    import sys as _sys_p
    try:
        from nokido_agent.app.forge_python_bin import LAFORGE_PYTHON as _py
    except Exception:  # noqa: BLE001 -- repli sur l'interpreteur courant du hub
        _py = _sys_p.executable
    depot = Path(__file__).resolve().parent.parent
    script = (depot / "tools" / "forge_moltbook.py").resolve()
    from nokido_agent.app.forge_sandbox_exec import run_argv_as_owner
    try:
        res = run_argv_as_owner([str(_py), str(script), "--publier", brouillon, sha12, "--defi-auto"],
                                timeout=timeout, cwd=str(depot), capture_output=True)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "verdict": "INDISPONIBLE", "motif": "execution owner impossible (%s)" % type(exc).__name__}
    if res.get("timed_out"):
        return {"ok": False, "verdict": "INCERTAIN",
                "motif": "delai depasse : lire le statut du brouillon avant tout nouvel essai"}
    for ligne in reversed([l for l in (res.get("stdout") or "").splitlines() if l.strip()]):
        try:
            d = json.loads(ligne)
        except ValueError:  # muet-ok : ligne non JSON (journal) -> la precedente est lue
            continue
        if isinstance(d, dict):
            return d
    return {"ok": False, "verdict": "ECHEC", "rc": res.get("rc"),
            "motif": (res.get("stderr") or "aucune sortie JSON de forge_moltbook")[-300:]}


def decideur_moltbook_publier(cible: str, oui: bool, parametres: dict | None = None,
                              ordre_id: str = "") -> dict | str:
    """Decision owner au tray (action `moltbook-publier`). N'execute QUE les parametres scelles au depot (empreinte,
    fail-closed si absente) ; `ok` = PUBLIE constate par la CLI, jamais un Oui pris pour un succes."""
    import re as _re_d
    with _VERROU:
        attendue = _EMPREINTES_ORDRES.pop(ordre_id, None) if ordre_id else None
    if not oui:
        return "REFUS : publication Moltbook refusee par l'owner, rien n'est envoye"

    def _refus(msg: str) -> dict:
        _consigner("moltbook_publier_refuse", id=ordre_id, motif=msg)
        return {"ok": False, "decision": msg, "error": msg}

    if not isinstance(parametres, dict):
        return _refus("REFUS : parametres absents")
    if attendue is None:
        return _refus("REFUS : empreinte du depot absente (hub redemarre ou ordre inconnu) : redeposer la demande")
    if not hmac.compare_digest(_empreinte_parametres(parametres), attendue):
        return _refus("REFUS : parametres alteres apres depot")
    b, s = str(parametres.get("brouillon") or ""), str(parametres.get("sha12") or "")
    if not _re_d.fullmatch(r"mb_\d{14}_[0-9a-f]{6}", b) or not _re_d.fullmatch(r"[0-9a-f]{12}", s):
        return _refus("REFUS : identifiant ou empreinte de brouillon invalide")
    res = _publier_moltbook_owner(b, s)
    return dict(res, ok=bool(res.get("ok")) and res.get("statut") == "PUBLIE")


enregistrer_decideur("moltbook-publier", decideur_moltbook_publier)

_RE_SHA40 = re.compile(r"[0-9a-f]{40}")


def deposer_promo_next(demandeur: str, sha: str, raison: str = "") -> dict:
    """PUB-INTERIM-003 : depose la decision `promo-next` (revision scellee par empreinte). Rien ne part avant les deux
    Oui de l'owner au tray. NR tests/nr/test_promo_next_tray_nr.py."""
    if not _RE_SHA40.fullmatch(str(sha or "")):
        return {"etat": REFUSE, "raison": "promo-next exige `cible` = sha de 40 caracteres hexadecimaux minuscules"}
    o = deposer("promo-next", demandeur, "Promouvoir alpha %s vers next PUBLIC%s" % (
        sha, (" : %s" % raison) if raison else ""), a_valider=True, cible=sha, parametres={"sha": sha})
    return {"etat": DEPOSE, "depose": True, "a_valider": True, "ordre": o["id"], "echeance_s": ECHEANCE_S,
            "note": "deux fenetres de validation au tray : rien n'est publie sans les deux Oui de l'owner"}


def decideur_promo_next(cible: str, oui: bool, parametres: dict | None = None, ordre_id: str = "") -> dict | str:
    """Decision owner au tray (deux Oui deja poses par le tray). Re-verifie le sceau : `ok` AUTORISE le tray a lancer
    l'envoi de CETTE revision, jamais un succes de publication (REQUESTED != ACHIEVED)."""
    with _VERROU:
        attendue = _EMPREINTES_ORDRES.pop(ordre_id, None) if ordre_id else None
    if not oui:
        return "REFUS : promotion next refusee par l'owner, rien n'est publie"

    def _refus(msg: str) -> dict:
        _consigner("promo_next_refusee", id=ordre_id, motif=msg)
        return {"ok": False, "decision": msg, "error": msg}

    if not isinstance(parametres, dict):
        return _refus("REFUS : parametres absents")
    if attendue is None:
        return _refus("REFUS : empreinte du depot absente (hub redemarre ou ordre inconnu) : redeposer la demande")
    if not hmac.compare_digest(_empreinte_parametres(parametres), attendue):
        return _refus("REFUS : parametres alteres apres depot")
    sha = str(parametres.get("sha") or "")
    if not _RE_SHA40.fullmatch(sha) or sha != str(cible or ""):
        return _refus("REFUS : revision invalide ou differente de la cible affichee")
    _consigner("promo_next_autorisee", id=ordre_id, sha=sha)
    return {"ok": True, "autorise": True, "sha": sha, "note": "le tray lance l'envoi ; verdict dans logs/promo_next_*"}


enregistrer_decideur("promo-next", decideur_promo_next)


def preparer_promo_next(sha: str, base_env) -> tuple:
    """(argv, env) de l'envoi, calcules DANS le tray : GO_PUBLIC poses sur une COPIE de l'environnement, jamais dans
    os.environ (PUB-INTERIM-003 critere 4). Revision non conforme = ValueError."""
    if not _RE_SHA40.fullmatch(str(sha or "")):
        raise ValueError("revision non conforme : 40 hex minuscules attendus")
    try:
        from nokido_agent.tools.forge_publication_gate import CONFIRM_1, CONFIRM_2
    except ImportError:
        from tools.forge_publication_gate import CONFIRM_1, CONFIRM_2
    try:
        from nokido_agent.app.forge_python_bin import LAFORGE_PYTHON as _py
    except Exception:  # noqa: BLE001 -- repli sur l'interpreteur courant
        _py = sys.executable
    env = dict(base_env)
    env["NOKIDO_GO_PUBLIC_1"], env["NOKIDO_GO_PUBLIC_2"] = CONFIRM_1, CONFIRM_2
    argv = [str(_py), str(ROOT / "tools" / "forge_dist_publish.py"), "--interim", "--source", sha, "--push"]
    return argv, env


def _question_gordon_valide(question) -> bool:
    """Memes bornes que ToolRegistry._valider_args_gordon : chaine 1..1000, ni tiret initial, ni controle, ni
    caractere special de shell. Revalidee AU MOMENT du Oui (defense en profondeur, apres l'empreinte)."""
    if not isinstance(question, str):
        return False
    q = question.strip()
    return (0 < len(q) <= 1000 and not q.startswith("-") and not any(ord(c) < 32 for c in q)
            and not any(c in "&|;<>^%!`$" for c in q))


def deposer_gordon_consulter(question: str, timeout, demandeur: str) -> dict:
    """07/12 (NR test_gordon_repli_tray_nr) : depose la decision `gordon-consulter` a valider au tray quand
    l'elicitation est INDISPONIBLE. Question exacte scellee par empreinte ; rien n'est lance avant le Oui."""
    params = {"question": str(question or "")[:1000], "timeout": float(timeout or 150),
              "demandeur": str(demandeur or "?")}
    return deposer("gordon-consulter", demandeur, "consulter Gordon : %s" % params["question"][:300],
                   a_valider=True, cible="gordon", parametres=params)


def _consulter_gordon_owner(question: str, timeout: float = 150.0) -> dict:
    """Lance `tools/forge_gordon.py <question>` sous session OWNER (meme voie que ToolRegistry._handle_gordon) ;
    rend le JSON de Gordon, ou un verdict TIMEOUT / INDISPONIBLE / ECHEC qui le dit."""
    import sys as _sys_g
    try:
        from nokido_agent.app.forge_python_bin import LAFORGE_PYTHON as _py
    except Exception:  # noqa: BLE001 -- repli sur l'interpreteur courant du hub
        _py = _sys_g.executable
    depot = Path(__file__).resolve().parent.parent
    script = (depot / "tools" / "forge_gordon.py").resolve()
    from nokido_agent.app.forge_sandbox_exec import run_argv_as_owner
    try:
        res = run_argv_as_owner([str(_py), str(script), question], timeout=float(timeout), cwd=str(depot),
                                capture_output=True)
    except Exception as exc:  # noqa: BLE001
        return {"verdict": "INDISPONIBLE", "motif": "execution owner impossible (%s)" % type(exc).__name__}
    if res.get("timed_out"):
        return {"verdict": "TIMEOUT", "motif": "forge_gordon depasse le delai (%s s)" % timeout}
    brut = (res.get("stdout") or "").strip()
    try:
        d = json.loads(brut) if brut else None
    except ValueError:  # muet-ok : sortie non JSON -> verdict ECHEC juste en dessous
        d = None
    if isinstance(d, dict):
        return d
    return {"verdict": "ECHEC", "rc": res.get("rc"),
            "motif": ((res.get("stderr") or brut or "aucune sortie JSON de forge_gordon")[-300:])}


def decideur_gordon_consulter(cible: str, oui: bool, parametres: dict | None = None,
                              ordre_id: str = "") -> dict | str:
    """Decision owner au tray (action `gordon-consulter`). N'execute QUE la question scellee au depot (empreinte,
    fail-closed si absente), revalidee ; `ok` = Gordon a rendu un verdict, jamais un Oui pris pour un succes."""
    with _VERROU:
        attendue = _EMPREINTES_ORDRES.pop(ordre_id, None) if ordre_id else None
    if not oui:
        return "REFUS : consultation Gordon refusee par l'owner, rien n'est lance"

    def _refus(msg: str) -> dict:
        _consigner("gordon_consulter_refuse", id=ordre_id, motif=msg)
        return {"ok": False, "decision": msg, "error": msg}

    if not isinstance(parametres, dict):
        return _refus("REFUS : parametres absents")
    if attendue is None:
        return _refus("REFUS : empreinte du depot absente (hub redemarre ou ordre inconnu) : redeposer la demande")
    if not hmac.compare_digest(_empreinte_parametres(parametres), attendue):
        return _refus("REFUS : parametres alteres apres depot")
    q = parametres.get("question")
    if not _question_gordon_valide(q):
        return _refus("REFUS : question invalide")
    try:
        t = min(300.0, max(10.0, float(parametres.get("timeout") or 150)))
    except (TypeError, ValueError):
        return _refus("REFUS : timeout invalide")
    res = _consulter_gordon_owner(q.strip(), t)
    return dict(res, ok=str(res.get("verdict") or "") not in ("ECHEC", "TIMEOUT", "INDISPONIBLE"))


enregistrer_decideur("gordon-consulter", decideur_gordon_consulter)


def _surface_de(agent: str):
    """`surface` declaree (interactive / autonomous / internal) au registre des identites ; None si illisible --
    jamais « interactive » par defaut : un registre muet garde le dialogue."""
    try:
        from nokido_agent.app import forge_videur as _v
        _v._load_store()
        return ((_v._cache.get("meta") or {}).get(str(agent or "").upper()) or {}).get("surface")
    except Exception:  # noqa: BLE001 - illisible = None, et le dialogue reste la regle
        return None


# Ordres de COMMANDE du tray (cycle : deposer -> l'owner lance la commande -> commande-faite avec l'extrait de son retour).
ORDRES_COMMANDES = ("commande-deposer", "commandes-en-attente", "commande-faite")


_RE_CIBLE_CI = None


def cible_ci_valide(cible: str) -> bool:
    """Forme de la cible de l'ordre ci-lancer : `[<owner>/<depot>:]<workflow>.yml@<ref>`. Le prefixe de depot est
    celui que `decideur_ci` sait servir depuis le 15/12 (liste blanche prive/public appliquee LA, sans appel hors
    liste) ; la validation amont le refusait encore (19/12, suite pure publique sur next impossible a lancer)."""
    import re
    global _RE_CIBLE_CI
    if _RE_CIBLE_CI is None:
        _RE_CIBLE_CI = re.compile(r"(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+:)?[A-Za-z0-9_.-]+\.ya?ml@[A-Za-z0-9_./-]+")
    return bool(cible) and _RE_CIBLE_CI.fullmatch(cible) is not None


async def demander_ordre(demandeur: str, ordre: str, raison: str = "", cible: str = "", texte: str = "",
                         pointeur: str = "", confirmer=None, demandeur_prouve: bool = False) -> dict:
    """Porte generique `hub action=demander_ordre ordre=<nom>`.

    - ordre du tray (ACTIONS) : question a l'owner par elicitation, ordre depose sur ACCEPTE ;
      SANS_CONFIRMATION (lecture seule) : depose sans question ;
    - ordre du hub (ORDRES_HUB) : question, puis execution ICI avec une preuve a usage unique ;
    - inconnu : REFUSE, et dit.
    """
    ordre = str(ordre or "").strip()
    if ordre in ("restart", "restart-hub"):
        return await redemarrer_stack(demandeur, raison, confirmer, demandeur_prouve=demandeur_prouve, action=ordre)
    if ordre == "commande-deposer":
        if not str(texte or "").strip():  # 6/11 : `commande=` au lieu de `texte=` deposait une commande vide, sans rien dire
            return {"etat": REFUSE, "raison": "commande vide : passer la commande dans texte=<commande>, le motif dans raison=<motif>"}
        # Une commande transite par le tray et le presse-papier : un secret y serait expose. Meme scanner que
        # governed_edit ; FAIL-CLOSED (scanner indisponible = refus dit).
        try:
            from nokido_agent.tools.forge_governed_edit import _scan_secrets
            fuites = _scan_secrets(str(texte))
        except Exception as e:  # noqa: BLE001
            return {"etat": REFUSE, "raison": "scan de secrets indisponible (%s) : depot refuse" % type(e).__name__}
        if fuites:
            _consigner("commande_refusee", demandeur=demandeur, motifs=len(fuites))
            return {"etat": REFUSE, "raison": "la commande porte un secret (%d motif(s)) : jamais par le presse-papier"
                    % len(fuites)}
        # 08/12 : la commande part telle quelle au presse-papier -- jugee sur le texte PUR, pas sur la prose.
        pure = _separer_commande(texte)[0]
        refus = None
        if not pure:
            refus = "commande vide une fois l'id et les commentaires retires"
        elif texte_caviarde(pure):
            refus = "texte caviarde ([..._N]) : redeposer la commande d'origine, non alteree"
        elif motif_syntaxe_cmd(pure):
            refus = "forme cmd.exe, le terminal de l'owner est PowerShell 7 -- %s" % motif_syntaxe_cmd(pure)
        if refus:
            _consigner("commande_refusee", demandeur=demandeur, raison=refus)
            return {"etat": REFUSE, "raison": refus}
        return {"etat": DEPOSE, "commande": deposer_commande(demandeur, texte, raison)["id"]}
    if ordre == "commandes-en-attente":
        return {"etat": "LISTE", "commandes": commandes_en_attente()}
    if ordre == "commande-faite":
        return marquer_commande(demandeur, cible, extrait_retour=texte)  # texte = extrait du retour colle par l'owner
    if ordre == "oauth-revoquer":
        # 3/11 : DEMANDE de revocation d'un client OAuth (cible = client_id) -> decision owner a la fenetre du tray ;
        # rien n'est revoque sans le Oui. Le demandeur (agent) ne decide jamais lui-meme.
        if not cible:
            return {"etat": REFUSE, "raison": "oauth-revoquer exige `cible` (client_id)"}
        o = deposer("oauth-revocation", demandeur, "Revoquer le client OAuth %s%s" % (
            str(cible)[:40], (" : %s" % raison) if raison else ""), a_valider=True, cible=str(cible))
        return {"etat": DEPOSE, "depose": True, "a_valider": True, "ordre": o["id"], "echeance_s": ECHEANCE_S,
                "note": "fenetre de validation au tray : rien n'est revoque sans le Oui de l'owner"}
    if ordre == "go-accorder":
        import re
        c = str(cible or "")
        if not re.fullmatch(r"[\w\-.]+", c):
            return {"etat": REFUSE, "raison": "go-accorder exige `cible` (cle d'item) de motif [\\w\\-.]+"}
        o = deposer("go-accord", demandeur, "Accorder le GO owner a l'item %s%s" % (
            c, (" : %s" % raison) if raison else ""), a_valider=True, cible=c)
        return {"etat": DEPOSE, "depose": True, "a_valider": True, "ordre": o["id"], "echeance_s": ECHEANCE_S,
                "note": "fenetre de validation au tray : rien n'est ecrit sans le Oui de l'owner"}
    if ordre == "chantier-ouvrir":
        # 15/12 : DEMANDE d'ouverture de chantier -> decision owner au tray ; rien n'est cree sans le Oui.
        try:
            from nokido_agent.tools.forge_worktree import nom_chantier_valide as _nom_ok
        except ImportError:
            from forge_worktree import nom_chantier_valide as _nom_ok
        c = str(cible or "").strip()
        if not _nom_ok(c):
            return {"etat": REFUSE, "raison": "chantier-ouvrir exige `cible` = nom [a-z0-9][a-z0-9_-]{0,39} (pas `taches`)"}
        o = deposer("chantier-ouverture", demandeur, "Ouvrir le chantier %s (worktree chantier/%s)%s" % (
            c, c, (" : %s" % raison) if raison else ""), a_valider=True, cible=c)
        return {"etat": DEPOSE, "depose": True, "a_valider": True, "ordre": o["id"], "echeance_s": ECHEANCE_S,
                "note": "fenetre de validation au tray : rien n'est cree sans le Oui de l'owner"}
    if ordre == "promo-next":
        return deposer_promo_next(demandeur, str(cible or "").strip(), raison)
    if ordre == "ci-lancer":
        # 6/11 : DEMANDE de lancement CI GitHub -> cible obligatoire de forme <workflow>.yml@<ref>
        # Validation stricte par regex, puis decision owner a la fenetre du tray ; rien n'est lance sans le Oui.
        import re
        c = str(cible or "").strip()
        if not cible_ci_valide(c):
            return {"etat": REFUSE, "raison": "ci-lancer exige `cible` de forme <workflow>.yml@<ref> "
                                              "(ou <owner>/<depot>:<workflow>.yml@<ref>, depot en liste blanche)"}
        o = deposer("ci-lancement", demandeur, "Lancer le workflow CI %s%s" % (
            c, (" : %s" % raison) if raison else ""), a_valider=True, cible=c)
        return {"etat": DEPOSE, "depose": True, "a_valider": True, "ordre": o["id"], "echeance_s": ECHEANCE_S,
                "note": "fenetre de validation au tray : rien n'est lance sans le Oui de l'owner"}
    if ordre == "release-chaine":
        # 11/11 : DEMANDE d'ecriture de release -> cible dans la liste FERMEE de forge_release_chaine ; decision
        # owner a la fenetre du tray, rien n'est ecrit sans le Oui.
        try:
            from nokido_agent.tools.forge_release_chaine import analyser_cible
        except Exception:  # noqa: BLE001 - module illisible : refus DIT, jamais une cible admise par defaut
            analyser_cible = None
        c = str(cible or "")
        if analyser_cible is None or analyser_cible(c) is None:
            return {"etat": REFUSE, "raison": "release-chaine exige `cible` parmi dist-pousser@vX.Y.Z, "
                                              "release-brouillon@vX.Y.Z, release-pieces@vX.Y.Z, "
                                              "release-notes@vX.Y.Z, wiki-pousser"}
        o = deposer("release-chaine-execution", demandeur, "Ecriture de release %s%s" % (
            c, (" : %s" % raison) if raison else ""), a_valider=True, cible=c)
        return {"etat": DEPOSE, "depose": True, "a_valider": True, "ordre": o["id"], "echeance_s": ECHEANCE_S,
                "note": "fenetre de validation au tray : rien n'est ecrit sans le Oui de l'owner"}
    if ordre in ("decision-oui", "decision-non", "decision-oui-ring1", "decision-expiree"):
        # 3/11 E4 (plan OAuth MCP) : REPONSE du tray a une DECISION (oauth-consentement), cible = id de l'ordre.
        # Aucune elicitation : l'owner a deja tranche dans la fenetre du tray. `decider` n'admet QUE le consommateur
        # prouve qui a pris l'ordre -- un agent qui appelle cette porte est refuse (il ne s'auto-approuve pas).
        # decision-oui-ring1 (3/11) : l'owner a accorde les droits eleves a la 2e fenetre du tray.
        if ordre == "decision-oui-ring1":
            import asyncio as _aio
            return await _aio.to_thread(decider, demandeur, cible, True, ring=1)
        if ordre == "decision-expiree":
            # 14/12 : fenetre du tray expiree sans reponse -- NON par defaut, consigne EXPIRE (pas un refus owner)
            import asyncio as _aio
            return await _aio.to_thread(decider, demandeur, cible, False, expire=True)
        import asyncio as _aio
        # le decideur (ex. integrer-critique : pytest) est bloquant : jamais sur la boucle du hub
        return await _aio.to_thread(decider, demandeur, cible, ordre == "decision-oui")
    if ordre not in ACTIONS and ordre not in ORDRES_HUB:
        # Les ordres de COMMANDE (traites plus haut) sont listes aussi (21/10) : sans eux, la route du tray
        # n'etait connue que de la memoire d'un agent, jamais d'une installation neuve.
        ordres_speciaux = {"ci-lancer", "release-chaine", "oauth-revoquer", "go-accorder", "chantier-ouvrir", "promo-next",
                           *ORDRES_COMMANDES}
        connus = sorted(set(ACTIONS) | set(ORDRES_HUB) | ordres_speciaux)
        return {"etat": REFUSE, "raison": "ordre inconnu %r (connus : %s)" % (ordre, ", ".join(connus))}
    if ordre in ORDRES_HUB and not cible:
        return {"etat": REFUSE, "raison": "%s exige `cible` (id du depot, ou client du pair)" % ordre}
    if ordre == "pair-repondre" and not pointeur:
        return {"etat": REFUSE, "raison": "pair-repondre exige `pointeur` (M2M pointer_ref)"}
    if ordre in SANS_CONFIRMATION:
        o = deposer(ordre, demandeur, raison)
        return {"etat": DEPOSE, "depose": True, "ordre": o["id"], "echeance_s": ECHEANCE_S,
                "confirmation": "aucune (lecture seule)"}
    if confirmer is None:
        from nokido_agent.app.forge_mcp_elicitation import confirmer_owner as confirmer
    titre, effet = ACTIONS.get(ordre) or ORDRES_HUB[ordre]
    if ordre == "pair-approuver":
        corps = _resume_depot(cible)
    elif ordre == "pair-repondre":
        corps = "Vers PAIR:%s -- intent OK_DONE, pointeur %s\nTexte : %s" % (cible, pointeur, texte[:1000])
    else:
        corps = "Execute par le tray, dans ta session ; sans tray actif, l'ordre expire en %d s." % int(ECHEANCE_S)
    detail = "%s\n%s\nDemande par %s%s" % (effet, corps, demandeur or "?", (" : %s" % raison) if raison else "")
    if demandeur_prouve and _surface_de(demandeur) == "interactive" and ordre == "restart":
        # Owner 30/10 : pour le restart, une fenetre de validation au tray (meme chemin que redemarrer_stack).
        o = deposer("restart", demandeur, raison, a_valider=True)
        return {"etat": DEPOSE, "depose": True, "a_valider": True, "ordre": o["id"], "echeance_s": ECHEANCE_S,
                "note": "fenetre de validation au tray : l'ordre ne s'execute que sur le Oui de l'owner"}
    if demandeur_prouve and _surface_de(demandeur) == "interactive" and ordre in ORDRES_HUB:
        # 03/12 (1er usage reel de 8106b88a7) : cette branche rendait encore la commande a coller pour un ordre du
        # pair. Comme `restart` ci-dessus : fenetre Oui/Non au tray, le hub execute sur le Oui.
        o = deposer_pair_ordre(ordre, demandeur, cible, texte, pointeur,
                               motif="demande du CLI pilote : %s" % titre)
        return {"etat": DEPOSE, "depose": True, "a_valider": True, "ordre": o["id"], "echeance_s": ECHEANCE_S,
                "note": "fenetre de validation au tray : rien ne sort sans le Oui de l'owner"}
    if demandeur_prouve and _surface_de(demandeur) == "interactive":
        # Owner 17/10 : la demande admin monte dans le CLI PILOTE (identite prouvee par son jeton, carte AGY
        # job_04ab2eb5) -- la question se pose dans SA session ; l'accord de l'owner reste le geste qu'il lance.
        return {"etat": "A_DEMANDER", "a_demander_dans_la_session": True, "depose": False,
                "question": "%s\n%s" % (titre, detail), "commande": _commande_de_repli(ordre, cible, texte, pointeur)}
    r = await confirmer(titre, detail)
    etat = (r or {}).get("etat")
    if etat != "ACCEPTE":
        _consigner("non_depose", action=ordre, demandeur=demandeur, etat=etat)
        rep = dict(r or {}, depose=False)
        if etat in ("EXPIRE", "INDISPONIBLE") and ordre in ORDRES_HUB:
            # 03/12 : un ordre du pair se valide a la fenetre Oui/Non du tray, le hub l'execute sur le Oui ;
            # plus jamais une commande a coller en console (owner 29/09 et 03/12).
            o = deposer_pair_ordre(ordre, demandeur, cible, texte, pointeur,
                                   motif="dialogue %s : %s" % (etat, titre))
            rep["repli_tray"] = o["id"]
            rep["note"] = "fenetre de validation au tray : rien ne sort sans le Oui de l'owner"
            return rep
        if etat in ("EXPIRE", "INDISPONIBLE"):
            # Repli PERSISTANT (19/10 : pair-approuver, dialogue expire a 120 s, rien depose) : la COMMANDE que
            # l'owner lancera lui-meme -- son geste reste l'accord ; jamais un ordre executable sans ACCEPTE.
            cmd = _commande_de_repli(ordre, cible, texte, pointeur)
            try:
                from nokido_agent.tools.forge_governed_edit import _scan_secrets
                fuites = _scan_secrets(cmd) if cmd else []
            except Exception as e:  # noqa: BLE001 - scanner indisponible : rien n'est depose, et c'est dit
                fuites = ["scanner indisponible (%s)" % type(e).__name__]
            if cmd and not fuites:
                rep["repli_commande"] = deposer_commande(demandeur, cmd, "dialogue %s : %s" % (etat, titre))["id"]
            elif cmd:
                rep["repli_refuse"] = "%d motif(s) de secret ou scanner indisponible" % len(fuites)
        return rep
    if ordre in ORDRES_HUB:
        return _executer_hub(ordre, demandeur, cible, texte, pointeur)
    o = deposer(ordre, demandeur, raison)
    return {"etat": DEPOSE, "depose": True, "ordre": o["id"], "echeance_s": ECHEANCE_S,
            "note": "REQUESTED != ACHIEVED : le tray doit prendre l'ordre"}


def _commande_de_repli(ordre: str, cible: str = "", texte: str = "", pointeur: str = "") -> str | None:
    """La commande console qui fait, par la main de l'owner, ce que le dialogue n'a pas pu faire accepter."""
    racine = Path(__file__).resolve().parent.parent
    try:
        from nokido_agent.app.forge_python_bin import LAFORGE_PYTHON as py
    except Exception:  # noqa: BLE001  # muet-ok : repli sur l'interpreteur courant, nomme dans la commande
        py = sys.executable
    outils = racine / "tools"
    if ordre == "pair-approuver" and cible:
        return '"%s" "%s" --approuver %s' % (py, outils / "forge_pair_quarantaine.py", cible)
    if ordre == "pair-repondre" and cible and pointeur:
        return '"%s" "%s" --repondre %s --pointer %s --texte "%s"' % (
            py, outils / "forge_pair_quarantaine.py", cible, pointeur, str(texte).replace('"', "'")[:1000])
    if ordre in ACTIONS:
        return '"%s" "%s" --action %s' % (py, outils / "nokido_launcher.py", ordre)
    return None


# Remèdes hors corps (fuites de handles)
# 31/10 (choix owner) : audiodg n'a plus de remede DEPOSABLE (ordre retire, cf. ACTIONS) -- sa fuite reste DETECTEE et
# signalee par fuyards_hors_corps, sans remede invente. Le mecanisme reste pour un futur remede {processus: ordre}.
REMEDES_HORS_CORPS: dict = {}


def remede_hors_corps(fuyard: dict) -> str | None:
    if not isinstance(fuyard, dict):
        return None
    name = fuyard.get("name")
    if not name:
        return None
    for k, v in REMEDES_HORS_CORPS.items():
        if k.lower() == str(name).lower():
            return v
    return None


def proposer_remedes(fuyards: list) -> list:
    props = []
    if not isinstance(fuyards, list):
        return props
    for f in fuyards:
        if not isinstance(f, dict):
            continue
        nom = f.get("name") or ""
        ordre_nom = None
        for k, v in REMEDES_HORS_CORPS.items():
            if k.lower() == str(nom).lower():
                ordre_nom = v
                break
        if not ordre_nom:
            continue
        props.append({
            "intent": "NEED_HUMAN_APPROVAL",
            "pointer_ref": f"ordre:{ordre_nom}",
            "confidence": 0.9,
            "fuyard": nom,
            "pid": f.get("pid"),
            "handles": f.get("handles"),
            "pente_min": f.get("pente_min"),
        })
    return props
