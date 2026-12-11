/**
 * supervisor_intention.ts — Source unique : drapeaux d'intention par port de dependance.
 * Lu par supervisor.ts ; la decision de respawn (supervisor_respawn.ts) reste pure.
 */
import { join } from "https://deno.land/std/path/mod.ts";

// Port de dépendance -> drapeau d'intention. MÊME vocabulaire que le reste de
// l'organisme (docker.wanted / llama.wanted / embed.wanted / rerank.wanted /
// snn.wanted), lu par forge_resource_manager (épargne) et par
// forge_llama_keeper._piliers_on_demand (rallumage).
export const DEP_INTENT: Record<number, string> = {
  8099: "embed.wanted",
  8100: "rerank.wanted",
  8091: "llama.wanted",
  // 25/11 : :8080 = SearXNG (conteneur searxng-laforge, Docker VMM) -> reveiller DOCKER. llama.wanted (reliquat de
  // llama-server sur :8080) laissait Docker eteint et NokidoWatchAgent gele. NR test_dep_intent_8080_docker_nr.
  8080: "docker.wanted",
  1234: "lmstudio.wanted",
  // 01/12 : Ollama (NokidoOllama) n'avait AUCUN drapeau -> intentionFraiche(11434)=null -> la quarantaine GPU
  // l'endormait en pleine generation de la digestion. declare_ollama_intent pose ollama.wanted.
  // NR tests/nr/test_intention_ollama_atteint_ollama_nr.py.
  11434: "ollama.wanted",
};

// Intention FRAICHE pour le port d'un service. Meme semantique que
// forge_llama_keeper._intention_voulue : sandbox/<drapeau> present et modifie
// depuis moins de 900 s ; illisible = pas d'intention (n'autorise rien, ne bloque rien).
export const INTENTION_TTL_MS = 900_000;

// 05/12 soir (owner « intention par drapeau de service » ; NR supervisor_intention_service_test.ts) : un service SANS
// port n'avait aucune intention possible -> le delestage RAM a endormi NokidoWatchAgent en plein lot de rattrapage
// (laforge-master.log 22:25:43). Son drapeau est tenu par le worker tant qu'un rattrapage est demande ou qu'un lot
// tourne (tools/forge_watch_agent_worker.py::_tenir_intention), meme TTL.
export const SERVICE_INTENT: Record<string, string> = {
  NokidoWatchAgent: "veille.wanted",
};

export function intentionFraiche(port: number | undefined, root: string, nom?: string): string | null {
  const flag = (port === undefined ? undefined : DEP_INTENT[port]) ?? (nom ? SERVICE_INTENT[nom] : undefined);
  if (!flag) return null;
  try {
    const mt = Deno.statSync(join(root, "sandbox", flag)).mtime;
    return mt && Date.now() - mt.getTime() < INTENTION_TTL_MS ? flag : null;
  } catch {
    return null;
  }
}
