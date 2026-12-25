# GitHub release Actions

Choose an entry point for your workflow:

| Goal | Guide |
| --- | --- |
| Install tools and publish tags and GitHub Releases | [Config-driven publication](#config-driven-github-publication) |
| Configure version text and contributor links | [Changelog generators](#changelog-generators) |
| Run project-owned publication scripts after a verified merge | [Root Action](#root-action-post-merge-commands) |
| Validate the release commit in separate CI jobs | [External CI and artifacts](#external-ci-and-artifacts) |
| Manage separate release operations and project tool setup | [Lower-level Actions](github-actions-reference.md) |
| Check contributor PR notes without publication | [PR note checks](checks.md#github-action-report) |

Built-in publication creates Git tags and GitHub Releases, not registry artifacts.
Keep changelog output enabled for GitHub Releases. Tags-only and script-only work can use disabled changelog output.
The CLI repository owns its [release routing and registry setup](https://github.com/changenote/changenote/blob/main/docs/development.md#repository-release-workflow).
For CLI installation and local checks, see [Development](development.md).
For the repository move and production cutover, see [Migration](migration.md).

## Root operations and reusable Actions

Use the root for a complete workflow, or compose single-purpose Actions for separate jobs, permissions, external CI, and approvals.
Enable trusted scripts or built-in publication through their inputs. Do not pass `operation` to root: GitHub can warn about undeclared inputs without failing.
See the [entry-point overview](../README.md) to choose an Action.

To reuse one installation, run `/setup` once and pass its trusted `cli-path` to subsequent Actions in the same job.
Never take the path from contributor data or pass it between jobs. Use the same exact CLI and project tool versions across jobs.

For standalone preparation, choose the [environment scope](github-actions-reference.md#environment-preparation) for your operation.
Set root `prepare: 'false'` after caller-owned preparation, including a previous `/prepare` step.
You still need the CLI and, for scripts, uv and Python 3.
Custom build dependencies remain caller-owned.
For removed interfaces and coordinated pin updates, see [Migration](migration.md#composable-action-interfaces).

## Root Action: post-merge commands

Use `changenote/action@<full-action-commit-sha>` to manage version PRs and run optional project commands after a managed PR is merged.
See [the command-hook workflow](https://github.com/changenote/example/blob/main/examples/actions/command-hooks.yml).
Replace all SHA placeholders with reviewed compatible full commit SHAs.
The root Action needs Bash, Git, `gh`, `jq`, and Python 3 on Linux. Ubuntu runners provide these tools.
For caller-owned preparation, follow the [lockfile synchronization requirements](https://github.com/changenote/changenote/blob/main/docs/configuration.md#automatic-lockfile-synchronization).
Never build the trusted CLI from a contributor PR.

The token needs contents and pull requests write permissions for PR management, including read access for merge association.
If generated PRs must start CI, use a GitHub App token or PAT through `github-token`; the default workflow token does not start PR workflows.

Use trusted Bash script text for `publish-script` and `release-script`.
For example, use `publish-script: uv publish` for prepared Python artifacts or `publish-script: cargo publish --locked` for a prepared crate.
The order is **`publish-script`, built-in tags and Releases, then `release-script`**.
Keep both publication controls false when a script owns tags or Releases.

Run scripts only on a normal base-branch push that merges a managed Release PR. A title or commit message is not authorization.
Merge, squash, and rebase merges are supported. Finish one release before merging the next: only the latest batch in the push is eligible.
An unrelated push will not retry an older batch.

Full-tree verification does not reserve the branch against a later merge. For historical batches containing notes, see [saved-batch compatibility](github-actions-reference.md#saved-batch-compatibility).

Scripts share a disposable worktree at the verified release commit. Do not change HEAD.
Build artifacts there or explicitly use an artifact directory downloaded by the workflow. Retain artifacts before the command exits if retries require identical bytes.
Git pushes need caller-provided Git authentication; setting `GH_TOKEN` alone does not configure a Git credential helper.

Both commands receive:

- `CHANGENOTE_RELEASE_COMMIT`: the verified full commit SHA.
- `CHANGENOTE_RELEASES`: a compact JSON array with `package`, `version`, and `tag` for every package in the batch.
  - Read this array for a monorepo.

The caller supplies trusted command text, runtimes, dependencies, artifacts, credentials, and job permissions.
Do not construct command inputs from PR titles, notes, or other contributor data.
The `github-token` input is not automatically exported to commands.
Pass needed credentials explicitly through the Action step's `env`, such as `GH_TOKEN` for a caller-owned GitHub Release script or the registry's required variable.
A command runs with the job's authority. This is not a security sandbox, and caller-provided secrets remain accessible to trusted code.
Grant `id-token: write` only when the configured publication method needs it.

Project tests, artifact checks, and a package dry run must pass before an upload.
The publication script can enforce those checks at the verified commit.
Metadata verification is not proof that project CI passed.
For separate CI jobs, native runners, independent deployment approvals, or cross-platform artifacts, keep the external-CI structure below rather than compress it into a single command job.
A composite Action cannot set job concurrency or call a reusable workflow as a job.
Configure caller concurrency with `cancel-in-progress: false`, but do not treat it as a durable FIFO queue: newer pending runs can replace older pending runs.

A PR-maintenance failure can leave completed publication work even though the Action failed. Check remote state before retrying.

### Hook retries and migration

A failed publication step cannot undo completed uploads, tags, or Releases.
Re-running the original eligible workflow repeats configured commands from the beginning, even when a GitHub Release already exists.
Scripts must handle already-published versions and partial uploads safely.
If a newer batch blocks a retry, inspect state and recover explicitly. Do not move tags or replace published packages automatically.

Replace `publish-command` with `publish-script` and `release-command` with `release-script` in workflows.

Consumers of the older root Action must restrict invocation to base-branch `push` and `workflow_dispatch` events.
Do not use the root on contributor PRs. Use `/check` for read-only note checks.
Consumers of removed entry points must migrate their workflow and Action SHA together; see [Migration](migration.md#composable-action-interfaces).
No consumer or production workflow is migrated by these examples.

### Hosted handoff and recovery

Local Git/mock tests do not establish release readiness.

| Responsible role | Prerequisite and action | Expected result and unverified path | Restriction |
| --- | --- | --- | --- |
| Repository maintainer | After separate authorization, configure a disposable repository, reviewed Action SHA, branch rules, token, and environments. Merge a managed PR, then re-run its original workflow. | Confirm hosted event delivery, merge association, command order, token scopes, branch permissions, and pending-run behavior. | Do not test with a production Release workflow. |
| Registry/project owner | After artifact review and specific upload authorization, configure credentials or Trusted Publishing and perform a controlled upload followed by the project release step. | Confirm registry ownership, OIDC configuration, deployment approvals, and actual publication. | Dummy-command tests authorize no upload. Never send secrets through chat. |

To stop custom publication, disable the consumer workflow or remove both commands; cancel active runs separately.
Restore the previous reviewed Action SHA and matching workflow to roll back code.
Do not edit saved release batches or move existing tags.
After a partial upload, inspect registry, tag, and Release state before retrying.
Reuse original artifacts if rebuilt bytes would conflict. Fix a faulty published package with a new version.
Yanks and asset removal require separate maintainer authorization.

## Config-driven GitHub publication

Enable `push-git-tags: 'true'` and `create-github-releases: 'true'` for PR management and full built-in GitHub publication.
Keep package settings in `.changenote/config.json`. Select workflow behavior and tool versions with Action inputs.
Before adopting [structured CLI settings](migration.md#structured-cli-settings), upgrade both the Action and CLI.
Use `/setup`, `/prepare`, `/manage-pr`, `/inspect`, and `/publish` for separate stages.

## Minimal workflow

Copy [the root usage example](../README.md#usage) to `.github/workflows/release.yml`.
Replace both SHA placeholders with reviewed full commit SHAs from the corresponding repositories.
Without scripts, a later push can complete an older batch without a new managed merge.
Use [external CI](#external-ci-and-artifacts) when CI must validate the exact release commit before publication.

For a manual operation menu, use [the composed workflow](https://github.com/changenote/example/blob/main/examples/actions/composed.yml).

Before use:

1. Create and commit the package configuration and version files.
2. Enable **Actions > General > Allow GitHub Actions to create and approve pull requests**.
3. Permit the bot to push the managed release branch.
4. If Release PRs must trigger CI, pass a GitHub App token or PAT through `github-token`.
   - PRs created with the default `GITHUB_TOKEN` do not automatically trigger PR workflows.
5. Use Ubuntu runners and the selected base branch for push and manual events.
   - Exclude contributor PR events, forced pushes, and deleted-branch pushes.

Repository settings and token permissions cannot be supplied by package configuration.
Do not merge another Release PR until the current batch and downstream artifacts are complete.

## Small root examples

These job fragments require a reviewed root Action SHA, Linux, a committed package configuration, and checkout with `persist-credentials: false`.
Use them only on the selected base branch with `push` or `workflow_dispatch`, and serialize the caller job with `cancel-in-progress: false`.
Replace SHA placeholders with reviewed full commit SHAs. Manual calls only manage the PR.

Default PR-only use:

```yaml
permissions:
  contents: write
  pull-requests: write
steps:
  - uses: changenote/action@<full-action-commit-sha>
```

Registry plus GitHub publication; the caller must supply build dependencies and registry credentials or approved Trusted Publishing:

```yaml
permissions:
  contents: write
  pull-requests: write
steps:
  - uses: changenote/action@<full-action-commit-sha>
    with:
      publish-script: bash scripts/publish.sh
      push-git-tags: 'true'
      create-github-releases: 'true'
```

Script-only publication; scripts own any external writes:

```yaml
permissions:
  contents: write
  pull-requests: write
steps:
  - uses: changenote/action@<full-action-commit-sha>
    with:
      publish-script: bash scripts/publish.sh
      release-script: bash scripts/release.sh
```

Tags-only publication, including disabled changelog output:

```yaml
permissions:
  contents: write
  pull-requests: write
steps:
  - uses: changenote/action@<full-action-commit-sha>
    with:
      push-git-tags: 'true'
```

Draft PR behavior; the same input is supported by `/manage-pr`:

```yaml
permissions:
  contents: write
  pull-requests: write
steps:
  - uses: changenote/action@<full-action-commit-sha>
    with:
      pr-draft: always
```

Use `always` if even an update with no generated changes must return the PR to draft. See [draft options](github-actions-reference.md#release-pr-workflow).

## Change source links

To include commit links, set `changelog.source_repository_url` to a canonical `https://github.com/<owner>/<repo>` URL.
For older CLIs such as `v0.13.0`, use `changelog.source_repository` instead.
These commits identify note edits, not necessarily the complete implementation. Include PR links explicitly.

Use the same exact compatible CLI version for PR generation, inspection, and publication.
Keep changelog output enabled for GitHub Releases and standalone publication inspection.
See the CLI [source-link rules](https://github.com/changenote/changenote/blob/main/docs/notes.md#automatic-commit-source-links) and [rollout limits](development.md#source-link-rollout).

## Changelog generators

Select `changelog.generator` in `.changenote/config.json`. Use one reviewed Action SHA and the same exact compatible CLI for all jobs, including checks.
Use [structured settings](migration.md#structured-cli-settings) with a compatible CLI. CLI `v0.17.0` accepts only the legacy forms below. CLI `v0.15.0` does not support generators.
The CLI [changelog guide](https://github.com/changenote/changenote/blob/main/docs/changelogs.md) defines the generator contract.

- Omit the setting or use `"generator": {"type": "native"}` for built-in sections, templates, and optional [commit links](#change-source-links). The legacy value is `"native"`.
- For PR and contributor links, set `"generator": {"type": "github"}` and `"source_repository_url": "https://github.com/owner/repo"` under `changelog`.
  - The legacy form uses `"generator": "github"` and `"source_repository"`.
  - Use the caller's repository. Root and `/manage-pr` check it against `GITHUB_REPOSITORY` and pass the selected base branch to the CLI.
  - The CLI uses `gh api graphql` with the Action's token to look up merged PRs from note history. Missing data can leave credits incomplete. Check warnings and review the links.
- For a custom Markdown body, use a command array. Review the command, its dependencies, and the trusted base branch before you set `allow-changelog-script: 'true'` on root or `/manage-pr`.
  - The default is `'false'`. A config file cannot grant permission. Do not enable the command in contributor PR workflows.
  - Supply the runtime and dependencies. The CLI runs the command once per nonempty generation in a temporary checkout of the base branch, not the caller's working directory.
  - On Linux, the CLI passes only `PATH`, `TMPDIR`, `TEMP`, `TMP`, and `SystemRoot` if set, not the management token, registry credentials, or the full workflow environment. This is not a sandbox. Do not change project files or Git state.

For example, save this script as `scripts/changelog.sh`:

```bash
set -euo pipefail
jq -e '{releases: [.releases[] | {package, body: (
  if .notes == [] then "Released with the fixed group."
  else "### Highlights\n\n" + (.notes | map(.summary) | join("\n\n")) end
)}]}'
```

Under `changelog`, set `"generator": {"type": "script", "command": ["bash", "scripts/changelog.sh"]}` and opt in as described above.
The legacy form is `"generator": ["bash", "scripts/changelog.sh"]`.
The script receives raw notes for the batch as JSON on stdin. It must return JSON on stdout with one nonempty body per package, without the version heading.
The CLI does not apply sections or templates to custom output. A failed command or invalid response stops PR generation without a fallback.

With no pending releases or with `changelog.enabled: false`, neither lookup nor script runs.
`status --include-note-sections` is an offline native preview. For enabled GitHub and custom generators, the PR shows the actual version entries from `release-notes`.
Review the changelog files if details exceed the PR size limit. Regeneration can overwrite manual edits on the managed branch.

The generator is independent of `publish-script` and `release-script`. It does not enable publication or change managed-merge routing.
[Publication verification](github-actions-reference.md#release-tree-verification) uses the merged bodies without another lookup or command.
A root invocation can separately generate a new PR for pending notes. Use `/inspect` and guarded `/publish` to retry only GitHub publication.

## Tool setup

CLI installation needs access to uv distribution servers and PyPI, and a compatible wheel. See [CLI installation](development.md#cli-installation).

Prepare for the configuration at the release parent, not just the current project. Historical releases can require different lockfile tools.
The Action prepares and stages `Cargo.lock`, `uv.lock`, and `package-lock.json` for primary and additional version files.
Do not use a `package.json` owned by `pnpm-lock.yaml` or `bun.lock` for automated releases with this Action. It can select an ancestor npm lockfile instead. Caller-owned preparation alone does not change which files the Action stages.

Preparation needs network access. Lockfile synchronization uses offline commands during generation and publication replay.
Do not rely on npm lifecycle scripts, uv project installation, or source builds during preparation.
Configure private package credentials through the package manager's normal configuration.
Do not depend on the Action's write token for dependency downloads.

Use the same Node.js, npm, Rust, and uv versions for PR generation, selection, and publication.
Version differences can change lockfiles and cause full-tree verification to fail.
Pin tool versions when reproducible lockfiles are required.
Check the CLI's [lockfile restrictions](https://github.com/changenote/changenote/blob/main/docs/configuration.md#automatic-lockfile-synchronization) before enabling preparation.

## Operations and inputs

| Create Releases | Push tags | Requested built-in work |
| --- | --- | --- |
| `false` | `false` | None; eligible custom scripts can still run. |
| `false` | `true` | Tags only. |
| `true` | `true` | Tags and GitHub Releases. |
| `true` | `false` | Input error, even when tags already exist. |

Use literal `true` or `false`. Historical note-bearing batches require complete existing tags and Releases regardless of target controls. Do not use scripts for them.

Use separate jobs if downstream work must be independent of PR-management failure.

| Input | Default | Rule |
| --- | --- | --- |
| `version` | `latest` | Stable PyPI CLI version; exact versions require a `v` prefix. |
| `github-token` | `github.token` | Contents and pull requests write for root and PR management. Inspection needs only contents read; publication needs contents write. |
| `base-branch` | Repository default branch | Root and preparation must run on this branch. |
| `cli-path` | Empty | Reuse the trusted same-job executable returned by `/setup`; otherwise install `version`. |
| `prepare` | `true` | Prepare pending PR work and selected-batch replay tools; set `false` after caller-owned preparation. |
| `node-version` | `lts/*` | Node.js for configured npm lockfiles. |
| `npm-version` | Bundled npm | Optional exact stable npm version. |
| `rust-toolchain` | `stable` | Toolchain for configured Cargo lockfiles. |
| `uv-version` | setup-uv default | uv for CLI installation and configured uv lockfiles. |
| `commit-message` | `chore(release): version packages` | Generated release commit message. |
| `pr-title` | `chore(release): version packages` | Managed PR title. |
| `allow-changelog-script` | `false` | Set `true` only to run a trusted [changelog generator](#changelog-generators) during PR generation. |
| `publish-script`, `release-script` | Empty | Trusted Bash scripts at a verified managed merge. |
| `push-git-tags` | `false` | Generate and push local annotated tags. |
| `create-github-releases` | `false` | Create Releases; requires explicit tags. |
| `pr-draft` | Empty | Empty creates ready PRs; `create` drafts new PRs; `always` also converts existing ready PRs to draft on updates, including unchanged trees. |

For tags-only or script-only retries, re-run the original eligible invocation with the same controls.
For full publication after CI, use the [guarded standalone workflow](#external-ci-and-artifacts).

## Outputs

Read outputs only after a successful Action step, except documented failure reports from `check` and `inspect`.

- `release-commit`: the selected verified commit, or empty.
- `releases`: compact JSON for every package in the batch:

  ```json
  [{"package":"pkg-a","version":"1.2.3","tag":"v1.2.3"}]
  ```

- `published`: whether this run created a remote tag or GitHub Release.
- `published-packages`: only packages changed remotely during this run.
- `publication-plan`: requested GitHub work, including `create-tag` for tags-only work.
- `publication-needed`: whether requested GitHub work is incomplete. This neither selects registry scripts nor proves registry publication.
- `ready`: stays false until all requested release work completes. Script exit success does not prove registry publication state. This is not a CI result or publication authorization.
- `has-notes`, `pr-number`, `pr-operation`: PR-management results.

`published` and `published-packages` exclude external script writes.

## External CI and artifacts

Use [the external CI workflow](https://github.com/changenote/example/blob/main/examples/actions/external-ci.yml) when external CI must validate the selected commit.
Adapt this single-package template to your repository.

The example uses the legacy `version_outputs` key. With [structured settings](migration.md#structured-cli-settings), replace it with `additional_version_files`. Both forms use paths relative to the package directory:

```json
{
  "packages": {
    "pkg-a": {
      "path": ".",
      "version_file": "VERSION",
      "version_outputs": ["web/package.json"],
      "tag_prefix": "v"
    }
  }
}
```

Keep CI, PR management, publication, and artifact builds in separate jobs to preserve permission and validation boundaries.
Provide reusable CI and Docker workflows that accept `revision` through `workflow_call`. The Docker workflow also needs `version-tag`.

1. Gate automatic CI on `publication-needed`. Keep manual retries explicit: they can rerun CI and artifact publication even when `published=false`.
2. Validate the exact `release-commit` from inspection. Pass it as `expected-release-commit` to both `publish` preparation and `/publish` to reject a changed target after CI.
3. Build artifacts from the verified commit and tag. The template takes the first `releases` entry because it has one package. For multiple packages, select the package explicitly.

## Verification limits

Linux container tests use real Git repositories and a mocked GitHub API.
Hosted tool installation, package-cache behavior, fork settings, token permissions, and branch rules still need a disposable-repository test.
No hosted publication or registry upload is authorized by these examples.
