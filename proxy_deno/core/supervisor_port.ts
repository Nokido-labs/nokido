/**
 * supervisor_port.ts — port en cours de fermeture au restart (08/12, NokidoWebHub :7400).
 *
 * NR : proxy_deno/core/supervisor_port_test.ts
 *
 * Aucune capacite de kill ici : sondes et horloge arrivent en parametres.
 */
export interface SondesPort {
  estOuvert(): Promise<boolean>;
  detenteur(): Promise<number | null>;
  maintenant(): number;
  dormir(ms: number): Promise<unknown>;
}

export type Liberation =
  | { issue: "libre" }
  | { issue: "etranger"; pid: number }
  | { issue: "tenu" } // un ancien pid tient encore le port a la borne
  | { issue: "illisible" }; // port tenu a la borne, detenteur non lu

/** Attend, au plus `borneMs`, que les anciens pids lachent le port. Un autre pid est rendu aussitot. */
export async function attendreLiberationPort(
  s: SondesPort,
  pidsAnciens: number[],
  borneMs: number,
): Promise<Liberation> {
  const fin = s.maintenant() + borneMs;
  while (true) {
    if (!(await s.estOuvert())) return { issue: "libre" };
    const pid = await s.detenteur();
    if (pid !== null && !pidsAnciens.includes(pid)) return { issue: "etranger", pid };
    if (s.maintenant() >= fin) return { issue: pid === null ? "illisible" : "tenu" };
    await s.dormir(200);
  }
}

/** Re-verification bornee d'un port tenu : jamais terminale en silence, jamais infinie. */
export async function reverifierPort(
  s: SondesPort,
  abandonnee: () => boolean,
  intervalleMs: number,
  essais: number,
): Promise<"libre" | "epuise" | "annule"> {
  for (let i = 0; i < essais; i++) {
    await s.dormir(intervalleMs);
    if (abandonnee()) return "annule";
    if (!(await s.estOuvert())) return abandonnee() ? "annule" : "libre";
  }
  return "epuise";
}

export function decisionWake(status: string, pid: number | null): { demarrer: boolean; motif?: string } {
  // 18/12 : "blocked" (ressource absente) -- un wake explicite vaut rearmement ; startService le persiste avant de
  // lever le blocage, et refuse si la persistance echoue.
  if (status === "sleeping" || status === "quarantine" || status === "blocked") return { demarrer: true };
  if (status !== "degraded") return { demarrer: false };
  if (pid === null) return { demarrer: true };
  return { demarrer: false, motif: `degraded mais le processus PID ${pid} vit : utiliser restart` };
}
