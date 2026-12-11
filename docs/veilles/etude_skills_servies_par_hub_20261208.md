# Étude : skills Nokido servies par le hub MCP (08/12)

**État** : prototype dans `app/forge_mcp_ressources.py`, interrupteur `NOKIDO_SKILLS_MCP` (seul `1` allume, OFF par
défaut). **Le hub ne le sert pas encore**, même allumé : `tools/nokido_hub.py` est un fichier critique, non modifié.

## DÉCLARÉ (documentation, non rejoué contre un client)

Sources : `code.claude.com/docs/en/mcp.md` (« Use skills from MCP servers »), `modelcontextprotocol.io`
(`extensions/skills/overview`, SEP-2640).

| Point | Contenu |
|---|---|
| Capacité | `capabilities.extensions["io.modelcontextprotocol/skills"]`, avec `resources` |
| Méthodes | `skills/list` et `skills/get` obligatoires ; fichiers lus par `resources/read` |
| Entrée | `uri` du SKILL.md, `frontmatter` (YAML en JSON), `resources[] = {uri, digest sha256, size}` |
| URI | `skill://<chemin>/<fichier>` ; le dernier segment du chemin égale `name` |
| Erreur | `skills/get` d'une URI inconnue : `-32602` |
| Client | bêta publique, Claude Code ≥ 2.1.331, nom affiché `serveur:skill` |
| Limites client | 100 skills par serveur ; 100 Ko par fichier texte, 400 Ko par skill |

Limites de la bêta qui pèsent sur Nokido :
- **Non pris en charge dans `claude -p`, l'Agent SDK, les sessions cloud et GitHub Actions.** Les exécuteurs headless
  ne peuvent pas les consommer : les copies locales ne peuvent pas être retirées.
- La règle `allow` `Skill(mcp__<serveur>__*)` ne vaut pas pour un serveur déclaré dans `.mcp.json`.
- Anthropic ne scanne pas les skills d'un serveur ajouté par `claude mcp add`.

## MESURÉ (ce worktree, ring 1, agent `CLAUDE`, vraie membrane)

**Source unique retenue : `docs/skills/`.** C'est déjà le canonique de `tools/forge_skill_sync.py` et le repli de
l'outil `skill`. Le prototype la lit à chaque appel : ni copie, ni cache.

| Emplacement | Constat |
|---|---|
| `docs/skills/` | 33 `SKILL.md` |
| `.agents/skills/` (dépôt) | 32 `SKILL.md`, copie tenue par le sync (`smithery-ai-cli` absente) |
| `.claude/skills/` (dépôt) | ignoré par git, donc absent du worktree : copie du checkout principal ILLISIBLE d'ici |
| `docs/skills_attic/` | retirées, jamais servies |

- Servies : **30** aux rings 1 et 2, **25** au ring 3 (`min_ring` de `forge_skill_policy`).
- Écartées : `forge-core` (réservée à Gemini et `.agents` ; son plus gros fichier fait 114 972 octets, au-delà de la
  limite client), `nokido` et `smithery-ai-cli` (non distribuées à Claude par le sync).
- Octets servis identiques à la source pour chaque fichier des 30 skills (NR).
- Identité exposée à la membrane (OAuth inconnu, ring 3) : 25 skills, soit autant qu'au ring 3 non filtré. La
  membrane n'en retient aucune aujourd'hui.
- Clés internes (`targets`, `min_ring`, `caps`), que le sync retire des copies : aucune trouvée au frontmatter des
  skills servies. Si l'une y est ajoutée, elle partira telle quelle au client.
- Défaut trouvé et corrigé : une date YAML au frontmatter écartait `forge-capability`.
- NR `test_skills_servies_par_hub_nr` et les NR ressources voisines : 69 verts.

## ILLISIBLE / non mesuré

- Aucun client réel n'a consommé ces réponses : compatibilité filaire non prouvée.
- `tools/forge_retrieval_sweep.py skill` : le préchargement ne trouve pas `skill` dans ce fichier, et l'exécuteur ne
  permet pas de le lancer.
- Skills du profil (`~/.claude`, `~/.gemini`, `~/.codex`) et marketplace : non lues.
- Écart de **contenu** entre `docs/skills` et ses copies : non comparé.
- Doc client : lue en partie seulement (section skills lue).

## Gardes du prototype

| Garde | Comportement |
|---|---|
| Interrupteur | OFF : liste vide, lecture inconnue |
| Ring | illisible = refus (plus strict que `skill_allowed_for_ring`, qui laisse passer) |
| Identité | sans agent, rien n'est servi |
| Membrane | si elle modifierait un seul fichier, la skill entière est retenue (jamais une instruction caviardée) |
| Chemins | seules les URI énumérées existent ; lien sortant de la source refusé |
| Illisible | frontmatter invalide, binaire, hors limites : skill écartée et motif journalisé |

La membrane ne filtre jamais un ring ≤ 1 (choix owner du 20/11) : pour eux, cette garde ne retient rien.

## Risques

1. **Une skill servie est une instruction** distribuée à tous les clients dès l'écriture du fichier. Qui peut écrire
   `docs/skills/` peut instruire le corps : `governed_edit`, tout agent avec écriture native, tout commit intégré.
2. **Provenance non prouvée.** Les empreintes ne sont pas signées (la spec dit qu'elles ne sont pas une frontière de
   sécurité). Elles prouvent la cohérence entre liste et lecture, pas l'auteur.
3. Le prototype lit l'arbre de travail : **un brouillon non commité serait servi**.
4. Le pare-feu anti-injection du sync (`_firewall_skill`) n'est **pas** rejoué au service.
5. Doublon côté client : la même skill apparaît en copie locale et en `serveur:skill`.
6. Chaque `skills/list` relit les 33 dossiers en synchrone dans la boucle du hub.
7. La politique de distribution est importée de `tools/forge_skill_sync.py` : les rings des CLI y sont lus **une fois,
   à l'import**. Un changement au registre des identités demande un redémarrage du hub.

## Plan de bascule

1. **Dérogation owner** (`allow_critical`, ring ≤ 1) pour câbler `tools/nokido_hub.py` :
   - `initialize` et `server/discover` : `_res.capacites_serveur()` au lieu de `_res.CAPACITES_SERVEUR` (adapter les
     deux assertions de `test_hub_ressources_cablage_nr`) ;
   - `resources/read` : `_res.lire(uri, msg_ring, agent_hdr)` ;
   - `skills/list` : `_res.lister_skills(msg_ring, agent_hdr)` ; `skills/get` :
     `_res.obtenir_skill(uri, msg_ring, agent_hdr)`, `None` rendant `-32602` ; les deux par `habiller_resultat`,
     appelés via `asyncio.to_thread` ;
   - vérifier que `tools/forge_mcp_proxy.py` et la validation d'en-têtes laissent passer `skills/*`.
2. **Provenance avant activation** : ne servir que le contenu commité sur la branche intégrée (blob git), puis rejouer
   le pare-feu anti-injection.
3. Essai sur une session interactive (geste owner : variable d'environnement et redémarrage du hub).
4. Les copies restent tant que le headless ne lit pas les skills MCP. Ensuite seulement, retirer la copie
   `~/.claude/skills` pour les surfaces interactives.
