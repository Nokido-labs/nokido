/**
 * supervisor_exit.ts — Classification des sorties de processus pour le superviseur.
 *
 * Contrat : config/codes_sortie_organes.json
 * Enquête : docs/enquete_skill_curator_faux_crash.md (2026-10-20)
 *
 * Une sortie d'organe avec le code INSTANCE_DEJA_VIVANTE (75) est une sortie
 * VOLONTAIRE (garde d'instance unique). Ce n'est pas un crash : elle ne doit
 * ni incrémenter quickFailCount, ni déclencher scheduleRestart, ni envoyer le
 * service en quarantaine.
 */

export interface CodesSortie {
  INSTANCE_DEJA_VIVANTE: number;
  // 19/11 : l'organe s'endort parce qu'une PROTHESE (Docker...) est retiree par politique. Dormant, pas mort.
  PROTHESE_RETIREE: number;
  // 18/12 (decision owner) : ressource EXPLICITEMENT absente (binaire introuvable) = erreur PERMANENTE.
  RESSOURCE_ABSENTE: number;
}

export const CODES_SORTIE_DEFAUT: CodesSortie = {
  INSTANCE_DEJA_VIVANTE: 75,
  PROTHESE_RETIREE: 69,
  RESSOURCE_ABSENTE: 72,
};

export type TypeSortie =
  | "instance_deja_vivante"
  | "prothese_retiree"
  | "ressource_absente"
  | "echec_rapide"
  | "sortie";

/** Blocage d'un service sur ressource absente : il ne repart que sur un rearmement explicite. */
export interface Blocage {
  motif: string;
  depuis: string;
}

/**
 * Fonction pure : un service bloque ne demarre que si l'appelant porte un rearmement EXPLICITE
 * (route nommee, journalisee). Aucun chemin automatique (dependance, phase, reveil, echeance) n'en porte.
 */
/**
 * 18/12 (decision owner, NR supervisor_exit_sommeil_test.ts) : ordre de sommeil note par le superviseur JUSTE AVANT
 * d'arreter un processus (pid + generation = lastStartMs du lancement). Une sortie n'est SOMMEIL que si elle vient de
 * CE processus et de CETTE generation : jamais par proximite temporelle ; pid inconnu = pas de preuve.
 */
export interface SommeilOrdonne {
  pid: number | null;
  generation: number;
}

export function sortieDeSommeilOrdonne(
  ordre: SommeilOrdonne | null | undefined,
  pidSortant: number,
  generationSortante: number,
): boolean {
  return !!ordre && ordre.pid !== null && ordre.pid === pidSortant && ordre.generation === generationSortante;
}

export function autoriserDemarrage(bloque: Blocage | null | undefined, rearme: string | undefined): boolean {
  if (!bloque) return true;
  return typeof rearme === "string" && rearme.trim().length > 0;
}

/**
 * Fonction pure classant la sortie d'un processus supervisé.
 */
export function classerSortie(
  code: number | null,
  elapsedMs: number,
  codes: CodesSortie,
  seuilRapideMs: number,
): TypeSortie {
  if (code !== null && code === codes.INSTANCE_DEJA_VIVANTE) {
    return "instance_deja_vivante";
  }
  if (code !== null && code === codes.PROTHESE_RETIREE) {
    return "prothese_retiree";
  }
  if (code !== null && code === codes.RESSOURCE_ABSENTE) {
    return "ressource_absente";
  }
  if (elapsedMs < seuilRapideMs) {
    return "echec_rapide";
  }
  return "sortie";
}

/**
 * Lit le contrat JSON des codes de sortie d'organes.
 * En cas d'erreur de lecture ou de parsing, renvoie la valeur de repli (75)
 * sans jamais lever d'exception pouvant faire échouer le superviseur.
 */
export function chargerCodesSortie(chemin: string): CodesSortie {
  try {
    const raw = Deno.readTextFileSync(chemin);
    const parsed = JSON.parse(raw);
    const val = Number(parsed?.INSTANCE_DEJA_VIVANTE);
    const prothese = Number(parsed?.PROTHESE_RETIREE);
    const absente = Number(parsed?.RESSOURCE_ABSENTE);
    if (Number.isInteger(val)) {
      return {
        INSTANCE_DEJA_VIVANTE: val,
        PROTHESE_RETIREE: Number.isInteger(prothese) ? prothese : CODES_SORTIE_DEFAUT.PROTHESE_RETIREE,
        RESSOURCE_ABSENTE: Number.isInteger(absente) ? absente : CODES_SORTIE_DEFAUT.RESSOURCE_ABSENTE,
      };
    }
  } catch {
    // Repli silencieux et robuste sur le contrat par défaut
  }
  return { ...CODES_SORTIE_DEFAUT };
}
