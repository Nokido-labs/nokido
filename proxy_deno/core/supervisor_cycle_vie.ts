/**
 * supervisor_cycle_vie.ts — evenements de CYCLE DE VIE des services, persistes dans le journal des ordres
 * (sandbox/supervisor_ordres.jsonl) et REJOUES au boot (decisions owner 18/12).
 *
 * Distinction fondatrice : une ligne d'ordre HTTP dit qu'une DEMANDE a ete recue (apres auth, avant traitement) ;
 * elle ne prouve aucune transition. Seuls les evenements `supervisor.lifecycle.v1` font etat.
 *
 * Rejeu : integral, en flux, dernier etat PAR SERVICE. Corruption traitee par perimetre :
 *  - ordre HTTP mal forme (prefixe `{"ts"`) -> ignore, signale ;
 *  - evenement illisible dont le service est identifiable -> CE service retenu (REPLAY_UNCERTAIN) : PARTIEL ;
 *  - evenement illisible sans service, prefixe ambigu, trou de sequence -> ILLISIBLE (perimetre non borne).
 * Un evenement REPLAY_RESOLVED (route explicite) leve l'ILLISIBLE et les incertitudes anterieures ; les blocages
 * PROUVES restent. Serialisation : `schema` toujours en tete, ce qui rend une ligne coupee classable.
 */

export const SCHEMA_CYCLE = "supervisor.lifecycle.v1";
const PREFIXE_CYCLE = `{"schema":"${SCHEMA_CYCLE}"`;
const PREFIXE_ORDRE = `{"ts":`;

export type TypeEvenement = "SERVICE_BLOCKED" | "SERVICE_REARMED" | "REPLAY_RESOLVED";

export interface EvenementCycle {
  schema: string;
  event: TypeEvenement;
  service: string;
  sequence: number;
  ts: string;
  reason?: string;
  source?: string;
  route?: string;
  agent_declare?: string;
  leve_sequence?: number | null;
}

export interface BlocageRejoue {
  motif: string;
  depuis: string;
  sequence: number;
}

export type EtatBlocages = "OK" | "PARTIEL" | "ILLISIBLE";

export interface EtatRejeu {
  etat: EtatBlocages;
  bloques: Map<string, BlocageRejoue>;
  anomalies: string[];
  derniereSequence: number;
}

export function evenementBloque(service: string, sequence: number, ts: string, reason: string, source: string): EvenementCycle {
  return { schema: SCHEMA_CYCLE, event: "SERVICE_BLOCKED", service, sequence, ts, reason, source };
}

export function evenementRearme(
  service: string,
  sequence: number,
  ts: string,
  route: string,
  agent: string,
  leveSequence: number | null,
): EvenementCycle {
  return {
    schema: SCHEMA_CYCLE,
    event: "SERVICE_REARMED",
    service,
    sequence,
    ts,
    route,
    agent_declare: agent,
    leve_sequence: leveSequence,
  };
}

export function evenementResolution(sequence: number, ts: string, route: string, agent: string): EvenementCycle {
  return { schema: SCHEMA_CYCLE, event: "REPLAY_RESOLVED", service: "*", sequence, ts, route, agent_declare: agent };
}

/** Une ligne JSON, `schema` en tete (JSON.stringify respecte l'ordre d'insertion des cles). */
export function serialiser(e: EvenementCycle): string {
  return JSON.stringify(e);
}

function serviceDansTexte(texte: string): string | null {
  const m = texte.match(/"service"\s*:\s*"([^"\\]+)"/);
  return m && m[1] !== "*" ? m[1] : null;
}

/** La ligne (coupee) pourrait-elle etre le debut d'un evenement de cycle de vie ? */
function peutEtreCycle(l: string): boolean {
  return l.startsWith(PREFIXE_CYCLE) || PREFIXE_CYCLE.startsWith(l);
}

function estPrefixeOrdre(l: string): boolean {
  return l.startsWith(PREFIXE_ORDRE) && !PREFIXE_CYCLE.startsWith(l);
}

/** Rejeu sur un tableau ou tout iterable (tests, petits journaux). Le boot utilise `nouveauRejeu` en flux. */
export function rejouerLignes(lignes: Iterable<string>, finSansCoupure: boolean): EtatRejeu {
  const r = nouveauRejeu();
  for (const l of lignes) r.pousser(l);
  return r.terminer(finSansCoupure);
}

/**
 * Rejeu EN FLUX a memoire bornee : seule la ligne courante est retenue en attente (pour savoir si elle est la
 * DERNIERE, donc peut-etre coupee). Memoire = blocages + anomalies, jamais le journal.
 */
