/**
 * supervisor_repos.ts — Budget de repos « intention ou sommeil » (choix owner 23/11). Decisions PURES.
 *
 * NR : proxy_deno/core/supervisor_repos_test.ts (joue par tests/nr/test_homeostasie_budget_repos_nr.py)
 *
 * Mesure job_4c4861316a22 (23/11, boot propre 12 h 00) : 74 services lances, 50 SANS intention, RAM au repos 79 %.
 * La regulation endormait, le BOOT reveillait tout. Un organe sans demande DORT ; il se reveille sur intention.
 *   - essentiel, intention declaree (services.toml) ou intention fraiche (`*.wanted`) : il demarre ;
 *   - un port dont un eveille a besoin (deps) est eveille avec lui, sauf port a reveil propre (DEP_INTENT : le
 *     demandeur pose `*.wanted`, le keeper rallume -- voie existante, on ne la double pas) ;
 *   - le reste NAIT `sleeping`, marque `repos` : le reveil RAM ne le leve pas (ce n'est pas lui qui l'a endormi),
 *     seule une demande (/service/start, wake, restart, assignation d'une tache, dep d'un reveille).
 * Le pool LLM garde son sommeil d'avant (reveil par /llm/activate). Aucun acces disque : tout arrive en parametres.
 */

export interface DefRepos {
  name: string;
  essential?: boolean;
  intention?: string;
  port?: number;
  deps?: number[];
  llmPool?: boolean;
  disabled?: boolean;
}

export interface DecisionBoot {
  statut: "stopped" | "sleeping";
  repos: boolean;
  motif: string;
}

export type ProfilBoot = "full" | "light";

/**
 * Noyau resident du profil allege (Section D, 2026-11-26) :
 * - NokidoMCP (hub MCP :8766 + tableau noir in-process, repond en < 2 s) ;
 * - NokidoSSoTMaintainer (maintien SSoT, stdlib pur).
 * Tout le reste dort (`repos: true`) ou demarre a la demande.
 */
export const NOYAU_PROFIL_LEGER: ReadonlySet<string> = new Set([
  "NokidoMCP",
  "NokidoSSoTMaintainer",
]);

export function planDeBoot(
  defs: DefRepos[],
  intentionFraiche: (port: number | undefined) => string | null,
  portsAReveilPropre: Set<number>,
  profil: ProfilBoot = "full",
  noyauLeger: ReadonlySet<string> = NOYAU_PROFIL_LEGER,
): Map<string, DecisionBoot> {
  const actifs = defs.filter((d) => !d.disabled);
  const plan = new Map<string, DecisionBoot>();
  for (const d of actifs) {
    if (d.llmPool) {
      plan.set(d.name, { statut: "sleeping", repos: false, motif: "pool_llm" });
      continue;
    }
    if (profil === "light") {
      if (noyauLeger.has(d.name)) {
        plan.set(d.name, {
          statut: "stopped",
          repos: false,
          motif: d.essential ? "essentiel" : "noyau_profil_leger",
        });
      } else {
        plan.set(d.name, { statut: "sleeping", repos: true, motif: "profil_leger_a_la_demande" });
      }
      continue;
    }
    const fraiche = intentionFraiche(d.port);
    const motif = d.essential
      ? "essentiel"
      : d.intention
      ? `intention:${d.intention}`
      : fraiche
      ? `intention_fraiche:${fraiche}`
      : null;
    plan.set(
      d.name,
      motif ? { statut: "stopped", repos: false, motif } : { statut: "sleeping", repos: true, motif: "sans_intention" },
    );
  }
  // Fermeture : ce dont un eveille a besoin est eveille (point fixe, borne par le nombre de services).
  let change = true;
  while (change) {
    change = false;
    for (const d of actifs) {
      if (plan.get(d.name)!.statut !== "stopped") continue;
      for (const port of d.deps ?? []) {
        if (portsAReveilPropre.has(port)) continue;
        for (const o of actifs) {
          const po = plan.get(o.name)!;
          if (o.port === port && po.repos) {
            plan.set(o.name, { statut: "stopped", repos: false, motif: `dep_de:${d.name}` });
            change = true;
          }
        }
      }
    }
  }
  return plan;
}

// ── REVEIL A ECHEANCE (choix owner 07/12 ~22 h 50) ──────────────────────────────────────────────────────────────
// Angle mort mesure (job_bc3c4f1adf7a, job_0404eaedda18) : un organe CYCLIQUE (cycle_s publie dans son pouls par
// forge_heartbeat.Cadence) sans essential/intention nait `sleeping` motif `sans_intention` et ne se reveille JAMAIS :
// 13 organes, pouls de 240,8 h (rein NokidoLogRetention, SSoTMaintainer, PhenomBuffer...). Le budget de repos du
// 23/11 reste : le superviseur reveille le dormeur a l'echeance de son cycle, UN cycle, puis le rend au sommeil.
//   - echeance = now - progres_ts (dernier cycle acheve) >= cycle_s ; sans progres_ts, l'age du pouls ;
//   - un seul reveil a echeance a la fois (budget RAM), le plus en retard (age/cycle_s) d'abord ;
//   - pouls ILLISIBLE -> abstention signalee (UNKNOWN n'est pas NO) ; cycle_s absent ou 0 -> pas cyclique ;
//   - rendormi quand un progres_ts posterieur au reveil est publie et que `travail_en_cours` est faux, ou, sans
//     travail declare, apres la borne (alors cycle manque) ; une DEMANDE survenue depuis le reveil le garde eveille ;
//   - cycle manque : dormeur dont l'age depasse son heartbeat_max_s declare (alerte, plus de silence).
// Decision PURE et synchrone : la boucle du superviseur n'attend rien ici (lecon d68661d4d, boucle figee le 12/09).

