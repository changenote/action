# Action development

This repository contains the GitHub Actions, not the Rust CLI source.
The CLI and its crates.io and PyPI publication remain in [changenote/changenote](https://github.com/changenote/changenote).

## Repository layout

See the [entry-point overview](../README.md) for the public Actions.
Consumer workflow templates and their checks are in [changenote/example](https://github.com/changenote/example/tree/main/examples/actions).

## CLI installation

The `version` input selects the CLI, not the Action release. For repeatable runs, use an exact stable version with the required `v` prefix, such as `v0.9.2`.

From the Action repository root, install the latest stable CLI with uv:

```sh
uv tool install --no-config --no-build --default-index https://pypi.org/simple --prerelease disallow changenote
export PATH="$(uv tool dir --bin):$PATH"
changenote --version
```

For an exact version, use `uv tool install --no-config --no-build --default-index https://pypi.org/simple 'changenote==0.9.2'`.
Put the trusted executable on `PATH` for local tests.

Action installations need access to uv distribution servers and PyPI, and a compatible prebuilt wheel.
For same-job reuse, follow the [Setup instructions](github-actions-reference.md#cli-setup).

For reproducible version PRs, selection, and publication, use the same exact CLI version in every job.
A reviewed Action SHA alone does not freeze the CLI when `version` is `latest`.
Old CLI versions might not support newer configuration or release data; test the selected version before production use.

## Local checks

Install Bash, Git, `gh`, `jq`, uv, ShellCheck, actionlint, and zizmor.
Run from the repository root after installing changenote:

```sh
for script in scripts/action/*.sh; do bash -n "$script"; done
shellcheck -x scripts/action/*.sh
actionlint
zizmor --offline .github/ action.yml setup/action.yml prepare/action.yml check/action.yml manage-pr/action.yml inspect/action.yml publish/action.yml
changenote status
uv run --no-project python -m unittest discover -s tests/actions -v
uv run --no-project --with pyyaml python -m unittest discover -s tests/action_metadata -v
```

These tests run locally without hosted publication. Include Rust for the Cargo lockfile fixtures.

## Published CLI compatibility

PyPI and crates.io can publish different CLI versions. Check PyPI for Action compatibility.
Published PyPI CLI `0.13.0` supports Swift `.xcconfig` version files and `changelog.source_repository`.
Use `version: 'v0.13.0'` for reproducible checks of the current integration fixtures.
Older PyPI CLI `0.9.2` does not support these features.
Do not skip tests or use a different registry as a silent fallback.

## Structured configuration checks

PyPI CLI `0.17.0` accepts legacy settings only. The standard suites also exercise structured paths, generator arguments, and release discovery with local fixtures.
To run the real [structured configuration](migration.md#structured-cli-settings) scenarios, put a trusted CLI with that support on `PATH` and run:

```sh
uv run --no-project python -m unittest discover -s tests/actions -p structured_config_integration.py -v
```

This suite repeats the generator checks below with structured settings. It also verifies PR file filters, linked baselines, additional version files, lockfiles, and retries after a configuration change.
Run both formats with the same CLI before rollout.

## Generator integration checks

The standard suite tests Action routing, PR body extraction, failure handling, and writer flags with a CLI test double as well as the existing real CLI fixtures.
Published CLI `0.15.0` supports the existing fixtures, not `changelog.generator`.
For [changelog generator](github-actions.md#changelog-generators) changes, also put a trusted generator-capable CLI on `PATH`.
Run both standard suites above and this additional suite from the Action root:

```sh
uv run --no-project python -m unittest discover -s tests/actions -p generator_integration.py -v
```

This suite uses the real generator and replay commands, local Git repositories, a test script, and mocked GitHub requests. It does not install an unreleased CLI or change CI pins.

Before rollout, maintainers must verify the CLI and Action together in an authorized test repository.
Check token access, branch selection, co-author links, the script runtime, the reviewed PR and Release text, and a publication retry without the generator.
Publish compatible versions separately. Pin the reviewed Action SHA and the same exact CLI version in each job before enabling a generator.

## Action releases

Release the `action` package independently of the CLI. Do not copy a CLI release number into `VERSION`.

Add notes according to the [Action note policy](../.changenote/README.md), then run `changenote status`.

Review the [Release workflow](../.github/workflows/release.yml) and the local Actions together: they run from the same commit, without a separate Action SHA update.
Merge the version PR only after review and required CI. The following push to `main` publishes the version tag and GitHub Release.

Before enabling this workflow:

1. Enable **Actions > General > Allow GitHub Actions to create and approve pull requests** in repository settings.
2. Permit the release job to write contents and pull requests and to push the managed release branch.
3. Check the repository's PR review and branch rules.
   - PRs created with the default `GITHUB_TOKEN` do not trigger PR CI automatically.
   - If PR CI is required, configure a reviewed GitHub App token or PAT through `github-token`.

Adding or testing this setup does not authorize `changenote version`, `changenote tag`, or a hosted Release run.
To stop release automation, disable the workflow before recovery.
Inspect remote publication state before a retry; never move existing tags or replace published artifacts automatically.
For an unexpected CLI change with `latest`, select an exact version in the caller workflow.

## Root release controls verification

The candidate starts from `51cbfee2492850a8a5f3e131572c07914dd2f84a` (the previous reviewed Action SHA).
Before edits, the tracked diff was empty (SHA-256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`).
Only the user-supplied plan was untracked. No external consumer pins were changed.

Published PyPI CLI `0.13.0` was tested in a disposable repository without Git worktrees.
With changelog output disabled, the committed metadata-only batch tagged successfully (exit 0).
The annotated `v1.0.1` peeled to release commit `1b2deaafdaac0f28a2169fb206431b86ef47fd5d`; no changelog existed.
`release-notes --package=probe --version 1.0.1` failed (exit 1) because changelog output was disabled.
An initial tag attempt with an untracked probe log failed the clean-tree check; the clean retry above passed.
No upstream change, source installation, or tag-generation fallback is needed.

Validation tools: changenote `0.13.0`, uv `0.13.5`, PyYAML `6.0.3`, jq `1.8.1`, ShellCheck `0.11.0`, actionlint `1.7.11`, and zizmor `1.32.0`.
Missing tools were installed outside the repository.
Bash syntax, ShellCheck, actionlint, offline zizmor, `changenote status`, and `git diff --check` passed.
The 61 non-worktree metadata checks passed locally, including Markdown paths/anchors and YAML example contracts.

[Implementation CI](https://github.com/changenote/action/actions/runs/43598901257) passed 215 integration tests and all 62 metadata tests (both exit 0) at `683d59965ff2874069ccc8f9595bd51e173d6679`.
CI selected published PyPI CLI `0.13.1` through the unchanged `latest` policy; the local compatibility probe used `0.13.0`.
The first CI run found six failures in remaining old-mode fixtures and private token fallback. These were corrected before the passing runs; no required gate was waived.
The full diff was reviewed for correctness, security, lifecycle safety, compatibility, regressions, and scope.

At `683d59965ff2874069ccc8f9595bd51e173d6679`, the verified source/test diff SHA-256 was `89840be752e6ab886c841d5aa7f591c875a7fa72e84acfbadea7f1d92395bbc1`:

```sh
git diff --binary 51cbfee2492850a8a5f3e131572c07914dd2f84a -- action.yml manage-pr/action.yml scripts/action tests | sha256sum
```

[PR checks](https://github.com/changenote/action/pull/11/checks) retain complete test results for the final revision.

The full integration suite and the metadata consumer-checkout smoke test require an authorized runner for disposable Git worktrees. The original verification session prohibited worktree creation.
Review the full CI results, CLI version, exit status, and tested commit before plan completion.
Focused metadata checks can run locally without the consumer-checkout smoke test; these do not replace full CI evidence.

Hosted validation remains a separate handoff to the repository maintainer and registry/project owner.
After separate authorization, use a disposable repository, a reviewed candidate, and owner-configured credentials or Trusted Publishing.
Exercise managed-merge routing, original-run retries, draft PR creation/conversion, selected tag/Release scopes, and an explicitly approved registry upload.
Mocks do not prove event delivery, branch rules, token scopes, hosted tool setup, OIDC, registry ownership, or upload success.
Do not roll out to production or upload registry packages based only on these checks. Do not send secrets through chat.
No release workflow dispatch, version tag, package publication, or external pin migration is authorized.
See [root migration and recovery](migration.md#root-release-controls) and [rollback rules](migration.md#rollback-and-recovery).

## Action composition verification

On 2026-11-14, local verification of the seven-entry refactor passed 188 integration tests and 55 metadata tests with published CLI `0.13.0`.
Bash syntax, ShellCheck, actionlint 1.7.11, changenote status, local Markdown links, and offline zizmor checks passed.
The security scan uses the explicit annotations described below; hosted behavior remains unverified.

Historical composition validation passed 184 integration tests and 51 metadata tests with an isolated CLI 0.12.1 wheel.
Both suites also passed with a PR merge ref in the parent environment.
[Hosted composition CI](https://github.com/changenote/action/actions/runs/43580500104) subsequently passed both suites with published PyPI CLI `0.13.0`.

Audit the seven public Action definitions and repository workflows with offline zizmor.
The npm audit exception covers only the caller's exact tool version, installed without a project lockfile and with lifecycle scripts disabled.
The self-repository exceptions apply only to the reviewed event checkout because the required actionlint does not support the suggested `$/` syntax. Neither exception waives other security checks.

Production pin updates still require a reviewed, published Action SHA.
See [migration and production-pin requirements](migration.md#composable-action-interfaces).
Hosted tools, token scopes, branch rules, and publication still need a separately authorized disposable-repository test.

## Source-link rollout

For `changelog.source_repository`, run the Action test suites with a compatible CLI on `PATH`. Use the same exact `version`, such as `v0.13.0`, for PR generation, selection, and publication.
Unreleased CLI features can be tested locally with an isolated wheel built from a reviewed CLI revision.

Enabling the setting remains a separate configuration change that requires authorization.
Validate hosted behavior in an authorized disposable repository before production rollout. Local completion is not release approval.

Before downgrading tooling, remove the setting if no batch has been generated.
For an existing batch, keep compatible tooling and its historical configuration; do not edit generated links to force replay to pass.
See the CLI [rollout and recovery rules](https://github.com/changenote/changenote/blob/main/docs/development.md#source-link-rollout).

## Verification limits

Local checks do not verify hosted uv setup, registry access from runners, project tool setup, package caches, fork events, token scopes, branch rules, or deployment approvals.
A maintainer must test these settings in an authorized disposable repository before production use.
No release or remote upload is approved by this guide.
For repository publication order and production pins, see [Migration](migration.md).
