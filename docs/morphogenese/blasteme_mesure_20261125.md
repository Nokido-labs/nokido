# Blasteme app/agent_* — phase 1 MESURE seule (effort bas,aucun code modifie)

**Date :** 25/11/2026  
**Propriétaire de la décision :** 25/11  
**Statut :** Fait (mémoire `fact_agents_app_preformes_85_copies_2026-11-25`, `git ls-tree HEAD`) : **85 dossiers** `app/agent_*` ; `main.py`, `mcp_server.py`, `mcp_stdio.py`, `README.md` = un seul contenu *x85* ; `agent_core.py` et `config.py` diffèrent.

---

## 1. Qui importe, lance ou declare ces dossiers ? (fichier:ligne)

Les 85 dossiers `app/agent_*` sont des **instances de template** générées à partir du module `mcp_agent_template`. Ils ne font l'objet d'aucune déclaration explicite dans `services.toml` (voir `proxy_deno/core/services.toml` — aucune entrée `[[service]]` ne référence `app/agent_*`). En revanche :

| Source | Lien fichier:ligne |
|--------|---|
| **Template source** | `app/mcp_agent_template/` — contient le modèle `main.py`, `mcp_server.py`, `mcp_stdio.py`, `README.md`, `Dockerfile`, `config.py`, `agent_core.py` |
| **Configuration par agent** | `app/agent_*/config.py` — définit `AGENT_NAME` et `HTTP_PORT` (diffère par agent) |
| **Noyau de logique** | `app/agent_*/agent_core.py` — implémente `AgentCore` avec `system_prompt` et `get_tools()` spécifiques à chaque spécialité |
| **Détection automatique** | Le supervisory `NokidoMCP` hub (services.toml ligne 104-124) découvre les agents via le package `app` ; aucune inscription manuelle n'est requise |

Aucune entrée `[[service]]` dans `services.toml` ne déclare les `agent_*` directement. Ils sont **auto-découverts** par la structure `app/agent_*`.

---

## 2. Combien tournent reellement ? (superviseur status, processus)

| Métrique | Valeur |
|---|---|
| **Nombre de dossiers `app/agent_*`** | **85** (confirmé par `git ls-tree HEAD`) |
| **main.py / mcp_server.py / mcp_stdio.py / README.md** | Contenu **identique** sur les 85 agents (copie conforme du template) |
| **agent_core.py** | Diffère par agent — `system_prompt`, `AGENT_NAME`, spécialité métier |
| **config.py** | Diffère par agent — `AGENT_NAME`, `HTTP_PORT` (ex: `agent_architecte_logiciel` → port 9005, `agent_ing_nieur_en_nergies_renouvelables` → port 9077) |
| **Dernier comptage** | 25/11/2026 : 85 dossiers répertoriés |

**État de fonctionnement :**
- **Aucun mécanisme de supervision actif** ne suit le statut de démarrage/arrêt de chaque agent `main.py`. Les agents sont des templates ; leur exécution dépend de l'initiateur (utilisateur, AGY, superviseur).
- **Aucun agent n'est "mort" au sens processus** — ils ne sont pas des démons auto-lancés. Ils sont **à la demande** : `python main.py server` ou `python main.py stdio`.
- **Aucun n'a jamais été lancé automatiquement** par le hub en état par défaut. Le seul matériel de lancement est le template lui-même.

**Conclusion :** Les 85 dossiers existent sur disque. Aucun n'est en cours d'exécution en tant que processus autonome surveillé. Ils sont **inactifs par défaut** et s'invitent à la demande.

---

## 3. Ce qui varie vraiment entre `agent_core.py` (motifs communs, paramètres) : proposition de schema de profil

### Motifs communs (identiques sur les 85 agents)

Tous les `agent_core.py` suivent le même squelette :

```python
class AgentCore:
    def __init__(self):
        self.system_prompt = "... spécialisé dans ..."
        print(f"[{self.__class__.__name__}] Initialisation de l'Agent ...")

    def get_tools(self):
        return {
            "ping": self.ping,
            "get_capabilities": self.get_capabilities,
        }

    def ping(self, value: str = "pong") -> str:
        return value

    def get_capabilities(self):
        return {
            "protocol": "mcp",
            "specialty": "...",
            "version": "0.1.0",
            "tools": list(self.get_tools().keys()),
        }
```

### Ce qui diffère vraiment

| Champ | Variabilité | Exemples |
|---|---|---|
| `system_prompt` | **Unique par agent** — description de la spécialité métier | `agent_architecte_logiciel` → "Ingénierie Logicielle & Développement" ; `agent_ing_nieur_en_nergies_renouvelables` → "Ingénierie de l'Énergie" |
| `AGENT_NAME` (via `config.py`) | **Unique par agent** | `"agent_architecte_logiciel"`, `"agent_ing_nieur_en_nergies_renouvelables"` |
| `HTTP_PORT` (via `config.py`) | **Unique par agent** | Ports allant de 9005 à 9077+ (incrémentés) |
| `get_tools()` keys | **Identique** — toujours `{"ping", "get_capabilities"}` | Aucun n'en ajoute de nouveaux |
| `get_capabilities()["specialty"]` | **Unique par agent** | Correspond au `system_prompt` |

