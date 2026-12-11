#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/forge_tui_textual.py — la TUI Textual de Nokido, branchee sur le REEL.

POURQUOI CE FICHIER EXISTE (2026-08-29)
=======================================
Deux moities de TUI trainaient sans jamais se rejoindre :

* `tools/archive_tui/swarm_dashboard_v2.py` (30 avril) — le LAYOUT est bon et
  l'archive dit vrai quand elle se declare « fonctionnelle et esthetique », mais
  tout ce qu'elle AFFICHE est faux : arbres d'agents en dur (« Cortex (7B) -
  Idle »), heartbeat fige a « 60 BPM | Sync OK » avec un emoji qui clignote, et
  un `simulate_event_bus` qui tire au hasard dans une liste d'evenements
  inventes. C'est une maquette de demonstration — exactement ce que la regle
  « GUI live-only, aucune tuile demo » interdit de servir.

* `tools/forge_tui.py` — les COLLECTEURS, eux, lisent du reel : HTTP sur les
  services, fichiers heartbeat sur disque, SQLite du RAG, git. Mais ses widgets
  Textual etaient colles APRES son `if __name__ == "__main__"`, donc
  inatteignables, dans un module dont la docstring dit « no textual ». Et ils
  etaient casses : `HeartbeatTail.on_mount` appelait un `scan_heartbeats` qui
  n'existe pas, `ServiceMonitor` posait ses `reactive` dans `__init__` (ou ils
  ne reagissent pas). Des widgets que personne ne monte ne se voient jamais
  echouer.

Ici on garde le layout de l'un et les donnees de l'autre. Aucune valeur n'est
inventee : ce qui ne se lit pas s'affiche ILLISIBLE, avec le type d'erreur — un
panneau vide et un panneau muet ne doivent pas se ressembler.

USAGE
=====
    LAFORGE_PYTHON tools/forge_tui_textual.py            # plein ecran (TTY requis)
    LAFORGE_PYTHON tools/forge_tui_textual.py --once     # un instantane texte
    LAFORGE_PYTHON tools/forge_tui_textual.py --vitrine  # la vitrine (servie par le pont web :7440)

