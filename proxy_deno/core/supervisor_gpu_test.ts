/**
 * supervisor_gpu_test.ts — NR 19/11 : la quarantaine GPU ne doit pas endormir l'organe SOLLICITE.
 *
 * Mesure : 40 « GPU quarantine sleep NokidoLlamaEmbed » en 8 h, toutes a tdr=0 et gpu 96-100 % (saturation par
 * l'embedder AU TRAVAIL demande), suivies chacune d'un reveil ~30 s plus tard : oscillation, :8099 instable.
 * L'effort n'est pas la detresse : le TDR (plantage pilote) reste un declencheur immediat.
 *
 * Joue par : deno test -A proxy_deno/core/supervisor_gpu_test.ts
 */
import { epargneQuarantaineGpu } from "./supervisor_gpu.ts";

function verifier(cond: boolean, msg: string): void {
  if (!cond) throw new Error(msg);
}

Deno.test("saturation sans TDR + intention fraiche -> epargne (effort, pas detresse)", () => {
  verifier(epargneQuarantaineGpu(0, "embed.wanted") === true, "l'organe sollicite ne doit pas etre endormi");
});

Deno.test("TDR recent -> jamais d'epargne, meme avec intention fraiche", () => {
  verifier(epargneQuarantaineGpu(1, "embed.wanted") === false, "un plantage pilote prime sur la demande");
});

Deno.test("saturation sans intention -> pas d'epargne (quarantaine comme avant)", () => {
  verifier(epargneQuarantaineGpu(0, null) === false, "sans demande, la saturation reste traitee");
  verifier(epargneQuarantaineGpu(0, "") === false, "intention vide = pas d'intention");
});