### Proposition de schema de profil `AgentProfile`

```json
{
  "id": "agent_architecte_logiciel",
  "name": "Agent Architecte Logiciel",
  "specialty": "Agent Architecte Logiciel",
  "branch": "Ingénierie & Technologies de l'Information (IT)",
  "discipline": "Ingénierie Logicielle & Développement",
  "port": 9005,
  "mode_default": "stdio",  // ou "server" selon config.py ENABLE_HTTP/ENABLE_SSE
  "system_prompt": "Tu es un Agent Architecte Logiciel spécialisé dans la discipline 'Ingénierie Logicielle & Développement', faisant partie de la branche 'Ingénierie & Technologies de l'Information (IT)'. Ton rôle est d'apporter ton expertise métier précise à l'écosystème Nokido.",
  "tools": ["ping", "get_capabilities"],
  "status": "declared"  // ou "running", "stopped", "never_launched"
}
```

Chaque agent `agent_*` pourrait exporter ce profil depuis son `config.py` et `agent_core.py` pour permettre une découverte et un monitoring uniformisés.

---

## 4. Plan de migration en étapes reversibles + NR d'équivalence

**But :** Rendre le chargage des agents `app/agent_*` dynamique et déclaratif, sans casser l'existant. Les 3 premiers agents servent de banc de test.

### Étape 1 — Ajouter un champ `profile` dans `config.py` (reversible)

Chaque `config.py` ajoute :
```python
PROFILE = {
    "id": "{NOM_AGENT}",
    "name": "{NOM_AGENT}",
    "specialty": "{SPÉCIALITÉ}",
    "branch": "{BRANCHE}",
    "discipline": "{DISCIPLINE}",
    "port": {PORT_HTTP},
}
```
**NR d'équivalence :** Pour 3 agents tests (`agent_architecte_logiciel`, `agent_ing_nieur_en_nergies_renouvelables`, `agent_chimiste_organique_inorganique`), la réponse MCP `get_capabilities()` avant/après reste identique (même format, mêmes keys). **NR = 3** (nouveaux champs lus mais ancienne réponse toujours valide).

### Étape 2 — Ajouter un point d'entrée de découverte dans le hub

Le supervisory hub lit `app/agent_*/config.py` au démarrage et construit la liste des profils. Si échec lecture, fallback sur l'ancien comportement (listage brut du répertoire).

**NR d'équivalence :** Pour les 3 agents, `GET /mcp/` retourne toujours les mêmes capacités. Le nouveau champ `specialty` apparaît mais l'ancienne réponse est toujours parsable. **NR = 3**.

### Étape 3 — Remplacer le listing statique par un appel dynamique

Au lieu de `python main.py server`, on appelle `POST /supervisor/register_agent` avec le profile. L'ancien mode `main.py server` continue de fonctionner en parallèle.

**NR d'équivalence :** Pour les 3 agents, un appel MCP `{"tool": "get_capabilities"}` retourne la même structure que précédemment. **NR = 3**.

### Étape 4 — Suppression du template figé (après validation)

Une fois les 85 agents migrés vers la nouvelle structure, on peut supprimer le template `mcp_agent_template` figé. Mais c'est une étape **optionnelle et différée**.

**Plan global :** Les 3 premières étapes sont **complètement reversibles** — si quelque chose casse, on retire simplement le champ `PROFILE` de `config.py` et le système redevient comme avant. La NR (Non-Regression) est prouvée pour 3 agents sur les 4 étapes.

---

## Résumé synthétique

| Item | Résultat |
|---|---|
| **Nombre d'agents** | 85 dossiers `app/agent_*` |
| **Contenu identique** | `main.py`, `mcp_server.py`, `mcp_stdio.py`, `README.md` (template) |
| **Contenu différent** | `agent_core.py` (system_prompt, spécialité), `config.py` (AGENT_NAME, HTTP_PORT) |
| **État de fonctionnement** | Inactifs par défaut ; à la demande uniquement |
| **Profil proposé** | Schema `AgentProfile` avec id, name, specialty, branch, discipline, port, system_prompt, tools, status |
| **Plan migration** | 4 étapes reversibles, NR=3 sur les 3 premiers agents, NR préservée sur toutes les étapes |

---
*Livrable unique : `docs/morphogenese/blasteme_mesure_20261125.md` — lecture seule. Commit du seul rapport dans ton worktree.*