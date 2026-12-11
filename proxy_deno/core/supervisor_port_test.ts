// NR 08/12 : ports, pids et horloge FACTICES -- aucun processus, aucun socket reel.
import { attendreLiberationPort, decisionWake, reverifierPort } from "./supervisor_port.ts";

function egal(a: unknown, b: unknown) {
  if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${JSON.stringify(a)} != ${JSON.stringify(b)}`);
}

/** Port tenu jusqu'a `libreAMs` ; `pid(t)` = detenteur lu a l'instant t (null = illisible). */
function monde(libreAMs: number, pid: (t: number) => number | null) {
  let t = 0;
  return {
    maintenant: () => t,
    dormir: (ms: number) => {
      t += ms;
      return Promise.resolve();
    },
    estOuvert: () => Promise.resolve(t < libreAMs),
    detenteur: () => Promise.resolve(t < libreAMs ? pid(t) : null),
  };
}

Deno.test("port tenu 3 s par l'ancien pid puis libere -> libre", async () => {
  const m = monde(3000, () => 111);
  egal(await attendreLiberationPort(m, [111], 15_000), { issue: "libre" });
  egal(m.maintenant() >= 3000 && m.maintenant() < 4000, true);
});

Deno.test("detenteur illisible pendant la fermeture -> on attend", async () => {
  egal(await attendreLiberationPort(monde(3000, () => null), [111], 15_000), { issue: "libre" });
});

Deno.test("pid etranger -> rendu tout de suite avec son pid", async () => {
  const m = monde(60_000, () => 999);
  egal(await attendreLiberationPort(m, [111, 222], 15_000), { issue: "etranger", pid: 999 });
  egal(m.maintenant(), 0);
});

Deno.test("ancien pid qui ne lache pas -> borne respectee", async () => {
  const m = monde(60_000, () => 222);
  egal(await attendreLiberationPort(m, [111, 222], 15_000), { issue: "tenu" });
  egal(m.maintenant(), 15_000);
});

Deno.test("port tenu a la borne, detenteur jamais lu -> illisible", async () => {
  egal(await attendreLiberationPort(monde(60_000, () => null), [111], 15_000), { issue: "illisible" });
});

Deno.test("re-verification : libre des que le port se libere", async () => {
  egal(await reverifierPort(monde(12_000, () => null), () => false, 5000, 10), "libre");
});

Deno.test("re-verification bornee, et annulee si le service a change d'etat", async () => {
  const m = monde(1e9, () => null);
  egal(await reverifierPort(m, () => false, 5000, 4), "epuise");
  egal(m.maintenant(), 20_000);
  egal(await reverifierPort(monde(0, () => null), () => true, 5000, 4), "annule");
});

Deno.test("wake : degraded sans pid demarre ; degraded avec pid refuse avec motif", () => {
  egal(decisionWake("degraded", null).demarrer, true);
  egal(decisionWake("sleeping", null).demarrer, true);
  egal(decisionWake("quarantine", null).demarrer, true);
  const d = decisionWake("degraded", 42);
  egal(d.demarrer, false);
  egal((d.motif ?? "").includes("42"), true);
  egal(decisionWake("running", 42), { demarrer: false });
});
