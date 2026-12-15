# 🧭 GUIDE DE SURVIE — Nokido Agent

Ce guide est l'index central pour la maintenance, l'auto-réparation et la continuité cognitive de l'agent.

## 🗂️ Index des Ressources Critiques

> `%NOKIDO_ROOT%` (racine du dépôt) et `%NOKIDO_WORKSPACE%` (son dossier parent) sont des gabarits : la publication
> remplace par eux les chemins machine (`tools/forge_dist_publish.py`, `_GEN_SUBS`) ; leurs valeurs par défaut sont
> posées par `app/forge_install_prerequis.py`. Le dossier de données se règle par `NOKIDO_DATA_DIR`
> (`app/forge_db_path.py`, `racine_donnees`).

- **Dernières Leçons Apprises** : `%NOKIDO_ROOT%/logs/lessons_learned.md`
- **Protocole de Session (LLM)** : `%NOKIDO_WORKSPACE%/CLAUDE.md`
- **État du Système** : `%NOKIDO_WORKSPACE%/SITUATION.md`
- **Mémoire de l'agent** : propre à chaque CLI (Gemini CLI n'existe plus : c'est AGY CLI) ; la mémoire partagée de
  Nokido est le RAG, interrogé par l'outil `rag` du hub.
- **Skill de Sauvetage** : `forge-rescue` (`docs/skills/forge-rescue/SKILL.md` ; l'ancien `laforge-rescue` est au
  grenier `docs/skills_attic/`)

## 🛠️ Auto-Réparation Rapide (First Aid)

### 1. Erreur de Permissions (`PermissionError: [Errno 13]`)
Si un script ne peut pas écrire ses logs ou accéder à un dossier :
```powershell
icacls "%NOKIDO_WORKSPACE%\logs" /grant "${env:USERNAME}:(OI)(CI)M" /T
```

### 2. Services HS ou Bloqués
Le superviseur `LaForge-Master` (:8765) est le **seul propriétaire** du hub et des services Nokido :
- **Hub ou pile entière** : `nssm restart LaForge-Master` (relance la pile, hub :8766 compris).
  **Jamais** `nssm restart LaForgeMCP` : un hub relancé hors du superviseur entre en conflit sur le port 8766
  (boucle de crash).
- **Un seul service** (`NokidoWebHub` :7400, `NokidoHomeostasis`…) : `POST :8765/supervisor/service/start/<Nom>`.
- `NokidoLlamaNative` (:8091) est **désactivé par défaut** et se lance à la demande (`disabled = true`,
  `proxy_deno/core/services.toml`).
- L'homéostasie est le service `NokidoHomeostasis` (il n'existe pas de service `NokidoOrchestrator`).

### 3. Libérer un Port Bloqué
Seulement si `LaForge-Master` ne reprend pas le port : il relance ensuite le hub lui-même. Ne jamais lancer un second
hub à la main.
```powershell
Stop-Process -Id (Get-NetTCPConnection -LocalPort 8766).OwningProcess -Force
```

## 🚫 Directives Anti-Bug (Règles d'Or)

1.  **PAS DE NUMÉROTATION** : Ne jamais livrer un script ou un bloc de code avec des numéros de ligne au début. PowerShell/Python ne les interprètent pas.
2.  **PYTHON ABSOLU** : Toujours utiliser `%USERPROFILE%/miniforge3/python.exe` (ou la variable `LAFORGE_PYTHON`). Ne jamais taper juste `python`.
3.  **CONSULTER D'ABORD** : Avant de créer un fichier dans `app/`, interroger l'existant par les outils du hub :
    `introspect`, puis `rag` (ou `rag_fts`). **Jamais** `RAGEngine` dans un script (il charge toute la base) ni de
    `SELECT … LIKE '%…%'` sur `rag_chunks` (balayage complet). **Ne pas réinventer la roue.**
4.  **PRIMARY KEYS** : Pour `rag_chunks`, l'ID est un `TEXT`. Utiliser `forge_self_correction._make_id(text, source)`.
5.  **CHEMINS WINDOWS** : Utiliser des `r"raw strings"` pour les chemins avec des backslashes 
ou privilégier les forward slashes `/`. Attention aux espaces dans les chemins.

## 🛡️ RÈGLES DE RECHERCHE SÉCURISÉE (ANTI-BLOCAGE UI)

**Crucial pour éviter de figer le CLI (Event Loop Block) :**

1.  **FILTRAGE** : Jamais de `Get-ChildItem -Recurse` sans filtre. Exclure : `.git`, `node_modules`, `.venv`, `*.db`.
2.  **LIMITE** : Toujours piper vers `Select-Object -First 30`.
3.  **DÉPORT** : Rediriger les gros flux vers un fichier temporaire (`> tmp.txt`) au lieu de stdout.
4.  **RAG PREFERENCE** : Utiliser `rag query=` ou `query sql=` (FTS) en priorité.

## 🧬 Systèmes Biomimétiques & Orchestration


### 1. Symbiotic Core (L'Hypothalamus)
Gère l'allumage des ressources et le suivi des processus.
- **Script** : `app/forge_symbiotic_core.py`
- **Registre PIDs** : `%NOKIDO_ROOT%/sandbox/pids/registry.json`
- **Action JIT** : Déclenche Ollama/Docker uniquement si nécessaire.

### 2. Symbiose Gemma/Gemini (Le Cortex)
Chaînage cognitif entre modèles locaux (Gemma) et cloud (Gemini).
- **Script** : `app/forge_symbiosis_bridge.py`
- **Flux** : Évaluation locale (Gemma) -> Escalade si complexe -> Exécution Cloud (Gemini) -> Validation locale.

### 3. Homéostasie (La Maintenance)
Daemon de surveillance en arrière-plan.
- **Script** : `tools/nokido_homeostasis.py`
- **Rôle** : Nettoie les processus orphelins (cleanup_orphans) et surveille la santé des services.

## 📦 Provenance & Fraîcheur de Publication

Avant chaque snapshot public produit par `tools/forge_dist_publish.py` :
- **Provenance des snapshots (D3)** : `distribution/SOURCES.md` associe chaque tag public (`vX.Y.Z`) au SHA source privé (extrait de `Curated snapshot of source <sha>`) et à sa date ISO, en garantissant l'unicité des tags et l'idempotence sur relance `--push`.
- **Changelog (D4)** : `CHANGELOG.md` est régénéré via `tools/forge_changelog.py` avant le snapshot ; son en-tête rappelle que les SHA cités appartiennent au dépôt privé (`MIRROR.md`), et une version sans entrée est refusée.
- **Fraîcheur documentaire** : `tools/forge_llms_txt.py --check` et `tools/forge_docs_index.py --check` sont exécutés avant mutation ; le frontmatter des pages wiki (`docs/wiki/*.md`) reçoit son empreinte réelle et son `status` calculé depuis `revu-le` dans le snapshot dist.
- **Portabilité des chemins (A7)** : aucun chemin machine en clair ; seules les variables documentées dans `PATHS.md` (`%NOKIDO_ROOT%`, `%NOKIDO_WORKSPACE%`, `%NOKIDO_DATA%`, `%USERPROFILE%`) sont utilisées.
