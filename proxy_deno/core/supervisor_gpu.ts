/**
 * supervisor_gpu.ts — Decision pure : la quarantaine GPU epargne-t-elle ce service ?
 *
 * NR : proxy_deno/core/supervisor_gpu_test.ts
 *
 * Mesure 19/11 : 40 « GPU quarantine sleep NokidoLlamaEmbed » en 8 h, toutes a tdr=0 et gpu 96-100 %. La saturation
 * venait de l'embedder lui-meme AU TRAVAIL demande ; chaque quarantaine (SIGTERM) etait suivie d'un reveil a la
 * demande ~30 s plus tard : oscillation, :8099 instable, porte d'import Kaggle en echec.
 *
 * Principe (corps) : l'effort n'est pas la detresse. Un muscle sollicite qui monte a 99 % n'est pas malade ; le
 * plantage du pilote (TDR) l'est. Donc : TDR recent -> quarantaine, toujours ; saturation SANS TDR -> on epargne
 * l'organe dont un consommateur tient l'intention (sandbox/<drapeau>.wanted dans son TTL, lu par _intentionFraiche) ;
 * saturation sans intention -> quarantaine comme avant.
 */
export function epargneQuarantaineGpu(tdrRecent: number, intention: string | null): boolean {
  return tdrRecent < 1 && intention !== null && intention !== "";
}
