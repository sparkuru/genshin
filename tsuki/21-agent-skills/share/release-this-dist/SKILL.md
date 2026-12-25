---
name: release-this-dist
description: Use when the user asks to save project release conventions in .release or to prepare, review, or publish distribution artifacts. Verify the build and release notes, then obtain explicit approval before writing to GitHub.
---

# Prepare a GitHub Release

Use the project's existing entry points. Stop at the requested stage for preparation-only or review-only tasks.

## Load repository conventions

At the start of each run, locate the target project's Git root and check for `.release` there in the original working tree, including untracked or ignored files. If absent, continue with the defaults below. Otherwise read it as plain text or Markdown before proposing release values. Carry the applicable rules into temporary checkouts and CI artifact review. If the file exists but cannot be read, report the problem before making affected decisions.

No fixed schema is required. The file may contain standing release instructions, templates, or both. Apply each rule only to the stages, components, or outputs it covers. Use the user's current instructions first, then applicable `.release` conventions, then skill defaults. Resolve material ambiguities with the user before the affected step. The file cannot grant permissions, waive verification or replace approvals.

For any release output, use the applicable template embedded in `.release` or referenced there by a path relative to the Git root. Resolve missing references before generating the affected output. Apply partial overrides to the default format when no replacement template is specified. Keep collaboration instructions out of public content.

## Save repository conventions

Only when asked to persist conventions, use the [authoring guide](references/release-file.md) to create or update `.release` in the target Git root. Keep one-off overrides local to the run. For a conventions-only request, stop after verifying the edits.

## Identify the release source

Start read-only. Read applicable project instructions and release configuration. Record the Git root, branch or detached state, full HEAD SHA, and staged, unstaged, and untracked changes. Identify the version source, test and packaging commands, artifact formats, and release workflows. Check their triggers and whether they create drafts or publish immediately. Resolve the Git remote and GitHub HOST/OWNER/REPO from the workflow and fetch/push URLs. Ask if the destination is ambiguous.

List all tags pointing at HEAD. Identify the previous version using the component, release line, channel, version ordering, and reachable history. Explain the chosen baseline. Tag creation time alone is insufficient. For a first release, record that there is no previous version. Use project rules and verified changes to propose a version, tag, and stable or prerelease status. Explain the choice and wait for confirmation. Validate a version the user already specified without asking for it again.

Check manifests, relevant lockfiles, or build-time version injection. If the version requires source changes, let the user make and commit them or obtain specific authorization, then confirm the final commit. Check the exact local and destination refs/tags/<tag>, peeling annotated tags to commits. For remote checks, git ls-remote --exit-code with the exact tag ref and its peeled form returns 2 for no match. Distinguish absent, unchecked, and failed checks. Reuse matching tags. Stop on a conflicting commit at either end and preserve the tag. A matching remote tag needs no push.

## Default release naming

Unless the user or applicable `.release` rules specify otherwise, use the project's established distribution name for `PROJECT` and the same version string throughout. For example, with `v1.0.0-1000`:

| Output | Default pattern | Example |
| --- | --- | --- |
| Release title | `PROJECT vA.B[C].D-abcd` | `PROJECT v1.0.0-1000` |
| Git tag | `vA.B[C].D-abcd` | `v1.0.0-1000` |
| Asset | `PROJECT-vA.B[C].D-abcd.ext` | `PROJECT-v1.0.0-1000.tar.gz` |

Use a single patch digit `D` from 0 through 9. Form `abcd` by concatenating the major digit, the minor version padded to two digits, and the patch digit. For a patch increment after `v1.2.9-1029`, propose `v1.3.0-1030` at version review.

Preserve the complete file extension. Resolve naming conflicts with package requirements or duplicate asset names before staging. Use the final filenames in the manifest and notes. If the next version is ambiguous, confirm the proposed value with the user during version review.

## Choose a workspace and verify the packages

Prefer verified artifacts from a successful official CI job for the confirmed SHA and target. For a local build, use a clean checkout at that SHA. If the user's checkout contains edits or stale inputs that could enter the package, build in a fresh temporary checkout. Preserve user files, configuration, and pre-existing outputs.

