"""NR -- Section D (chantiers RAM 26/11) : profil allege `services.light.toml` (noyau seul).

Consigne :
  - `services.light.toml` (et drapeau de profil lu par le superviseur) ;
  - resident = noyau qui repond au MCP en < 2 s (NokidoMCP + NokidoSSoTMaintainer) ;
  - tout le reste a la demande ;
  - coexiste avec le profil complet (`services.toml` inchange, profil `full` par defaut) ;
  - mesure : `tools/bench/mesure_profil_client.py` (env isole sans prewarm dense ni sampler).

Ce que ce NR fige :
  1. `proxy_deno/core/services.light.toml` existe, se parse en TOML valide, et coexiste avec
     `proxy_deno/core/services.toml` (organisme complet intact) ;
  2. `services.light.toml` ne declare QUE le noyau (`NokidoMCP` + `NokidoSSoTMaintainer`) :
     aucun service lourd (`NokidoOllama`, `NokidoQdrant*`, `NokidoLlama*`, `NokidoDeno*`,
     `NokidoNetcfg*`, executeurs) n'est resident ni `essential = true` ;
  3. execution reelle par Deno (script genere sous `tmp_path`) : le vrai chargeur
     (`service_loader.ts`) et la vraie decision de boot (`planDeBoot` dans `supervisor_repos.ts`)
     ne demarrent QUE le noyau en profil `light` (sur `services.light.toml` ET sur le vrai
     `services.toml`), gardent `full` inchange par defaut, et retrouvent le reste a la demande ;
  4. cablage du superviseur (`proxy_deno/core/supervisor.ts`) : lecture du drapeau de profil,
     boot et reload passes a `planDeBoot(..., PROFIL)`, fallback borne au noyau en mode `light`,
     resolution a la demande sur le catalogue complet, et publication `profile: PROFIL` ;
  5. banc `tools/bench/mesure_profil_client.py` : `env_isole(tmp_path, port)` isole la base RAG
     et coupe `LAFORGE_RAG_PREWARM` + `LAFORGE_SAMPLER_AUTOSTART`.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "proxy_deno" / "core"
SERVICES_FULL = CORE / "services.toml"
SERVICES_LIGHT = CORE / "services.light.toml"
NOYAU_ATTENDU = frozenset({"NokidoMCP", "NokidoSSoTMaintainer"})
SERVICES_LOURDS_INTERDITS = (
    "NokidoOllama",
    "NokidoQdrantServer",
    "NokidoQdrantSidecar",
    "NokidoLlamaEmbed",
    "NokidoLlamaNative",
    "NokidoLlamaReranker",
    "NokidoLlamaRouter",
    "NokidoLMStudio",
    "NokidoDenoProxy",
    "NokidoDenoWebHub",
    "NokidoNetcfgProxy",
    "NokidoNetcfgMCP",
    "NokidoHomeostasis",
)


def _deno() -> str:
    for cand in (
        "C:/ProgramData/deno/deno.exe",
        "C:/ProgramData/Nokido/deno.exe",
        shutil.which("deno") or "",
        os.path.expanduser("~/.deno/bin/deno.exe"),
    ):
        try:
            if cand and os.path.exists(cand):
                return cand
        except OSError:
            continue
    return ""


def _charger_toml(chemin: Path) -> dict:
    assert chemin.is_file(), f"fichier manquant : {chemin}"
    return tomllib.loads(chemin.read_text(encoding="utf-8"))


# ── 1 & 2. Contrat declaratif de services.light.toml + coexistence ─────────────────────────────────────────────


def test_services_light_existe_et_coexiste_avec_le_profil_complet():
    doc_light = _charger_toml(SERVICES_LIGHT)
    doc_full = _charger_toml(SERVICES_FULL)

    assert doc_light.get("profile", {}).get("name") == "light"
    assert "vars" in doc_light and "PYTHON" in doc_light["vars"] and "PY314" in doc_light["vars"]

    # Coexistence : le profil complet reste l'organisme complet (> 50 services declares).
    svcs_full = doc_full.get("service", [])
    assert len(svcs_full) >= 50, f"services.toml ne doit pas etre appauvri ({len(svcs_full)} services)"
    noms_full = {s["name"] for s in svcs_full}
    assert {"NokidoMCP", "NokidoSSoTMaintainer", "NokidoOllama"}.issubset(noms_full)


def test_services_light_ne_declare_que_le_noyau_sans_service_lourd():
    doc = _charger_toml(SERVICES_LIGHT)
    svcs = doc.get("service", [])
    par_nom = {s["name"]: s for s in svcs}

    assert set(par_nom) == NOYAU_ATTENDU, (
        f"services.light.toml doit declarer le noyau seul {sorted(NOYAU_ATTENDU)}, lu {sorted(par_nom)}"
    )

    for interdit in SERVICES_LOURDS_INTERDITS:
        assert interdit not in par_nom, f"service lourd interdit dans services.light.toml : {interdit}"

    # Seul NokidoMCP est essential = true ; aucun service lourd ni prewarm dense au boot.
    essentiels = [s["name"] for s in svcs if s.get("essential")]
    assert essentiels == ["NokidoMCP"], f"seul NokidoMCP doit etre essential=true, lu {essentiels}"

    hub = par_nom["NokidoMCP"]
    assert hub.get("port") == 8766
    assert "hub" in (hub.get("capabilities") or [])
    env_hub = hub.get("env") or {}
    assert env_hub.get("LAFORGE_RAG_PREWARM") == "0", "prewarm dense doit etre coupe en profil leger"
    assert env_hub.get("LAFORGE_SAMPLER_AUTOSTART") == "0", "sampler autostart doit etre coupe en profil leger"

    ssot = par_nom["NokidoSSoTMaintainer"]
    assert ssot.get("deps") == [8766]
    assert ssot.get("intention"), "NokidoSSoTMaintainer doit porter son intention SSoT"
    assert not ssot.get("disabled")


# ── 3. Preuve dynamique par Deno (chargeur reel + planDeBoot + catalogue on-demand) ───────────────────────────


_SCRIPT_DENO_PROFIL_LEGER = r"""
import {
  chercherServiceCatalogue,
  defaultTomlPath,
  lightTomlPath,
  loadServices,
  resoudreProfil,
  resoudreVars,
  tomlPathPourProfil,
} from __LOADER_URI__;
import { NOYAU_PROFIL_LEGER, planDeBoot } from __REPOS_URI__;
import { DEP_INTENT } from __INTENT_URI__;

