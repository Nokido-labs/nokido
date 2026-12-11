# Mirrors and provenance

You may be reading Nokido on GitHub, GitLab, Codeberg, SourceForge or Hugging Face. This page says what each copy is.

## The chain

```
private development repo (branch alpha)
  └─ tools/forge_dist_publish.py   curated snapshot: export rules, owner identity genericised, checks
       └─ github.com/Nokido-labs/nokido   PUBLIC SOURCE, branch main + version tags
            └─ workflow "Release to PyPI"   wheel + sdist, release assets (docsets, knowledge pack, SHA256SUMS)
                 └─ workflow "Miroirs publics"   push main + tags, never forced, to GitLab / Codeberg / SourceForge / HF
```

1. **Snapshot, not history.** Each release is one curated snapshot commit; history is flattened on purpose
   (see `docs/DECISIONS.md`). The commit message names its source: `Curated snapshot of source <sha>`.
2. **What is left out, and why**: `.gitattributes` (`export-ignore`) and `.git-publish-rules.json` (blocked paths,
   each with its reason). Nothing private leaves: mirrors are cloned anonymously from the public repo.
3. **Where to contribute**: issues, pull requests, discussions → <https://github.com/Nokido-labs/nokido>.
   Mirrors are read-only; a mirror that diverges on `main` says so instead of being overwritten.
4. **Commit SHAs in `CHANGELOG.md`** (`alpha 6c1692ccc..11ff2f7fa`) belong to the PRIVATE development repo: they do
   not resolve on any public copy. The only public anchor is the snapshot commit of each tag and its
   `RELEASE_MANIFEST.json` release asset.
5. **Release assets** (not in git): documentation packs `nokido_pack_docset-*`, the pre-vectorised knowledge
   pack `nokido_knowledge_pack_<version>.npz`, wheel + sdist, `SHA256SUMS.txt`. Verify before use:
   `sha256sum -c SHA256SUMS.txt`. Usage: `docs/wiki/19-Knowledge-Pack.md`.

## Agents landing here

Read `AGENTS.md` first (entry-point hierarchy, cold-clone rules), then `RULES_SHARED.md`.
