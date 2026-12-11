# Diagnostic P0-L1 : faux positifs du juge d'ancrage mémoire

- **Date** : 2026-11-20
- **SHA d'alpha** : `7d54fe83d` (base réelle du worktree de la tâche ; le rendu recopiait le SHA du portefeuille K)
- **Sources lues** :
  - `docs/PORTEFEUILLE_LOTS_20261120.md` (l. 15-24)
  - `sandbox/workspace/ancrage_memoire.json` (généré le `2026-10-30 20:18`, 750 règles, 6 452 fichiers distribués, `750/750 ANCRE`)
  - `tools/forge_intent_verifier.py` (`_verdicts` L658-L692, `_est_ecartee` L722-L724, `regles_de_la_memoire` L727-L742, `ancrage_memoire` L751-L772, `_main_memoire` L871-L922)
  - `docs/roadmap_state.json` (champ `reste` de `P0_regles_memoire_vers_corps_distribue_20261022` : `INCONNU` — non lu directement)

---

## 1. Outil et fonction qui décident `ANCRE`

- **Outil** : `tools/forge_intent_verifier.py` (mode `--memoire --dist <chemin>`, point d'entrée `_main_memoire` à `tools/forge_intent_verifier.py:871-922`).
- **Orchestration** : `ancrage_memoire(regles, fichiers_distribues)` à `tools/forge_intent_verifier.py:751-772` filtre les fichiers sous `memory/` puis délègue le calcul des verdicts à `_verdicts`.
- **Fonction de décision** : `_verdicts(ens, idx, nfic)` à `tools/forge_intent_verifier.py:658-692` (la décision `ANCRE` est à `tools/forge_intent_verifier.py:683`).

---

## 2. Critère réellement appliqué (cité du code)

Dans `tools/forge_intent_verifier.py:661-684` :

```python
    df_max = max(8, int(nfic * 0.02))
    ...
        termes = _elargis([t for t in dict.fromkeys(_RE_TOK.findall(e["texte"].lower()))
                           if t not in _BANNIS][:25])
        porteurs: dict = {}
        rares = []
        for t in termes:
            f = idx.get(t)
            if not f or len(f) > df_max:
                continue
            rares.append(t)
            for c in f:
                porteurs[c] = porteurs.get(c, 0) + 1
        seuil = max(2, -(-len(termes) * 3 // 10))
        ancrage = sorted([c for c, n in porteurs.items() if n >= seuil])
        ident = [t for t in rares if _RE_IDENT.match(t)]
        v = ("ANCRE" if (ancrage and ident) else "PRESENT" if ancrage
             else "PARTIEL" if rares else "ABSENT")
```

### Pourquoi cela produit `750/750 ANCRE` dans `ancrage_memoire.json`

1. **Seuil historique trop bas** : comme le note le commentaire à `tools/forge_intent_verifier.py:674-677`, `ancrage_memoire.json` (généré le `2026-10-30 20:18`) a été produit avec l'ancien seuil de **2 termes rares** dans un même fichier (`CHANGELOG.md`, `app/Nokido.py`, `forge-core/SKILL.md` portent facilement 2 termes de n'importe quelle fiche).
2. **Pollution par les métadonnées RAG** : les termes rares incluent systématiquement des jetons de structure RAG (`episodic_memory`, `node_type`, `modified`) qui ne font pas partie de la règle métier.
3. **Seuil `df_max` permissif** : `int(6452 * 0.02) = 129` fichiers autorisés par terme « rare », ce qui laisse passer des mots génériques (`accord`, `adapter`, `remote`, `autonomie`, `causes`, `issues`, `requires`).
4. **Absence de vérification sémantique ou d'archive** : des fichiers d'historique ou d'archive figée (`CHANGELOG.md`, `.agents/skills/forge-core/SKILL.md`) comptent comme « ancrage » au même titre qu'un code actif ou une règle distribuée.

---

## 3. Cinq verdicts `ANCRE` concrets tirés de `sandbox/workspace/ancrage_memoire.json`

1. **`memory:accord_gate_claude_gemini_2026-06-12`**
   - **Fichiers « ancrants »** : `.agents/skills/forge-m2m-debat-mesure/SKILL.md`, `CHANGELOG.md`, `RULES_SHARED.md`, `app/forge_agent_proxy.py`
   - **Verdict** : **Faux positif** (partiel/bruité) — `termes_rares` contient les métadonnées `episodic_memory` et `node_type`, des radicaux tronqués (`verrouill`, `fonctionnalit`) et des mots génériques (`accord`, `tours`, `construire`). `CHANGELOG.md` ne prouve pas l'ancrage actif d'une règle.

2. **`memory:acp_veille_ingress_adapter_2026-06-21`**
   - **Fichiers « ancrants »** : `.agents/skills/forge-core/SKILL.md`, `CHANGELOG.md`, `GEMINI.md`, `app/Nokido.py`
   - **Verdict** : **Faux positif** — `.agents/skills/forge-core/SKILL.md` est une archive figée (juin 2026) et `CHANGELOG.md` est un journal ; aucun de ces fichiers n'implémente `forge_acp_server` ni un adaptateur ingress.