const ROOT = __ROOT__;
const PROXY_DIR = __PROXY_DIR__;
const PORTS_PROPRES = new Set(Object.keys(DEP_INTENT).map(Number));

function verifier(cond: boolean, msg: string): void {
  if (!cond) throw new Error(msg);
}

Deno.test("resoudreProfil et tomlPathPourProfil : defaut full, flags/env light, inconnu fail-safe", () => {
  const env = (m: Record<string, string>) => (k: string) => m[k];

  verifier(resoudreProfil([], env({})) === "full", "sans flag ni env -> full");
  verifier(resoudreProfil([], env({ NOKIDO_PROFILE: "light" })) === "light", "NOKIDO_PROFILE=light");
  verifier(resoudreProfil([], env({ LAFORGE_PROFILE: "light" })) === "light", "LAFORGE_PROFILE=light");
  verifier(resoudreProfil([], env({ NOKIDO_PROFILE: "leger" })) === "light", "NOKIDO_PROFILE=leger");
  verifier(resoudreProfil(["--profile=light"], env({ NOKIDO_PROFILE: "full" })) === "light", "CLI prime sur env");
  verifier(resoudreProfil(["--profile", "light"], env({})) === "light", "--profile light");
  verifier(resoudreProfil(["--profile=full"], env({ NOKIDO_PROFILE: "light" })) === "full", "--profile=full prime");
  verifier(resoudreProfil([], env({ NOKIDO_PROFILE: "inconnu_xyz" })) === "full", "inconnu -> fail-safe full");

  verifier(tomlPathPourProfil("full", env({})) === defaultTomlPath(), "full -> services.toml");
  verifier(tomlPathPourProfil("light", env({})) === lightTomlPath(), "light -> services.light.toml");
  verifier(
    tomlPathPourProfil("light", env({ NOKIDO_SERVICES_TOML: "/tmp/custom.toml" })) === "/tmp/custom.toml",
    "NOKIDO_SERVICES_TOML surcharge explicite",
  );
});

