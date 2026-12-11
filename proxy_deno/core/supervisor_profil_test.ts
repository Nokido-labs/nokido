/**
 * supervisor_profil_test.ts -- Profil allege `services.light.toml` (Section D, 2026-11-26).
 *
 * Joue par `tests/nr/test_profil_leger_noyau_seul_nr.py`. Verifie contre le VRAI chargeur
 * (`service_loader.ts`), les VRAIS registres (`services.light.toml` et `services.toml`) et la VRAIE
 * decision de boot (`supervisor_repos.ts`) :
 *   1. resolution du profil (defaut = full, NOKIDO_PROFILE / LAFORGE_PROFILE / --profile=light) ;
 *   2. `services.light.toml` ne charge que le noyau (NokidoMCP + NokidoSSoTMaintainer), sans prewarm dense ;
 *   3. en profil `light`, `planDeBoot` ne demarre QUE le noyau (meme face au registre complet `services.toml`) ;
 *   4. coexistence : en profil `full` (defaut), l'organisme complet reste inchange ;
 *   5. a la demande : `chercherServiceCatalogue` retrouve tout service hors noyau dans `services.toml`.
 */
import { fromFileUrl } from "https://deno.land/std@0.224.0/path/mod.ts";
import {
  chercherServiceCatalogue,
  defaultTomlPath,
  lightTomlPath,
  loadServices,
  resoudreProfil,
  resoudreVars,
  tomlPathPourProfil,
} from "./service_loader.ts";
import { NOYAU_PROFIL_LEGER, planDeBoot } from "./supervisor_repos.ts";
import { DEP_INTENT } from "./supervisor_intention.ts";

const ROOT = fromFileUrl(new URL("../../", import.meta.url)).replace(/[\\/]$/, "");
const PROXY_DIR = fromFileUrl(new URL("../", import.meta.url)).replace(/[\\/]$/, "");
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

  // Coexistence : en profil full (defaut), l'organisme complet garde ses essentiels et intentions.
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

  // En profil full, pas de repli implicite : on ne cherche que dans le registre actif.
  let appels = 0;
  const horsActif = chercherServiceCatalogue("NokidoOllama", light, "full", () => {
    appels++;
    return chargerComplet();
  });
  verifier(horsActif === null && appels === 0, "en profil full, chercherServiceCatalogue ne relit pas d'autre fichier");
});
