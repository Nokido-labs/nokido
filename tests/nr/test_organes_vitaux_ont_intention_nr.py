"""NR 25/11 nuit (choix owner « intention pour les 5 ») : la regle de boot du superviseur (supervisor_repos.planDeBoot,
owner 23/11) fait naitre `sleeping` tout service sans `essential` ni `intention` ; neverSleep ne l'en exempte pas
(il concerne le delestage RAM). Mesure 25/11 20 h 30 : Homeostasis, OrganPulse, Coagulation, LlamaKeeper et
ServiceCrashWatcher dormaient depuis le boot de 10 h 01 -- dont le guetteur des morts de services. Ces cinq organes
DECLARENT une intention : ils naissent eveilles, et hook_integrity_check (ecarts_schema) signale leur pouls perime."""
import tomllib
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
VITAUX = ("NokidoHomeostasis", "NokidoOrganPulse", "NokidoCoagulation", "NokidoLlamaKeeper", "NokidoServiceCrashWatcher")


def test_cinq_organes_vitaux_declarent_une_intention():
    services = tomllib.loads((RACINE / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8"))["service"]
    par_nom = {s.get("name"): s for s in services}
    manquants = [n for n in VITAUX if not str((par_nom.get(n) or {}).get("intention") or "").strip()]
    assert not manquants, "organes vitaux sans intention (naitront sleeping au boot) : %s" % manquants
    assert all(par_nom[n].get("disabled") is not True for n in VITAUX)