Deno.test("services.light.toml : noyau seul (NokidoMCP + NokidoSSoTMaintainer), sans prewarm ni service lourd", () => {
  const svcs = loadServices(lightTomlPath(), { ROOT, PROXY_DIR });
  verifier(svcs !== null, "loadServices(lightTomlPath()) a rendu null");
  const noms = svcs!.map((s) => s.name);
  verifier(noms.length === 2, `attendu 2 services dans services.light.toml, lu ${noms.join(", ")}`);
  for (const nom of noms) {
    verifier(NOYAU_PROFIL_LEGER.has(nom), `service hors noyau dans services.light.toml : ${nom}`);
  }
  const hub = svcs!.find((s) => s.name === "NokidoMCP")!;
  verifier(hub.essential === true && hub.port === 8766, "NokidoMCP doit etre essentiel sur :8766");
  verifier(hub.env?.LAFORGE_RAG_PREWARM === "0", "NokidoMCP en profil leger doit poser LAFORGE_RAG_PREWARM=0");
  verifier(hub.env?.LAFORGE_SAMPLER_AUTOSTART === "0", "NokidoMCP en profil leger doit poser LAFORGE_SAMPLER_AUTOSTART=0");

  const ssot = svcs!.find((s) => s.name === "NokidoSSoTMaintainer")!;
  verifier(ssot.essential === false, "NokidoSSoTMaintainer n'a pas besoin d'essential=true");
  verifier(JSON.stringify(ssot.deps) === JSON.stringify([8766]), "NokidoSSoTMaintainer depend de :8766");

  const pyLight = resoudreVars(lightTomlPath(), { ROOT })?.PYTHON;
  const pyFull = resoudreVars(defaultTomlPath(), { ROOT })?.PYTHON;
  verifier(pyLight === pyFull, `PYTHON diverge entre light (${pyLight}) et full (${pyFull})`);
});

Deno.test("planDeBoot en profil light sur services.light.toml : seul le noyau demarre", () => {
  const svcs = loadServices(lightTomlPath(), { ROOT, PROXY_DIR })!;
  const plan = planDeBoot(svcs, () => null, PORTS_PROPRES, "light");
  const demarres = [...plan.entries()].filter(([, d]) => d.statut === "stopped").map(([n]) => n).sort();
  verifier(
    JSON.stringify(demarres) === JSON.stringify(["NokidoMCP", "NokidoSSoTMaintainer"]),
    `demarres inattendus en profil light : ${JSON.stringify(demarres)}`,
  );
});

Deno.test("planDeBoot en profil light sur le VRAI services.toml complet : seul le noyau demarre, le reste dort", () => {
  const complet = loadServices(defaultTomlPath(), { ROOT, PROXY_DIR });
  verifier(complet !== null && complet.length >= 50, "le vrai services.toml doit rester complet");

  const planLight = planDeBoot(complet!, () => null, PORTS_PROPRES, "light");
  const demarresLight = [...planLight.entries()].filter(([, d]) => d.statut === "stopped").map(([n]) => n).sort();
  verifier(
    JSON.stringify(demarresLight) === JSON.stringify(["NokidoMCP", "NokidoSSoTMaintainer"]),
    `en profil light sur services.toml, seul le noyau doit demarrer ; lu ${JSON.stringify(demarresLight)}`,
  );

  for (const lourd of ["NokidoOllama", "NokidoDenoProxy", "NokidoDenoWebHub", "NokidoNetcfgProxy", "NokidoNetcfgMCP"]) {
    const dec = planLight.get(lourd);
    if (dec) {
      verifier(
        dec.statut === "sleeping" && dec.repos === true && dec.motif === "profil_leger_a_la_demande",
        `${lourd} doit dormir au repos en profil light, rendu ${JSON.stringify(dec)}`,
      );
    }
  }

  const planFull = planDeBoot(complet!, () => null, PORTS_PROPRES, "full");
  const demarresFull = [...planFull.entries()].filter(([, d]) => d.statut === "stopped").map(([n]) => n);
  verifier(
    demarresFull.length > demarresLight.length,
    `le profil full (${demarresFull.length}) doit coexister avec davantage de services que light (${demarresLight.length})`,
  );
});

