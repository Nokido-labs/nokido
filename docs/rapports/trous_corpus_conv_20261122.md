# Enquête L4 — Trous du corpus conversationnel (22/11/2026)

Objet : diagnostiquer les 4 trous relevés dans `docs/roadmap_organisation_v2.md` § Étape 0 et proposer un correctif minimal par trou (extension de fonctions existantes, aucun nouveau module).

---

## Q1 — Sessions AGY headless (trou depuis le 16/11, 485 sessions / `inserted=0`)

### Constat prouvé
- **Où écrivent les slots headless AGY :** Dans `tools/forge_task_executor.py` (`_env_agy`, L2894–L2922), chaque slot headless AGY reçoit un profil isolé sous `sandbox/profils_headless/agy_<slot>/` avec les variables d'environnement :
  - `USERPROFILE`, `HOME`, `GEMINI_CLI_HOME` → `sandbox/profils_headless/agy_<slot>/`
  - Les transcriptions CLI AGY sont donc écrites sous :
    `sandbox/profils_headless/agy_<slot>/.gemini/antigravity-cli/brain/<uuid>/.system_generated/logs/transcript.jsonl`
- **Ce que scanne l'indexeur :** Dans `app/forge_conv_indexer.py`, `AGY_HISTORY` (L70) vaut uniquement :
  `OWNER_HOME / ".gemini" / "antigravity-cli" / "brain"`
  `index_agy_sessions(brain_dir=None)` (L470–L493) et `SOURCES` (L95–L96) ne scannent que `AGY_HISTORY` (le profil owner, figé à 485 sessions depuis le 16/11).

### Correctif minimal
- Étendre `index_agy_sessions()` dans `app/forge_conv_indexer.py` pour scanner `AGY_HISTORY` **et** les profils headless `ROOT / "sandbox" / "profils_headless" / "agy_*" / ".gemini" / "antigravity-cli" / "brain"` (si `brain_dir is None`).

---

## Q2 — OpenCode et Mammouth (0 session indexée)

### Constat prouvé
- **`tools/forge_opencode_journal.py` :** Lit uniquement `%USERPROFILE%\.local\share\opencode\log\opencode.log` (constante `JOURNAL_DEFAUT`, L20, surchargeable par `LAFORGE_OPENCODE_LOG`) via `chemin_journal()` (L38–L39) pour détecter les pannes fournisseur (`QuotaJournalOpenCode`), pas les transcriptions de sessions.
- **`app/forge_conv_indexer.py` :** Ni `opencode` ni `mammouth` (fork d'OpenCode configuré via `OPENCODE_CONFIG_DIR` dans `tools/forge_cli_route.py`, L83) ne figurent dans `SOURCES` (L90–L99), `racines_couvertes()` (L102–L112) ou `index_all()` (L1182–L1205).
- **Stockage réel des sessions :** **ILLISIBLE** depuis le compte sandbox de cette tâche (le répertoire utilisateur `%USERPROFILE%\.local\share\opencode\` est hors périmètre de lecture autorisé).

### Correctif minimal
- Une fois le format exact du stockage sous `~/.local/share/opencode/` vérifié en session owner, ajouter une entrée dans `SOURCES` / `racines_couvertes()` et un itérateur dans `app/forge_conv_indexer.py`, branché dans `index_all()`.

---

## Q3 — ChatGPT / Claude Desktop / Gemini Web (`created_at` vide)

### Constat prouvé
- **ChatGPT (`conv_chatgpt/`) :**
  - L'ingesteur est `tools/forge_conv_exports.py` (`indexer_export`, L198–L214 ; `messages_chatgpt`, L137–L154 ; `fragments`, L183–L196).
  - `messages_chatgpt()` extrait bien `create_time` par message (`_epoch(m.get("create_time"))`, L153).
  - **Cause du `created_at` vide :** `fragments()` (L183–L196) formate la date dans l'en-tête texte (`[role] titre — YYYY-MM-DD`), mais ne renvoie qu'un **2-uplet** `(source, entete + p)` sans transmettre le timestamp `ts` à `inserer(lot)`.
- **Claude Desktop (`conv_claude_desktop/`) :**
  - `app/forge_conv_indexer.py` (`iter_desktop_conv_chunks`, L733–L772) ne lit pas `created_at` sur `conv` / `msg` et renvoie un 2-uplet `(source, window)`.
  - De plus, `CLAUDE_DESKTOP_DEFAULT = ROOT.parent / "data-Claude-Desktop-03052026"` (L72) est introuvable au nocturne (hors dépôt `Nokido/`).
- **Gemini Web (`conv_gemini_web/`) :**
  - `app/forge_conv_indexer.py` (`iter_gemini_web_chunks`, L658–L701) renvoie un 2-uplet `(source, text)` sans timestamp (ni frontmatter, ni fallback `txt_path.stat().st_mtime`).
  - `GEMINI_WEB_DEFAULT = ROOT.parent / "SessionGeminiWeb"` (L74) est également introuvable au nocturne.
- **Note sur `_insert_chunks` :** `app/forge_conv_indexer.py` (`_insert_chunks`, L967–L1063) supporte déjà les **3-uplets** `(source, text, ts_msg)` et rattrape automatiquement les lignes existantes où `created_at IS NULL`.

### Correctif minimal
- Dans `tools/forge_conv_exports.py` (`fragments`), émettre un 3-uplet `(source, entete + p, ts_iso)` quand `ts` est présent.
- Dans `app/forge_conv_indexer.py` (`iter_desktop_conv_chunks` et `iter_gemini_web_chunks`), émettre un 3-uplet avec `created_at` (champ JSON ou fallback `file_mtime`).

---

## Q4 — Synthèse des correctifs et NR à écrire

| Trou | Fonction à étendre | Fichier | NR estimée |
|---|---|---|---|
| AGY slots headless | `index_agy_sessions` | `app/forge_conv_indexer.py` | `tests/nr/test_conv_indexer_agy_slots_nr.py` : simuler `AGY_HISTORY` + `sandbox/profils_headless/agy_1/.gemini/antigravity-cli/brain/.../transcript.jsonl`, vérifier l'indexation des deux |
| OpenCode / Mammouth | `SOURCES`, `racines_couvertes`, `index_all` | `app/forge_conv_indexer.py` | `tests/nr/test_conv_indexer_opencode_nr.py` : fixture session OpenCode, vérifier l'insertion `conv_opencode/` |
| Dates ChatGPT (`conv_chatgpt/`) | `fragments` | `tools/forge_conv_exports.py` | `tests/nr/test_conv_exports_created_at_nr.py` : vérifier que `fragments()` émet un 3-uplet avec timestamp ISO non nul |
| Dates Claude Desktop & Gemini Web | `iter_desktop_conv_chunks`, `iter_gemini_web_chunks` | `app/forge_conv_indexer.py` | `tests/nr/test_conv_indexer_web_dates_nr.py` : vérifier l'émission du 3-uplet (champ date ou fallback `mtime`) |