Inspect the project's output conventions before choosing a destination. Use a suitable dist/, build/, or equivalent directory when available. If none exists, create the expected output directory or work in a fresh temporary workspace under /tmp. Standard build commands may create their normal outputs and caches there. Stage final deliverables in a fresh per-run directory. Use an ignored project output path or an external workspace so generated files stay out of Git status. If a fixed output path would overwrite earlier files, use a fresh checkout. Keep scratch downloads, logs, and intermediates under /tmp unless the user specifies a destination.

Run the project's actual tests and build and packaging commands for local builds. Preserve the native distribution format. Unpack, install, or execute the final package as appropriate and check its version, target platform, required files, and permissions. Record checks actually performed and explain skipped checks. Stop on failed required checks. For each upload, record its unique asset name, absolute path, platform, and SHA-256 of the final bytes. Select files individually and exclude logs and internal metadata.

Compare the original checkout's final status and diff with the initial state. Preserve unrelated changes. Clean up only confirmed task-owned scratch files that are safe to remove. Avoid broad Git cleanup or resets. Retain and report the exact paths of deliverables needed for review, upload, or recovery.

## Review the notes

By default, create `notes.md` alongside the staged deliverables in the per-run distribution directory. Use the applicable template or the [default release notes template](references/release-notes.md). Fill placeholders from verified facts and the final manifest. Keep the notes out of the upload asset list.

By default, include a FUNCTION tree under Features in every release alongside the feature summary. Cover all shipped user-facing capabilities on the first release and only additions since the previous release thereafter. Follow the tree format and baseline rules in the default template.

Show the full proposed release body from the file and record its SHA-256. Give the absolute path, tell the user they can edit the file directly, and ask them to confirm the displayed text or reply after saving edits.

On each review reply, reread the file and compare its SHA-256 with the last version shown before applying edits or accepting approval. If the file changed, preserve the user's edits and summarize the differences. Apply any requested revisions to the current file. After any change, show the full updated body, record its new SHA-256, and ask for confirmation again. Proceed only when the user confirms the unchanged version last shown. Keep remote operations read-only through this review.

## Authorize the remote operations

After approval of the notes, present a separate action summary with the actual values and wait for explicit authorization of that summary.

- Full build commit SHA, version, tag, local and remote tag states, and exact tag creation, reuse, or push operations.
- Absolute path and SHA-256 of the reviewed notes, release title, stable or prerelease status, and latest designation if publishing.
- Git remote name and push destination, GitHub HOST/OWNER/REPO, release entry point or existing draft URL, and the full asset manifest.
- Ordered remote operations, who creates the release, CI effects of pushing the tag, and final state: keep as draft or publish publicly.

If CI creates the release, let CI be its sole creator. Identify its draft by repository and tag if a URL is not available yet. Stop if the match is ambiguous or CI would publish before approval or asset verification. Resolve the workflow conflict before pushing. Approval of the notes alone grants no remote write authority. If any summarized value changes, present the updated summary for authorization. Submit changed notes for review first.

## Execute, verify, and recover

Recheck the remote tag, existing releases including drafts, and local notes and asset hashes before acting. Treat access and network errors as unresolved. If already public, report the existing release and stop without edits or reuploads. For an existing draft, verify its URL, tag, title, body, channel, and assets. Resolve differences only as authorized.

When authorized, create the exact tag at the confirmed SHA according to project conventions and push only the exact tag refspec. Never force-push or include branches. Read and peel the remote ref again and compare its commit with the build SHA. The gh flag --verify-tag checks existence only.

Pass -R "$repo" to every gh release command, with repo set to the confirmed HOST/OWNER/REPO. After remote commit verification, wait for the designated CI draft or run gh release create "$tag" -R "$repo" --verify-tag --draft --title "$title" --notes-file "$notes" with --prerelease when approved. Verify the draft identity before using gh release upload for each missing asset.

Compare the complete remote asset list, names, upload states, and SHA-256 digests with the manifest. If the service provides no digest, download into a fresh directory and hash the bytes. Pause on mismatches, extra assets, or unverifiable uploads. Verify the remote title and notes. Leave a draft-only release in draft. After successful verification and explicit approval to publish, use gh release edit with --draft=false and the approved --latest=true or --latest=false setting, preserving the channel.

After partial failure, requery and report the remote tag state, draft URL, uploaded and missing assets, and any unknowns. Resume from verified state. Upload only missing files, preserve tags and existing assets, and reuse the confirmed draft. Finally read back the release URL, visibility, channel, latest status where applicable, tag commit, and remote assets. Report completion only after the remote state matches the authorization.
