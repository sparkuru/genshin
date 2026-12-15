# Authoring a repository's .release

Adapt the outline below to the user's language and requested conventions. Keep only useful sections, replace placeholders, and omit authoring guidance. For an existing file, preserve its style and unrelated content. Update matching rules in place to avoid contradictory instructions. Leave this skill reference unchanged.

```markdown
# Release conventions

## <When or where the rule applies>
<Describe the required behavior and any exceptions.>

## Template for <output>
<Insert the requested template verbatim or give its path from the Git root.>
```

Preserve placeholders meant to be filled at release time. Save only the agreed rules, without inferring permanent defaults from a single release.

## Git visibility

From the target Git root, check whether Git already tracks `.release` with `git ls-files -- .release`. If tracked, preserve tracking and explain that ignore rules cannot hide tracked changes. Never remove it from the index automatically.

For an untracked file, default to a local convention. Unless the user wants it visible to Git, ensure the root `.gitignore` covers it. Reuse an effective rule there or append `/.release` on its own line, creating the file if necessary. Preserve existing entries and avoid duplicates. Check the effective rule with `git check-ignore -v -- .release`.

If the user wants Git to see the file, skip the default ignore entry. Remove a dedicated `/.release` entry or add a narrow `!/.release` exception if needed, leaving broader rules intact. Verify the resulting visibility with `git status --short --ignored -- .release .gitignore`. Report the files changed and whether `.release` is ignored, visible, or tracked.
