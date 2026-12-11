// NR 05/12 soir (owner « intention par drapeau de service ») : le delestage RAM a endormi NokidoWatchAgent en plein
// lot de rattrapage (laforge-master.log 22:25:43 « Sleeping NokidoWatchAgent ») -- les intentions n'etaient lues
// que par PORT, le worker n'en a pas. Un service SANS port declare son drapeau dans SERVICE_INTENT.
import { intentionFraiche, SERVICE_INTENT } from "./supervisor_intention.ts";

function verifier(c: boolean, m: string) {
  if (!c) throw new Error(m);
}

Deno.test("service sans port : intention fraiche par son drapeau de service", () => {
  const root = Deno.makeTempDirSync();
  Deno.mkdirSync(`${root}/sandbox`);
  verifier(SERVICE_INTENT["NokidoWatchAgent"] === "veille.wanted", "drapeau du worker de veille");
  verifier(intentionFraiche(undefined, root, "NokidoWatchAgent") === null, "sans drapeau : aucune intention");
  Deno.writeTextFileSync(`${root}/sandbox/veille.wanted`, "x");
  verifier(intentionFraiche(undefined, root, "NokidoWatchAgent") === "veille.wanted", "drapeau frais : intention");
  verifier(intentionFraiche(undefined, root, "AutreService") === null, "un autre service n'en profite pas");
});

Deno.test("le drapeau de port reste prioritaire et l'appel a deux arguments inchange", () => {
  const root = Deno.makeTempDirSync();
  Deno.mkdirSync(`${root}/sandbox`);
  Deno.writeTextFileSync(`${root}/sandbox/embed.wanted`, "x");
  verifier(intentionFraiche(8099, root) === "embed.wanted", "appel historique (port, root)");
  verifier(intentionFraiche(8099, root, "NokidoWatchAgent") === "embed.wanted", "port d'abord");
});