`--once` n'exige pas de terminal : il sert aux comptes de service et au controle
depuis un agent, la ou une TUI ne peut pas s'afficher.
"""

from __future__ import annotations

__FORGE_COLOR__ = "interface/proprioception-terminal"

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.tools import forge_tui  # noqa: E402 — les collecteurs REELS, jamais reecrits ici

INTERVALLE_S = 3.0

# (identifiant, titre, NOM du collecteur). Chaque collecteur vit dans forge_tui :
# cette TUI n'a pas le droit d'avoir sa propre idee de l'etat du systeme, sinon
# deux surfaces divergeraient sur ce qu'est « le RAG ».
# On garde le NOM et non la fonction : resolu a l'appel, le collecteur reste
# substituable — sans quoi un test devrait joindre le reseau, SQLite et git pour
# verifier un affichage, donc ne serait plus hermetique.
SOURCES = (
    ("services", "SERVICES", "check_services"),
    ("heartbeats", "HEARTBEATS", "get_heartbeats"),
    ("rag", "RAG", "get_rag_status"),
    ("git", "GIT", "get_git_info"),
)


def collecter() -> dict:
    """Rend {identifiant: (titre, lignes, erreur|None)}.

    TROIS etats par source : des lignes / une liste vide / illisible. Un
    collecteur qui leve ne doit pas vider le panneau en silence — un ecran calme
    se lit comme un systeme calme."""
    out = {}
    for ident, titre, nom_fn in SOURCES:
        try:
            lignes = list(getattr(forge_tui, nom_fn)() or [])
            out[ident] = (titre, lignes, None)
        except Exception as ex:  # noqa: BLE001 — illisible EST un resultat, on le nomme
            out[ident] = (titre, [], "%s: %s" % (type(ex).__name__, str(ex)[:120]))
    return out


def instantane() -> str:
    """Le meme etat, en texte, sans terminal ni Textual."""
    lignes = ["Nokido — instantane %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"), ""]
    for _ident, (titre, corps, erreur) in collecter().items():
        lignes.append("── %s ──" % titre)
        if erreur:
            lignes.append("   ILLISIBLE — %s" % erreur)
        elif not corps:
            lignes.append("   (aucune ligne — lu, et vide)")
        else:
            lignes += ["   " + l for l in corps]
        lignes.append("")
    return "\n".join(lignes)


def _construire_app():
    """Importe Textual seulement ici : `--once` doit marcher sans lui."""
    from textual.app import App, ComposeResult
    from textual.containers import Grid
    from textual.widgets import Footer, Header, Static

    class Panneau(Static):
        """Un cadre, un titre, et ce que la source a REELLEMENT rendu."""

        def __init__(self, titre: str, **kw) -> None:
            super().__init__(**kw)
            self.titre = titre
            self.border_title = titre
            # Ce qui a ete AFFICHE, tel quel. Textual ne rend pas le contenu d'un
            # Static de facon stable d'une version a l'autre (`renderable` a
            # disparu) : sans ce miroir, aucun test ne peut verifier qu'un panneau
            # montre bien ce que le collecteur a rendu — et un panneau qu'on ne
            # verifie pas est un panneau qui peut se vider en silence.
            self.dernier_texte = ""

        def poser(self, lignes: list, erreur: str | None) -> None:
            if erreur:
                texte = "[b red]ILLISIBLE[/b red]\n%s" % erreur
            elif not lignes:
                texte = "[dim](aucune ligne — lu, et vide)[/dim]"
            else:
                texte = "\n".join(lignes)
            self.dernier_texte = texte
            self.update(texte)

    class NokidoTUI(App):
        TITLE = "Nokido — etat vivant"
        BINDINGS = [("q", "quit", "Quitter"), ("r", "rafraichir", "Rafraichir")]
        CSS = """
        Grid#grille { grid-size: 2 2; grid-gutter: 1; padding: 1; }
        Panneau {
            border: round $accent; padding: 0 1; height: 100%;
            overflow-y: auto;
        }
        """

        def compose(self) -> ComposeResult:
            yield Header(show_clock=True)
            with Grid(id="grille"):
                for ident, titre, _nom in SOURCES:
                    yield Panneau(titre, id="p_" + ident)
            yield Footer()

        def on_mount(self) -> None:
            self.rafraichir()
            self.set_interval(INTERVALLE_S, self.rafraichir)

        def action_rafraichir(self) -> None:
            self.rafraichir()

        def rafraichir(self) -> None:
            # Les collecteurs font des I/O bloquantes (HTTP, SQLite, git) : dans la
            # boucle d'evenements ils gelent l'affichage. Un fil dedie, et le
            # resultat repasse par call_from_thread.
            self.run_worker(self._collecte, thread=True, exclusive=True)

        def _collecte(self) -> None:
            for ident, (_titre, lignes, erreur) in collecter().items():
                self.call_from_thread(self._poser, ident, lignes, erreur)

        def _poser(self, ident: str, lignes: list, erreur: str | None) -> None:
            try:
                self.query_one("#p_" + ident, Panneau).poser(lignes, erreur)
            except Exception as ex:  # noqa: BLE001 — panneau demonte pendant l'arret
                self.log("panneau %s injoignable : %s" % (ident, type(ex).__name__))

    return NokidoTUI


# ── LA VITRINE (owner 08/12) ─────────────────────────────────────────────────
# Un bandeau d'une ligne en PUSH, une ligne de commande, un panneau de resultat. C'est elle que sert le pont web
# (:7440). Tout passe par le hub :8766 (ou la route du portail pour le debat) : ni shell, ni SQL. Seule lecture
# locale : le registre du pont ombre, qu'aucune route du hub ne sert. NR : tests/nr/test_tui_vitrine_nr.py

URI_CORPS, URI_TACHES, URI_ABO = "nokido://corps", "nokido://taches", "nokido://abonnements"
URIS = (URI_CORPS, URI_TACHES, URI_ABO)
COMMANDES = (
    ("/corps", "score, hormones actives (émetteur, raison), ressenti"),
    ("/taches", "délégations en vol, dernières transitions, gels (vue vivante)"),
    ("/quotas", "par surface : disponible, à sec, exclue"),
    ("/demande", "<texte> : dépose une consigne et assigne la tâche"),
    ("/cherche", "<question> : introspect puis rag, avec sources"),
    ("/debat", "<sujet> : combinaisons proposées et coût estimé"),
    ("/decisions", "ce qui attend l'owner"),
)
PERIODE_SONDAGE_S = 20.0
_HORS_VOL = ("needs_human", "a_revoir")
_LIGNES_MAX = 25
_URL_HUB = "http://127.0.0.1:8766/mcp"
_URL_DEBAT = "http://127.0.0.1:7400/api/debate/options"


class PushIndisponible(Exception):
    """Cause redigee ICI : la seule dont le texte est affiche (celui d'une exception tierce peut porter un secret)."""


def _cause(e: Exception) -> str:
    """Meme regle que forge_job_watch_cli._cause_push, appliquee a la classe de CE module (cliquet clones 08/12)."""
    try:
        from nokido_agent.tools.forge_job_watch_cli import _cause_push
    except ImportError:
        from forge_job_watch_cli import _cause_push
    return _cause_push(e, PushIndisponible)


class HubReel:
    """Les voies gouvernees, avec l'identite du client existante (meme motif que forge_job_watch_cli)."""

    def _poster(self, methode: str, params: dict, delai: float):
        import json
        import os
        import urllib.request

        from nokido_agent.app.forge_hub_client import entetes_organe

        # Identite DECLAREE du processus, sinon SERVICES (defaut de forge_hub_client). Jamais une identite plus
        # forte choisie ici : les ressources exigent ring <= 1, c'est a l'owner de la donner au service.
        entetes = entetes_organe(os.environ.get("NOKIDO_IDENTITE") or os.environ.get("LAFORGE_AGENT") or "SERVICES")
        entetes["Accept"] = "application/json, text/event-stream"
        corps = json.dumps({"jsonrpc": "2.0", "id": 1, "method": methode, "params": params}).encode()
        return urllib.request.urlopen(urllib.request.Request(_URL_HUB, data=corps, headers=entetes, method="POST"),
                                      timeout=delai)

    def _appel(self, methode: str, params: dict, delai: float) -> dict:
        import json

        with self._poster(methode, params, delai) as r:
            d = json.loads(r.read())
        if "error" in d:
            code = d["error"].get("code")
            erreur = PushIndisponible("refus JSON-RPC %s" % code)
            erreur.rpc = code
            raise erreur
        return d["result"]

    def lire(self, uri: str) -> dict:
        import json

        try:
            res = self._appel("resources/read", {"uri": uri}, 15)
        except PushIndisponible as e:
            if getattr(e, "rpc", None) != -32002:
                raise
            return {"etat": "ABSENT", "motif": "inconnue ou interdite à cette identité, -32002"}
        return json.loads(res["contents"][0]["text"])

    def outil(self, nom: str, args: dict) -> str:
        res = self._appel("tools/call", {"name": nom, "arguments": args}, 180)
        texte = "\n".join(c.get("text", "") for c in res.get("content") or [])
        if res.get("isError"):
            raise PushIndisponible("outil %s en erreur : %s" % (nom, texte[:200]))
        return texte

    def ecouter(self, uris, stop):
        filtre = {"notifications": {"resourceSubscriptions": list(uris)}}
        # le hub bat au plus toutes les 45 s : 120 s de silence = flux coupe
        with self._poster("subscriptions/listen", filtre, 120) as r:
            for brut in r:
                if stop.is_set():
                    return
                yield brut.decode("utf-8", "replace")

    def options_debat(self) -> dict:
        import json
        import urllib.request

        with urllib.request.urlopen(_URL_DEBAT, timeout=30) as r:
            return json.loads(r.read())

    def dossiers_owner(self):
        """Producteur existant (hook de session) : None = lu et aucun dossier."""
        from nokido_agent.tools.claude_session_start import alerte_file_owner

        return alerte_file_owner()


def _muette(uri: str, d: dict) -> list:
    """Ligne d'etat d'une ressource qui n'est pas FRAIS : jamais un vide presente comme « rien »."""
    etat = d.get("etat") or "INCONNU"
    if etat == "FRAIS":
        return []
    motif = " (%s)" % d["motif"] if d.get("motif") else ""
    return ["%s : %s%s" % (uri, etat.replace("PERIME", "PÉRIMÉ"), motif)]


def bandeau(vues: dict, push: str) -> str:
    corps, taches, abo = (vues.get(u) for u in URIS)

    if corps is None:
        c = "corps …"
    elif corps.get("score") is None:
        c = "corps %s" % (corps.get("diagnostic") or corps.get("etat") or "INCONNU")
    else:
        conf = corps.get("confiance")
        c = "corps %s (conf %s)" % (corps["score"], "INCONNUE" if conf is None else conf)
        if corps.get("diagnostic") == "PERIME":
            c += " PÉRIMÉ"

    if taches is None:
        t = "en vol …"
    elif taches.get("etat") != "FRAIS":
        t = "en vol %s" % (taches.get("etat") or "INCONNU")
    else:
        t = "en vol %d" % sum(1 for x in taches.get("taches") or [] if x.get("status") not in _HORS_VOL)

    if abo is None:
        a = "à sec …"
    else:
        secs = [s for s in abo.get("surfaces") or [] if s.get("etat") == "a_sec"]
        if abo.get("etat") == "FRAIS":
            a = "à sec %d" % len(secs)
        else:
            a = "à sec %s" % (abo.get("etat") or "INCONNU")
            if secs:
                a += " (%d connue(s))" % len(secs)
    return " · ".join((c, t, a, push))


def vue_corps(d: dict) -> list:
    out = _muette(URI_CORPS, d)
    score = d.get("score")
    out.append("score %s · confiance %s · diagnostic %s" % (
        "ABSENT" if score is None else score,
        "INCONNUE" if d.get("confiance") is None else d["confiance"], d.get("diagnostic") or "INCONNU"))
    for h in d.get("hormones") or []:
        out.append("%s %s — émetteur %s — %s" % (h.get("hormone"), h.get("niveau"), h.get("source") or "INCONNU",
                                                 h.get("raison") or "raison ABSENTE"))
    if d.get("etat") == "VIDE":
        out.append("aucune hormone déclarée active (lu)")
    out.append("ressenti : %s" % (d.get("ressenti") or "ABSENT (non porté par nokido://corps)"))
    return out


def vue_taches(d: dict) -> list:
    out = _muette(URI_TACHES, d)
    if out:
        return out
    taches = d.get("taches") or []
    out.append("non terminales : %d" % len(taches))
    for t in taches:
        dep = " ← attend %s" % t["depend_de"] if t.get("depend_de") else ""
        out.append("  %s  %s  %s%s" % (t.get("job_id"), t.get("agent"), t.get("status"), dep))
    if "transitions" not in d:
        out.append("transitions : ABSENT")
    else:
        out.append("dernières transitions :")
        out += ["  %s  %s  %s" % (x.get("updated_at"), x.get("job_id"), x.get("status"))
                for x in d["transitions"][:8]]
    out.append("gels : ABSENT (non portés par nokido://taches)")
    return out


def vue_quotas(d: dict) -> list:
    out = _muette(URI_ABO, d)
    for s in d.get("surfaces") or []:
        etat = s.get("etat")
        if etat == "a_sec":
            etat = "à sec jusqu'au %s" % (s.get("exclu_jusqu_au") or "INCONNU")
        elif etat == "exclu":
            etat = "exclue jusqu'au %s" % (s.get("exclu_jusqu_au") or "INCONNU")
        out.append("%-28s %s" % (s.get("surface"), etat))
    return out or ["aucune surface listée (lu)"]


def _extrait(texte: str) -> list:
    lignes = [l for l in (texte or "").splitlines() if l.strip()]
    if not lignes:
        return ["  réponse VIDE (ne prouve pas une absence)"]
    out = ["  " + l[:300] for l in lignes[:_LIGNES_MAX]]
    if len(lignes) > _LIGNES_MAX:
        out.append("  [tronqué : %d ligne(s) de plus]" % (len(lignes) - _LIGNES_MAX))
    return out


def cmd_demande(hub, texte: str, dossier: Path) -> list:
    """Consigne DEPOSEE puis assignee par pointeur : jamais de consigne en ligne (capability-gate)."""
    import hashlib
    import json
    import uuid

    contenu = texte.replace("\r\n", "\n").replace("\r", "\n") + "\n"
    nom = "tui_%s_%s.md" % (datetime.now().strftime("%Y%m%d_%H%M%S"), uuid.uuid4().hex[:4])
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / nom).write_bytes(contenu.encode("utf-8"))
    pointeur = "consigne:%s@%s" % (nom, hashlib.sha256(contenu.encode("utf-8")).hexdigest()[:12])
    brut = hub.outil("task", {"action": "assign", "agent": "AUTO", "description": pointeur})
    try:
        r = json.loads(brut)
    except ValueError:
        r = {}
    if not r.get("ok"):
        return ["assignation REFUSÉE ou ILLISIBLE : %s" % str(r.get("error") or brut)[:300],
                "consigne déposée : %s" % pointeur]
    return ["tâche %s" % r.get("task_id"), pointeur]