3. **`memory:active_inference_routing_2026-06-13`**
   - **Fichiers « ancrants »** : `.agents/skills/forge-core/SKILL.md`, `.agents/skills/forge-m2m-debat-mesure/SKILL.md`, `.agents/skills/forge-tdd/SKILL.md`, `.agents/skills/forge-veille-approfondie/SKILL.md`
   - **Verdict** : **Faux positif** — ni `forge-tdd/SKILL.md` ni `forge-veille-approfondie/SKILL.md` ne portent de règle sur le routage par inférence active (Friston) ; l'ancrage repose sur `episodic_memory`, `node_type` et des termes génériques (`apprentissage`, `autonomie`, `suivante`).

4. **`memory:aer_evenementiel_mesure_2026-08-05`**
   - **Fichiers « ancrants »** : `.agents/skills/forge-anatomy/SKILL.md`, `.agents/skills/nokido/SKILL.md`, `DOCTRINE.md`, `app/forge_aer.py`
   - **Verdict** : **Vrai positif partiel** (`app/forge_aer.py` existe bien dans le corps distribué), mais **pollué** par les métadonnées (`episodic_memory`, `node_type`, `modified`) et des fichiers généraux (`DOCTRINE.md`, `nokido/SKILL.md`).

5. **`memory:agent_backend_issues`**
   - **Fichiers « ancrants »** : `.agents/skills/forge-android/SKILL.md`, `.agents/skills/forge-core/BACKENDS.md`, `.agents/skills/forge-core/SECURITY.md`, `.agents/skills/forge-core/SKILL.md`
   - **Verdict** : **Faux positif** — `.agents/skills/forge-android/SKILL.md` n'a aucun rapport avec `agt_lmstudio` ou `agt_sambanova` ; il est retenu uniquement via des termes génériques (`episodic_memory`, `issues`, `requires`).

---

## 4. Critères stricts de non-ancrage (pour les NR du lot L2)

Un test de non-régression (NR) du lot `P0_regles_memoire_vers_corps_distribue_20261022-L2` devra vérifier que `_verdicts` / `ancrage_memoire` **refuse** (`ABSENT`, `PARTIEL` ou `PRESENT`, jamais `ANCRE`) dans les cas suivants :

1. **Exclusion des métadonnées RAG** : une fiche contenant uniquement des jetons de format (`episodic_memory`, `node_type`, `modified`) et des mots génériques présents dans des fichiers sans rapport ne doit **pas** obtenir `ANCRE`.
2. **Exclusion des journaux et archives** : un terme présent uniquement dans `CHANGELOG.md` ou dans une archive figée (`.agents/skills/forge-core/SKILL.md`) ne doit **pas** suffire à ancrer une règle.
3. **Seuil proportionnel strict** : une règle de N termes dont moins de 30 % des termes (et au moins 2) apparaissent dans un même fichier cible doit être classée `PARTIEL` ou `ABSENT`, jamais `ANCRE`.
4. **Identifiant métier requis** : sans au moins un identifiant technique spécifique (`_RE_IDENT`) effectivement présent dans le fichier ancrant (et non dans un fichier non lié comme `forge-android/SKILL.md` pour `agt_lmstudio`), le verdict ne doit **pas** être `ANCRE`.
5. **Non-régression globale** : sur un jeu de test synthétique combinant une règle réellement implémentée et une règle fictive/orpheline, la première doit être `ANCRE` et la seconde `ABSENT` ou `PARTIEL` (jamais `100 % ANCRE`).

---

## 5. Mesure avant/après le lot L2 (ajout du vérificateur, 20/11 ~22 h 25)

L2 intégré en `f0440becd` (NR, rouge 5/7 au commit RED) + `9c367be26` (correctif, vert 8/8 en worktree jetable).
Même corps distribué (`C:/tmp/nokido-dist`, 7 475 fichiers), mêmes 1 049 règles (4 372 lignes RAG lues par
`idx_rag_source`, plage `memory:*`) ; script `C:/tmp/laforge_jobs/mesure_juge_ancrage_20261120.py`.

| verdict | 30/10 (ancien seuil, 750 règles) | avant L2 (job_e792e2e62668) | après L2 (job_08f1abe99670) |
|---|---|---|---|
| ANCRE | 750 | 110 | 79 |
| PRESENT | 0 | 0 | 49 |
| PARTIEL | 0 | 939 | 921 |
| ABSENT | 0 | 0 | 0 |

Après L4 (`9481a4bc1` + `e2512d048`, catalogues générés `docs/wiki/20-Modules-Reference*.md` et
`tools/forge_card_summaries.json` = non-preuve ; job_a75c8a40d008) : **ANCRE 60 / PRESENT 33 / PARTIEL 956 / ABSENT 0**.
L'échantillon P0-L3 (`docs/rapports/echantillon_ancre_juge_memoire_20261120.md`) estimait 40-50 % de faux ANCRE, dont
3 sur 4 dus à ces catalogues : 79 -> 60 est cohérent ; un nouvel échantillon reste à tirer pour l'état après L4.

Le « 750/750 » était déjà périmé avant L2 (seuil relevé depuis le 30/10). Reste ouvert : vérifier un échantillon des
79 ANCRE (vrais ancrages ?) et expliquer ABSENT = 0 (toute règle a au moins un terme rare). `_verdicts` est aussi lu
par le point des énoncés et le registre des demandes : l'exigence `ident_ancre` s'y applique désormais.
