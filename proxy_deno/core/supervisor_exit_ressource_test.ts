// NR 18/12 (decision owner) : une ressource EXPLICITEMENT absente (binaire introuvable) n'est pas une
// panne transitoire. Mesure 17/12 : NokidoOpenAITunnel relance 118 fois, exit 2 en 0 s, binaire absent.
// Contrat : config/codes_sortie_organes.json. Ce qui ne change PAS : tout autre code garde la relance.
import { autoriserDemarrage, chargerCodesSortie, classerSortie, CODES_SORTIE_DEFAUT } from "./supervisor_exit.ts";
import { fromFileUrl, join } from "https://deno.land/std@0.224.0/path/mod.ts";

const CONTRAT = join(fromFileUrl(new URL(".", import.meta.url)), "..", "..", "config", "codes_sortie_organes.json");
const SEUIL = 30_000;

function verifier(cond: boolean, msg: string) {
  if (!cond) throw new Error(msg);
}

Deno.test("contrat : RESSOURCE_ABSENTE = 72 lu dans le VRAI fichier", () => {
  const c = chargerCodesSortie(CONTRAT);
  verifier(c.RESSOURCE_ABSENTE === 72, `Attendu 72, recu ${c.RESSOURCE_ABSENTE}`);
});

Deno.test("contrat : repli RESSOURCE_ABSENTE = 72 si fichier absent", () => {
  const c = chargerCodesSortie("Z:/n_existe_pas/codes.json");
  verifier(c.RESSOURCE_ABSENTE === 72, `Attendu repli 72, recu ${c.RESSOURCE_ABSENTE}`);
  verifier(CODES_SORTIE_DEFAUT.RESSOURCE_ABSENTE === 72, "defaut 72");
});

Deno.test("classerSortie : 72 = ressource_absente, rapide ou lente", () => {
  const c = chargerCodesSortie(CONTRAT);
  verifier(classerSortie(72, 0, c, SEUIL) === "ressource_absente", "72 rapide");
  verifier(classerSortie(72, 999_999, c, SEUIL) === "ressource_absente", "72 lente");
});

Deno.test("classerSortie : transitoires et inconnus gardent la relance", () => {
  const c = chargerCodesSortie(CONTRAT);
  verifier(classerSortie(2, 0, c, SEUIL) === "echec_rapide", "2 rapide = echec_rapide");
  verifier(classerSortie(1, 999_999, c, SEUIL) === "sortie", "1 lente = sortie");
  for (const code of [null, 0, 1, 2, 127, 255, -1]) {
    const t = classerSortie(code, 0, c, SEUIL);
    verifier(t !== "ressource_absente", `code ${code} classe a tort ${t}`);
  }
  verifier(classerSortie(75, 0, c, SEUIL) === "instance_deja_vivante", "75 inchange");
  verifier(classerSortie(69, 0, c, SEUIL) === "prothese_retiree", "69 inchange");
});

Deno.test("autoriserDemarrage : bloque = refus sauf rearmement explicite", () => {
  verifier(autoriserDemarrage(null, undefined) === true, "non bloque : demarre");
  const b = { motif: "ressource_absente", depuis: "2026-12-18 00:00:00" };
  verifier(autoriserDemarrage(b, undefined) === false, "bloque sans rearmement : refus");
  verifier(autoriserDemarrage(b, "") === false, "rearmement vide : refus");
  verifier(autoriserDemarrage(b, "POST /supervisor/wake/X") === true, "rearmement explicite : demarre");
});
