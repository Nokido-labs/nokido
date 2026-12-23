/**
 * service_loader.ts — load the declarative service registry (services.toml)
 * for the Nokido supervisor.
 *
 * Step 1 of the portable-supervisor migration (docs/portable_supervisor_plan.md).
 * loadServices() returns the ServiceDef[] parsed from services.toml, or null
 * on ANY error so the supervisor can fall back to its in-code array — editing
 * services.toml therefore cannot brick the boot path.
 *
 * Self-test:  deno run --allow-read proxy_deno/core/service_loader.ts
 */

// 2026-10-12 : GHSA-crjp-8r9q-2j9r (pollution de prototype, @std/toml <= 1.0.8, corrige en 1.0.9) -- deno.land/std
// s'est fige en 0.224.0, la suite vit sur JSR. Equivalence des deux parseurs mesuree sur services.toml et vars.local.
import { parse } from "jsr:@std/toml@1.0.11";
import { dirname, fromFileUrl } from "https://deno.land/std@0.224.0/path/mod.ts";

export interface ServiceDef {
  name: string;
  wave: number;
  cmd: string;
  args: string[];
  cwd: string;
  env?: Record<string, string>;
  deps?: number[];
  port?: number;
  essential: boolean;
  disabled?: boolean;
  type?: "process" | "provider";
  startCmd?: string[];
  stopCmd?: string[];
  llmPool?: boolean;
  neverSleep?: boolean;
  /**
   * Route the service through forge_runas_launcher.py instead of spawning the
   * cmd directly. Four modes :
   *   - "sandbox-online"  : run as LaForgeSbxOnline (loopback + outbound OK)
   *   - "sandbox-offline" : run as LaForgeSbxOffline (loopback only, no net)
   *   - "interactive"     : run in the active console user session via
   *                         WTSQueryUserToken (needs GUI desktop — Playwright
   *                         Firefox, OAuth browser flows). Caller process
   *                         (supervisor / NSSM) needs SeTcbPrivilege
   *                         (LocalSystem has it by default).
   *   - "trusted"         : run as LaForgeTrusted, the CONFIANCE principal
   *                         already provisioned by forge_sandbox_setup.py
   *                         (SEC-COF-016) ; creds absent/unreadable -> the
   *                         launcher REFUSES, never falls back to a sandbox
   *                         account nor interactive.
   * All modes wrap the child in a Job Object with KILL_ON_JOB_CLOSE so a
   * supervisor restart cleans up children deterministically.
   */
  runAs?: "sandbox-online" | "sandbox-offline" | "interactive" | "trusted";
  /**
   * Path (relative to ROOT) to a JSON heartbeat file the service writes.
   * Thresholds depend on heartbeat_tier (default "normal"). Convention
   * JSON: {service, ts, iter, stats, health}. See docs/heartbeat_schema.md.
   */
  heartbeat?: string;
  /**
   * Heartbeat reactivity tier (Phase 6 régulation hydraulique multi-échelle).
   * - "fast"   poll 5s,  degraded 30s,  restart 90s   (services critiques RT)
   * - "normal" poll 30s, degraded 300s, restart 600s  (default)
   * - "slow"   poll 60s, degraded 1800s, restart 3600s (long-cycle daemons 6h/12h)
   * Économise des reads pour les loops lents ; durcit la détection pour les RT.
   */
  heartbeat_tier?: "fast" | "normal" | "slow";
  /**
   * Seuil de relance sur pouls perime DECLARE par le service (s). Jusqu'au 27/10 cette cle
   * etait ecrite dans services.toml et lue par PERSONNE : seul le tier comptait (harness worker
   * declare 90 s, relance a 3600 s). Le superviseur l'OBSERVE (journal des ecarts) ; il ne
   * l'applique que si HEARTBEAT_MAX_S_ENFORCE=1 (gate neuf = non bloquant le temps du bruit).
   */
  heartbeat_max_s?: number;
  /**
   * CONTRAT DE SANTE APPLICATIVE (2026-09-11). Chemin HTTP a interroger sur
   * `port` pour savoir si l'APPLICATION repond -- pas seulement si le socket
   * accepte. Sans ce champ, le service est HEALTH_UNKNOWN : un etat DIT, qui
   * ne se range jamais du cote sain.
   *
   * Defaut mesure ce jour-la : NokidoWebHub a tenu :7400 en LISTENING plus de
   * cinq heures avec /health en TIMEOUT, et le superviseur le declarait
   * `running` sur le seul `isPortOpen()`. TRANSPORT_UP n'est pas APPLICATION_UP.
   *
   * Il n'existe AUCUN chemin universel -- mesure du 2026-08-18 :
   *   :7400 /health=200  :7474 /health=401 mais /=200  :7500 /health=404 mais /=200
   * D'ou un chemin PAR SERVICE, jamais une sonde unique imposee a tous.
   */
  health_path?: string;
  /**
   * JOURNAL SANS PIPE (2026-10-01). Service Python lance par tools/forge_logboot.py : il ecrit
   * lui-meme son journal horodate, et le superviseur ne le pipe PAS. Le pool bloquant de Deno est
   * plafonne a 4 x coeurs logiques (16 -> 64) et chaque pipe d'enfant y immobilise un thread :
   * 114 lectures pour 64 threads mesurees, 51 journaux sur 56 livres par paquets. Ignore -- et dit
   * dans le journal du superviseur -- pour une commande non Python.
   */
  logboot?: boolean;
  /**
   * REGISTRE D'IDENTITE ET D'INTENTION (2026-11-08, consigne owner : LE SUPERVISEUR PUBLIE).
   * Chaque service porte son intention et son objectif declares dans services.toml.
   */
  intention?: string;
  objectif?: string;
}

