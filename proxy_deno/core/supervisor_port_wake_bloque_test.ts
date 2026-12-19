// NR 18/12 -- defaut trouve par le banc de redemarrage reel (tools/forge_banc_superviseur_cycle_vie.py) :
// POST /supervisor/wake sur un service BLOQUE (ressource absente) repondait 200 sans rien lancer, faute de quoi
// SERVICE_REARMED n'etait jamais ecrit. La branche wake convertissait "blocked" en "stopped", que decisionWake ne
// demarre pas. Un wake explicite d'un service bloque EST un rearmement : il doit demarrer (startService persiste
// SERVICE_REARMED avant de lever le blocage).
import { assertEquals } from "jsr:@std/assert@1";
import { decisionWake } from "./supervisor_port.ts";

Deno.test("wake : un service blocked demarre (rearmement explicite)", () => {
  assertEquals(decisionWake("blocked", null).demarrer, true);
});

Deno.test("wake : stopped et running ne changent pas (aucun elargissement)", () => {
  assertEquals(decisionWake("stopped", null).demarrer, false);
  assertEquals(decisionWake("running", 123).demarrer, false);
  assertEquals(decisionWake("sleeping", null).demarrer, true);
});
