# Release Process

1. Review requested release scope and current Git state.
2. Complete the read-only audit required by `AGENTS.md`.
3. Run tests, lint, type checks, and project-specific integration checks.
4. Inspect dependency declarations and security-sensitive changes.
5. Update the canonical version and all intentional mirrors.
6. Add the release entry to `CHANGELOG.md`.
7. Update user and developer documentation.
8. Build packages using the project's packaging workflow or PKGforge.
9. Inspect artifacts using the validation tools for each package format.
10. Test installation in a clean environment.
11. Review the final diff and confirm no unrelated files are included.
12. Create the version tag on the exact release commit.
13. Publish artifacts and release notes using the authorized process.
14. Verify published files, metadata, checksums, and release page.

The `svf release` command automates the version-ownership steps of this process: it plans the version from Git history (step 5), updates the changelog (step 6), creates the release commit, tags the release commit (step 12), and verifies the tag points at the release commit. It never runs tests or builds: step 3 belongs to the caller, and metadata generation and package builds (steps 8 through 10) belong to PKGForge, sequenced by ProForge. Publishing (steps 13 and 14) always remains manual.

Never publish from an unverified working tree. Do not claim a release is complete until published artifacts have been checked.
