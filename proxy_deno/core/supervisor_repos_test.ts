/**
 * supervisor_repos_test.ts -- budget de repos « intention ou sommeil » (choix owner 23/11).
 *
 * Joue par tests/nr/test_homeostasie_budget_repos_nr.py. Le registre FACTICE passe par le VRAI chargeur
 * (`loadServices`) puis par la decision que le superviseur applique au boot et au reload (`planDeBoot`) :
 *   - essentiel -> running (stopped puis demarre par la vague) ;
 *   - intention declaree ou intention fraiche (`*.wanted`) -> running ;
 *   - sans intention -> NAIT sleeping, marque `repos` (le reveil RAM ne le leve pas, seule une demande) ;
 *   - port dont un eveille a besoin (deps) -> eveille, sauf port a reveil propre (DEP_INTENT : le keeper le rallume) ;
 *   - reveil d'un service : ses deps au repos sont reveillees avec lui.
 * La garde du reveil RAM (`!state.repos`) reste inline dans supervisor.ts (NR test_service_gele_jamais_reveille...).
 */
import { join } from "https://deno.land/std@0.224.0/path/mod.ts";
import { loadServices } from "./service_loader.ts";
import { dormeursDesDeps, echeancesCycliques, type EtatEcheance, planDeBoot, REVEIL_BORNE_MIN_S } from "./supervisor_repos.ts";
import { DEP_INTENT } from "./supervisor_intention.ts";

function verifier(cond: boolean, msg: string): void {
  if (!cond) throw new Error(msg);
}

// ── Reveil a echeance (choix owner 07/12 ~22 h 50) ─────────────────────────────────────────────────────────────
// Angle mort mesure (job_bc3c4f1adf7a, job_0404eaedda18) : 13 organes cycliques (cycle_s declare dans leur pouls)
// naissent `sleeping` motif `sans_intention` et ne se reveillent JAMAIS -- pouls de 240,8 h (rein, SSoTMaintainer,
// PhenomBuffer...). Le superviseur les reveille a l'echeance de leur cycle, UN cycle, puis les rend au sommeil.
const NOW = 2_000_000_000;
function dormeur(name: string, o: Partial<EtatEcheance> = {}): EtatEcheance {
  return {
    name,
    status: "sleeping",
    repos: true,
    sommeilVoulu: false,
    pouls: { cycle_s: 3600, travail_en_cours: false, progres_ts: NOW - 240.8 * 3600 },
    poulsTs_s: NOW - 240.8 * 3600,
    reveilEcheance_s: 0,
    demandeDepuisReveil: false,
    ...o,
  };
}

Deno.test("echeance : un dormeur cyclique en retard est reveille ; heartbeat_max_s depasse = cycle manque", () => {
  const d = echeancesCycliques([dormeur("Rein", { heartbeat_max_s: 7200 })], NOW);
  verifier(d.reveiller.join() === "Rein", `reveiller=${d.reveiller}`);
  verifier(d.cyclesManques.join() === "Rein", `cyclesManques=${d.cyclesManques}`);
  verifier(d.rendormir.length === 0, `rendormir=${d.rendormir}`);
});

Deno.test("echeance : cycle pas encore echu, ou organe non cyclique (cycle_s absent/0) -> rien", () => {
  const frais = dormeur("Frais", { pouls: { cycle_s: 3600, progres_ts: NOW - 600 }, poulsTs_s: NOW - 600 });
  const sansCycle = dormeur("SansCycle", { pouls: { cycle_s: 0, progres_ts: NOW - 99_999 } });
  const d = echeancesCycliques([frais, sansCycle], NOW);
  verifier(d.reveiller.length === 0 && d.cyclesManques.length === 0, JSON.stringify(d));
});

Deno.test("echeance : pouls ILLISIBLE -> abstention (UNKNOWN n'est pas NO), signale", () => {
  const d = echeancesCycliques([dormeur("Muet", { pouls: null, poulsTs_s: null })], NOW);
  verifier(d.reveiller.length === 0, `reveiller=${d.reveiller}`);
  verifier(d.illisibles.join() === "Muet", `illisibles=${d.illisibles}`);
});

Deno.test("echeance : sans progres_ts, l'age se lit sur le ts du pouls", () => {
  const d = echeancesCycliques([dormeur("Ancien", { pouls: { cycle_s: 600 }, poulsTs_s: NOW - 700 })], NOW);
  verifier(d.reveiller.join() === "Ancien", `reveiller=${d.reveiller}`);
});