function resolveVars(s: string, vars: Record<string, string>): string {
  return s.replace(/\$\{(\w+)\}/g, (_m, k) => vars[k] ?? `\${${k}}`);
}

/**
 * Load services.toml. `runtimeVars` (e.g. absolute ROOT/PROXY_DIR computed by
 * the supervisor) override the toml [vars] table. Returns null on any failure.
 */
// Cache par empreinte (mtime+taille) — POURQUOI, mesure 2026-07-29.
// `readTextFileSync` + `parse` sur 58 Ko de TOML est SYNCHRONE : ca bloque
// l'event loop Deno ENTIERE. Or le superviseur rappelle loadServices() avant
// CHAQUE wake/restart ("def refreshed from toml before wake"), et le cycle
// circadien en declenche 9 d'affilee. Pendant ces rafales, aucun `await` ne
// progresse : les lectures de heartbeat depassaient 1 s et 22 services sur 26
// restaient `never_read` — un capteur aveugle, donc AUCUNE autoregulation.
// L'intention d'origine (relire le toml pour prendre les editions a chaud) est
// conservee : on garde un statSync (quelques microsecondes) et on ne relit +
// reparse QUE si le fichier a change.
// CHEMINS MACHINE (2026-10-08). Mesure sur VM neuve (Windows, Linux, macOS ; run 37816375828) : 0 des 60 services
// actifs ne tournait, parce que le dist publie `[vars]` avec des chemins generises (`%USERPROFILE%/...`) que rien ne
// developpait (`launch failed -- NotFound`, puis 33 services en attente du hub). `${ROOT}/config/vars.local.toml`,
// ecrit par `nokido-doctor --ecrire-vars` et jamais versionne, porte les chemins de CETTE machine et passe par-dessus
// `[vars]` ; `%NOM%` est developpe depuis l'environnement ; un chemin reste non resolu est DIT au journal au lieu
// d'etre lance a l'aveugle dix fois. Sans le fichier, le poste de reference est inchange.
function _varsLocales(root: string): { vars: Record<string, string>; empreinte: string } {
  const p = `${root}/config/vars.local.toml`;
  try {
    const st = Deno.statSync(p);
    // deno-lint-ignore no-explicit-any
    const doc = parse(Deno.readTextFileSync(p)) as any;
    return { vars: doc.vars ?? {}, empreinte: `${st.mtime?.getTime() ?? 0}:${st.size}` };
  } catch (e) {
    if (e instanceof Deno.errors.NotFound) return { vars: {}, empreinte: "absent" };
    console.error(`[supervisor] ${p} ILLISIBLE (${e}) : chemins machine ignores`);
    return { vars: {}, empreinte: "illisible" };
  }
}

// `%NOKIDO_ROOT%` / `%NOKIDO_WORKSPACE%` (forme generisee du dist pour la racine et le dossier de travail) se
// deduisent de la racine quand l'environnement ne les donne pas (2e mesure VM du 08/10 : un cwd `%NOKIDO_ROOT%`).
function _defautsEnv(root?: string): Record<string, string> {
  return root ? { NOKIDO_ROOT: root, NOKIDO_WORKSPACE: dirname(root) } : {};
}

