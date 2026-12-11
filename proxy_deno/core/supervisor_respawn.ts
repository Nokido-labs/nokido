/**
 * supervisor_respawn.ts — Decision PURE : respawn ou sommeil d'un organe mort silencieusement.
 *
 * NR : proxy_deno/core/supervisor_respawn_test.ts
 *
 * Un organe A LA DEMANDE (disabled) mort sans intention fraiche ni demande
 * explicite recente (/service/start, /wake) dort ; sinon respawn.
 * Aucun acces disque : tout arrive en parametres.
 */
export function decideRespawn(
  disabled: boolean,
  intention: string | null,
  demarreSurDemandeIlYaMs: number | null,
  ttlMs: number,
): "sleep" | "respawn" {
  if (!disabled) return "respawn";
  if (intention) return "respawn";
  if (demarreSurDemandeIlYaMs !== null && demarreSurDemandeIlYaMs < ttlMs) return "respawn";
  return "sleep";
}

/**
 * 05/12 (NR supervisor_disabled_frais_test.ts) : `disabled` relu du REGISTRE a la sortie d'un service -- le registre
 * lisible prime sur la definition en memoire (chargee au demarrage du superviseur) ; illisible ou service absent :
 * la memoire, jamais une valeur inventee.
 */
export function disabledCourant(frais: { disabled?: boolean } | null | undefined, memoire: boolean): boolean {
  if (frais === null || frais === undefined) return memoire;
  return !!frais.disabled;
}