Deno.test("echeance : un seul reveil a la fois, le plus en retard (age/cycle) d'abord ; aucun si un cycle court", () => {
  const a = dormeur("A", { pouls: { cycle_s: 3600, progres_ts: NOW - 2 * 3600 } });
  const b = dormeur("B", { pouls: { cycle_s: 600, progres_ts: NOW - 6000 } });
  const d = echeancesCycliques([a, b], NOW);
  verifier(d.reveiller.join() === "B", `reveiller=${d.reveiller} (attendu B, retard x10)`);
  const enCours = dormeur("C", { status: "running", repos: false, reveilEcheance_s: NOW - 60,
    pouls: { cycle_s: 600, travail_en_cours: true } });
  const d2 = echeancesCycliques([a, b, enCours], NOW);
  verifier(d2.reveiller.length === 0, `reveiller=${d2.reveiller} alors qu'un cycle a echeance court`);
});

Deno.test("echeance : sommeil voulu, hors repos, ou deja running -> jamais reveille par l'echeance", () => {
  const d = echeancesCycliques([
    dormeur("Voulu", { sommeilVoulu: true }),
    dormeur("Deleste", { repos: false }),
    dormeur("Vivant", { status: "running", repos: false }),
  ], NOW);
  verifier(d.reveiller.length === 0, `reveiller=${d.reveiller}`);
});

Deno.test("echeance : rendormi apres UN cycle (progres_ts posterieur au reveil, plus de travail)", () => {
  const reveil = NOW - 300;
  const fini = dormeur("Fini", { status: "running", repos: false, reveilEcheance_s: reveil,
    pouls: { cycle_s: 3600, travail_en_cours: false, progres_ts: reveil + 120 } });
  const occupe = dormeur("Occupe", { status: "running", repos: false, reveilEcheance_s: reveil,
    pouls: { cycle_s: 3600, travail_en_cours: true, progres_ts: reveil - 99 } });
  const demande = dormeur("Demande", { status: "running", repos: false, reveilEcheance_s: reveil,
    demandeDepuisReveil: true, pouls: { cycle_s: 3600, travail_en_cours: false, progres_ts: reveil + 120 } });
  const d = echeancesCycliques([fini, occupe, demande], NOW);
  verifier(d.rendormir.join() === "Fini", `rendormir=${d.rendormir} (Occupe travaille, Demande a ete demande)`);
});

Deno.test("echeance : sans progres ni travail au-dela de la borne -> rendormi ET cycle manque", () => {
  const reveil = NOW - REVEIL_BORNE_MIN_S - 1;
  const inerte = dormeur("Inerte", { status: "running", repos: false, reveilEcheance_s: reveil,
    pouls: { cycle_s: 3600, travail_en_cours: false, progres_ts: reveil - 99 } });
  const d = echeancesCycliques([inerte], NOW);
  verifier(d.rendormir.join() === "Inerte", `rendormir=${d.rendormir}`);
  verifier(d.cyclesManques.join() === "Inerte", `cyclesManques=${d.cyclesManques}`);
});

Deno.test("echeance : pouls PAS ENCORE LU (undefined, boot) -> ni ILLISIBLE ni reveil (mesure 22:46:33, 2fbb12932)", () => {
  // Au 1er tour, le tier le plus rapide decidait pour les dormeurs des AUTRES tiers, pas encore lus : 19 « ILLISIBLE »
  // journalises une seule fois (donc faux pour toujours), dont NokidoLogRetention au pouls parfaitement lisible.
  const d = echeancesCycliques([dormeur("PasLu", { pouls: undefined, poulsTs_s: null })], NOW);
  verifier(d.illisibles.length === 0 && d.reveiller.length === 0, JSON.stringify(d));
});

Deno.test("echeance : reveille dont le pouls reste illisible -> rendormi a la borne (ne tient pas la place)", () => {
  const reveil = NOW - REVEIL_BORNE_MIN_S - 1;
  const muet = dormeur("MuetEveille", { status: "running", repos: false, reveilEcheance_s: reveil, pouls: null });
  const d = echeancesCycliques([muet], NOW);
  verifier(d.rendormir.join() === "MuetEveille", `rendormir=${d.rendormir}`);
});

Deno.test("echeance : reveil a echeance deleste (sleeping hors repos) -> abandonne, ne bloque pas les suivants", () => {
  const deleste = dormeur("Deleste", { status: "sleeping", repos: false, reveilEcheance_s: NOW - 120 });
  const suivant = dormeur("Suivant");
  const d = echeancesCycliques([deleste, suivant], NOW);
  verifier(d.abandons.join() === "Deleste", `abandons=${d.abandons}`);
  verifier(d.reveiller.join() === "Suivant", `reveiller=${d.reveiller} (le deleste ne tient plus la place)`);
});

