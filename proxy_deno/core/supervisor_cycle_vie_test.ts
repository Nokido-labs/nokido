// NR 18/12 (decisions owner) : le blocage d'un service survit au superviseur par des EVENEMENTS DE CYCLE DE VIE
// ecrits dans sandbox/supervisor_ordres.jsonl, distincts des ordres HTTP (une commande recue n'est pas une transition).
import {
  evenementBloque,
  evenementRearme,
  evenementResolution,
  rejouerLignes,
  SCHEMA_CYCLE,
  serialiser,
} from "./supervisor_cycle_vie.ts";

function verifier(cond: boolean, msg: string) {
  if (!cond) throw new Error(msg);
}
const ORDRE = (chemin: string) =>
  JSON.stringify({ ts: "2026-12-18T00:00:00Z", methode: "POST", chemin, agent_declare: "X", secret_presente: "supervisor" });
const B = (svc: string, seq: number) => serialiser(evenementBloque(svc, seq, "2026-12-18T00:00:00Z", "RESOURCE_UNAVAILABLE", "exit:72"));
const R = (svc: string, seq: number, leve: number) =>
  serialiser(evenementRearme(svc, seq, "2026-12-18T00:01:00Z", "POST /supervisor/wake", "OWNER", leve));

Deno.test("format : champs obligatoires, schema en tete de ligne", () => {
  const l = B("S", 1);
  verifier(l.startsWith(`{"schema":"${SCHEMA_CYCLE}"`), "schema en premier : " + l.slice(0, 60));
  const o = JSON.parse(l);
  for (const k of ["schema", "event", "service", "sequence", "ts", "reason", "source"]) verifier(k in o, "champ " + k);
  const r = JSON.parse(R("S", 2, 1));
  for (const k of ["route", "agent_declare", "leve_sequence"]) verifier(k in r, "rearme : champ " + k);
});

Deno.test("rejeu : journal sans evenement = OK, rien de bloque", () => {
  const e = rejouerLignes([ORDRE("/supervisor/wake/S"), ORDRE("/supervisor/service/start/S")], true);
  verifier(e.etat === "OK" && e.bloques.size === 0, JSON.stringify(e));
});

Deno.test("rejeu : bloque restaure ; une commande HTTP de demarrage ne leve rien", () => {
  const e = rejouerLignes([B("S", 1), ORDRE("/supervisor/service/start/S")], true);
  verifier(e.etat === "OK" && e.bloques.has("S"), "S reste bloque");
  verifier(e.derniereSequence === 1, "sequence 1");
});

Deno.test("rejeu : dernier etat PAR SERVICE (rearme leve S, pas T)", () => {
  const e = rejouerLignes([B("S", 1), B("T", 2), R("S", 3, 1)], true);
  verifier(!e.bloques.has("S") && e.bloques.has("T") && e.etat === "OK", JSON.stringify([...e.bloques.keys()]));
  const e2 = rejouerLignes([B("S", 1), R("S", 2, 1), B("S", 3)], true);
  verifier(e2.bloques.get("S")?.sequence === 3, "re-bloque apres rearmement");
});

Deno.test("rejeu : rearmement qui ne leve pas le bon blocage = service incertain (PARTIEL)", () => {
  const e = rejouerLignes([B("S", 1), R("S", 2, 99)], true);
  verifier(e.etat === "PARTIEL" && e.bloques.get("S")?.motif === "REPLAY_UNCERTAIN", JSON.stringify(e));
});

Deno.test("rejeu : rearmement explicite sans blocage (suspension globale) = neutre", () => {
  const e = rejouerLignes([serialiser(evenementRearme("S", 1, "t", "POST /supervisor/wake", "OWNER", null))], true);
  verifier(e.etat === "OK" && !e.bloques.has("S"), JSON.stringify(e));
  const e2 = rejouerLignes([serialiser(evenementRearme("S", 1, "t", "POST /supervisor/wake", "OWNER", 7))], true);
  verifier(e2.etat === "PARTIEL", "leve 7 sans blocage = incertain");
});

Deno.test("corruption : ordre HTTP mal forme ignore et signale", () => {
  const e = rejouerLignes([B("S", 1), '{"ts":"2026-12-18T00:00:00Z","methode":"PO', ORDRE("/x")], true);
  verifier(e.etat === "OK" && e.bloques.has("S") && e.anomalies.length === 1, JSON.stringify(e));
});

Deno.test("corruption : evenement illisible, service identifiable = ce service seul retenu", () => {
  const e = rejouerLignes([`{"schema":"${SCHEMA_CYCLE}","event":"SERVICE_BLOCKED","service":"T","seq`], false);
  verifier(e.etat === "PARTIEL" && e.bloques.get("T")?.motif === "REPLAY_UNCERTAIN", JSON.stringify(e));
});

Deno.test("corruption : evenement illisible sans service = ILLISIBLE", () => {
  const e = rejouerLignes([`{"schema":"${SCHEMA_CYCLE}","event":"SERV`], false);
  verifier(e.etat === "ILLISIBLE", JSON.stringify(e));
});

Deno.test("ligne finale coupee : prefixe ambigu = ILLISIBLE, prefixe d'ordre = ignoree", () => {
  verifier(rejouerLignes([B("S", 1), '{"'], false).etat === "ILLISIBLE", "prefixe ambigu");
  verifier(rejouerLignes([B("S", 1), '{"ts":"2026'], false).etat === "OK", "prefixe d'ordre HTTP");
});

Deno.test("integrite : trou de sequence = ILLISIBLE (evenement perdu, service inconnu)", () => {
  verifier(rejouerLignes([B("S", 1), B("T", 3)], true).etat === "ILLISIBLE", "trou 1 -> 3");
});

Deno.test("resolution explicite : leve l'ILLISIBLE anterieur, garde les blocages prouves", () => {
  const res = serialiser(evenementResolution(3, "2026-12-18T00:02:00Z", "POST /supervisor/blocages/resoudre", "OWNER"));
  const e = rejouerLignes([B("S", 1), `{"schema":"${SCHEMA_CYCLE}","event":"SERV`, res], true);
  verifier(e.etat === "OK" && e.bloques.has("S"), JSON.stringify(e));
});