export function nouveauRejeu(): { pousser: (ligne: string) => void; terminer: (finSansCoupure: boolean) => EtatRejeu } {
  const bloques = new Map<string, BlocageRejoue>();
  const anomalies: string[] = [];
  let illisible = false;
  let derniere = 0;
  let enAttente: string | null = null;
  let numero = 0;
  const incertain = (svc: string, motif: string) => {
    anomalies.push(`${svc}: ${motif}`);
    bloques.set(svc, { motif: "REPLAY_UNCERTAIN", depuis: "rejeu", sequence: derniere });
  };
  const traiter = (brute: string, i: number, derniereLigne: boolean, finSansCoupure: boolean) => {
    const l = brute.trim();
    if (!l) return;
    let o: unknown;
    try {
      o = JSON.parse(l);
    } catch {
      if (estPrefixeOrdre(l)) {
        anomalies.push(`ordre HTTP illisible l.${i + 1}${derniereLigne && !finSansCoupure ? " (ligne finale coupee)" : ""}`);
        return;
      }
      if (peutEtreCycle(l) || l.includes(SCHEMA_CYCLE)) {
        const svc = serviceDansTexte(l);
        if (svc) incertain(svc, `evenement illisible l.${i + 1}`);
        else {
          illisible = true;
          anomalies.push(`evenement illisible sans service l.${i + 1}`);
        }
        return;
      }
      illisible = true;
      anomalies.push(`ligne non classable l.${i + 1}`);
      return;
    }
    if (!o || typeof o !== "object" || (o as { schema?: unknown }).schema !== SCHEMA_CYCLE) return; // ordre HTTP
    const e = o as EvenementCycle;
    const svc = typeof e.service === "string" && e.service ? e.service : null;
    if (!Number.isInteger(e.sequence) || typeof e.ts !== "string") {
      if (svc && svc !== "*") incertain(svc, `evenement incomplet l.${i + 1}`);
      else {
        illisible = true;
        anomalies.push(`evenement incomplet sans service l.${i + 1}`);
      }
      return;
    }
    if (e.sequence !== derniere + 1) {
      if (e.sequence <= derniere && svc && svc !== "*") {
        incertain(svc, `sequence ${e.sequence} non croissante l.${i + 1}`);
        return;
      }
      illisible = true; // trou : un evenement d'un service inconnu a ete perdu
      anomalies.push(`trou de sequence ${derniere} -> ${e.sequence} l.${i + 1}`);
    }
    derniere = Math.max(derniere, e.sequence);
    if (e.event === "REPLAY_RESOLVED") {
      illisible = false;
      for (const [s, b] of [...bloques]) if (b.motif === "REPLAY_UNCERTAIN") bloques.delete(s);
      anomalies.push(`resolution explicite l.${i + 1} (${e.route ?? "?"})`);
      return;
    }
    if (!svc || svc === "*") {
      illisible = true;
      anomalies.push(`evenement sans service l.${i + 1}`);
      return;
    }
    if (e.event === "SERVICE_BLOCKED") {
      bloques.set(svc, { motif: e.reason ?? "RESOURCE_UNAVAILABLE", depuis: e.ts, sequence: e.sequence });
    } else if (e.event === "SERVICE_REARMED") {
      const b = bloques.get(svc);
      if (b && b.motif !== "REPLAY_UNCERTAIN" && e.leve_sequence === b.sequence) bloques.delete(svc);
      else if (b && b.motif === "REPLAY_UNCERTAIN" && e.leve_sequence === null) bloques.delete(svc);
      else if (!b && e.leve_sequence === null) return; // rearmement explicite sous suspension globale : sans blocage
      else incertain(svc, `rearmement l.${i + 1} sans blocage correspondant (leve ${e.leve_sequence})`);
    } else {
      incertain(svc, `evenement inconnu ${String(e.event)} l.${i + 1}`);
    }
  };
  return {
    pousser(ligne: string) {
      if (enAttente !== null) traiter(enAttente, numero - 1, false, true);
      enAttente = ligne;
      numero++;
    },
    terminer(finSansCoupure: boolean): EtatRejeu {
      if (enAttente !== null) traiter(enAttente, numero - 1, true, finSansCoupure);
      enAttente = null;
      const partiel = [...bloques.values()].some((b) => b.motif === "REPLAY_UNCERTAIN");
      return { etat: illisible ? "ILLISIBLE" : partiel ? "PARTIEL" : "OK", bloques, anomalies, derniereSequence: derniere };
    },
  };
}
