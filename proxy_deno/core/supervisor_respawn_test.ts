import { assertEquals } from "https://deno.land/std@0.224.0/assert/mod.ts";
import { decideRespawn } from "./supervisor_respawn.ts";
import { INTENTION_TTL_MS } from "./supervisor_intention.ts";

Deno.test("disabled sans intention ni demande -> sleep", () => {
  assertEquals(decideRespawn(true, null, null, INTENTION_TTL_MS), "sleep");
});
Deno.test("disabled + demande trop ancienne -> sleep", () => {
  assertEquals(decideRespawn(true, null, INTENTION_TTL_MS + 1, INTENTION_TTL_MS), "sleep");
});
Deno.test("disabled + intention -> respawn", () => {
  assertEquals(decideRespawn(true, "embed.wanted", null, INTENTION_TTL_MS), "respawn");
});
Deno.test("disabled + demarre sur demande il y a 60 s -> respawn", () => {
  assertEquals(decideRespawn(true, null, 60_000, INTENTION_TTL_MS), "respawn");
});
Deno.test("non disabled -> respawn", () => {
  assertEquals(decideRespawn(false, null, null, INTENTION_TTL_MS), "respawn");
});
