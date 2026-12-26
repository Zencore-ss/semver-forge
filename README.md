# SemVer Forge

Automatic project version tracking. SemVer Forge provides six project commands:

- `init`: initialize version tracking.
- `next`: inspect Git history, choose the correct SemVer increment, and update configured version files.
- `sync`: synchronize configured metadata to the current canonical version.
- `release`: mark a release point in history: version synchronization, changelog notes, a release commit, and a verified tag.
- `config`: inspect and manage system, user, and project configuration.
- `check`: inspect project version synchronization and configuration without writing.


## Install
if you are operating this from the Android Linux terminal emulator application known as termux you may alternatively build from source yourself using the termux-create-package command if installed pointing it at the package manifest file located in packaging/termux/semver-forge.yaml
you may alternatively as well use the build script that is in the same directory folder 
if you would like to just download and install pre-built versions of this package or any other packages that I have built I invite you to check out https://github.com/GR00T-User-706/zencore.git 

either way that you choose to install this application a functions the same unless you intentionally install older versions 

SemVer Forge requires Python 3.10+ and Git.

```sh
python -m pip install .
svf --help
```
The package exposes `svf` as its primary executable and retains `semver-forge` as a compatibility alias. The Python distribution remains `semver-forge`. Existing pipx installations can be upgraded from the repository with `pipx install --force .`.

## Initialize a project

Run this from the project directory:

```sh
svf init
```

Initialization inspects existing project metadata, chooses a canonical version source, detects compatible synchronization targets, and writes `.semver-forge.toml`. Existing version values are preserved. Conflicting version sources must be resolved before initialization.

## Calculate and apply the next version

```sh
svf next
```

SemVer Forge inspects commits since the last processed Git boundary and applies the highest qualifying impact:

| Commit impact | Version change |
|---|---|
| Breaking change (`!` or `BREAKING CHANGE:`) | Major |
| `feat` | Minor |
| `fix`, `perf` | Patch |
| Docs, tests, style, refactor, build, CI, chore | No version change by default |

The command updates configured version files when a version change is warranted. It records the processed Git commit in `.semver-forge.toml`, so running `next` again does not count the same commits twice.

Preview without writing:

```sh
svf next --dry-run
```

## Synchronize metadata

```sh
svf sync
```

By default, `svf sync` copies the canonical version to configured targets. Use
`svf check --debug` to inspect those references without writing. To find additional
supported metadata and synchronize it, run `svf sync --discover`.

Discovery scans nested directories, including YAML manifests with a single
unambiguous version field. It skips Git internals, dependency trees, virtual
environments and common build directories. It keeps distinct patterns in the
same file and skips duplicates. It validates the proposed configuration
before writing and saves new targets after verifying the synchronized files. To supply an explicit version for the canonical
source and all targets, use `svf sync --version VERSION`.

## Create a local release

```sh
svf release --dry-run
svf release
```

The release command plans the next version from Git history, synchronizes version files and metadata, updates the changelog, creates the release commit, tags it, and verifies the tag points at the release commit. It never runs test or build commands and never publishes; run tests and package builds with your build tooling, and keep publishing outside SemVer Forge. Preview without writing using `--dry-run`, generate notes only with `--notes-only`, pin an exact version with `--override VERSION`, and authorize non-interactively with `--yes`.

## Configuration

Configuration is layered in this order: system (`/etc/svfconfig`, or `$PREFIX/etc/svfconfig` in Termux), user (`~/.svfconfig`), then project (`.semver-forge.toml`, with `semver-forge.toml` supported as a legacy filename). Project values take precedence. Use `svf config` to print the project TOML, and `svf config --list` to list recognized keys. Use `--verbose` for scope and effective-value details. See [the example configuration](config/semver-forge.example.toml), [configuration reference](docs/CONFIGURATION.md), and `man svf-config` for TOML syntax and the complete schema.

Examples:

```sh
svf config
svf config --get commits.types.feat
svf config --set commits.types.feat '"minor"'
svf config --global --set git.tag_prefix '"v"'
svf config --system --edit
```

Reads do not create configuration files. Writes create parent directories as needed, validate TOML and effective required settings, preserve unrelated configuration text, and use atomic replacement. System-scope writes may require elevated permissions.

## Read-only diagnostics

```sh
svf check
svf check --json
svf check --verbose
svf check --debug
svf --json check --debug
```

`svf check` lists synchronized files and flags individual problems. Use
`--verbose` for the full report, including configuration scopes and discovery.
Use `--debug` to see each key or pattern, where it matched, and the expected
and observed versions. The check runs locally and leaves project files alone.

A completed check normally exits `0`. With `--debug`, the exit status is `0`
for matching versions, `1` for drift, or `3` for an inspection error.
See the [CLI reference](docs/CLI_REFERENCE.md#check) for details.

## Versioning rules

Conventional Commit types are classified using the project's configured `[commits.types]` table. Breaking changes take precedence over features, and features take precedence over fixes. Unrecognized and ignored commit types do not trigger a version change by default.

Git is required for `next`, because commit history is the input to version selection. `init` can create project configuration without Git, but automatic version selection requires a Git repository.

## Tests

Run the test suite with:

```sh
./tests/run-tests.sh
```

## Project standards

See [PROJECT_STANDARDS.md](docs/PROJECT_STANDARDS.md) for the project-specific documentation, packaging, contribution, and validation standards.