function _developperEnv(v: string, defauts: Record<string, string> = {}): string {
  return v.replace(/%([A-Za-z_][A-Za-z0-9_]*)%/g, (m, n) => {
    const val = Deno.env.get(n) ?? defauts[n] ?? (n === "USERPROFILE" ? Deno.env.get("HOME") : undefined);
    return val ? val : m;
  });
}

function _fusionner(
  base: Record<string, unknown>,
  locales: Record<string, string>,
  runtimeVars: Record<string, string>,
  defauts: Record<string, string>,
): Record<string, string> {
  const vars: Record<string, string> = {};
  for (const [k, v] of Object.entries({ ...base, ...locales, ...runtimeVars })) {
    vars[k] = _developperEnv(String(v), defauts);
  }
  return vars;
}

/** Les [vars] telles que le chargeur les applique : services.toml, puis config/vars.local.toml, puis les variables
 *  d'execution, `%NOM%` developpe. Le superviseur y prend l'interpreteur de ses lanceurs runAs (2e mesure VM du
 *  08/10 : le litteral du poste de reference faisait echouer les 10 services runAs ailleurs que sur lui).
 *  Rend null si le TOML est illisible : l'appelant garde son repli. */
export function resoudreVars(
  tomlPath: string,
  runtimeVars: Record<string, string> = {},
): Record<string, string> | null {
  try {
    // deno-lint-ignore no-explicit-any
    const doc = parse(Deno.readTextFileSync(tomlPath)) as any;
    const locales = _varsLocales(runtimeVars.ROOT ?? ".").vars;
    return _fusionner(doc.vars ?? {}, locales, runtimeVars, _defautsEnv(runtimeVars.ROOT));
  } catch {
    return null;
  }
}

const _RE_NON_RESOLU = /%[A-Za-z_][A-Za-z0-9_]*%/;
const _RE_ABSOLU = /^([A-Za-z]:[\\/]|\/)/;

// Un chemin absent est prouve par NotFound ; tout autre refus (droits, verrou) laisse le doute : on ne desactive
// rien sur un « je n'ai pas pu regarder » (UNKNOWN n'est pas NO).
function _absent(p: string): boolean {
  try {
    Deno.statSync(p);
    return false;
  } catch (e) {
    return e instanceof Deno.errors.NotFound;
  }
}

// Hors Windows, un executable declare en `.exe` (ecrit pour le poste de reference : caddy, forge_dispatcher) dont le
// fichier est ABSENT (NotFound prouve) se cherche sans l'extension -- mesure 3 de l'organisme sur VM Linux/macOS,
// 2026-10-09. Le `.exe` present reste prefere ; un refus d'acces ne change rien (UNKNOWN n'est pas NO) ; si aucun des
// deux n'existe, le chemin DECLARE est garde pour que l'erreur de lancement le nomme.
export function cmdPortable(
  cmd: string,
  os: string = Deno.build.os,
  absent: (p: string) => boolean = _absent,
): string {
  if (os === "windows" || !/\.exe$/i.test(cmd) || !absent(cmd)) return cmd;
  const sans = cmd.slice(0, -4);
  return absent(sans) ? cmd : sans;
}

const _cacheParFichier = new Map<string, { empreinte: string; services: ServiceDef[] }>();

