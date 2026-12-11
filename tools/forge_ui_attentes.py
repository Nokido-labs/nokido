"""Attentes BORNEES de la campagne UI : aucune page ne peut la figer.

`_BUDGET_S` n'etait lu qu'en tete de la boucle des routes, et `page.evaluate` n'a pas de
delai natif : une page qui ne rend jamais tenait la recette sans fin (25 min au rejeu).
Ici chaque attente est bornee par le budget RESTANT. Un depassement leve `PageFigee`, qui
herite de BaseException pour traverser les `except Exception` de la campagne : la page figee
est NON JUGEE, jamais prise pour un defaut ni pour un succes.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import time

# Ouvertures qui rendent un objet a borner a son tour (page, locator).
_SOUS_OBJETS = ("page", "first", "last", "keyboard", "mouse")
_FABRIQUES = ("locator", "nth")


class PageFigee(BaseException):
    """Une attente a depasse sa borne."""


async def attendre(attente, delai_s: float):
    """Rend le resultat, ou leve TimeoutError SANS attendre qu'une annulation aboutisse."""
    tache = asyncio.ensure_future(attente)
    faites, _ = await asyncio.wait({tache}, timeout=max(0.0, delai_s))
    if not faites:
        tache.cancel()
        tache.add_done_callback(lambda t: t.cancelled() or t.exception())
        raise TimeoutError("attente depassee (%.1f s)" % delai_s)
    return tache.result()


def tuer_pilote(navigateur) -> None:
    """Tue le pilote Playwright et sa descendance (le navigateur) quand il ne ferme plus."""
    try:
        pw = navigateur._pw
        proc = getattr(pw, "_impl_obj", pw)._connection._transport._proc
        import psutil

        racine = psutil.Process(proc.pid)
        for enfant in racine.children(recursive=True):
            try:
                enfant.kill()
            except psutil.NoSuchProcess:  # muet-ok : deja mort, c'est le but
                pass
        racine.kill()
        print("[campagne] pilote Playwright %s tue (fermeture sans reponse)" % proc.pid, flush=True)
    except Exception as exc:  # noqa: BLE001 - dit, le rapport s'ecrit quand meme
        print("[campagne] pilote NON tue (%s: %s)" % (type(exc).__name__, exc), flush=True)


class Garde:
    """Echeance de la passe, position courante et premiere interruption."""

    def __init__(self, echeance: float, plafond_s: float, marqueur=None):
        self.echeance = echeance
        self.plafond_s = plafond_s
        self.marqueur = marqueur
        self.phase, self.route = "lancement", None
        self.interruption = None
        self.figees: list = []  # routes perdues seules (budget restant au moment du gel)

    def reprendre(self) -> bool:
        """Apres une page figee coupee par le plafond PAR APPEL, seule SA route est perdue : True, on continue.
        False si c'est le budget restant qui a coupe (ou s'il est epuise) : la passe s'arrete."""
        if not (self.interruption or {}).get("par_plafond") or time.time() >= self.echeance:
            return False
        self.figees.append(self.interruption)
        self.interruption = None
        return True

    def marquer(self, phase: str, route: str | None = None) -> None:
        """Ecrit AVANT chaque unite : si le processus est tue, on sait ou il etait."""
        self.phase, self.route = phase, route
        if self.marqueur is None:
            return
        try:
            self.marqueur.write_text(json.dumps({"phase": phase, "route": route, "ts": time.time()}),
                                     encoding="utf-8")
        except OSError as exc:
            print("[campagne] marqueur %s non ecrit (%s)" % (self.marqueur, exc), flush=True)

    def interrompre(self, motif: str, par_plafond: bool = False) -> PageFigee:
        if self.interruption is None:
            self.interruption = {"phase": self.phase, "route": self.route, "motif": motif,
                                 "par_plafond": par_plafond}
            print("[campagne] INTERRUPTION phase=%s route=%s : %s" % (self.phase, self.route, motif),
                  flush=True)
        return PageFigee(motif)

    async def borner(self, attente, nom: str):
        restant = self.echeance - time.time()
        if self.interruption is not None or restant <= 0:
            if inspect.iscoroutine(attente):
                attente.close()
            raise self.interrompre("budget global epuise avant `%s`" % nom)
        try:
            return await attendre(attente, min(restant, self.plafond_s))
        except TimeoutError as exc:
            # Un TimeoutError rendu par l'appel lui-meme (Playwright) n'est pas le notre.
            if not str(exc).startswith("attente depassee"):
                raise
            par_plafond = restant > self.plafond_s
            suite = "" if par_plafond else " (borne = budget restant, %.0f s)" % restant
            raise self.interrompre("page figee : `%s` sans reponse%s" % (nom, suite), par_plafond) from None


class Borne:
    """Mandataire : toute coroutine obtenue a travers lui passe par `Garde.borner`."""

    def __init__(self, cible, garde: Garde):
        self._cible = cible
        self._garde = garde

    def __getattr__(self, nom):
        valeur = getattr(self._cible, nom)
        if nom in _SOUS_OBJETS:
            return Borne(valeur, self._garde)
        if not callable(valeur):
            return valeur

        def appel(*args, **kwargs):
            rendu = valeur(*args, **kwargs)
            if inspect.isawaitable(rendu):
                return self._garde.borner(rendu, nom)
            if nom.startswith("get_by_") or nom in _FABRIQUES:
                return Borne(rendu, self._garde)
            return rendu

        return appel


class NavigateurBorne:
    """`async with` autour du navigateur : lancement et fermeture bornes, interruption absorbee.

    Une `PageFigee` sortie du bloc est avalee ICI : les passes s'arretent, la campagne
    continue jusqu'a l'ecriture du rapport partiel. L'attente figee n'est qu'annulee ; le
    processus qui la bloque (le navigateur) est ferme ici juste apres, et son pilote TUE
    s'il ne repond pas. Les deux bornes sont rabattues sur le budget restant.
    """

    # Budget epuise : un navigateur sain garde ce delai pour se fermer proprement avant d'etre tue.
    GRACE_FERMETURE_S = 2.0

    def __init__(self, navigateur, garde: Garde, lancement_s: float, fermeture_s: float, tuer):
        self._nav = navigateur
        self._garde = garde
        self._lancement_s = lancement_s
        self._fermeture_s = fermeture_s
        self._tuer = tuer

    async def __aenter__(self):
        borne = min(self._lancement_s, max(0.0, self._garde.echeance - time.time()))
        try:
            await attendre(self._nav.__aenter__(), borne)
        except TimeoutError as exc:
            self._tuer(self._nav)
            raise RuntimeError("navigateur non lance (phase=%s route=%s) : %s"
                               % (self._garde.phase, self._garde.route, exc)) from None
        return Borne(self._nav, self._garde)

    async def __aexit__(self, type_exc, exc, trace):
        borne = min(self._fermeture_s, max(self.GRACE_FERMETURE_S, self._garde.echeance - time.time()))
        try:
            await attendre(self._nav.__aexit__(None, None, None), borne)
        except TimeoutError:
            print("[campagne] fermeture sans reponse en %.1f s (phase=%s route=%s)"
                  % (borne, self._garde.phase, self._garde.route), flush=True)
            self._tuer(self._nav)
        return isinstance(exc, PageFigee)
