# Release Process

1. Review the requested release scope and current Git state.
2. Complete the read-only audit required by `AGENTS.md`.
3. Run tests, lint, type checks, and project-specific integration checks.
4. Inspect dependency declarations and security-sensitive changes.
5. Use SemVer Forge to select and synchronize the canonical project version.
6. Use SVF changelog maintenance to ensure the unreleased history is represented.
7. Build packages through PKGForge.
8. Require at least one actual artifact whose package version matches the canonical project version.
9. Finalize the changelog entry and commit release metadata.
10. Create and push the matching Git tag.
11. Publish the GitHub Release with its release notes and package artifacts.
12. Verify the published release and attached assets.

ProForge owns the combined release workflow and coordinates SVF, PKGForge, Git, and GitHub. SVF does not create tags or publish releases. PKGForge does not manage release lifecycle. A release is not complete without a version-matching package artifact attached to the published GitHub Release.

Never publish from an unverified working tree. Do not claim a release is complete until the published artifact and release page have been checked.
