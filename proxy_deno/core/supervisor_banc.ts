/**
 * supervisor_banc.ts — isolation du banc de redemarrage reel du superviseur (decision owner 18/12).
 *
 * Pourquoi : prouver qu'un blocage survit a la DISPARITION du processus superviseur exige deux vrais processus
 * Deno, sans toucher au superviseur vivant (qui tient :8765) ni au coffre, au hub ou aux services reels.
 *
 * - `resoudrePortControle` : LAFORGE_SUPERVISOR_CTRL_PORT ; absent = defaut (8765, production inchangee) ;
 *   present mais invalide = ERREUR, jamais de repli silencieux sur le port de production.
 * - `verifierModeBanc` : LAFORGE_SUPERVISOR_TEST_MODE=1 n'est accepte que sur un port de test ET dans une racine
 *   portant le marqueur MARQUEUR_BANC. Toute autre combinaison arrete le superviseur.
 */

export const PORT_CONTROLE_PRODUCTION = 8765;
export const MARQUEUR_BANC = ".nokido_banc_superviseur";

export function resoudrePortControle(brut: string | undefined, defaut: number): number {
  if (brut === undefined) return defaut;
  if (!/^[0-9]{1,5}$/.test(brut)) {
    throw new Error(`LAFORGE_SUPERVISOR_CTRL_PORT invalide (${JSON.stringify(brut)}) : arret, pas de repli sur ${defaut}`);
  }
  const port = Number(brut);
  if (port < 1 || port > 65535) {
    throw new Error(`LAFORGE_SUPERVISOR_CTRL_PORT hors plage (${port}) : arret, pas de repli sur ${defaut}`);
  }
  return port;
}

export interface ModeBanc {
  actif: boolean;
}

export function verifierModeBanc(
  brut: string | undefined,
  port: number,
  marqueurPresent: () => boolean,
): ModeBanc {
  if (brut === undefined) return { actif: false };
  if (brut !== "1") {
    throw new Error(`LAFORGE_SUPERVISOR_TEST_MODE=${JSON.stringify(brut)} : seule la valeur 1 est admise`);
  }
  if (port === PORT_CONTROLE_PRODUCTION) {
    throw new Error("mode banc REFUSE sur le port de production 8765 : fournir LAFORGE_SUPERVISOR_CTRL_PORT");
  }
  if (!marqueurPresent()) {
    throw new Error(`mode banc REFUSE : racine sans marqueur ${MARQUEUR_BANC} (jamais sur le vrai depot)`);
  }
  return { actif: true };
}