export function loadServices(
  tomlPath: string,
  runtimeVars: Record<string, string> = {},
): ServiceDef[] | null {
  try {
    const _locales = _varsLocales(runtimeVars.ROOT ?? ".");
    const _st = Deno.statSync(tomlPath);
    const _empreinte = [
      tomlPath,
      _st.mtime?.getTime() ?? 0,
      _st.size,
      JSON.stringify(runtimeVars),
      _locales.empreinte,
    ].join("|");
    const _hit = _cacheParFichier.get(tomlPath);
    if (_hit && _empreinte === _hit.empreinte) {
      return _hit.services;
    }
    const raw = Deno.readTextFileSync(tomlPath);
    // deno-lint-ignore no-explicit-any
    const doc = parse(raw) as any;
    const _defauts = _defautsEnv(runtimeVars.ROOT);
    const vars = _fusionner(doc.vars ?? {}, _locales.vars, runtimeVars, _defauts);
    const rv = (x: unknown) => _developperEnv(resolveVars(String(x ?? ""), vars), _defauts);

    const out: ServiceDef[] = [];
    for (const s of (doc.service ?? [])) {
      const svc: ServiceDef = {
        name: String(s.name),
        wave: Number(s.wave),
        cmd: cmdPortable(rv(s.cmd)),
        args: Array.isArray(s.args) ? s.args.map(rv) : [],
        cwd: rv(s.cwd ?? "."),
        essential: Boolean(s.essential),
      };
      if (s.env && typeof s.env === "object") {
        svc.env = {};
        for (const [k, v] of Object.entries(s.env)) svc.env[k] = rv(v);
      }
      // Site utilisateur masque (P1_site_utilisateur_masque_env_certifie_20261021, decision owner 22/10 « par etapes,
      // mesure ») : UNIQUEMENT l'interprete de BASE miniforge (${PYTHON} ; mesure : ONLY_USER = pipx, userpath, aucune
      // version differente -> sans risque). ${PY314} / ${PY312_RYZEN} INCHANGES tant que les paquets ONLY_USER ne
      // sont pas installes dans l'env (cf. rapport etape 2). Choix explicite du TOML (env deja pose / -s) respecte.
      if (
        (String(s.cmd ?? "").trim() === "${PYTHON}" || /(^|[\\/])miniforge3[\\/]python(\.exe)?$/i.test(svc.cmd)) &&
        !svc.args.slice(0, 3).includes("-s")
      ) {
        svc.env = svc.env ?? {};
        if (svc.env.PYTHONNOUSERSITE === undefined) svc.env.PYTHONNOUSERSITE = "1";
      }
      if (Array.isArray(s.deps)) svc.deps = s.deps.map(Number);
      if (s.port != null) svc.port = Number(s.port);
      if (s.disabled) svc.disabled = true;
      // `propre_au_poste` (owner 2026-10-08) : un service propre au poste de reference (son runner CI) ne demarre
      // pas sur une machine ou son dossier ou son executable absolu n'existe pas -- dit, jamais compte en echec.
      if (s.propre_au_poste === true && !svc.disabled) {
        // `poste_temoin` (2026-10-09) : quand ni la commande ni le dossier ne trahissent l'autre machine (un service
        // lance par ${PYTHON} dans ${ROOT}), un chemin propre au poste en tient lieu -- NokidoOpenAITunnel et son
        // tunnel-client sous ${NOKIDO_BIN}.
        const temoins = [svc.cwd, svc.cmd, ...(s.poste_temoin ? [rv(s.poste_temoin)] : [])];
        const manque = temoins.find((p) => _RE_ABSOLU.test(p) && _absent(p));
        if (manque) {
          svc.disabled = true;
          console.error(
            `[supervisor] ${svc.name} : propre au poste de reference (${manque} absent ici) -- non demarre, sans echec`,
          );
        }
      }
      if (s.type === "provider" || s.type === "process") svc.type = s.type;
      if (Array.isArray(s.startCmd)) svc.startCmd = s.startCmd.map(rv);
      if (Array.isArray(s.stopCmd)) svc.stopCmd = s.stopCmd.map(rv);
      if (s.llmPool) svc.llmPool = true;
      if (s.neverSleep) svc.neverSleep = true;
      if (
        s.runAs === "sandbox-online" || s.runAs === "sandbox-offline" ||
        s.runAs === "interactive" || s.runAs === "trusted"
      ) {
        svc.runAs = s.runAs;
      }
      if (typeof s.health_path === "string" && s.health_path.length > 0) {
        svc.health_path = s.health_path;
      }
      if (s.logboot === true) svc.logboot = true;
      if (typeof s.heartbeat === "string" && s.heartbeat.length > 0) {
        svc.heartbeat = rv(s.heartbeat);
      }
      if (
        s.heartbeat_tier === "fast" || s.heartbeat_tier === "normal" ||
        s.heartbeat_tier === "slow"
      ) {
        svc.heartbeat_tier = s.heartbeat_tier;
      }
      if (typeof s.heartbeat_max_s === "number" && Number.isFinite(s.heartbeat_max_s) && s.heartbeat_max_s > 0) {
        svc.heartbeat_max_s = s.heartbeat_max_s;
      }
      if (typeof s.intention === "string" && s.intention.trim().length > 0) {
        svc.intention = s.intention.trim();
      }
      if (typeof s.objectif === "string" && s.objectif.trim().length > 0) {
        svc.objectif = s.objectif.trim();
      }

      if (!svc.name || !Number.isFinite(svc.wave)) {
        throw new Error(`invalid service entry: ${JSON.stringify(s.name)}`);
      }
      if (!svc.cmd && svc.type !== "provider") {
        throw new Error(`service ${svc.name}: empty cmd`);
      }
      out.push(svc);
    }
    if (out.length === 0) throw new Error("no [[service]] entries");
    const _nonResolus = out.filter((s) =>
      !s.disabled && _RE_NON_RESOLU.test([s.cmd, s.cwd ?? "", ...s.args].join(" "))
    );
    if (_nonResolus.length) {
      console.error(
        `[supervisor] chemins NON RESOLUS pour ${_nonResolus.length} service(s) actif(s) : ` +
          _nonResolus.slice(0, 12).map((s) => s.name).join(", ") +
          (_nonResolus.length > 12 ? " ..." : "") +
          " -- `nokido-doctor --ecrire-vars` ecrit les chemins de cette machine (config/vars.local.toml)",
      );
    }
    _cacheParFichier.set(tomlPath, { empreinte: _empreinte, services: out });
    return out;
  } catch (e) {
    console.error(
      `[supervisor] services.toml load failed -> in-code fallback: ${e}`,
    );
    return null;
  }
}

