// NR 18/12 (decision owner, mesure job_c4637da8c7a1 sur 7 jours) : le tier relancait 50 fois un service AVANT son
// heartbeat_max_s declare (45 fois NokidoDeportEmbed : battement apres la vague, puis pause de 3600 s = tue a chaque
// cycle). Choix owner : seuil = max(tier, declare) -- supprime les relances prematurees, n'en AJOUTE aucune (les 12
// cas ou le declare relancerait plus tot restent en observation). L'interrupteur HEARTBEAT_MAX_S_ENFORCE=1 garde
// son sens d'avant (seuil declare strict).
import { assertEquals } from "jsr:@std/assert@1";
import { seuilRelanceBattement } from "./supervisor_respawn.ts";

Deno.test("seuil : un declare plus long que le tier l'emporte (cycle long non tue)", () => {
  assertEquals(seuilRelanceBattement(3600, 10800, false), 10800); // NokidoDeportEmbed
});

Deno.test("seuil : un declare plus court ne relance PAS plus tot (aucune relance ajoutee)", () => {
  assertEquals(seuilRelanceBattement(600, 180, false), 600); // NokidoGraphExplorer reste en observation
});

Deno.test("seuil : sans declaration, le tier seul", () => {
  assertEquals(seuilRelanceBattement(3600, undefined, false), 3600);
  assertEquals(seuilRelanceBattement(3600, 0, false), 3600);
});

Deno.test("seuil : interrupteur HEARTBEAT_MAX_S_ENFORCE = declare strict (comportement d'avant conserve)", () => {
  assertEquals(seuilRelanceBattement(600, 180, true), 180);
  assertEquals(seuilRelanceBattement(3600, 10800, true), 10800);
  assertEquals(seuilRelanceBattement(3600, undefined, true), 3600);
});
