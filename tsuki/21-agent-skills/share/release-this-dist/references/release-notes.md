# Release notes template

Draw from the project changelog, the component's diff from its previous release to the confirmed commit, and verified pull requests. Replace placeholders and omit empty sections. Include compatibility claims, test results, or user impact only when verified. Keep maintainer checklists, internal logs, and TODOs out of the public notes.

Build the FUNCTION tree from verified public interfaces, documentation, and package behavior at the confirmed commit. For the first release, inventory all available user-facing features. For later releases, compare with the selected previous release of the same component and include only newly available capabilities, including new modes of existing commands. Keep fixes, renames, and removals in the relevant change sections. If the comparison is unresolved, verify the baseline before claiming there are no additions.

Use the project or component as the root. Group entries by user task or functional area. Give each operation its own leaf. Wrap the full command, UI path, or API signature in backticks, then add a semicolon, a space, and a concise result. Preserve meaningful flags and argument order. Use placeholders for user inputs and secrets. Adapt the branches to the product and use the language of the notes. For a release with no additions, keep the tree with a single leaf reading “No new features” in that language.

## <Component> <version>

<Introduce the project and its purpose on first release. Otherwise summarize the most important change. Identify the channel for a prerelease.>

### Features

<Summarize the main capabilities on first release or the benefits of new features since the previous release. Omit this paragraph if there are no additions.>

#### FUNCTION tree

```text
<PROJECT-NAME>
├── <TASK-GROUP>
│   ├── `<DEFAULT-ACTION>`; <DEFAULT-BEHAVIOR>
│   ├── `<ACTION> <OPTION>`; <MODE-SPECIFIC-BEHAVIOR>
│   └── `<ACTION> <INPUT>`; <RESULT>
└── <ANOTHER-TASK-GROUP>
    ├── `<OPERATION>`; <RESULT>
    └── `<RELATED-OPERATION>`; <RESULT>
```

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
