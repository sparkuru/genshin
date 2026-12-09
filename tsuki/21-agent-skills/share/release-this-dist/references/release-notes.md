# Release notes template

Draw from the project changelog, the component's diff from its previous release to the confirmed commit, and verified pull requests. Replace placeholders and omit empty sections. Include compatibility claims, test results, or user impact only when verified. Keep maintainer checklists, internal logs, and TODOs out of the public notes.

## <Component> <version>

<Summarize the most important change in one or two sentences. Identify the channel for a prerelease.>

### Notable changes

- <Describe an observable change and link to its verified pull request.>

### Breaking changes and migration

<Identify affected versions and previous behavior. Give the verified migration steps.>

### Download and install

| Platform and architecture | Asset | Installation or usage |
| --- | --- | --- |
| <Target> | <Exact filename> | <Project-supported instructions> |

### SHA-256 checksums

Run `sha256sum <filename>` or `shasum -a 256 <filename>` in the download directory and compare the result with the listed digest.

```text
<full SHA-256>  <filename>
```

[Full changelog](https://<host>/<owner>/<repo>/compare/<previous-tag>...<release-tag>)

For a first release, use the commit history at the release SHA. Verify the repository and comparison range before including the link.
