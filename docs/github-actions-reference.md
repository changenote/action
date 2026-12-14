# Lower-level GitHub Actions

Use these Actions when the workflow manages separate release operations and project package-manager setup.
Use `/setup` to share a trusted CLI in one job and `/prepare` for project tools and offline caches.
For automatic setup, use root's [config-driven release operations](github-actions.md#config-driven-github-publication).
For project-owned publication scripts, use the [root Action guide](github-actions.md#root-action-post-merge-commands).

- [Requirements](#requirements)
- [CLI setup](#cli-setup)
- [Environment preparation](#environment-preparation)
- [Release PR workflow](#release-pr-workflow)
- [Publication inspection](#publication-inspection)
- [Publication workflow](#publication-workflow)
- [Inputs and outputs](#inputs-and-outputs)
- [Recovery and limits](#recovery-and-limits)

For contributor PRs, use the read-only [check Action](checks.md#github-action-report).

## Requirements

The Release PR and publication Actions require Linux, Bash, Git, `gh`, `jq`, and a clean checkout.
Ubuntu GitHub-hosted runners include these tools.
For reproducible runs, pin `version` to an exact stable CLI release with a `v` prefix.

- Run at the repository root.
- Package version files, lockfiles, changelogs, and `.changenote/releases.json` must not be symlinks.
- For standalone operations, use the same project tool versions as preparation. Set `RUSTUP_TOOLCHAIN` explicitly when it must override checked-in Rust toolchain files.
- Prepare the package managers and cached dependencies required by [lockfile synchronization](https://github.com/changenote/changenote/blob/main/docs/configuration.md#automatic-lockfile-synchronization).
- Select a CLI version compatible with the reviewed Action SHA.
  - Use the same exact `version` across PR generation, inspection, and publication to avoid changes between jobs.

## CLI setup

Use [Setup](../setup/README.md) to install the CLI without a consumer checkout or GitHub token.
Installation needs network access to uv distribution servers and PyPI, and a compatible prebuilt wheel.
See [CLI installation](development.md#cli-installation) for local setup.

| Input | Default | Behavior |
| --- | --- | --- |
| `version` | `latest` | Latest stable PyPI CLI, or an exact stable version with a required `v` prefix, such as `v0.13.0`. |
| `uv-version` | Empty | Use setup-uv's default version. |

The Action SHA pins Action code, not CLI `latest`.

| Output | Meaning |
| --- | --- |
| `cli-path` | Absolute trusted executable path; valid only in this job. |
| `version` | Exact installed CLI version with a `v` prefix. |

Pass these outputs to later Actions' `cli-path` and `version` inputs to reuse the same installation.
Never use a path from contributor data or transfer it between jobs.

## Environment preparation

Use [Prepare](../prepare/README.md) for project tools and offline dependency caches before standalone operations.
It requires Linux, Bash, Git, `gh`, `jq`, and standard coreutils, but no consumer checkout.
Run it on `workflow_dispatch` or a normal `push` to the selected base branch, not a forced push, branch deletion, or contributor PR event.
Every scope needs only `contents: read`.

| `operation` | Environment selected |
| --- | --- |
| `manage-pr` (default) | Current pending release plan. |
| `inspect` | Latest saved batch's parent configuration and consumed notes. |
| `publish` | Same batch scope, guarded by the required `expected-release-commit`. |
| `auto` | Saved-batch scope and the current pending PR plan. |

These scopes select preparation only. Use `inspect` to prepare for discovery and `publish` after inspection or external CI selects the exact commit.

| Input | Default | Behavior |
| --- | --- | --- |
| `cli-path` | Empty | Install `version`, or reuse a trusted same-job Setup output. |
| `version` | `latest` | Stable PyPI CLI; exact versions require a `v` prefix. |
| `operation` | `manage-pr` | One of the four scopes above. |
| `github-token` | `github.token` | Repository token with contents read permission. |
| `base-branch` | Empty | Use the repository default branch; the workflow must run on that branch. |
| `expected-release-commit` | Empty | Required full lowercase 40-character batch SHA for `publish`; rejected for other scopes. |
| `node-version` | `lts/*` | Node.js for configured npm lockfiles. |
| `npm-version` | Empty | Use npm bundled with Node.js, or select an exact stable `x.y.z` version. |
| `rust-toolchain` | `stable` | Rust toolchain for configured Cargo lockfiles, not CLI installation. |
| `uv-version` | Empty | Use setup-uv's default for CLI installation and configured uv lockfiles. |

Do not assume caches transfer between jobs. See [Tool setup](github-actions.md#tool-setup) for lockfile restrictions and private package credentials.
Use the same CLI and project tool versions for preparation and later operations.

| Output | Meaning |
| --- | --- |
| `cargo` | Whether the selected environment requires Cargo. |
| `npm` | Whether the selected environment requires npm. |
| `uv` | Whether the selected environment requires uv lockfile support. |
| `pr-environment-ready` | Whether current PR preparation succeeded or was not requested. |

In `auto`, check `pr-environment-ready` before PR work. A current-plan failure need not block publication of an earlier release.

## Release PR workflow

This two-job example uses `/manage-pr` for PR management and `/publish` for built-in tags and GitHub Releases.
Use the [command-hook workflow](https://github.com/changenote/example/blob/main/examples/actions/command-hooks.yml) when your project owns publication.
Replace each SHA placeholder with a reviewed full commit SHA. The CLI and Action must use compatible release-plan formats.

```yaml
name: Release
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: changenote-release-main
  cancel-in-progress: false
jobs:
  release:
    permissions:
      contents: write
      pull-requests: write
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          ref: main
          fetch-depth: 0
          persist-credentials: false
      - uses: changenote/action/manage-pr@<full-action-commit-sha>
        with:
          base-branch: main

  publish:
    needs: release
    if: ${{ always() && github.ref == 'refs/heads/main' && needs.release.result != 'cancelled' }}
    permissions:
      contents: write
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          ref: main
          fetch-depth: 0
          persist-credentials: false
      - uses: changenote/action/publish@<full-action-commit-sha>
        with:
          base-branch: main
```

Reserve `changenote-release/<base-branch>` for automation. For example, `release/1.x` uses `changenote-release/release/1.x`.
See [branch migration](migration.md#release-pr-branch-names) before upgrading from the previous naming format.

To postpone a release, leave the PR open. Closing it does not cancel pending notes.

`pr-draft` is available on root and `/manage-pr`:

| Value | Creation | Updates |
| --- | --- | --- |
| Empty (default) | Ready PR | Preserve draft status. |
| `create` | Draft PR | Preserve draft status. |
| `always` | Draft PR | Convert managed ready PRs to draft, including unchanged generated trees. |

If draft conversion fails, check the branch and PR text before retrying. Either may already have changed.

Use a CLI that supports `status --include-note-sections`. For native output, configure changelog sections to customize both the Release PR and the changelog.
For GitHub credits or a trusted command, see [Changelog generators](github-actions.md#changelog-generators).
If the PR omits release details, review the generated version files and changelogs.

In repository settings, enable **Actions > General > Allow GitHub Actions to create and approve pull requests**. Branch rules must permit the bot to push the release branch. The Action never approves or merges its PR.

PRs created with the default `GITHUB_TOKEN` do not automatically trigger PR workflows. If CI must run on the Release PR, use a GitHub App token (recommended) or PAT with repository contents and pull requests write permissions. Pass it through `github-token`. Checkout credentials do not select the Action's token.

## Publication inspection

Use `/inspect` with `contents: read` on Linux with Bash, Git, `gh`, `jq`, and standard coreutils. No checkout is needed.
Gate automatic GitHub publication on `publication-needed`, not a nonempty `release-commit`: inspection includes completed batches.

```yaml
name: Publication inspection
on:
  workflow_dispatch:
permissions:
  contents: read
jobs:
  inspect:
    runs-on: ubuntu-latest
    steps:
      - uses: changenote/action/inspect@<full-action-commit-sha>
        with:
          base-branch: main
```

Use a reviewed Action SHA and a compatible CLI `version`. Inspection is advisory, not a reservation or permission to publish. Remote state can change afterward.

The `publication-plan` actions are `create-tag-and-release`, `create-release`, `none`, and `conflict`.
On failure, check the diagnostic. Conflicts return an inspected report with `ready=false`; an empty plan after an error does not mean publication is complete.

## Publication workflow

The two-job workflow allows publication to recover an earlier batch even if PR management fails.
Unlike root, a manual dispatch in this example runs both PR management and publication.
The [CLI repository's release workflow](https://github.com/changenote/changenote/blob/main/docs/development.md#repository-release-workflow) uses its own routing policy.

### Release-tree verification

Merge, squash, and rebase merges are supported. Verification uses the release commit's first parent and the notes consumed by that release.

- With native output, the generated text must match exactly.
- With enabled GitHub or custom generators, reviewers can edit only the new version body in each changelog.
  - Check the text and credits before merging. Verification checks the insertion point, version heading, nonempty body, version boundaries, and unchanged history. It does not prove that the body matches the notes.
  - Inspection, publication, and retries use the reviewed body at the release SHA. They do not need the generator runtime or query GitHub for credits.

The complete reconstructed Git tree must match. Do not edit version files, lockfiles, retained notes, configuration, or unrelated files in the release commit.
To change generators before merge, update the base branch and regenerate the PR. Later configuration changes cannot change verification of an existing release.

If the newest release cannot be verified, investigate it rather than relying on an older release.
Do not use `version --no-lockfiles` for new releases.

### GitHub Release bodies

Keep changelog output enabled. Check that each package's `CHANGELOG.md` at the release commit contains exactly one nonempty entry for the released version.
Later changelog edits cannot fix that release body.

Inspect entries locally with [`release-notes`](https://github.com/changenote/changenote/blob/main/docs/releases.md#read-a-release-entry).

### Saved-batch compatibility

Upgrade the Action before enabling file-free CLI releases. Use `release-commit` and `releases` instead of reading `.changenote/releases.json`.

For historical batches containing `notes`, use matching old tooling or inspect missing or conflicting publication manually. These batches require complete existing publication.
Do not edit committed batch data or rewrite GitHub Release text. See [file-free rollout and recovery](migration.md#file-free-release-identity).

### Remote state

Check that existing remote tags point to the selected commit and each existing Release has a matching tag and is not a draft.

Use `/publish` for full GitHub publication. For tags or scripts alone, see the [root target matrix](github-actions.md#operations-and-inputs).
To retry post-merge scripts, re-run the original eligible workflow. Scripts must handle partial publication safely.

## Inputs and outputs

The setup and preparation interfaces are listed under [CLI setup](#cli-setup) and [Environment preparation](#environment-preparation).
The [check Action reference](checks.md#github-action-report) covers PR coverage, exemptions, and reports.
For the root interface, see [Operations and inputs](github-actions.md#operations-and-inputs) and [Outputs](github-actions.md#outputs).

| Action | Input | Default |
| --- | --- | --- |
| All public Actions | `version` | `latest`; or an exact stable PyPI CLI version with a required `v` prefix |
| Release PR, Publication, Inspection | `github-token` | Workflow token |
| Release PR, Publication, Inspection | `base-branch` | Repository default branch |
| Release PR | `commit-message` | `chore(release): version packages` |
| Release PR | `pr-title` | `chore(release): version packages` |
| Root | `publish-script`, `release-script` | Empty; no custom publication |
| Release PR | `allow-changelog-script` | `false`; set `true` only for a trusted generator command |
| Release PR | `pr-draft` | Empty; also accepts `create` or `always` |
| Operation Actions | `cli-path` | Empty; or a trusted same-job `/setup` output |
| Publication | `expected-release-commit` | Empty; retain latest-batch selection |

After external CI, pass the full lowercase 40-character `release-commit` from inspection as `expected-release-commit` to avoid publishing a different batch.

See the outputs for [PR management](../manage-pr/README.md#outputs), [inspection](../inspect/README.md#outputs), and [publication](../publish/README.md#outputs).
Read publication outputs only after success. `published` and `published-packages` describe GitHub changes, not registry uploads.

## Recovery and limits

Disable the Release workflow to stop automation.

After a partial failure, retry the latest validated batch before merging another Release PR.
History rewrites or manual batch edits require manual inspection.
Never move tags automatically.
For the CLI repository's retry procedure, see [Repository release workflow](https://github.com/changenote/changenote/blob/main/docs/development.md#repository-release-workflow).
For the Action repository cutover, see [Migration](migration.md).

If PR creation or cleanup fails, inspect the marked PR and branch before retrying. Do not delete a branch without checking its commit and PR history.

Before production use, verify repository permissions, branch rules, and App-token CI behavior in a disposable repository.
