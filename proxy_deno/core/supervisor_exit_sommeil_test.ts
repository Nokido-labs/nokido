// NR 18/12 (decision owner) -- mesure : chaque « NokidoLlamaEmbed: exited code=1 » suivait de 0,2 s un « Sleeping
// NokidoLlamaEmbed » ordonne par le superviseur (arret force = code 1). La sortie se lisait comme une panne. Exigence
// owner : la classification SOMMEIL repose sur un lien CAUSAL (meme PID, meme generation, ordre de sommeil explicite),
// jamais sur la proximite temporelle ; un exit spontane reste une panne ; l'exit d'un autre processus ou d'une autre
// generation n'est pas absorbe.
import { assertEquals } from "jsr:@std/assert@1";
import { sortieDeSommeilOrdonne } from "./supervisor_exit.ts";

const GEN = 1_797_550_000_000;

Deno.test("sommeil : sortie du processus endormi, meme generation = SOMMEIL", () => {
  assertEquals(sortieDeSommeilOrdonne({ pid: 20048, generation: GEN }, 20048, GEN), true);
});

Deno.test("sommeil : exit spontane sans ordre de sommeil = PAS sommeil (reste une panne)", () => {
  assertEquals(sortieDeSommeilOrdonne(null, 20048, GEN), false);
  assertEquals(sortieDeSommeilOrdonne(undefined, 20048, GEN), false);
});

Deno.test("sommeil : autre processus = PAS absorbe", () => {
  assertEquals(sortieDeSommeilOrdonne({ pid: 11336, generation: GEN }, 20048, GEN), false);
});

Deno.test("sommeil : autre generation (meme PID recycle) = PAS absorbe", () => {
  assertEquals(sortieDeSommeilOrdonne({ pid: 20048, generation: GEN - 3_440_000 }, 20048, GEN), false);
});

Deno.test("sommeil : PID de l'ordre inconnu = pas de preuve, PAS sommeil", () => {
  assertEquals(sortieDeSommeilOrdonne({ pid: null, generation: GEN }, 20048, GEN), false);
});
