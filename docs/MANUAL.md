# 📖 Nokido — Mode d'Emploi Complet

> Version 17.0.0 — Mars 2026

---

## Table des matières

1. [Installation](#1-installation)
2. [Premiers pas](#2-premiers-pas)
3. [Commandes CLI](#3-commandes-cli)
4. [Architecture & agents](#4-architecture--agents)
5. [Configuration (.env)](#5-configuration-env)
6. [RAG — Base de connaissance](#6-rag--base-de-connaissance)
7. [MCP Server — Intégration Claude Code](#7-mcp-server--intégration-claude-code)
8. [Workflow OSS complet](#8-workflow-oss-complet)
9. [Interface TUI](#9-interface-tui)
10. [Dépannage](#10-dépannage)

---

## 1. Installation

### Prérequis

| Requis | Version |
|--------|---------|
| Python | ≥ 3.10 |
| Docker | Optionnel (pour isolation) |
| Git | ≥ 2.40 |

### Installation

Le paquet `nokido-agent` n'est pas encore publié sur PyPI : il s'installe depuis les sources.

```bash
# Depuis un clone (développement)
git clone https://github.com/Nokido-labs/nokido.git
cd nokido
pip install -e ".[dev]"

# Ou le paquet seul, directement depuis GitHub
pip install "nokido-agent @ git+https://github.com/Nokido-labs/nokido.git"
```

### Vérification

```bash
nokido-doctor       # dit ce que Nokido cherche sur la machine et ne trouve pas
nokido-composants   # pose les composants natifs et les modèles épinglés (somme et taille vérifiées)
```

La wheel n'embarque aucun binaire tiers (licences, poids, builds par plateforme) :
`nokido-doctor` est la première commande à lancer après l'installation.

---

## 2. Premiers pas

```bash
nokido status                              # santé du serveur d'inférence + résumé des slots
nokido tools                               # outils exposés par le hub Nokido
nokido ask "Que fait forge_embed_router ?" # question one-shot, réponse streamée
nokido                                     # sans argument : chat interactif multi-tour
```

---

## 3. Commandes CLI

La commande `nokido` (alias `nokido-cli`) est le point d'entrée `tools/llama_cli.py`.

### Syntaxe générale

```bash
nokido [COMMANDE] [ARGUMENTS]
```

### Commandes disponibles

```bash
# Dialogue
nokido chat                       # chat interactif multi-tour (défaut)
nokido ask "<question>"           # question one-shot, réponse streamée

# Serveur d'inférence local
nokido models                     # modèles chargés
nokido status                     # santé + résumé des slots
nokido slots                      # détail des slots d'inférence
nokido metrics                    # métriques Prometheus brutes (/metrics)
nokido props                      # propriétés runtime (/props)

# Hub Nokido (:8766)
nokido tools                      # liste des outils du hub
nokido hub <outil> '<json>'       # appel direct d'un outil
nokido <outil> '<json>'           # raccourci : une sous-commande par outil du hub

# Revue
nokido ultra --base origin/main   # Ultra-Review locale du diff (ForgeAudit, 4 prismes)
```

Autres points d'entrée du paquet : `nokido-hub`, `nokido-doctor`, `nokido-vault`,
`nokido-secrets`, `nokido-composants` (`[project.scripts]` de `pyproject.toml`).

### Exemples réels

```bash
nokido hub query '{"query":"rag_engine","limit":3}'
nokido hub web_search '{"query":"llama.cpp vulkan"}'
nokido ultra --base origin/alpha
```

---

> ⚠️ **Sections 4 à 10 : archive de l'agent LaForge v17**, en cours de révision. Les modes
> CHEF/CLINE/DEBAT, le workflow de correction de PR et les commandes qui y figurent ne
> décrivent plus le Nokido actuel. Référence à jour : le [wiki](wiki/) et le `README.md`.

## 4. Architecture & agents

Nokido tourne en 4 modes agent, orchestrés automatiquement :

### CHEF — Le planificateur

```
Rôle : Lit le contexte RAG, analyse la tâche, assigne les sous-tâches
Input : Task texte + RAG context (29 règles)
Output : Plan structuré JSON → CLINE
```

### CLINE — L'exécuteur

```
Rôle : Clone le repo, applique le fix, lance les tests, commit
Input : Plan de CHEF
Output : Patch + résultats de tests → DEBAT
```

### DEBAT — Le validateur

```
Rôle : Relit le fix, cherche les edge cases, valide ou rejette
Input : Patch de CLINE
Output : Approbation ou correction → boucle CLINE
```

### AUTO PILOT — L'autonome

```
Rôle : Surveille le système, relance les boucles, gère les timeouts
Mode : Fonctionne en tâche de fond
Triggers : heartbeat gelé, drift > seuil, entropy critique
```

### Changer de mode manuellement

```bash
# Via l'interface TUI
python app/Nokido.py
# Commande : @mode CHEF | CLINE | DEBAT | AUTO

# Via MCP
nokido exec --mode AUTO
```

---

## 5. Configuration (.env)

Créer `Nokido.env` à la racine du projet :

```env
# ── LLM Principal ─────────────────────────────────────────────
ANTHROPIC_API_KEY=sk-ant-...
# ou
GEMINI_API_KEY=AIza...
# ou Ollama local (gratuit)
LAFORGE_DEFAULT_MODEL=ollama/qwen2.5-coder:7b

# ── GitHub ────────────────────────────────────────────────────
GITHUB_TOKEN=ghp_...

# ── Environnement ─────────────────────────────────────────────
LAFORGE_ENV=dev          # dev | prod
LAFORGE_MCP_DEV=false    # true = actions simulées

# ── RAG ───────────────────────────────────────────────────────
RAG_MAX_RESULTS=10
RAG_SIMILARITY_THRESHOLD=0.75

# ── Timeouts ──────────────────────────────────────────────────
LAFORGE_IDLE_TIMEOUT=3600   # secondes avant auto-rollback
```

### Modèles supportés

| Provider | Modèle | Usage |
|----------|--------|-------|
| Anthropic | `claude-sonnet-4-6` | Recommandé |
| Anthropic | `claude-opus-4-6` | Tâches complexes |
| Google | `gemini-2.0-flash` | Rapide + gratuit |
| Ollama | `qwen2.5-coder:7b` | Local, gratuit |
| Ollama | `deepseek-coder-v2:16b` | Local, performant |

---

## 6. RAG — Base de connaissance

Nokido accumule des règles à chaque fix. Ces règles sont interrogées avant chaque nouvelle tâche.

### Voir les règles en base

```python
from tools.forge_source_discovery import ForgeSourceDiscovery
disc = ForgeSourceDiscovery()
print(disc.stats())
# {'total_entries': 29, 'by_category': {...}, 'avg_similarity': 0.82}
```

### Ajouter une règle manuellement

```python
disc.ingest_to_rag(
    content="Always check isinstance(x, bytes) before calling .decode()",
    url="https://github.com/user/requests/pull/7295",
    title="bytes decode safety — psf/requests fix",
    query="bytes decode isinstance python safety"
)
```

### Recherche sémantique

```python
results = disc.search("exception handling None check", max_results=5)
for r in results:
    print(r['title'], r['score'])
```

---

## 7. MCP Server — Intégration Claude Code

Nokido expose un serveur MCP pour s'intégrer nativement avec Claude Code.

### Démarrer le serveur MCP

```bash
# Mode stdio (Claude Code)
python tools/nokido_mcp_server.py

# Mode HTTP (développement)
python tools/forge_mcp_http.py --port 8765
```

### Configuration Claude Code

Dans `.claude/settings.json` :

```json
{
  "mcpServers": {
    "laforge": {
      "command": "python",
      "args": ["~/Script python IA/Nokido/tools/nokido_mcp_server.py"],
      "env": {}
    }
  }
}
```

### Outils MCP disponibles

| Tool | Description |
|------|-------------|
| `nokido_fix` | Lance un fix autonome sur un repo |
| `nokido_stats` | Retourne les métriques live |
| `nokido_rag_search` | Recherche sémantique dans le RAG |
| `nokido_pr_status` | Statut des PRs ouvertes |
| `nokido_mode` | Change le mode agent actif |

---

## 8. Workflow OSS complet

Voici le déroulé exact d'un fix de bout en bout :

```
┌─ 1. ANALYSE ────────────────────────────────────────────────┐
│  nokido "fix bugs in Delgan/loguru"                        │
│  → CHEF charge le contexte RAG (29 règles)                  │
│  → CHEF identifie les patterns suspects                      │
└──────────────────────────────────────────────────────────────┘
         │
         ▼
┌─ 2. CLONE & SCAN ───────────────────────────────────────────┐
│  git clone --depth 1 --single-branch Delgan/loguru          │
│  → Scan des fichiers .py via tree-sitter AST                │
│  → Identification des candidats (score > 0.75)              │
└──────────────────────────────────────────────────────────────┘
         │
         ▼
┌─ 3. FIX ────────────────────────────────────────────────────┐
│  CLINE génère le patch minimal                               │
│  → 1-5 lignes modifiées en moyenne                          │
│  → Respecte le style du fichier existant                    │
│  → AST Sentinel valide avant commit                         │
└──────────────────────────────────────────────────────────────┘
         │
         ▼
┌─ 4. TESTS ──────────────────────────────────────────────────┐
│  CLINE génère les tests                                      │
│  → Cas nominal + edge cases + régression                    │
│  → pytest --tb=short                                        │
│  → Si échec → boucle DEBAT → correction → retry             │
└──────────────────────────────────────────────────────────────┘
         │
         ▼
┌─ 5. PR ─────────────────────────────────────────────────────┐
│  Fork du repo sur user/                                   │
│  git commit -m "fix: ..."                                   │
│  git push user/loguru                                     │
│  GitHub API → create_pull_request()                         │
│  → Description + test results + /claim si bounty           │
└──────────────────────────────────────────────────────────────┘
         │
         ▼
┌─ 6. RAG UPDATE ─────────────────────────────────────────────┐
│  La règle apprise est ancrée dans le RAG                    │
│  → Disponible pour le prochain fix                          │
└──────────────────────────────────────────────────────────────┘
```

---

## 9. Interface TUI

### Lancer l'interface complète

```bash
python app/Nokido.py
```

### Raccourcis clavier

| Touche | Action |
|--------|--------|
| `Ctrl+C` | Quitter |
| `Tab` | Changer d'onglet |
| `F1` | Aide |
| `F5` | Rafraîchir |
| `Ctrl+L` | Vider les logs |
| `Ctrl+S` | Sauvegarder situation |

### Commandes dans la TUI

```
@fix <owner>/<repo>         Lance un fix
@mode CHEF|CLINE|DEBAT|AUTO Changer de mode
@rag search <query>         Chercher dans le RAG
@stats                      Afficher les métriques
@pr list                    Lister les PRs ouvertes
@snapshot                   Sauvegarder l'état
```

---

## 10. Dépannage

### "Nokido engine not fully loaded"

```bash
# S'assurer d'être dans le bon répertoire
cd "~/Script python IA/Nokido"
python nokido_cli.py --stats
```

### "No module named 'faiss'"

```bash
pip install faiss-cpu
```

### "GitHub API rate limit"

```bash
# Vérifier le token dans Nokido.env
echo $GITHUB_TOKEN
# ou
grep GITHUB_TOKEN Nokido.env
```

### Tests qui échouent

```bash
# Lancer uniquement les tests rapides
pytest tests/ -m "not slow" -v

# Tests de non-régression
pytest tests/nr/ -v
```

### Reset complet

```bash
# Supprimer le cache RAG (garde la DB)
python rag_sanitize.py

# Reset complet (⚠️ perte des règles RAG)
python cleanup_logs.py --all
```

---

## 📞 Support

- **GitHub Issues** : https://github.com/Nokido-labs/nokido/issues
- **Discord** : *(à venir)*

---

*Nokido v17.0.0 — Autonomous OSS Contribution Agent*  
*Documentation générée avec l'aide de Nokido lui-même.*
