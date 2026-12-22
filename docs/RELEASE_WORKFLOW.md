# Release workflow

SemVer Forge owns canonical version selection, version-file synchronization, and changelog maintenance. It does not create release tags, build packages, or publish GitHub Releases.

ProForge owns the combined package release operation:

1. Read the canonical version and project release configuration from SVF.
2. Synchronize configured version targets and update the changelog's `[Unreleased]` section.
3. Read release notes from `[Unreleased]` when a previous versioned release exists. When no previous release exists, use all existing changelog entries.
4. Build the project's registered package manifests through PKGForge.
5. Require at least one real package artifact and verify that every manifest's package version matches the canonical SVF version.
6. Finalize the changelog entry for that version and commit the release metadata.
7. Create the matching Git tag and push it to the configured `origin` remote.
8. Create the GitHub Release and attach the built package artifacts.

A failed or missing package build stops the workflow before a release tag is created. A tag alone is not a package release.

Use:

```sh
proforge release PROJECT
proforge release PROJECT --yes
```

The release command requires Git, SVF, PKGForge, the GitHub CLI (`gh`), an authenticated GitHub CLI session, a configured `origin` remote, and a clean working tree before it begins.