def cmd_cherche(hub, question: str) -> list:
    out = []
    for titre, nom, args in (("introspect", "introspect", {"query": question, "budget_tokens": 600}),
                             ("rag", "rag", {"action": "search", "topic": question, "limit": 3})):
        out.append("── %s ──" % titre)
        try:
            out += _extrait(hub.outil(nom, args))
        except Exception as e:  # noqa: BLE001 -- la panne d'une source est DITE, l'autre reste servie
            out.append("  ILLISIBLE — %s" % _cause(e))
    return out


def cmd_debat(hub, sujet: str) -> list:
    try:
        d = hub.options_debat()
    except Exception as e:  # noqa: BLE001
        return ["api_debate_options : ABSENT — %s" % _cause(e)]
    out = ["sujet : %s (rien n'est lancé)" % sujet]
    if not d.get("lisible"):
        out.append("mesure des providers : ILLISIBLE — %s" % (d.get("raison") or "raison INCONNUE"))
    if not d.get("combinaisons"):
        out.append("combinaisons : ABSENT — %s" % (d.get("combinaisons_raison") or "raison INCONNUE"))
    for c in d.get("combinaisons") or []:
        cout = c.get("cout") or {}
        out.append("%s · effort %s · %s" % (c.get("nom"), c.get("effort"), cout.get("libelle") or "coût INCONNU"))
        out += ["    route %s · modèle %s" % (p.get("provider"), p.get("modele") or "INCONNU")
                for p in c.get("participants") or []]
        if c.get("juge"):
            out.append("    juge %s" % c["juge"])
    return out