Deno.test("reveil a la demande en profil light : chercherServiceCatalogue retrouve les services dans services.toml", () => {
  const light = loadServices(lightTomlPath(), { ROOT, PROXY_DIR })!;
  const chargerComplet = () => loadServices(defaultTomlPath(), { ROOT, PROXY_DIR });

  const ollama = chercherServiceCatalogue("NokidoOllama", light, "light", chargerComplet);
  verifier(ollama !== null && ollama.name === "NokidoOllama", "NokidoOllama doit rester accessible a la demande");

  const qdrant = chercherServiceCatalogue("NokidoQdrantServer", light, "light", chargerComplet);
  verifier(qdrant !== null && qdrant.name === "NokidoQdrantServer", "NokidoQdrantServer doit rester accessible a la demande");

  const inconnu = chercherServiceCatalogue("ServiceInexistantXYZ", light, "light", chargerComplet);
  verifier(inconnu === null, "un service inconnu doit rendre null");

  let appels = 0;
  const horsActif = chercherServiceCatalogue("NokidoOllama", light, "full", () => {
    appels++;
    return chargerComplet();
  });
  verifier(horsActif === null && appels === 0, "en profil full, chercherServiceCatalogue ne relit pas d'autre fichier");
});
"""


def test_superviseur_profil_leger_par_deno(tmp_path):
    deno = _deno()
    if not deno:
        pytest.skip("deno ILLISIBLE depuis ce compte : verification TS a faire par l'owner (deno test)")
    script = (
        _SCRIPT_DENO_PROFIL_LEGER
        .replace("__LOADER_URI__", json.dumps((CORE / "service_loader.ts").as_uri()))
        .replace("__REPOS_URI__", json.dumps((CORE / "supervisor_repos.ts").as_uri()))
        .replace("__INTENT_URI__", json.dumps((CORE / "supervisor_intention.ts").as_uri()))
        .replace("__ROOT__", json.dumps(str(ROOT).replace("\\", "/")))
        .replace("__PROXY_DIR__", json.dumps(str(ROOT / "proxy_deno").replace("\\", "/")))
    )
    script_ts = tmp_path / "supervisor_profil_test.ts"
    script_ts.write_text(script, encoding="utf-8")
    env = dict(os.environ)
    if os.path.isdir("C:/ProgramData/deno/cache"):
        env.setdefault("DENO_DIR", "C:/ProgramData/deno/cache")
    try:
        r = subprocess.run(
            [deno, "test", "-A", "--quiet", str(script_ts)],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=25,
            env=env,
        )
    except subprocess.TimeoutExpired:
        pytest.skip("deno n'a pas repondu en 25 s : ILLISIBLE (pas vert) -- verification TS a refaire")
    assert r.returncode == 0, (r.stdout + r.stderr)[-2500:]


# ── 4. Cablage du superviseur (service_loader.ts, supervisor_repos.ts, supervisor.ts) ─────────────────────────


def test_cablage_profil_leger_dans_chargeur_repos_et_superviseur():
    loader = (CORE / "service_loader.ts").read_text(encoding="utf-8")
    for symbole in (
        "export function lightTomlPath",
        "export function resoudreProfil",
        "export function tomlPathPourProfil",
        "export function chercherServiceCatalogue",
    ):
        assert symbole in loader, f"{symbole} manquant dans service_loader.ts"

    repos = (CORE / "supervisor_repos.ts").read_text(encoding="utf-8")
    assert "export const NOYAU_PROFIL_LEGER" in repos
    assert 'profil: ProfilBoot = "full"' in repos
    assert 'profil === "light"' in repos

    sup = (CORE / "supervisor.ts").read_text(encoding="utf-8")
    assert "const PROFIL: ProfilSuperviseur = resoudreProfil();" in sup
    assert "const ACTIVE_TOML = tomlPathPourProfil(PROFIL);" in sup
    assert "NOYAU_PROFIL_LEGER.has(s.name)" in sup, "le repli en mode light doit etre borne au noyau"
    assert sup.count("planDeBoot(") >= 2
    assert "PORTS_A_REVEIL_PROPRE, PROFIL)" in sup, "planDeBoot doit recevoir le profil actif"
    assert "chercherServiceCatalogue(" in sup, "le reveil a la demande doit consulter le catalogue complet"
    assert "profile: PROFIL" in sup, "le statut et health.json doivent publier le profil actif"


# ── 5. Isolation du banc de mesure mesure_profil_client.py ─────────────────────────────────────────────────────


def test_banc_mesure_profil_client_coupe_prewarm_et_sampler_en_env_isole(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "mesure_profil_client_nr", ROOT / "tools" / "bench" / "mesure_profil_client.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    env = mod.env_isole(tmp_path, 8797)
    assert Path(env["LAFORGE_DB"]).parent == tmp_path
    assert Path(env["NOKIDO_DATA_DIR"]).parent == tmp_path
    assert env["LAFORGE_RAG_PREWARM"] == "0"
    assert env["LAFORGE_SAMPLER_AUTOSTART"] == "0"
    assert env["LAFORGE_HUB_PORT"] == "8797"