/** Borne (s) d'un reveil a echeance sans progres ni travail declare : au-dela, rendu au sommeil, cycle manque. */
export const REVEIL_BORNE_MIN_S = 900;

export interface EtatEcheance {
  name: string;
  status: string;
  repos: boolean;
  /** Sommeil voulu non echu (POST /supervisor/sleep) : jamais leve par l'echeance. */
  sommeilVoulu: boolean;
  /** Charge brute du dernier pouls : null = ILLISIBLE ou absent ; undefined = PAS ENCORE LU (boot) -> aucune decision.
   *  Mesure 22:46:33 (2fbb12932) : confondus, 19 dormeurs pas encore lus sortaient « ILLISIBLE » une fois pour toutes. */
  pouls: Record<string, unknown> | null | undefined;
  /** ts effectif du dernier pouls (s), null = ILLISIBLE. */
  poulsTs_s: number | null;
  heartbeat_max_s?: number;
  /** Instant (s) du reveil par l'echeance ; 0 = pas reveille par elle. */
  reveilEcheance_s: number;
  /** Une demande (/service/start, wake) est arrivee depuis le reveil : elle prend le relais. */
  demandeDepuisReveil: boolean;
}

export interface DecisionEcheance {
  reveiller: string[];
  rendormir: string[];
  cyclesManques: string[];
  illisibles: string[];
  /** Reveil a echeance interrompu par autre chose (delestage, quarantaine) : a rendre au repos. */
  abandons: string[];
}

function _num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

export function echeancesCycliques(etats: EtatEcheance[], now_s: number, maxSimultanes = 1): DecisionEcheance {
  const d: DecisionEcheance = { reveiller: [], rendormir: [], cyclesManques: [], illisibles: [], abandons: [] };
  let enCours = 0;
  for (const e of etats) {
    if (e.reveilEcheance_s <= 0) continue;
    if (e.status === "sleeping" || e.status === "quarantine") {
      d.abandons.push(e.name);
      continue;
    }
    enCours++;
    if (e.demandeDepuisReveil || e.status !== "running") continue;
    // Pouls pas encore lu ou illisible : pas de progres prouve ; la borne le rend quand meme au sommeil, sinon il
    // tiendrait pour toujours la place du reveil suivant.
    if (e.pouls?.travail_en_cours === true) continue;
    const progres = e.pouls ? _num(e.pouls.progres_ts) : null;
    if (progres !== null && progres > e.reveilEcheance_s) {
      d.rendormir.push(e.name);
    } else if (now_s - e.reveilEcheance_s >= Math.max(e.heartbeat_max_s ?? 0, REVEIL_BORNE_MIN_S)) {
      d.rendormir.push(e.name);
      d.cyclesManques.push(e.name);
    }
  }
  const dus: { name: string; retard: number }[] = [];
  for (const e of etats) {
    if (e.reveilEcheance_s > 0 || e.status !== "sleeping" || !e.repos || e.sommeilVoulu) continue;
    if (e.pouls === undefined) continue; // pas encore observe : ni ILLISIBLE ni reveil
    if (!e.pouls) {
      d.illisibles.push(e.name);
      continue;
    }
    const cycle = _num(e.pouls.cycle_s);
    if (cycle === null || cycle <= 0) continue;
    const ref = _num(e.pouls.progres_ts) ?? e.poulsTs_s;
    if (ref === null) {
      d.illisibles.push(e.name);
      continue;
    }
    const age = now_s - ref;
    if (e.heartbeat_max_s && age >= e.heartbeat_max_s) d.cyclesManques.push(e.name);
    if (age >= cycle) dus.push({ name: e.name, retard: age / cycle });
  }
  dus.sort((a, b) => b.retard - a.retard);
  d.reveiller = dus.slice(0, Math.max(0, maxSimultanes - enCours)).map((x) => x.name);
  return d;
}

/** Dormeurs au repos qui portent un port dont `deps` a besoin : reveilles avec le service demande. */
export function dormeursDesDeps(
  deps: number[] | undefined,
  etats: Iterable<{ name: string; port?: number; status: string; repos?: boolean }>,
): string[] {
  if (!deps?.length) return [];
  const voulus = new Set(deps);
  const out: string[] = [];
  for (const e of etats) {
    if (e.repos && e.status === "sleeping" && e.port !== undefined && voulus.has(e.port)) out.push(e.name);
  }
  return out;
}