def cmd_decisions(hub) -> list:
    import json

    out = ["── dossiers d'arbitrage (pont ombre) ──"]
    try:
        out.append("  " + (hub.dossiers_owner() or "aucun dossier (registre lu)"))
    except Exception as e:  # noqa: BLE001
        out.append("  ILLISIBLE — %s" % _cause(e))
    out.append("── commandes déposées au tray ──")
    try:
        r = json.loads(hub.outil("hub", {"action": "demander_ordre", "ordre": "commandes-en-attente"}))
        if r.get("etat") != "LISTE":
            out.append("  ILLISIBLE — état %s" % r.get("etat"))
        else:
            out += ["  %s  %s" % (c.get("id"), str(c.get("texte"))[:200]) for c in r["commandes"]] or [
                "  aucune au journal (journal absent non distingué par le hub)"]
    except Exception as e:  # noqa: BLE001
        out.append("  ILLISIBLE — %s" % _cause(e))
    out.append("── tâches en attente d'un humain ──")
    try:
        d = hub.lire(URI_TACHES)
        if d.get("etat") != "FRAIS":
            out += ["  " + l for l in _muette(URI_TACHES, d)]
        else:
            out += ["  %s  %s  %s" % (t.get("job_id"), t.get("agent"), t.get("status"))
                    for t in d.get("taches") or [] if t.get("status") in ("needs_human", "NEED_HUMAN_APPROVAL")
                    ] or ["  aucune parmi les non terminales"]
            out.append("  limite : un NEED_HUMAN_APPROVAL rendu par une tâche close n'est pas dans la ressource")
    except Exception as e:  # noqa: BLE001
        out.append("  ILLISIBLE — %s" % _cause(e))
    return out