const TOML = `
[[service]]
name = "Hub"
wave = 1
cmd = "x"
port = 8766
essential = true

[[service]]
name = "AvecIntention"
intention = "capability:x"
wave = 4
cmd = "x"
deps = [8766, 6333]

[[service]]
name = "Qdrant"
wave = 2
cmd = "x"
port = 6333

[[service]]
name = "Embed"
wave = 2
cmd = "x"
port = 8099

[[service]]
name = "ConsommeEmbed"
intention = "rag:x"
wave = 4
cmd = "x"
deps = [8099]

[[service]]
name = "NokidoTaskExecutorAgy"
wave = 5
cmd = "x"
args = ["tools/forge_task_executor.py", "--agent", "WORKER_CODE"]
deps = [8766]

[[service]]
name = "Hebbian"
wave = 4
cmd = "x"
neverSleep = true

[[service]]
name = "Gele"
disabled = true
wave = 4
cmd = "x"

[[service]]
name = "PoolLlm"
llmPool = true
wave = 3
cmd = "x"
port = 8080

[[service]]
name = "Rerank"
wave = 3
cmd = "x"
port = 8100
`;

function registreFactice() {
  const dir = Deno.makeTempDirSync();
  const p = join(dir, "services.toml");
  Deno.writeTextFileSync(p, TOML);
  const defs = loadServices(p, { ROOT: dir, PROXY_DIR: dir });
  verifier(defs !== null, "le chargeur reel a rendu null sur le registre factice");
  return defs!;
}

Deno.test("boot : essentiel et intention eveilles, sans intention NAIT sleeping (repos)", () => {
  const plan = planDeBoot(registreFactice(), () => null, new Set(Object.keys(DEP_INTENT).map(Number)));
  const d = (n: string) => {
    const x = plan.get(n);
    verifier(x !== undefined, `${n} absent du plan`);
    return x!;
  };
  verifier(d("Hub").statut === "stopped" && !d("Hub").repos, "essentiel : doit demarrer");
  verifier(d("AvecIntention").statut === "stopped" && !d("AvecIntention").repos, "intention declaree : doit demarrer");
  verifier(d("NokidoTaskExecutorAgy").statut === "sleeping" && d("NokidoTaskExecutorAgy").repos,
    "executeur sans intention : doit naitre sleeping au repos");
  verifier(d("Hebbian").statut === "sleeping" && d("Hebbian").repos,
    "neverSleep concerne le delestage RAM, pas le repos : sans intention il dort");
  verifier(!plan.has("Gele"), "un service disabled reste hors des etats (reveil a la demande inchange)");
  verifier(d("PoolLlm").statut === "sleeping" && !d("PoolLlm").repos, "pool LLM : sommeil d'avant, inchange");
  verifier(d("Rerank").statut === "sleeping" && d("Rerank").repos, "reranker sans intention : repos");
});

Deno.test("boot : une dep d'un eveille est eveillee, sauf port a reveil propre (*.wanted)", () => {
  const plan = planDeBoot(registreFactice(), () => null, new Set(Object.keys(DEP_INTENT).map(Number)));
  verifier(plan.get("Qdrant")!.statut === "stopped" && plan.get("Qdrant")!.motif === "dep_de:AvecIntention",
    `Qdrant (dep :6333 d'un eveille) doit demarrer, rendu ${JSON.stringify(plan.get("Qdrant"))}`);
  verifier(plan.get("Embed")!.repos, ":8099 a son reveil propre (embed.wanted) : il reste au repos");
});

Deno.test("boot : une intention fraiche (*.wanted) eveille le service de ce port", () => {
  const plan = planDeBoot(registreFactice(), (port) => (port === 8100 ? "rerank.wanted" : null), new Set());
  verifier(plan.get("Rerank")!.statut === "stopped" && plan.get("Rerank")!.motif === "intention_fraiche:rerank.wanted",
    `rendu ${JSON.stringify(plan.get("Rerank"))}`);
});

Deno.test("reveil d'un service : ses deps au repos sont reveillees avec lui", () => {
  const etats = [
    { name: "Qdrant", port: 6333, status: "sleeping", repos: true },
    { name: "Embed", port: 8099, status: "sleeping", repos: true },
    { name: "Deleste", port: 7000, status: "sleeping", repos: false },
  ];
  const r = dormeursDesDeps([6333, 7000], etats);
  verifier(JSON.stringify(r) === JSON.stringify(["Qdrant"]), `rendu ${JSON.stringify(r)}`);
  verifier(dormeursDesDeps(undefined, etats).length === 0, "sans deps : rien");
});