export type ProfilSuperviseur = "full" | "light";

/** Default path: services.toml next to this module (organisme complet, defaut inchange). */
export function defaultTomlPath(): string {
  return fromFileUrl(new URL("./services.toml", import.meta.url));
}

/** Light profile path: services.light.toml next to this module (coexiste avec services.toml). */
export function lightTomlPath(): string {
  return fromFileUrl(new URL("./services.light.toml", import.meta.url));
}

/**
 * Resout le profil du superviseur depuis les arguments CLI (`--profile=light` ou `--profile light`)
 * puis l'environnement (`NOKIDO_PROFILE`, `LAFORGE_PROFILE`). Defaut : `"full"` (organisme complet).
 * Une valeur inconnue replie sur `"full"` (fail-safe) et le DIT au journal.
 */
export function resoudreProfil(
  args: readonly string[] = Deno.args,
  envGet: (k: string) => string | undefined = (k) => Deno.env.get(k),
): ProfilSuperviseur {
  let brut: string | undefined;
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a.startsWith("--profile=")) {
      brut = a.slice("--profile=".length);
      break;
    }
    if (a === "--profile" && i + 1 < args.length) {
      brut = args[i + 1];
      break;
    }
  }
  if (brut === undefined) {
    brut = envGet("NOKIDO_PROFILE") ?? envGet("LAFORGE_PROFILE");
  }
  const norm = (brut ?? "").trim().toLowerCase();
  if (!norm || norm === "full" || norm === "complet") return "full";
  if (norm === "light" || norm === "leger") return "light";
  console.error(`[supervisor] profil inconnu "${brut}" -> repli sur "full"`);
  return "full";
}

/** Chemin TOML actif pour le profil donne (surcharge explicite NOKIDO_SERVICES_TOML / LAFORGE_SERVICES_TOML). */
export function tomlPathPourProfil(
  profil: ProfilSuperviseur,
  envGet: (k: string) => string | undefined = (k) => Deno.env.get(k),
): string {
  const explicite = (envGet("NOKIDO_SERVICES_TOML") ?? envGet("LAFORGE_SERVICES_TOML") ?? "").trim();
  if (explicite) return explicite;
  return profil === "light" ? lightTomlPath() : defaultTomlPath();
}

/**
 * Resolution a la demande d'un service par nom : cherche dans le registre actif, puis en profil
 * allege dans le catalogue complet (`services.toml`) pour que tout le reste reste reveillable
 * a la demande sans etre charge au boot.
 */
export function chercherServiceCatalogue(
  name: string,
  actifs: readonly ServiceDef[],
  profil: ProfilSuperviseur,
  chargerComplet: () => ServiceDef[] | null,
): ServiceDef | null {
  const direct = actifs.find((s) => s.name === name);
  if (direct) return direct;
  if (profil !== "light") return null;
  const complet = chargerComplet();
  return complet?.find((s) => s.name === name) ?? null;
}

// ── self-test ──────────────────────────────────────────────────────────
if (import.meta.main) {
  const svcs = loadServices(defaultTomlPath(), {
    ROOT: ".",
    PROXY_DIR: "./proxy_deno",
  });
  if (!svcs) {
    console.error("FAIL: loader returned null");
    Deno.exit(1);
  }
  console.log(`OK: ${svcs.length} services loaded`);
  for (const s of svcs) {
    const flags = [
      s.disabled ? "disabled" : "",
      s.llmPool ? "llmPool" : "",
      s.type === "provider" ? "provider" : "",
    ].filter(Boolean).join(",");
    console.log(
      `  w${s.wave} ${s.name.padEnd(24)} port=${s.port ?? "-"} ` +
        `${flags}  cmd=${s.cmd.slice(0, 40)}`,
    );
  }
}