_VUES = {"/corps": (URI_CORPS, vue_corps), "/taches": (URI_TACHES, vue_taches), "/quotas": (URI_ABO, vue_quotas)}


def construire_vitrine(hub=None, consignes_dir=None, periode_s: float = PERIODE_SONDAGE_S):
    import json
    import threading

    from textual.app import App, ComposeResult
    from textual.suggester import SuggestFromList
    from textual.widgets import Input, Log, RichLog

    hub = hub or HubReel()
    dossier = Path(consignes_dir) if consignes_dir else ROOT / "sandbox" / "consignes"

    class Vitrine(App):
        TITLE = "Nokido"
        BINDINGS = [("ctrl+q", "quit", "Quitter")]
        CSS = """
        #bandeau { height: 1; background: black; color: cyan; scrollbar-size: 0 0; }
        #resultat { height: 1fr; padding: 0 1; }
        #saisie { dock: bottom; border: none; height: 1; color: yellow; }
        """

        def compose(self) -> ComposeResult:
            yield Log(id="bandeau")
            yield RichLog(id="resultat", wrap=True, markup=False, min_width=20)
            yield Input(placeholder="/aide", id="saisie",
                        suggester=SuggestFromList([c for c, _ in COMMANDES] + ["/aide"]))

        def on_mount(self) -> None:
            self.vues, self.push, self.vue, self.tour = {}, "PUSH …", None, 0
            self.stop = threading.Event()
            self._peindre_bandeau()
            self.query_one("#saisie", Input).focus()
            self._fil(self._veille)

        def on_unmount(self) -> None:
            self.stop.set()

        # Fils DEMONS : un flux ou une recherche qui bloque ne doit pas retenir le processus d'une session fermee.
        def _fil(self, fn, *args) -> None:
            threading.Thread(target=fn, args=args, daemon=True).start()

        def _rendre(self, fn, *args) -> None:
            if self.stop.is_set():
                return
            try:
                self.call_from_thread(fn, *args)
            except RuntimeError:  # muet-ok : l'application s'est arretee entre le test et l'appel
                self.stop.set()

        # ── veille ──
        def _relire(self, uri: str) -> None:
            try:
                d = hub.lire(uri)
            except Exception as e:  # noqa: BLE001
                d = {"etat": "ILLISIBLE", "motif": _cause(e)}
            self._rendre(self._poser, uri, d)

        def _veille(self) -> None:
            while not self.stop.is_set():
                for uri in URIS:
                    self._relire(uri)
                try:
                    for brut in hub.ecouter(URIS, self.stop):
                        self._trame(brut.strip())
                    raise PushIndisponible("flux clos par le hub")
                except Exception as e:  # noqa: BLE001 -- toute panne du flux est DITE puis couverte par le sondage
                    if self.stop.is_set():
                        return
                    self._rendre(self._dire_push, "PUSH INDISPONIBLE (%s), sondage %g s" % (_cause(e), periode_s))
                self.stop.wait(periode_s)

        def _trame(self, trame: str) -> None:
            if not trame.startswith(("data:", "{")):
                return
            msg = json.loads(trame[5:] if trame.startswith("data:") else trame)
            if "error" in msg:
                raise PushIndisponible("refus JSON-RPC %s" % msg["error"].get("code"))
            methode, params = msg.get("method"), msg.get("params") or {}
            if methode == "notifications/subscriptions/acknowledged":
                honorees = (params.get("notifications") or {}).get("resourceSubscriptions") or []
                if not set(URIS) <= set(honorees):
                    raise PushIndisponible("abonnement non honoré : droits ou ressource absente")
                self._rendre(self._dire_push, "PUSH actif")
                for uri in URIS:  # rattrape ce qui a change avant l'abonnement
                    self._relire(uri)
            elif methode == "notifications/resources/updated" and params.get("uri") in URIS:
                self._relire(params["uri"])  # la notification est un SIGNAL : on relit l'etat

        # ── affichage ──
        def _peindre_bandeau(self) -> None:
            ligne = self.query_one("#bandeau", Log)
            ligne.clear()
            ligne.write(bandeau(self.vues, self.push))

        def _dire_push(self, etat: str) -> None:
            self.push = etat
            self._peindre_bandeau()

        def _poser(self, uri: str, d: dict) -> None:
            change = self.vues.get(uri) != d
            self.vues[uri] = d
            self._peindre_bandeau()
            if change and self.vue and _VUES[self.vue][0] == uri:  # vue vivante
                self._afficher(_VUES[self.vue][1](d))

        def _afficher(self, lignes: list) -> None:
            panneau = self.query_one("#resultat", RichLog)
            panneau.clear()
            for l in lignes:
                panneau.write(l)

        # ── commandes ──
        def on_input_submitted(self, event: Input.Submitted) -> None:
            saisie = event.value.strip()
            event.input.value = ""
            if not saisie:
                return
            nom, _, reste = saisie.partition(" ")
            nom, reste = nom.lower(), reste.strip()
            self.vue, self.tour = None, self.tour + 1
            if nom == "/aide":
                self._afficher(["%-11s %s" % c for c in COMMANDES])
            elif nom not in [c for c, _ in COMMANDES]:
                self._afficher(["commande inconnue : %s — /aide" % nom])
            elif nom in ("/demande", "/cherche", "/debat") and not reste:
                self._afficher(["usage : %s <texte>" % nom])
            else:
                self._afficher(["%s …" % nom])
                self._fil(self._executer, nom, reste, self.tour)

        def _executer(self, nom: str, reste: str, tour: int) -> None:
            try:
                if nom in _VUES:
                    uri = _VUES[nom][0]
                    lignes = _VUES[nom][1](hub.lire(uri))
                elif nom == "/demande":
                    lignes = cmd_demande(hub, reste, dossier)
                elif nom == "/cherche":
                    lignes = cmd_cherche(hub, reste)
                elif nom == "/debat":
                    lignes = cmd_debat(hub, reste)
                else:
                    lignes = cmd_decisions(hub)
            except Exception as e:  # noqa: BLE001 -- une commande en panne le DIT
                lignes = ["%s : ILLISIBLE — %s" % (nom, _cause(e))]
            self._rendre(self._resultat, nom, tour, lignes)

        def _resultat(self, nom: str, tour: int, lignes: list) -> None:
            if tour != self.tour:  # une reponse lente n'ecrase pas la commande suivante
                return
            self.vue = nom if nom in _VUES else None
            self._afficher(lignes)

    return Vitrine


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--once" in argv:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass  # muet-ok : la sortie reste lisible en ascii degrade
        print(instantane())
        return 0
    try:
        app = (construire_vitrine() if "--vitrine" in argv else _construire_app())()
    except ImportError as ex:
        print("textual absent (%s) — `--once` reste disponible." % ex, file=sys.stderr)
        return 2
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
