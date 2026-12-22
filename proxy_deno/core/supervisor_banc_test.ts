// NR 18/12 (decision owner) : banc de redemarrage reel, isole du superviseur vivant.
import { MARQUEUR_BANC, resoudrePortControle, verifierModeBanc } from "./supervisor_banc.ts";

function verifier(cond: boolean, msg: string) {
  if (!cond) throw new Error(msg);
}
function leve(f: () => unknown): boolean {
  try {
    f();
    return false;
  } catch {
    return true;
  }
}

Deno.test("port : absent = 8765 (production inchangee)", () => {
  verifier(resoudrePortControle(undefined, 8765) === 8765, "defaut");
});

Deno.test("port : valide = port demande", () => {
  verifier(resoudrePortControle("18765", 8765) === 18765, "surcharge");
});

Deno.test("port : invalide = arret explicite, jamais de repli sur 8765", () => {
  for (const v of ["", "abc", "0", "70000", "8765.5", " 18765x"]) {
    verifier(leve(() => resoudrePortControle(v, 8765)), `valeur ${JSON.stringify(v)} acceptee a tort`);
  }
});

Deno.test("mode banc : absent = production, aucune exigence", () => {
  verifier(verifierModeBanc(undefined, 8765, () => false).actif === false, "inactif");
});

Deno.test("mode banc : refuse sur le port de production", () => {
  verifier(leve(() => verifierModeBanc("1", 8765, () => true)), "port 8765 accepte a tort");
});

Deno.test("mode banc : refuse sans marqueur de racine de test", () => {
  verifier(leve(() => verifierModeBanc("1", 18765, () => false)), "racine non marquee acceptee a tort");
});

Deno.test("mode banc : actif seulement si port de test ET marqueur", () => {
  verifier(verifierModeBanc("1", 18765, () => true).actif === true, "actif");
  verifier(MARQUEUR_BANC.length > 0, "marqueur nomme");
});

Deno.test("mode banc : valeur autre que 1 = arret explicite", () => {
  verifier(leve(() => verifierModeBanc("oui", 18765, () => true)), "valeur ambigue acceptee");
});
