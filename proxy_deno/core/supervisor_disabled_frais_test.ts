/**
 * NR 05/12 (owner « desactive-le », NokidoTaskExecutorAntigravityGcp) : `disabled = true` commite le 01/12 21:00, mais
 * le superviseur (demarre 01/12 14:04) gardait la definition EN MEMOIRE et relancait l'executeur a chaque sortie
 * (5 fois). Deux trous : (1) la sortie normale relancait SANS decideRespawn (seule la mort silencieuse le consultait) ;
 * (2) la definition n'etait pas relue du registre. Regle : a la sortie, disabled FRAIS du registre (memoire si
 * illisible), puis decideRespawn.
 */
import { assertEquals } from "https://deno.land/std@0.224.0/assert/mod.ts";
import { dirname, fromFileUrl, join } from "https://deno.land/std@0.224.0/path/mod.ts";
import { disabledCourant } from "./supervisor_respawn.ts";

Deno.test("registre lisible : sa valeur prime sur la memoire", () => {
  assertEquals(disabledCourant({ disabled: true }, false), true);
  assertEquals(disabledCourant({ disabled: false }, true), false);
  assertEquals(disabledCourant({}, true), false);
});

Deno.test("registre illisible ou service absent : la memoire, jamais une invention", () => {
  assertEquals(disabledCourant(null, true), true);
  assertEquals(disabledCourant(undefined, false), false);
});

Deno.test("la sortie normale passe par decideRespawn avec disabled frais", () => {
  const src = Deno.readTextFileSync(join(dirname(fromFileUrl(import.meta.url)), "supervisor.ts"));
  const i = src.indexOf("const classification = classerSortie(");
  const fin = src.indexOf("function scheduleRestart", i);
  const sortie = src.slice(i, fin);
  assertEquals(sortie.includes("disabledCourant("), true, "disabled relu du registre a la sortie");
  assertEquals(sortie.includes("decideRespawn("), true, "sortie normale = decideRespawn, plus de relance aveugle");
});
